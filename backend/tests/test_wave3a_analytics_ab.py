"""Wave 3A: analytics depth + A/B UI backend contract.

Covers per-post insights (history, vs agent average, template rank),
best-time honesty (insufficient data never invents a slot), template
performance, date/page/agent filters, and ownership scoping on both
the analytics and /ab endpoints (foreign ids 404, never leak).
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.analytics.queries import best_time_to_post, post_insights, template_performance
from backend.api.routes import ab as ab_routes
from backend.api.routes import analytics as analytics_routes
from backend.models.ab_test import ABTest, ABTestResult
from backend.models.agent import Agent
from backend.models.analytics import Analytics
from backend.models.base import Base
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.security.tenant import scope_session

UTC = timezone.utc


def _request(user):
    return SimpleNamespace(state=SimpleNamespace(user=user), method="GET", headers={})


class Wave3ATests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                                    poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        with self.sessions() as db:
            for uid in (1, 2):
                db.add(User(id=uid, email=f"u{uid}@test.local", password="x" * 12,
                            plan="admin", timezone="America/New_York"))
                db.flush()
                db.add(Page(id=uid, user_id=uid, platform="facebook",
                            page_id=f"p{uid}", page_name=f"Page {uid}",
                            access_token="test-only"))
                db.flush()
                agent = Agent(id=uid, user_id=uid, page_id=uid, name=f"Agent {uid}",
                              description="d")
                agent.pages = [db.get(Page, uid)]
                db.add(agent)
            db.commit()
        self.user1 = SimpleNamespace(id=1, timezone="America/New_York")
        self.user2 = SimpleNamespace(id=2, timezone="America/New_York")

    def tearDown(self):
        self.engine.dispose()

    def _post(self, db, *, owner=1, when=None, template=None, points=10, rate=0.05,
              impressions=1000, measured=True, content="hello world post"):
        post = Post(agent_id=owner, page_id=owner, content=content, content_type="text",
                    post_status="published", template_key=template,
                    published_time=when or datetime(2026, 12, 1, 14, tzinfo=UTC),
                    engagement_points=points, engagement_score=rate)
        db.add(post)
        db.commit()
        db.refresh(post)
        if measured:
            db.add(Analytics(post_id=post.id, likes=points, comments=1, shares=0,
                             impressions=impressions, engagement_rate=rate,
                             engagement_points=points,
                             timestamp=datetime(2026, 12, 2, tzinfo=UTC)))
            db.commit()
        return post

    # -- post insights ---------------------------------------------------
    def test_post_insights_history_average_and_template(self):
        with self.sessions() as db:
            target = self._post(db, template="bold_pop", points=30, rate=0.09)
            db.add(Analytics(post_id=target.id, likes=5, comments=0, shares=0,
                             impressions=200, engagement_rate=0.025, engagement_points=5,
                             timestamp=datetime(2026, 12, 1, 20, tzinfo=UTC)))
            self._post(db, template="bold_pop", points=10, rate=0.03)
            self._post(db, template="clean_lower", points=20, rate=0.06)
            db.commit()
            result = post_insights(db=db, post_id=target.id, user_id=1)
        self.assertEqual([h["engagement_points"] for h in result["history"]], [5, 30])
        self.assertEqual(result["post"]["agent_name"], "Agent 1")
        # Peers average 15 points; target 30 => +100%.
        self.assertEqual(result["agent_average"]["posts"], 2)
        self.assertAlmostEqual(result["vs_agent_average"]["engagement_points_delta_pct"], 100.0)
        self.assertEqual(result["template_performance"]["posts"], 2)
        self.assertEqual(result["template_performance"]["rank_by_points"], 1)

    def test_post_insights_foreign_post_is_none_and_route_404s(self):
        with self.sessions() as db:
            foreign = self._post(db, owner=2)
            self.assertIsNone(post_insights(db=db, post_id=foreign.id, user_id=1))
            scope_session(db, 1)
            with self.assertRaises(HTTPException) as ctx:
                analytics_routes.post_insights_endpoint(foreign.id, _request(self.user1), db=db)
            self.assertEqual(ctx.exception.status_code, 404)

    def test_post_insights_unmeasured_post_is_honest(self):
        with self.sessions() as db:
            post = self._post(db, measured=False, points=0, rate=0.0)
            result = post_insights(db=db, post_id=post.id, user_id=1)
        self.assertEqual(result["history"], [])
        self.assertFalse(result["post"]["measured"])
        self.assertIsNone(result["agent_average"]["avg_engagement_points"])
        self.assertIsNone(result["vs_agent_average"]["engagement_points_delta_pct"])

    # -- filters -----------------------------------------------------------
    def test_filters_date_page_agent_and_foreign_404(self):
        with self.sessions() as db:
            early = self._post(db, when=datetime(2026, 11, 5, 15, tzinfo=UTC), points=5)
            late = self._post(db, when=datetime(2026, 12, 10, 15, tzinfo=UTC), points=50)
            self._post(db, owner=2, when=datetime(2026, 12, 10, 15, tzinfo=UTC), points=99)
            scope_session(db, 1)
            req = _request(self.user1)
            ranged = analytics_routes.top_posts(req, date_from="2026-12-01",
                                                date_to="2026-12-31", limit=10, db=db)["posts"]
            self.assertEqual([p["post_id"] for p in ranged], [late.id])
            by_page = analytics_routes.engagement_rate(req, page_id=1, limit=50, db=db)["series"]
            self.assertEqual({p["post_id"] for p in by_page}, {early.id, late.id})
            with self.assertRaises(HTTPException) as ctx:
                analytics_routes.top_posts(req, agent_id=2, limit=10, db=db)
            self.assertEqual(ctx.exception.status_code, 404)
            with self.assertRaises(HTTPException) as ctx:
                analytics_routes.top_posts(req, page_id=2, limit=10, db=db)
            self.assertEqual(ctx.exception.status_code, 404)
            with self.assertRaises(HTTPException) as ctx:
                analytics_routes.top_posts(req, date_from="2026-12-31",
                                           date_to="2026-12-01", limit=10, db=db)
            self.assertEqual(ctx.exception.status_code, 400)
            with self.assertRaises(HTTPException) as ctx:
                analytics_routes.follower_growth(2, req, days=30, db=db)
            self.assertEqual(ctx.exception.status_code, 404)

    # -- template performance ----------------------------------------------
    def test_template_performance_measured_only(self):
        with self.sessions() as db:
            self._post(db, template="bold_pop", points=30)
            self._post(db, template="bold_pop", points=10)
            self._post(db, template="ghost", measured=False)
            self._post(db, template=None, points=99)
            self._post(db, owner=2, template="bold_pop", points=99)
            rows = template_performance(db=db, user_id=1)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["template_key"], "bold_pop")
        self.assertEqual(rows[0]["posts"], 2)
        self.assertEqual(rows[0]["avg_engagement_points"], 20)

    # -- best time -----------------------------------------------------------
    def test_best_time_insufficient_data_is_honest(self):
        with self.sessions() as db:
            empty = best_time_to_post(db=db, user_id=1, timezone_name="America/New_York")
            self.assertFalse(empty["sufficient"])
            self.assertEqual(empty["suggestions"], [])
            for i in range(3):
                self._post(db, when=datetime(2026, 12, 1 + i, 14, tzinfo=UTC))
            thin = best_time_to_post(db=db, user_id=1, timezone_name="America/New_York")
        self.assertFalse(thin["sufficient"])
        self.assertEqual(thin["posts_analyzed"], 3)
        self.assertIn("at least 8", thin["reason"])
        self.assertEqual(thin["suggestions"], [])

    def test_best_time_suggests_own_best_slot_in_user_timezone(self):
        with self.sessions() as db:
            # Tuesdays 14:00 UTC = 09:00 New York, strong; other slots weak.
            for week in range(3):
                self._post(db, when=datetime(2026, 11, 3, 14, tzinfo=UTC)
                           + timedelta(weeks=week), points=100)
            for i in range(6):
                self._post(db, when=datetime(2026, 11, 4 + i, 20, tzinfo=UTC), points=5)
            result = best_time_to_post(db=db, user_id=1, timezone_name="America/New_York")
        self.assertTrue(result["sufficient"])
        top = result["suggestions"][0]
        self.assertEqual((top["weekday_label"], top["hour"], top["posts"]), ("Tuesday", 9, 3))
        self.assertGreater(top["vs_overall_pct"], 0)

    # -- A/B -----------------------------------------------------------------
    def _ab_payload(self, **kw):
        base = dict(agent_id=1, niche="budget meals", topic=None, kind="caption_template",
                    template_a="bold_pop", template_b="clean_lower")
        base.update(kw)
        return ab_routes.ABTestCreate(**base)

    def test_ab_create_list_decide_results_ownership(self):
        with self.sessions() as db:
            scope_session(db, 1)
            req = _request(self.user1)
            created = ab_routes.create_test(self._ab_payload(), req, db=db)["test"]
            self.assertEqual(created["kind_label"], "Caption style")
            self.assertFalse(created["can_decide"])
            self.assertIn("needs 3 more", created["explanation"])
            with self.assertRaises(HTTPException) as ctx:  # foreign agent
                ab_routes.create_test(self._ab_payload(agent_id=2, template_a="x"), req, db=db)
            self.assertEqual(ctx.exception.status_code, 404)

            for _ in range(3):
                db.add(ABTestResult(ab_test_id=created["id"], template_key="bold_pop",
                                    impressions=1000, engagement_rate=0.05,
                                    engagement_points=50))
                db.add(ABTestResult(ab_test_id=created["id"], template_key="clean_lower",
                                    impressions=1000, engagement_rate=0.04,
                                    engagement_points=40))
            db.commit()
            listed = ab_routes.list_tests(req, db=db)["tests"]
            self.assertEqual(len(listed), 1)
            self.assertTrue(listed[0]["can_decide"])
            self.assertEqual(listed[0]["variants"]["a"]["samples"], 3)

            decided = ab_routes.decide_test(created["id"], req, db=db)["test"]
            self.assertEqual(decided["status"], "decided")
            self.assertEqual(decided["winner"], "bold_pop")
            self.assertIn("won", decided["explanation"])
            detail = ab_routes.get_test(created["id"], req, db=db)
            self.assertEqual(len(detail["results"]), 6)

        with self.sessions() as db:  # other tenant sees nothing, cannot decide
            scope_session(db, 2)
            req2 = _request(self.user2)
            self.assertEqual(ab_routes.list_tests(req2, db=db)["tests"], [])
            with self.assertRaises(HTTPException) as ctx:
                ab_routes.decide_test(created["id"], req2, db=db)
            self.assertEqual(ctx.exception.status_code, 404)
            with self.assertRaises(HTTPException) as ctx:
                ab_routes.performance(req2, agent_id=1, db=db)
            self.assertEqual(ctx.exception.status_code, 404)

    def test_ab_decide_without_enough_data_stays_undecided(self):
        with self.sessions() as db:
            scope_session(db, 1)
            req = _request(self.user1)
            created = ab_routes.create_test(self._ab_payload(), req, db=db)["test"]
            result = ab_routes.decide_test(created["id"], req, db=db)["test"]
            self.assertEqual(result["status"], "awaiting_metrics")
            self.assertIsNone(result["winner"])
            self.assertIn("Still collecting", result["explanation"])


if __name__ == "__main__":
    unittest.main()
