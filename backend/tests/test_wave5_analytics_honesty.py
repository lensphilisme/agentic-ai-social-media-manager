"""Wave 5: analytics honesty + Meta App Review pack wiring.

Proves: unmeasured posts are excluded from totals/averages/top-post and
labelled (never zero-filled or ranked by a stale points column), weekly
totals match the seeded measured posts/metrics exactly, follower delta
needs an in-week sample with a baseline (one old sample is not a 0
change), Instagram is counted-but-unmeasured with the exact permission
named, and the review pack/legal/connect copy match the code's scopes.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")
# Test-only Fernet key (not a real secret) so encrypt/decrypt_token work.
os.environ.setdefault("TOKEN_ENCRYPTION_KEY",
                      "nQq2o8OJHmBIuj9vPbgXWgSuLnB2lKukBKd8lXeUY9A=")

import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend import wave4
from backend.analytics import instagram_insights
from backend.analytics.queries import (
    best_performing_content_type, post_insights, top_performing_posts)
from backend.integrations.facebook.oauth import FACEBOOK_LOGIN_SCOPES
from backend.models.agent import Agent
from backend.models.analytics import Analytics
from backend.models.base import Base
from backend.models.page import Page
from backend.models.page_metric import PageMetric
from backend.models.post import Post
from backend.models.user import User
from backend.security.crypto import encrypt_token

UTC = timezone.utc
REPO = Path(__file__).resolve().parents[2]
# Week of Mon 2026-12-14 .. Sun 2026-12-20 in America/New_York.
WEEK = "2026-12-16"


class Wave5Base(unittest.TestCase):
    def setUp(self):
        # Full-suite import order may have built settings before this
        # module set the env var; ensure a (test-only) key either way.
        from config.settings import settings
        if not settings.token_encryption_key:
            settings.token_encryption_key = os.environ["TOKEN_ENCRYPTION_KEY"]
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False, expire_on_commit=False)
        self.db = self.sessions()
        self.db.add(User(id=2, email="u@test", password="x" * 12, plan="free",
                         timezone="America/New_York"))
        self.db.flush()
        self.page = Page(id=10, user_id=2, platform="facebook", page_id="111",
                         page_name="Mine", access_token=encrypt_token("page-token"),
                         instagram_id="ig-1", instagram_username="mine.ig")
        self.db.add(self.page)
        self.db.flush()
        self.db.add(Agent(id=20, user_id=2, page_id=10, name="Mine", status="paused"))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def _post(self, pid, *, when, points=0, measured=None, content_type="text",
              ig_media=None):
        post = Post(id=pid, agent_id=20, page_id=10, content=f"post {pid}",
                    content_type=content_type, post_status="published",
                    published_time=when, engagement_points=points,
                    instagram_media_id=ig_media,
                    instagram_status="published" if ig_media else None)
        self.db.add(post)
        self.db.flush()
        if measured is not None:
            self.db.add(Analytics(post_id=pid, timestamp=datetime(2026, 12, 16, tzinfo=UTC),
                                  **measured))
        self.db.commit()
        return post

    def _weekly(self):
        return wave4.weekly_report(self.db, user_id=2,
                                   timezone_name="America/New_York", week_start=WEEK)


class WeeklyHonestyTests(Wave5Base):
    def test_totals_avg_top_match_measured_seed_only(self):
        # Two measured posts + one unmeasured with a huge stale points
        # column: totals/avg/top must describe the measured two exactly.
        self._post(100, when=datetime(2026, 12, 15, 15, tzinfo=UTC), ig_media="ig-m1",
                   measured=dict(likes=40, comments=5, shares=2, impressions=1000,
                                 engagement_rate=0.047, engagement_points=50))
        self._post(101, when=datetime(2026, 12, 16, 15, tzinfo=UTC),
                   measured=dict(likes=3, comments=1, shares=0, impressions=100,
                                 engagement_rate=0.04, engagement_points=5))
        self._post(102, when=datetime(2026, 12, 16, 16, tzinfo=UTC), points=9999,
                   ig_media="ig-m2")
        report = self._weekly()
        self.assertEqual(report["posts_published"], 3)
        self.assertEqual(report["posts_measured"], 2)
        self.assertEqual(report["engagement"], {
            "likes": 43, "comments": 6, "shares": 2,
            "impressions": 1100, "engagement_points": 55})
        self.assertEqual(report["avg_engagement_points"], 27.5)
        self.assertEqual(report["top_post"]["post_id"], 100)
        self.assertTrue(report["top_post"]["measured"])
        self.assertIn("measured posts only", report["copy_text"])
        # Instagram: counted, unmeasured, permission named, no numbers.
        ig = report["instagram"]
        self.assertEqual(ig["posts_crossposted"], 2)
        self.assertEqual(ig["posts_measured"], 0)
        self.assertFalse(ig["measured"])
        self.assertEqual(ig["permission_needed"], "instagram_manage_insights")
        self.assertNotIn("likes", ig)
        self.assertIn("Instagram engagement is not measured yet", report["copy_text"])

    def test_none_measured_claims_no_numbers_or_top_post(self):
        self._post(100, when=datetime(2026, 12, 15, 15, tzinfo=UTC), points=9999)
        report = self._weekly()
        self.assertEqual(report["posts_measured"], 0)
        self.assertIsNone(report["avg_engagement_points"])
        self.assertIsNone(report["top_post"])
        self.assertIn("not measured yet", report["copy_text"])
        self.assertIn("no top post is claimed", report["copy_text"])

    def test_follower_delta_needs_in_week_sample_and_baseline(self):
        # One pre-week sample only: followers known, delta is NOT 0.
        self.db.add(PageMetric(page_id=10, fan_count=100, followers_count=100,
                               timestamp=datetime(2026, 12, 10, 12, tzinfo=UTC)))
        self.db.commit()
        page = self._weekly()["followers"]["pages"][0]
        self.assertEqual(page["followers"], 100)
        self.assertIsNone(page["delta"])
        self.assertIn("during this week", page["delta_reason"])
        self.assertIsNone(self._weekly()["followers"]["total_delta"])
        # Add an in-week sample: delta is the real difference.
        self.db.add(PageMetric(page_id=10, fan_count=130, followers_count=130,
                               timestamp=datetime(2026, 12, 16, 12, tzinfo=UTC)))
        self.db.commit()
        followers = self._weekly()["followers"]
        self.assertEqual(followers["pages"][0]["delta"], 30)
        self.assertEqual(followers["total_delta"], 30)
        self.assertEqual(followers["pages_measured"], 1)

    def test_follower_delta_never_mixes_followers_and_fans(self):
        # Baseline has fans only, current has both: compare fans to fans.
        self.db.add_all([
            PageMetric(page_id=10, fan_count=100, followers_count=None,
                       timestamp=datetime(2026, 12, 10, 12, tzinfo=UTC)),
            PageMetric(page_id=10, fan_count=110, followers_count=500,
                       timestamp=datetime(2026, 12, 16, 12, tzinfo=UTC)),
        ])
        self.db.commit()
        page = self._weekly()["followers"]["pages"][0]
        self.assertEqual(page["metric"], "fan_count")
        self.assertEqual(page["delta"], 10)


class QueryHonestyTests(Wave5Base):
    def test_best_content_type_measured_only(self):
        self._post(100, when=datetime(2026, 12, 15, tzinfo=UTC), content_type="photo",
                   measured=dict(likes=1, comments=0, shares=0, impressions=10,
                                 engagement_rate=0.1, engagement_points=20))
        self._post(101, when=datetime(2026, 12, 15, 1, tzinfo=UTC),
                   content_type="photo", points=9999)  # unmeasured, must not drag avg
        self._post(102, when=datetime(2026, 12, 15, 2, tzinfo=UTC),
                   content_type="video", points=9999)  # no measurements at all
        buckets = {b["content_type"]: b for b in best_performing_content_type(
            db=self.db, user_id=2, date_from=datetime(2026, 12, 14, tzinfo=UTC),
            date_to=datetime(2026, 12, 21, tzinfo=UTC))}
        self.assertEqual(buckets["photo"]["avg_engagement_points"], 20.0)
        self.assertEqual((buckets["photo"]["posts"], buckets["photo"]["posts_measured"]), (2, 1))
        self.assertIsNone(buckets["video"]["avg_engagement_points"])
        self.assertFalse(buckets["video"]["measured"])

    def test_top_posts_unmeasured_never_outranks_measured(self):
        self._post(100, when=datetime(2026, 12, 15, tzinfo=UTC),
                   measured=dict(likes=1, comments=0, shares=0, impressions=10,
                                 engagement_rate=0.1, engagement_points=5))
        self._post(101, when=datetime(2026, 12, 16, tzinfo=UTC), points=9999)
        posts = top_performing_posts(db=self.db, user_id=2)
        self.assertEqual([p["post_id"] for p in posts], [100, 101])
        self.assertFalse(posts[1]["measured"])
        self.assertEqual(posts[1]["freshness_label"], "not measured yet")
        self.assertFalse(posts[1]["impressions_measured"])

    def test_post_insights_no_deltas_when_unmeasured(self):
        self._post(100, when=datetime(2026, 12, 15, tzinfo=UTC), points=9999)
        self._post(101, when=datetime(2026, 12, 15, 1, tzinfo=UTC),
                   measured=dict(likes=1, comments=0, shares=0, impressions=10,
                                 engagement_rate=0.1, engagement_points=5))
        result = post_insights(db=self.db, post_id=100, user_id=2)
        self.assertFalse(result["post"]["measured"])
        self.assertEqual(result["vs_agent_average"], {
            "engagement_points_delta_pct": None,
            "engagement_rate_delta_pct": None,
            "impressions_delta_pct": None})


class InstagramInsightsTests(Wave5Base):
    def _transport(self, payload, status=200):
        def call(method, url, **kw):
            return SimpleNamespace(status_code=status, json=lambda: payload)
        return call

    def test_capability_blocked_without_permission(self):
        result = instagram_insights.check_capability(
            self.page, transport=self._transport({"data": [
                {"permission": "instagram_content_publish", "status": "granted"}]}))
        self.assertFalse(result["capable"])
        self.assertIn("instagram_manage_insights", result["reason"])
        self.assertIn("not measured", result["reason"])

    def test_capability_granted_and_fetch_parses_honestly(self):
        granted = instagram_insights.check_capability(
            self.page, transport=self._transport({"data": [
                {"permission": "instagram_manage_insights", "status": "granted"}]}))
        self.assertTrue(granted["capable"])
        fetched = instagram_insights.fetch_media_insights(
            self.page, "ig-m1", transport=self._transport({"data": [
                {"name": "reach", "values": [{"value": 321}]},
                {"name": "likes", "values": [{"value": 12}]},
                # comments/shares/saved omitted by Meta -> None, never 0
            ]}))
        self.assertEqual(fetched["reach"], 321)
        self.assertEqual(fetched["likes"], 12)
        self.assertIsNone(fetched["comments"])
        self.assertIsNone(fetched["shares"])
        self.assertTrue(fetched["measured"])

    def test_fetch_rejection_is_honest_and_leaks_nothing(self):
        with self.assertRaises(RuntimeError) as ctx:
            instagram_insights.fetch_media_insights(
                self.page, "ig-m1", transport=self._transport(
                    {"error": {"code": 10, "message": "secret-ish payload"}}, status=403))
        self.assertIn("instagram_manage_insights", str(ctx.exception))
        self.assertNotIn("secret-ish", str(ctx.exception))
        self.assertNotIn("page-token", str(ctx.exception))


class ReviewPackWiringTests(unittest.TestCase):
    def test_pack_names_every_scope_and_feature(self):
        doc = (REPO / "docs" / "META_APP_REVIEW.md").read_text()
        for scope in FACEBOOK_LOGIN_SCOPES:
            self.assertIn(scope, doc)
        for needed in ("pages_messaging", "instagram_manage_messages",
                       "instagram_manage_insights", "Page Public Content Access",
                       "/privacy", "/terms", "/data-deletion",
                       "/pages/connect/callback", "Screencast",
                       "REVIEWER_APP_EMAIL", "Data Deletion Instructions URL"):
            self.assertIn(needed, doc)
        # No real-looking secrets in the pack.
        self.assertNotIn("EAA", doc)

    def test_connect_page_explains_permissions(self):
        page = (REPO / "frontend/web/src/app/(panel)/pages/connect/page.tsx").read_text()
        for scope in FACEBOOK_LOGIN_SCOPES:
            self.assertIn(scope, page)
        for text in ("What you are granting", "Privacy Policy",
                     "Data Deletion", "stored encrypted"):
            self.assertIn(text, page)

    def test_legal_pages_cover_review_gaps(self):
        privacy = (REPO / "frontend/web/src/app/privacy/page.tsx").read_text()
        for text in ("AI-generated content and disclosure", "30 days",
                     "instagram", "public"):
            self.assertIn(text.lower(), privacy.lower())
        deletion = (REPO / "frontend/web/src/app/data-deletion/page.tsx").read_text()
        self.assertIn("30 days", deletion)
        for route in ("privacy", "terms", "data-deletion"):
            self.assertTrue(
                (REPO / f"frontend/web/src/app/{route}/page.tsx").exists(), route)


if __name__ == "__main__":
    unittest.main()
