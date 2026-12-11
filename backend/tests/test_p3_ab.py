"""P3 A/B template selection tests (unittest, in-memory SQLite).

Covers: choose_template with no data (default + awaiting_metrics),
with 3+ samples per variant and a 25% margin (winner + exact reason
format), with a 5% margin below threshold (stays on default),
decide_ab_test flipping status and recording winner/margin,
record_variant_result incrementing samples, and sync from Analytics
rows creating results only for posts that have metrics (a post with no
Analytics row creates nothing).
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401  (register all models)
from backend.models.ab_test import ABTest, ABTestResult
from backend.models.agent import Agent
from backend.models.analytics import Analytics
from backend.models.base import Base
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.orchestrator.ab_select import (
    choose_template,
    decide_ab_test,
    record_post_template,
    record_variant_result,
    sync_ab_results_from_analytics,
)

NICHE = "budget meals"
KIND = "caption_template"
A = "hormozi_classic"
B = "hormozi_current"


class ABSelectTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        with self.sessions() as db:
            db.add(User(id=1, email="one@test.local", password="x", plan="admin"))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="one",
                        access_token="tok"))
            db.flush()
            agent = Agent(id=1, user_id=1, page_id=1, name="Anna", description="space")
            agent.pages = [db.get(Page, 1)]
            db.add(agent)
            db.commit()

    def tearDown(self):
        self.engine.dispose()

    def _make_test(self, db, **overrides):
        kwargs = dict(agent_id=1, niche=NICHE, kind=KIND, template_a=A, template_b=B)
        kwargs.update(overrides)
        test = ABTest(**kwargs)
        db.add(test)
        db.commit()
        db.refresh(test)
        return test

    def _make_post(self, db, template_key, ab_test_id=None):
        post = Post(agent_id=1, page_id=1, content="hello world", content_type="text",
                    post_status="published", template_key=template_key,
                    ab_test_id=ab_test_id)
        db.add(post)
        db.commit()
        db.refresh(post)
        return post

    def _record(self, db, test_id, template_key, rate, post_id=None):
        return record_variant_result(
            db, ab_test_id=test_id, template_key=template_key, post_id=post_id,
            impressions=1000, engagement_rate=rate, engagement_points=int(rate * 1000),
        )

    # -- choose_template -------------------------------------------------

    def test_no_data_returns_default_awaiting_metrics(self):
        with self.sessions() as db:
            result = choose_template(
                db, niche=NICHE, kind=KIND, candidates=[A, B], default=A)
            self.assertEqual(result["template_key"], A)
            self.assertEqual(result["status"], "awaiting_metrics")
            self.assertEqual(result["reason"], f"no measured data yet — using default {A}")
            self.assertIsNone(result["evidence"]["ab_test_id"])

    def test_test_without_rows_returns_default(self):
        with self.sessions() as db:
            self._make_test(db)
            result = choose_template(
                db, niche=NICHE, kind=KIND, candidates=[A, B], default=A)
            self.assertEqual(result["template_key"], A)
            self.assertEqual(result["status"], "awaiting_metrics")
            self.assertEqual(result["evidence"]["ab_test_id"], 1)

    def test_winner_with_25pct_margin(self):
        with self.sessions() as db:
            test = self._make_test(db)
            for _ in range(3):
                self._record(db, test.id, A, 0.05)
                self._record(db, test.id, B, 0.04)
            result = choose_template(
                db, niche=NICHE, kind=KIND, candidates=[A, B], default=B)
            self.assertEqual(result["template_key"], A)
            self.assertEqual(result["status"], "decided")
            self.assertEqual(
                result["reason"],
                "chosen because it outperformed hormozi_current by 25% on 3 posts",
            )
            self.assertEqual(result["evidence"]["samples_a"], 3)
            self.assertEqual(result["evidence"]["samples_b"], 3)

    def test_margin_below_threshold_stays_on_default(self):
        with self.sessions() as db:
            test = self._make_test(db)
            for _ in range(3):
                self._record(db, test.id, A, 0.042)
                self._record(db, test.id, B, 0.04)
            result = choose_template(
                db, niche=NICHE, kind=KIND, candidates=[A, B], default=B)
            self.assertEqual(result["template_key"], B)
            self.assertEqual(result["status"], "awaiting_metrics")
            self.assertIn("no measured data yet", result["reason"])

    def test_too_few_samples_stays_on_default(self):
        with self.sessions() as db:
            test = self._make_test(db)
            for _ in range(2):
                self._record(db, test.id, A, 0.05)
                self._record(db, test.id, B, 0.04)
            result = choose_template(
                db, niche=NICHE, kind=KIND, candidates=[A, B], default=B)
            self.assertEqual(result["template_key"], B)
            self.assertEqual(result["status"], "awaiting_metrics")

    def test_decided_test_keeps_recorded_winner(self):
        with self.sessions() as db:
            test = self._make_test(db)
            for _ in range(3):
                self._record(db, test.id, A, 0.05)
                self._record(db, test.id, B, 0.04)
            decide_ab_test(db, test.id)
            result = choose_template(
                db, niche=NICHE, kind=KIND, candidates=[A, B], default=B)
            self.assertEqual(result["template_key"], A)
            self.assertEqual(result["status"], "decided")
            self.assertEqual(
                result["reason"],
                "chosen because it outperformed hormozi_current by 25% on 3 posts",
            )

    # -- decide_ab_test ---------------------------------------------------

    def test_decide_flips_status_and_records_winner_margin(self):
        with self.sessions() as db:
            test = self._make_test(db)
            for _ in range(3):
                self._record(db, test.id, A, 0.05)
                self._record(db, test.id, B, 0.04)
            outcome = decide_ab_test(db, test.id)
            self.assertEqual(outcome["status"], "decided")
            self.assertEqual(outcome["winner"], A)
            self.assertAlmostEqual(outcome["winner_margin_pct"], 25.0)
            self.assertEqual(outcome["samples_a"], 3)
            self.assertEqual(outcome["samples_b"], 3)
            stored = db.get(ABTest, test.id)
            self.assertEqual(stored.status, "decided")
            self.assertIsNotNone(stored.decided_at)

    def test_decide_leaves_thin_test_awaiting_metrics(self):
        with self.sessions() as db:
            test = self._make_test(db)
            self._record(db, test.id, A, 0.09)
            self._record(db, test.id, B, 0.01)
            outcome = decide_ab_test(db, test.id)
            self.assertEqual(outcome["status"], "awaiting_metrics")
            self.assertIsNone(outcome["winner"])

    # -- record_variant_result --------------------------------------------

    def test_record_variant_result_increments_samples(self):
        with self.sessions() as db:
            test = self._make_test(db)
            self._record(db, test.id, A, 0.05)
            self._record(db, test.id, A, 0.06)
            self._record(db, test.id, B, 0.04)
            stored = db.get(ABTest, test.id)
            self.assertEqual(stored.samples_a, 2)
            self.assertEqual(stored.samples_b, 1)
            rows = db.query(ABTestResult).filter(ABTestResult.ab_test_id == test.id).all()
            self.assertEqual(len(rows), 3)

    def test_record_variant_result_unknown_test_raises(self):
        with self.sessions() as db:
            with self.assertRaises(ValueError):
                record_variant_result(
                    db, ab_test_id=999, template_key=A, post_id=None,
                    impressions=0, engagement_rate=0.0, engagement_points=0,
                )

    # -- record_post_template ---------------------------------------------

    def test_record_post_template_stamps_post(self):
        with self.sessions() as db:
            test = self._make_test(db)
            post = self._make_post(db, None)
            record_post_template(db, post, f"carousel_cover:numbered", ab_test_id=test.id)
            stored = db.get(Post, post.id)
            self.assertEqual(stored.template_key, "carousel_cover:numbered")
            self.assertEqual(stored.ab_test_id, test.id)

    # -- sync_ab_results_from_analytics -----------------------------------

    def test_sync_creates_results_only_for_posts_with_metrics(self):
        with self.sessions() as db:
            test = self._make_test(db)
            with_metrics = self._make_post(db, A, ab_test_id=test.id)
            without_metrics = self._make_post(db, B, ab_test_id=test.id)
            db.add(Analytics(post_id=with_metrics.id, likes=40, comments=5, shares=5,
                             impressions=1000, engagement_rate=0.05,
                             engagement_points=50))
            db.commit()
            outcome = sync_ab_results_from_analytics(db)
            self.assertEqual(outcome["results_created"], 1)
            self.assertEqual(outcome["results_updated"], 0)
            self.assertEqual(outcome["posts_skipped_no_metrics"], 1)
            rows = db.query(ABTestResult).filter(ABTestResult.ab_test_id == test.id).all()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0].post_id, with_metrics.id)
            self.assertEqual(rows[0].template_key, A)
            self.assertAlmostEqual(rows[0].engagement_rate, 0.05)
            stored = db.get(ABTest, test.id)
            self.assertEqual(stored.samples_a, 1)
            self.assertEqual(stored.samples_b, 0)
            # Re-sync updates in place instead of double-counting.
            outcome2 = sync_ab_results_from_analytics(db)
            self.assertEqual(outcome2["results_created"], 0)
            self.assertEqual(outcome2["results_updated"], 1)
            rows2 = db.query(ABTestResult).filter(ABTestResult.ab_test_id == test.id).all()
            self.assertEqual(len(rows2), 1)

    def test_sync_ignores_posts_without_template_or_test(self):
        with self.sessions() as db:
            post = self._make_post(db, None)
            db.add(Analytics(post_id=post.id, likes=10, comments=0, shares=0,
                             impressions=100, engagement_rate=0.10,
                             engagement_points=10))
            db.commit()
            outcome = sync_ab_results_from_analytics(db)
            self.assertEqual(outcome["results_created"], 0)
            self.assertEqual(db.query(ABTestResult).count(), 0)


if __name__ == "__main__":
    unittest.main()
