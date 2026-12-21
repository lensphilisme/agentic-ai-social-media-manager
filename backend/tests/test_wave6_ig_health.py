"""Wave 6 child C: IG insights store + Page health score.

Proves: snapshots persist only when instagram_manage_insights is
verified present (omitted metrics NULL, real zeros kept), the weekly
report shows real IG totals only from in-week snapshots and otherwise
the exact unmeasured block (never zeros), and the Page health score is
computed from token state / recent failures / cadence / measured-only
engagement with honest insufficient-data states.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")
os.environ.setdefault("TOKEN_ENCRYPTION_KEY",
                      "nQq2o8OJHmBIuj9vPbgXWgSuLnB2lKukBKd8lXeUY9A=")

import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend import wave4
from backend.analytics.collector import collect_instagram_metrics
from backend.analytics.page_health import page_health
from backend.models.agent import Agent
from backend.models.analytics import Analytics
from backend.models.base import Base
from backend.models.instagram_metric import InstagramMetric
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.security.crypto import encrypt_token

UTC = timezone.utc
REPO = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 19, 12, tzinfo=UTC)


class Wave6Base(unittest.TestCase):
    def setUp(self):
        from config.settings import settings
        if not settings.token_encryption_key:
            settings.token_encryption_key = os.environ["TOKEN_ENCRYPTION_KEY"]
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(self.engine, autoflush=False, expire_on_commit=False)()
        self.db.add(User(id=2, email="u@test", password="x" * 12, plan="free",
                         timezone="America/New_York"))
        self.db.flush()
        self.page = Page(id=10, user_id=2, platform="facebook", page_id="111",
                         page_name="Mine", access_token=encrypt_token("page-token"),
                         instagram_id="ig-1", instagram_username="mine.ig",
                         created_at=datetime(2026, 11, 1, tzinfo=UTC))
        self.db.add(self.page)
        self.db.flush()
        self.db.add(Agent(id=20, user_id=2, page_id=10, name="Mine", status="active",
                          posting_frequency=1))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def _post(self, pid, *, when, ig_media=None, status="published", ig_status=None):
        post = Post(id=pid, agent_id=20, page_id=10, content=f"post {pid}",
                    post_status=status, published_time=when if status == "published" else None,
                    publish_started_at=when, created_at=when,
                    instagram_media_id=ig_media,
                    instagram_status=ig_status or ("published" if ig_media else None))
        self.db.add(post)
        self.db.commit()
        return post

    def _transport(self, *, granted, calls):
        def call(method, url, **kw):
            calls.append(url)
            if url.endswith("me/permissions"):
                data = ([{"permission": "instagram_manage_insights", "status": "granted"}]
                        if granted else
                        [{"permission": "instagram_content_publish", "status": "granted"}])
                return SimpleNamespace(status_code=200, json=lambda: {"data": data})
            return SimpleNamespace(status_code=200, json=lambda: {"data": [
                {"name": "reach", "values": [{"value": 321}]},
                {"name": "likes", "values": [{"value": 0}]},  # real measured zero
                # comments/shares/saved omitted by Meta -> NULL, never 0
            ]})
        return call


class InstagramStoreTests(Wave6Base):
    def test_no_permission_writes_nothing_and_never_fetches(self):
        self._post(100, when=NOW - timedelta(days=1), ig_media="ig-m1")
        calls = []
        sampled, rows = collect_instagram_metrics(
            db=self.db, transport=self._transport(granted=False, calls=calls))
        self.assertEqual((sampled, rows), (0, 0))
        self.assertEqual(self.db.query(InstagramMetric).count(), 0)
        self.assertTrue(all(u.endswith("me/permissions") for u in calls))

    def test_granted_persists_snapshot_nulls_and_real_zero(self):
        self._post(100, when=NOW - timedelta(days=1), ig_media="ig-m1")
        self._post(101, when=NOW - timedelta(days=1), ig_media="ig-m2")
        calls = []
        sampled, rows = collect_instagram_metrics(
            db=self.db, user_id=2, transport=self._transport(granted=True, calls=calls))
        self.assertEqual((sampled, rows), (2, 2))
        # Capability verified once per Page, not per post.
        self.assertEqual(sum(u.endswith("me/permissions") for u in calls), 1)
        row = self.db.query(InstagramMetric).filter_by(post_id=100).one()
        self.assertEqual((row.reach, row.likes), (321, 0))
        self.assertIsNone(row.comments)
        self.assertIsNone(row.shares)
        self.assertIsNone(row.saved)
        self.assertEqual(row.instagram_media_id, "ig-m1")

    def test_weekly_unmeasured_block_exact_without_snapshots(self):
        self._post(100, when=datetime(2026, 12, 15, 15, tzinfo=UTC), ig_media="ig-m1")
        report = wave4.weekly_report(self.db, user_id=2,
                                     timezone_name="America/New_York", week_start="2026-12-16")
        ig = report["instagram"]
        self.assertFalse(ig["measured"])
        self.assertEqual(ig["posts_measured"], 0)
        self.assertNotIn("totals", ig)
        self.assertNotIn("likes", ig)
        self.assertIn("no Instagram numbers are reported", report["copy_text"])

    def test_weekly_real_totals_latest_in_week_snapshot_only(self):
        self._post(100, when=datetime(2026, 12, 15, 15, tzinfo=UTC), ig_media="ig-m1")
        self._post(101, when=datetime(2026, 12, 16, 15, tzinfo=UTC), ig_media="ig-m2")
        self.db.add_all([
            # Older snapshot for 100 — superseded by the Dec 17 one.
            InstagramMetric(post_id=100, page_id=10, instagram_media_id="ig-m1",
                            reach=100, likes=1, timestamp=datetime(2026, 12, 16, tzinfo=UTC)),
            InstagramMetric(post_id=100, page_id=10, instagram_media_id="ig-m1",
                            reach=321, likes=12, comments=None, shares=2, saved=None,
                            timestamp=datetime(2026, 12, 17, tzinfo=UTC)),
            # After week end: must not inflate this week's report.
            InstagramMetric(post_id=100, page_id=10, instagram_media_id="ig-m1",
                            reach=99999, likes=9999,
                            timestamp=datetime(2026, 12, 25, tzinfo=UTC)),
        ])
        self.db.commit()
        report = wave4.weekly_report(self.db, user_id=2,
                                     timezone_name="America/New_York", week_start="2026-12-16")
        ig = report["instagram"]
        self.assertTrue(ig["measured"])
        self.assertEqual((ig["posts_crossposted"], ig["posts_measured"]), (2, 1))
        self.assertEqual(ig["totals"]["reach"], 321)
        self.assertEqual(ig["totals"]["likes"], 12)
        self.assertIsNone(ig["totals"]["comments"])  # never zero-filled
        self.assertIsNone(ig["totals"]["saved"])
        self.assertEqual(ig["totals_measured_posts"]["reach"], 1)
        self.assertEqual(ig["permission_needed"], "instagram_manage_insights")
        self.assertIn("321 reach", report["copy_text"])
        self.assertIn("remain unmeasured", report["copy_text"])
        self.assertNotIn("99999", report["copy_text"])


class PageHealthTests(Wave6Base):
    def _seed_activity(self, *, measured_engagement=True):
        for i in range(7):  # 7 published in window (expected 14 at 1/day)
            self._post(100 + i, when=NOW - timedelta(days=1, hours=i))
        self._post(200, when=NOW - timedelta(days=1), status="failed")
        if measured_engagement:
            self.db.add(Analytics(post_id=100, likes=40, comments=5, shares=5,
                                  impressions=1000, engagement_rate=0.05,
                                  engagement_points=55, timestamp=NOW))
            self.db.commit()

    def test_score_components_exact(self):
        self._seed_activity()
        health = page_health(self.db, self.page, now=NOW)
        by_key = {c["key"]: c for c in health["components"]}
        self.assertEqual(by_key["token_health"]["score"], 100.0)
        self.assertEqual(by_key["recent_failures"]["score"], 87.5)  # 7/8
        self.assertEqual(by_key["cadence"]["score"], 50.0)  # 7 vs 14 expected
        self.assertEqual(by_key["engagement"]["score"], 100.0)  # 5% rate
        self.assertEqual(health["score"], 84.4)
        self.assertEqual(health["status"], "healthy")
        self.assertEqual(health["measured_weight"], 100)

    def test_unmeasured_engagement_excluded_never_zero(self):
        self._seed_activity(measured_engagement=False)
        health = page_health(self.db, self.page, now=NOW)
        by_key = {c["key"]: c for c in health["components"]}
        self.assertIsNone(by_key["engagement"]["score"])
        self.assertEqual(by_key["engagement"]["status"], "insufficient_data")
        # Renormalised over the 80 measured weight, not dragged down by 0.
        self.assertEqual(health["measured_weight"], 80)
        self.assertEqual(health["score"], 80.5)

    def test_insufficient_data_when_only_token_known(self):
        self.db.query(Agent).update({Agent.status: "paused"})
        self.db.commit()
        health = page_health(self.db, self.page, now=NOW)
        self.assertIsNone(health["score"])
        self.assertEqual(health["status"], "insufficient_data")
        self.assertIn("Not enough measured data", health["summary"])

    def test_credential_issue_zeroes_token_component(self):
        self.page.credential_issue_at = NOW
        self.db.commit()
        self._seed_activity()
        health = page_health(self.db, self.page, now=NOW)
        by_key = {c["key"]: c for c in health["components"]}
        self.assertEqual(by_key["token_health"]["score"], 0.0)
        self.assertEqual(health["status"], "at_risk")  # (0+2187.5+1250+2000)/100=54.4
        self.assertEqual(health["score"], 54.4)

    def test_endpoints_and_foreign_404(self):
        from backend.api.routes.pages import get_page_health, list_page_health
        self._seed_activity()
        listed = list_page_health(user_id=2, db=self.db)
        self.assertEqual([p["page_id"] for p in listed["pages"]], [10])
        self.assertEqual(get_page_health(10, db=self.db)["score"], 84.4)
        self.db.info["tenant_id"] = 999
        with self.assertRaises(HTTPException) as ctx:
            get_page_health(10, db=self.db)
        self.assertEqual(ctx.exception.status_code, 404)


class WiringTests(unittest.TestCase):
    def test_model_and_migration_registered(self):
        self.assertIn("instagram_metrics", Base.metadata.tables)
        migrate = (REPO / "backend/db/migrate.py").read_text()
        self.assertIn("CREATE TABLE IF NOT EXISTS instagram_metrics", migrate)
        collector = (REPO / "backend/analytics/collector.py").read_text()
        self.assertIn("collect_instagram_metrics(db=db, user_id=user_id)", collector)

    def test_ui_cards_honest_states(self):
        # Wave 25: health cards moved into PagesClient; the honest
        # states live across page (fetch) + client (render).
        pages = (REPO / "frontend/web/src/app/(panel)/pages/page.tsx").read_text()
        pages += (REPO / "frontend/web/src/components/PagesClient.tsx").read_text()
        for text in ("Page health", "Insufficient data", "insufficient data",
                     "/pages/health?user_id="):
            self.assertIn(text, pages)
        weekly = (REPO / "frontend/web/src/components/WeeklyReport.tsx").read_text()
        self.assertIn("measured posts only", weekly)
        self.assertIn("instagram_manage_insights", weekly)


if __name__ == "__main__":
    unittest.main()
