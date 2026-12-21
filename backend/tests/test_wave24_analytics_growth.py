"""Wave 24 analytics/growth UX+correctness (local, no push).

Proves: top-posts ranks by measured points in SQL (a stale-column
crowd cannot push the true best out), NULL/negative legacy metrics
never crash averages/templates/rank, follower series reports
truncation and drops the partial oldest day, best-time explains
itself and refuses a zero-engagement "best" slot, competitor shares
exclude missing nodes (not averaged as 0) with per-metric sample
sizes, competitor growth delta/stale is measured-only, and the CSV
cell sanitiser keeps formula protection on its fast path.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave24_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")
os.environ.setdefault(
    "TOKEN_ENCRYPTION_KEY", "nQq2o8OJHmBIuj9vPbgXWgSuLnB2lKukBKd8lXeUY9A=")

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.analytics.competitors import _growth_summary, snapshot_competitor
from backend.analytics.queries import (
    best_performing_content_type, best_time_to_post,
    follower_growth_over_time, follower_series_both, post_insights,
    template_performance, top_performing_posts)
from backend.api.routes.operations import _csv_cell
from backend.models.agent import Agent
from backend.models.analytics import Analytics
from backend.models.base import Base
from backend.models.feature_stack import CompetitorPage, CompetitorSnapshot
from backend.models.page import Page
from backend.models.page_metric import PageMetric
from backend.models.post import Post
from backend.models.user import User
from backend.security.crypto import encrypt_token

UTC = timezone.utc
NOW = datetime.now(UTC)


class Wave24Base(unittest.TestCase):
    def setUp(self):
        from config.settings import settings
        if not settings.token_encryption_key:
            settings.token_encryption_key = os.environ["TOKEN_ENCRYPTION_KEY"]
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(self.engine, autoflush=False,
                               expire_on_commit=False)()
        self.db.add(User(id=2, email="u@test", password="x" * 12,
                         plan="free", timezone="UTC"))
        self.db.flush()
        self.db.add(Page(id=10, user_id=2, platform="facebook", page_id="111",
                         page_name="Mine",
                         access_token=encrypt_token("page-token")))
        self.db.flush()
        self.db.add(Agent(id=20, user_id=2, page_id=10, name="Mine",
                          status="paused"))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def _post(self, pid, *, when=None, stale_points=0, measured=None,
              content_type="text", template_key=None):
        post = Post(id=pid, agent_id=20, page_id=10, content=f"post {pid}",
                    content_type=content_type, template_key=template_key,
                    post_status="published",
                    published_time=when or NOW - timedelta(days=1),
                    engagement_points=stale_points)
        self.db.add(post)
        self.db.flush()
        if measured is not None:
            self.db.add(Analytics(post_id=pid, timestamp=NOW, **measured))
        self.db.commit()
        return post


class TopPostsTests(Wave24Base):
    def test_measured_best_not_pushed_out_by_stale_crowd(self):
        # 510 unmeasured posts with huge stale points used to fill the
        # 500-candidate pool and exclude the true measured best.
        for pid in range(1000, 1510):
            self._post(pid, stale_points=99999)
        self._post(2000, stale_points=0, measured=dict(
            likes=9, comments=1, shares=0, impressions=100,
            engagement_rate=0.1, engagement_points=42))
        self._post(2001, stale_points=0, measured=dict(
            likes=1, comments=0, shares=0, impressions=10,
            engagement_rate=0.1, engagement_points=3))
        top = top_performing_posts(db=self.db, user_id=2, limit=2)
        self.assertEqual([p["post_id"] for p in top], [2000, 2001])
        self.assertTrue(all(p["measured"] for p in top))

    def test_null_and_negative_legacy_metrics_do_not_crash(self):
        self._post(3000, template_key="quote-a", measured=dict(
            likes=None, comments=-4, shares=None, impressions=None,
            engagement_rate=None, engagement_points=None))
        self._post(3001, template_key="quote-a", measured=dict(
            likes=5, comments=1, shares=1, impressions=50,
            engagement_rate=0.14, engagement_points=10))
        templates = template_performance(db=self.db, user_id=2)
        self.assertEqual(templates[0]["total_impressions"], 50)
        self.assertEqual(templates[0]["avg_engagement_points"], 5.0)
        buckets = best_performing_content_type(db=self.db, user_id=2)
        self.assertEqual(buckets[0]["avg_engagement_points"], 5.0)
        insights = post_insights(db=self.db, post_id=3001, user_id=2)
        self.assertEqual(insights["template_performance"]["rank_by_points"], 1)
        self.assertEqual(insights["agent_average"]["avg_likes"], 0.0)


class FollowerSeriesTests(Wave24Base):
    def test_negative_counts_never_charted_and_meta_reported(self):
        self.db.add_all([
            PageMetric(page_id=10, fan_count=-5, followers_count=100,
                       timestamp=NOW - timedelta(days=2)),
            PageMetric(page_id=10, fan_count=50, followers_count=-1,
                       timestamp=NOW - timedelta(days=1)),
            PageMetric(page_id=10, fan_count=60, followers_count=120,
                       timestamp=NOW),
        ])
        self.db.commit()
        meta: dict = {}
        fan, followers = follower_series_both(
            db=self.db, page_id=10, days=30, user_id=2, meta=meta)
        self.assertEqual([r["fan_count"] for r in fan], [50, 60])
        self.assertEqual([r["followers_count"] for r in followers], [100, 120])
        self.assertFalse(meta["truncated"])
        self.assertEqual(meta["days_requested"], 30)
        # Foreign page: empty, not another tenant's series.
        fan2, _ = follower_series_both(db=self.db, page_id=10, user_id=999)
        self.assertEqual(fan2, [])

    def test_truncation_reported_and_partial_day_dropped(self):
        # >10000 samples inside the window: oldest day is partial.
        base = NOW - timedelta(days=20)
        self.db.add_all([
            PageMetric(page_id=10, fan_count=1000 + i,
                       timestamp=base + timedelta(minutes=i))
            for i in range(10050)
        ])
        self.db.commit()
        meta: dict = {}
        series = follower_growth_over_time(
            db=self.db, page_id=10, days=30, user_id=2, meta=meta)
        self.assertTrue(meta["truncated"])
        self.assertEqual(meta["days_returned"], len(series))
        self.assertGreater(series[0]["day"], base.date().isoformat())


class BestTimeExplainTests(Wave24Base):
    def _seed(self, points_by_slot):
        pid = 4000
        for (weekday_offset, hour), points_list in points_by_slot.items():
            for points in points_list:
                when = (datetime(2026, 12, 7, hour, tzinfo=UTC)
                        + timedelta(days=weekday_offset))  # 2026-12-07 = Monday
                self._post(pid, when=when, measured=dict(
                    likes=points, comments=0, shares=0, impressions=100,
                    engagement_rate=points / 100, engagement_points=points))
                pid += 1

    def test_suggestion_explains_sample_confidence_and_method(self):
        self._seed({(0, 9): [50, 60], (1, 9): [1, 1], (2, 9): [1, 1],
                    (3, 9): [1, 1]})
        result = best_time_to_post(db=self.db, user_id=2, timezone_name="UTC")
        self.assertTrue(result["sufficient"])
        self.assertIn("not a prediction", result["method"])
        top = result["suggestions"][0]
        self.assertEqual((top["weekday_label"], top["hour"]), ("Monday", 9))
        self.assertEqual(top["confidence"], "low")
        self.assertEqual(top["sample_share_pct"], 25.0)
        self.assertTrue(top["beats_overall_average"])
        self.assertIn("2 measured post(s)", top["explanation"])
        self.assertIn("only 2 post(s)", top["caution"])

    def test_zero_engagement_has_no_best_time(self):
        self._seed({(0, 9): [0, 0], (1, 9): [0, 0], (2, 9): [0, 0],
                    (3, 9): [0, 0]})
        result = best_time_to_post(db=self.db, user_id=2, timezone_name="UTC")
        self.assertFalse(result["sufficient"])
        self.assertEqual(result["suggestions"], [])
        self.assertIn("no engagement yet", result["reason"])


class CompetitorTests(Wave24Base):
    def test_missing_shares_excluded_not_averaged_as_zero(self):
        competitor = CompetitorPage(
            id=1, user_id=2, platform="facebook",
            platform_page_id="999", label="")
        self.db.add(competitor)
        self.db.commit()

        def transport(method, url, params=None):
            if url.endswith("/posts"):
                return SimpleNamespace(status_code=200, json=lambda: {"data": [
                    {"created_time": "2026-12-19T10:00:00+0000",
                     "shares": {"count": 10},
                     "reactions": {"summary": {"total_count": 4}},
                     "comments": {"summary": {"total_count": 2}}},
                    {"created_time": "2026-12-20T10:00:00+0000",
                     # no shares node, no summaries: unmeasured, not 0
                     },
                ]})
            return SimpleNamespace(status_code=200, json=lambda: {
                "name": "Rival", "fan_count": 500, "followers_count": 600,
                "talking_about_count": True})  # bool is not a count

        snap = snapshot_competitor(self.db, competitor, transport=transport)
        self.assertEqual(snap.status, "ok")
        self.assertIsNone(snap.talking_about_count)
        engagement = snap.engagement
        self.assertEqual(engagement["avg_shares"], 10.0)
        self.assertEqual(engagement["shares_sampled"], 1)
        self.assertEqual(engagement["reactions_sampled"], 1)
        self.assertEqual(engagement["posts_sampled"], 2)
        self.assertEqual(engagement["latest_post_at"],
                         "2026-12-20T10:00:00+0000")

    def test_growth_delta_needs_two_snapshots_and_flags_stale(self):
        def snap(days_ago, followers):
            return CompetitorSnapshot(
                competitor_id=1, status="ok", followers_count=followers,
                fan_count=followers - 10,
                captured_at=NOW - timedelta(days=days_ago))

        one = _growth_summary([snap(0, 100)])
        self.assertFalse(one["measured"])
        self.assertIsNone(one["followers_delta"])
        two = _growth_summary([snap(0, 130), snap(10, 100)])  # newest first
        self.assertTrue(two["measured"])
        self.assertEqual(two["followers_delta"], 30)
        self.assertEqual(two["followers_delta_pct"], 30.0)
        self.assertEqual(two["followers_per_day"], 3.0)
        self.assertFalse(two["stale"])
        stale = _growth_summary([snap(5, 130), snap(15, 100)])
        self.assertTrue(stale["stale"])


class CsvCellTests(unittest.TestCase):
    def test_formula_protection_survives_fast_path(self):
        self.assertEqual(_csv_cell("hello world"), "hello world")
        self.assertEqual(_csv_cell("123 go"), "123 go")
        self.assertEqual(_csv_cell("=SUM(A1:A2)"), "'=SUM(A1:A2)")
        self.assertEqual(_csv_cell("  +cmd"), "'  +cmd")
        self.assertEqual(_csv_cell("\t=cmd"), "'\t=cmd")
        self.assertEqual(_csv_cell("＝SUM(A1)"), "'＝SUM(A1)")  # fullwidth =
        self.assertEqual(_csv_cell("@handle"), "'@handle")
        self.assertEqual(_csv_cell(""), "")
        self.assertEqual(_csv_cell(None), "")
        self.assertEqual(_csv_cell(42), 42)


if __name__ == "__main__":
    unittest.main()
