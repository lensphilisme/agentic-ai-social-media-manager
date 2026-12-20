"""Wave 6 child E: performance fixes + content series planner.

Perf: dashboard conditional-aggregation counts stay correct with fewer
queries, agent/influencer lists no longer N+1 the pages M2M, analytics
latest-snapshot picks the newest row, perf indexes exist in both the
models and migrate.PERF_INDEXES.
Series: plan N parts, schedule staggered, empty parts never schedule,
status derives from posts, cancel/edit/isolation.
"""
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/wave6_test.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.models import draft, draft_variant, engagement_task, agent_action_log, ab_test  # noqa: F401
from backend.api.main import create_app
from backend.models.agent import Agent
from backend.models.analytics import Analytics
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.comment import Comment
from backend.models.page import Page
from backend.models.page_metric import PageMetric
from backend.models.post import Post
from backend.models.user import User
from backend.security.auth import token_digest


class Wave6Base(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                                    poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        self.now = datetime.now(timezone.utc)
        for target in ("backend.db.session.SessionLocal", "backend.api.routes.auth.SessionLocal"):
            patcher = patch(target, self.sessions)
            patcher.start()
            self.addCleanup(patcher.stop)
        with self.sessions() as db:
            for uid in (1, 2):
                db.add(User(id=uid, email=f"w6-{uid}@example.test", password="x" * 20,
                            timezone="America/New_York"))
                db.flush()
                db.add(Page(id=uid, user_id=uid, platform="facebook", page_id=f"pg-{uid}",
                            page_name=f"Page {uid}", access_token="tok"))
                db.flush()
                db.add(Agent(id=uid, user_id=uid, page_id=uid, name=f"Agent {uid}",
                             status="active"))
                db.add(AuthSession(user_id=uid, token_hash=token_digest(f"w6-{uid}"),
                                   expires_at=self.now + timedelta(hours=1)))
            db.commit()
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)
        self.one = {"Authorization": "Bearer w6-1"}
        self.two = {"Authorization": "Bearer w6-2"}

    def count_queries(self, fn):
        counter = {"n": 0}

        def _count(conn, cursor, statement, parameters, context, executemany):
            counter["n"] += 1

        event.listen(self.engine, "before_cursor_execute", _count)
        try:
            result = fn()
        finally:
            event.remove(self.engine, "before_cursor_execute", _count)
        return result, counter["n"]


class SeriesTests(Wave6Base):
    def _create(self, **over):
        payload = {
            "title": "Boiler mistakes", "brief": "5-part series", "agent_id": 1,
            "part_count": 3, "cadence_hours": 24,
            "start_at": (self.now + timedelta(days=1)).isoformat(),
            "parts": [{"title": "Mistake one", "body": "Body one"},
                      {"title": "", "body": "Body two"},
                      {"title": "Finale", "body": "Body three"}],
            "schedule": True,
        }
        payload.update(over)
        return self.client.post("/series", json=payload, headers=self.one)

    def test_create_and_schedule_staggered(self):
        r = self._create()
        self.assertEqual(r.status_code, 200, r.text)
        series = r.json()["series"]
        self.assertEqual(series["status"], "scheduled")
        self.assertEqual(series["scheduled_count"], 3)
        times = [datetime.fromisoformat(p["scheduled_time"]) for p in series["parts"]]
        self.assertEqual(times[1] - times[0], timedelta(hours=24))
        self.assertEqual(times[2] - times[1], timedelta(hours=24))
        with self.sessions() as db:
            posts = db.query(Post).order_by(Post.scheduled_time).all()
            self.assertEqual(len(posts), 3)
            self.assertTrue(all(p.post_status == "scheduled" and p.approved for p in posts))
            self.assertIn("Part 1/3: Mistake one", posts[0].content)
            self.assertIn("Part 2/3", posts[1].content)
            self.assertEqual(posts[0].content_json["series_part"], 1)

    def test_empty_part_never_schedules(self):
        r = self._create(parts=[{"body": "One"}, {"body": "  "}, {"body": "Three"}])
        self.assertEqual(r.status_code, 400, r.text)
        self.assertIn("2", r.json()["detail"])
        with self.sessions() as db:
            self.assertEqual(db.query(Post).count(), 0)
        # Saving the plan without scheduling is fine, then fill + schedule.
        r = self._create(schedule=False,
                         parts=[{"body": "One"}, {"body": ""}, {"body": "Three"}])
        self.assertEqual(r.status_code, 200, r.text)
        sid = r.json()["series"]["id"]
        self.assertEqual(r.json()["series"]["status"], "planned")
        r = self.client.post(f"/series/{sid}/schedule", json={}, headers=self.one)
        self.assertEqual(r.status_code, 400, r.text)
        r = self.client.patch(f"/series/{sid}/parts/2", json={"body": "Two now"},
                              headers=self.one)
        self.assertEqual(r.status_code, 200, r.text)
        r = self.client.post(f"/series/{sid}/schedule", json={}, headers=self.one)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(len(r.json()["scheduled"]), 3)
        # Re-scheduling is a no-op (no double posts).
        r = self.client.post(f"/series/{sid}/schedule", json={}, headers=self.one)
        self.assertEqual(r.json()["scheduled"], [])
        with self.sessions() as db:
            self.assertEqual(db.query(Post).count(), 3)

    def test_status_derives_from_posts_and_cancel(self):
        sid = self._create().json()["series"]["id"]
        with self.sessions() as db:
            post = db.query(Post).order_by(Post.id).first()
            post.post_status = "published"
            post.published_time = self.now
            db.commit()
        r = self.client.get(f"/series/{sid}", headers=self.one)
        self.assertEqual(r.json()["series"]["status"], "in_progress")
        self.assertEqual(r.json()["series"]["published_count"], 1)
        # Editing a published part is refused; a scheduled part syncs its post.
        r = self.client.patch(f"/series/{sid}/parts/1", json={"body": "late edit"},
                              headers=self.one)
        self.assertEqual(r.status_code, 400, r.text)
        r = self.client.patch(f"/series/{sid}/parts/2", json={"body": "Edited two"},
                              headers=self.one)
        self.assertEqual(r.status_code, 200, r.text)
        with self.sessions() as db:
            contents = [p.content for p in db.query(Post).order_by(Post.id)]
            self.assertIn("Edited two", contents[1])
        r = self.client.post(f"/series/{sid}/cancel", json={}, headers=self.one)
        self.assertEqual(r.json()["canceled_posts"], 2)
        self.assertEqual(r.json()["series"]["status"], "canceled")
        with self.sessions() as db:
            statuses = [p.post_status for p in db.query(Post).order_by(Post.id)]
            self.assertEqual(statuses, ["published", "canceled", "canceled"])

    def test_isolation_and_validation(self):
        sid = self._create().json()["series"]["id"]
        for method, url in (("get", f"/series/{sid}"),
                            ("post", f"/series/{sid}/cancel"),
                            ("delete", f"/series/{sid}")):
            r = getattr(self.client, method)(url, headers=self.two,
                                             **({"json": {}} if method == "post" else {}))
            self.assertEqual(r.status_code, 404, (method, r.text))
        r = self.client.get("/series", headers=self.two)
        self.assertEqual(r.json()["series"], [])
        # Another user's agent cannot be used.
        r = self._create(agent_id=2)
        self.assertEqual(r.status_code, 404, r.text)
        # Past start refused when scheduling.
        r = self._create(start_at=(self.now - timedelta(days=1)).isoformat())
        self.assertEqual(r.status_code, 400, r.text)
        # Part count bounds (pydantic).
        r = self._create(part_count=1, parts=[{"body": "x"}])
        self.assertEqual(r.status_code, 422, r.text)


class PerfTests(Wave6Base):
    def test_dashboard_counts_and_query_budget(self):
        with self.sessions() as db:
            db.add_all([
                Post(id=11, agent_id=1, page_id=1, content="pub today",
                     post_status="published", approved=True, published_time=self.now),
                Post(id=12, agent_id=1, page_id=1, content="upcoming",
                     post_status="scheduled", approved=True,
                     scheduled_time=self.now + timedelta(days=1)),
                Post(id=13, agent_id=1, page_id=1, content="needs approval",
                     post_status="scheduled", approved=False,
                     scheduled_time=self.now + timedelta(days=2)),
                Post(id=14, agent_id=1, page_id=1, content="draft", post_status="draft"),
                Post(id=21, agent_id=2, page_id=2, content="other",
                     post_status="published", approved=True, published_time=self.now),
            ])
            db.flush()
            db.add_all([
                Comment(id=31, post_id=11, comment_id="c1", content="hi",
                        reply_status="replied", replied_at=self.now),
                Comment(id=32, post_id=11, comment_id="c2", content="yo",
                        reply_status="pending"),
                Comment(id=33, post_id=11, comment_id="c3", content="hey",
                        reply_status="review"),
            ])
            db.add_all([
                PageMetric(id=41, page_id=1, fan_count=100, followers_count=90,
                           timestamp=self.now - timedelta(days=1)),
                PageMetric(id=42, page_id=1, fan_count=110, followers_count=None,
                           timestamp=self.now),
            ])
            db.commit()
        r, queries = self.count_queries(
            lambda: self.client.get("/dashboard/overview?user_id=1&days=30", headers=self.one))
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["total_posts"], 4)
        self.assertEqual(body["posts_published_today"], 1)
        self.assertEqual(body["scheduled_posts_upcoming"], 2)
        self.assertEqual(body["pending_post_approvals"], 1)
        self.assertEqual(body["comments_replied_today"], 1)
        self.assertEqual(body["total_comments_replied"], 1)
        self.assertEqual(body["pending_comments"], 2)
        self.assertEqual(body["pages_connected"], 1)
        self.assertEqual(body["active_agents"], 1)
        self.assertTrue(body["follower_growth"])
        self.assertTrue(body["followers_series"])
        # Was 18 SQL/req in the seeded profile (13 counts + 2 follower
        # queries + auth); conditional aggregation + one follower query.
        self.assertLessEqual(queries, 12, f"dashboard used {queries} queries")

    def test_agent_list_no_n_plus_1(self):
        with self.sessions() as db:
            for aid in range(10, 20):
                db.add(Agent(id=aid, user_id=1, page_id=1, name=f"Agent {aid}",
                             status="active"))
            db.commit()
        r, queries = self.count_queries(
            lambda: self.client.get("/agents?user_id=1", headers=self.one))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(len(r.json()), 11)
        self.assertTrue(all(a["page_ids"] == [1] for a in r.json()))
        # Was 23 SQL for 10 agents (lazy pages + primary db.get each).
        self.assertLessEqual(queries, 8, f"agents list used {queries} queries")
        r, queries = self.count_queries(
            lambda: self.client.get("/influencers", headers=self.one))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertLessEqual(queries, 8, f"influencers list used {queries} queries")

    def test_latest_analytics_snapshot_wins(self):
        with self.sessions() as db:
            db.add(Post(id=11, agent_id=1, page_id=1, content="pub",
                        post_status="published", approved=True,
                        published_time=self.now - timedelta(days=1),
                        platform_post_id="fb-11"))
            db.flush()
            db.add_all([
                Analytics(id=51, post_id=11, likes=1, impressions=10,
                          engagement_points=5, timestamp=self.now - timedelta(days=1)),
                Analytics(id=52, post_id=11, likes=9, impressions=99,
                          engagement_points=50, timestamp=self.now),
                # Same timestamp, lower id: must not win over id 52.
                Analytics(id=50, post_id=11, likes=3, impressions=30,
                          engagement_points=15, timestamp=self.now),
            ])
            db.commit()
            from backend.analytics.queries import _latest_map, top_performing_posts
            latest = _latest_map(db, [11])
            self.assertEqual(latest[11].id, 52)
            top = top_performing_posts(db=db, user_id=1, limit=5)
            self.assertEqual(top[0]["likes"], 9)
            self.assertEqual(top[0]["engagement_points"], 50)

    def test_perf_indexes_in_models_and_migrate(self):
        from backend.db.migrate import PERF_INDEXES
        migrate_names = {stmt.split()[5] for stmt in PERF_INDEXES}
        model_names = {idx.name for table in Base.metadata.tables.values()
                       for idx in table.indexes if idx.name}
        self.assertTrue(migrate_names <= model_names,
                        f"migrate-only indexes: {migrate_names - model_names}")
        self.assertIn("idx_posts_status_scheduled", model_names)
        self.assertIn("idx_content_series_user_status", model_names)


if __name__ == "__main__":
    unittest.main()
