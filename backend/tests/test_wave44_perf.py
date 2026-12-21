"""WAVE 44 backend perf round 2 (seeded profile, local).

Measured before (6k posts/comments/analytics, 30 agents, 12 pages):
weekly-report 133 SQL / 462ms min, dashboard/overview 12 SQL,
posts?limit=200 1,012,038 bytes, template picker catalog rebuild
35-96ms per call (336 skill files re-read).

Contracts pinned here:
- picker catalog is cached (deep-copy isolated, pool counts still
  re-annotate motion badges, reset forces a rebuild);
- weekly report SQL is bounded independent of page/queue counts and
  latest-snapshot semantics are unchanged;
- dashboard overview SQL is bounded and counts are unchanged;
- posts summary omits content_json only; default shape unchanged;
- global search results unchanged with column-only queries;
- cron tick reports phase timings / deferred counts / budget left,
  and a still-running publish phase is not re-entered immediately;
- wave-44 indexes exist in models and the migration list.
"""
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
import backend.models.instagram_metric  # noqa: F401
from backend import template_catalog, wave4
from backend.api.main import create_app
from backend.global_search import global_search
from backend.models.agent import Agent
from backend.models.analytics import Analytics
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.comment import Comment
from backend.models.draft import Draft
from backend.models.page import Page
from backend.models.page_metric import PageMetric
from backend.models.post import Post
from backend.models.topic import Topic
from backend.models.user import User
from backend.security.auth import token_digest

UTC = timezone.utc


class Wave44PerfTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        self.now = datetime.now(UTC)
        self.sql_count = 0
        self.statements = []

        @event.listens_for(self.engine, "before_cursor_execute")
        def _count(conn, cursor, statement, params, context, executemany):
            self.sql_count += 1
            self.statements.append(statement)

        for target in ("backend.db.session.SessionLocal",
                       "backend.api.routes.auth.SessionLocal"):
            patcher = patch(target, self.sessions)
            patcher.start()
            self.addCleanup(patcher.stop)
        with self.sessions() as db:
            db.add(User(id=1, email="w44@example.test", password="x",
                        timezone="America/New_York",
                        daily_text_limit=10, daily_image_limit=4))
            db.flush()
            for pid in range(1, 7):
                db.add(Page(id=pid, user_id=1, platform="facebook",
                            page_id=f"pg-{pid}", page_name=f"Page {pid}",
                            access_token="t"))
                db.add(PageMetric(page_id=pid, fan_count=100,
                                  followers_count=110,
                                  timestamp=self.now - timedelta(days=10)))
                db.add(PageMetric(page_id=pid, fan_count=120,
                                  followers_count=135,
                                  timestamp=self.now - timedelta(hours=1)))
            db.flush()
            for aid in range(1, 7):
                db.add(Agent(id=aid, user_id=1, page_id=aid,
                             name=f"Agent {aid}", status="active",
                             posting_schedule={"type": "custom",
                                               "times": ["09:00"],
                                               "timezone": "America/New_York"}))
            db.add(AuthSession(user_id=1, token_hash=token_digest("w44"),
                               expires_at=self.now + timedelta(hours=1)))
            db.commit()
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)
        self.headers = {"Authorization": "Bearer w44"}

    def _post(self, db, **kw):
        kw.setdefault("agent_id", 1)
        kw.setdefault("page_id", 1)
        kw.setdefault("content", "hello world")
        post = Post(**kw)
        db.add(post)
        db.flush()
        return post

    # -- template catalog cache -----------------------------------------

    def test_picker_catalog_cached_isolated_and_pool_aware(self):
        template_catalog.reset_template_catalog_cache()
        self.addCleanup(template_catalog.reset_template_catalog_cache)
        first = template_catalog.picker_families()
        # Mutating a returned copy must not poison the cache.
        first[0]["templates"].clear()
        first.append({"id": "junk", "templates": []})
        second = template_catalog.picker_families()
        self.assertTrue(second[0]["templates"])
        self.assertNotIn("junk", [f["id"] for f in second])
        # Pool counts re-annotate on the copy, cache stays unannotated.
        pooled = template_catalog.picker_families({"product": 3, "footage": 2})
        motion = next(f for f in pooled if f["id"] == "motion")
        by_id = {t["id"]: t for t in motion["templates"]}
        for key in ("product-video", "raw_footage_topic_video"):
            if key in by_id:
                self.assertTrue(by_id[key]["autonomous"], key)
        plain = template_catalog.picker_families()
        motion = next(f for f in plain if f["id"] == "motion")
        by_id = {t["id"]: t for t in motion["templates"]}
        for key in ("product-video", "raw_footage_topic_video"):
            if key in by_id:
                self.assertFalse(by_id[key]["autonomous"], key)
        # Id sets come from the same catalog.
        self.assertTrue(template_catalog.motion_template_ids())
        self.assertTrue(template_catalog.video_template_ids())
        self.assertTrue(
            template_catalog.motion_template_ids()
            <= template_catalog.all_template_ids())

    # -- weekly report ----------------------------------------------------

    def test_weekly_report_bounded_sql_and_latest_semantics(self):
        monday = (self.now - timedelta(days=self.now.weekday())).replace(
            hour=12, minute=0, second=0, microsecond=0)
        with self.sessions() as db:
            for i in range(30):
                post = self._post(
                    db, agent_id=(i % 6) + 1, page_id=(i % 6) + 1,
                    content=f"published {i}", post_status="published",
                    approved=True, published_time=monday + timedelta(hours=i),
                    content_json={"slides": ["x" * 500]})
                # Stale snapshot must lose to the latest.
                db.add(Analytics(post_id=post.id, likes=999, comments=0,
                                 shares=0, impressions=10,
                                 engagement_points=9999,
                                 timestamp=self.now - timedelta(days=2)))
                db.add(Analytics(post_id=post.id, likes=2, comments=1,
                                 shares=0, impressions=100,
                                 engagement_points=i,
                                 timestamp=self.now - timedelta(days=1)))
            for i in range(30):
                self._post(db, agent_id=(i % 6) + 1, page_id=(i % 6) + 1,
                           content=f"queued {i}", post_status="scheduled",
                           approved=True,
                           scheduled_time=monday + timedelta(days=8, hours=i))
            db.commit()

            self.sql_count = 0
            report = wave4.weekly_report(
                db, user_id=1, timezone_name="UTC",
                week_start=monday.date().isoformat())
            # Bounded: published + latest analytics + top names + pages
            # + 2 sample windows + queue + drafts + IG = <= 10,
            # independent of 6 pages / 30 queued (was 2/page + 2/post).
            self.assertLessEqual(self.sql_count, 10, self.statements)
            self.assertEqual(report["posts_published"], 30)
            self.assertEqual(report["posts_measured"], 30)
            self.assertEqual(report["engagement"]["likes"], 60)
            self.assertEqual(report["top_post"]["engagement_points"], 29)
            self.assertEqual(report["next_week_scheduled"], 30)
            self.assertTrue(all(item["agent_name"] and item["page_name"]
                                for item in report["next_week_queue"]))
            self.assertEqual(len(report["followers"]["pages"]), 6)

    # -- dashboard --------------------------------------------------------

    def test_dashboard_overview_bounded_sql_counts_unchanged(self):
        with self.sessions() as db:
            self._post(db, post_status="published", approved=True,
                       published_time=self.now)
            self._post(db, post_status="scheduled", approved=False,
                       scheduled_time=self.now + timedelta(days=1))
            post = self._post(db, post_status="published", approved=True,
                              published_time=self.now - timedelta(days=1))
            db.add(Comment(post_id=post.id, comment_id="c1", author="A",
                           content="nice", reply_status="pending",
                           like_count=5))
            db.add(Draft(agent_id=1, page_id=1, topic="t", status="pending"))
            db.add(Topic(agent_id=1, title="new topic", status="new"))
            db.commit()

        self.sql_count = 0
        r = self.client.get("/dashboard/overview",
                            params={"user_id": 1}, headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        # Handler is 5 queries; auth/tenant adds the rest (was 12 total).
        self.assertLessEqual(self.sql_count, 8, self.statements)
        body = r.json()
        self.assertEqual(body["pages_connected"], 6)
        self.assertEqual(body["active_agents"], 6)
        self.assertEqual(body["total_posts"], 3)
        self.assertEqual(body["pending_post_approvals"], 1)
        self.assertEqual(body["pending_comments"], 1)
        self.assertEqual(body["pending_drafts"], 1)
        self.assertEqual(body["topics_new"], 1)
        self.assertEqual(body["timezone"], "America/New_York")

        r = self.client.get("/dashboard/top-comments",
                            params={"user_id": 1}, headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        rows = r.json()["rows"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["agent_name"], "Agent 1")
        self.assertEqual(rows[0]["like_count"], 5)

    # -- posts payload ------------------------------------------------------

    def test_posts_summary_omits_only_content_json(self):
        with self.sessions() as db:
            self._post(db, content="caption " * 50, post_status="draft",
                       content_json={"slides": [{"heading": "h" * 400}]})
            db.commit()
        full = self.client.get("/posts", headers=self.headers)
        self.assertEqual(full.status_code, 200, full.text)
        self.assertEqual(
            full.json()[0]["content_json"]["slides"][0]["heading"], "h" * 400)
        summary = self.client.get("/posts", params={"summary": "true"},
                                  headers=self.headers)
        self.assertEqual(summary.status_code, 200, summary.text)
        row = summary.json()[0]
        self.assertIsNone(row["content_json"])
        # Content stays whole (list rows seed the editor).
        self.assertEqual(row["content"], "caption " * 50)
        self.assertEqual(set(row), set(full.json()[0]))
        self.assertLess(len(summary.content), len(full.content))

    # -- global search ------------------------------------------------------

    def test_global_search_results_unchanged(self):
        with self.sessions() as db:
            self._post(db, content="needle in a post", post_status="draft",
                       content_json={"slides": ["x" * 500]})
            post = self._post(db, content="other", post_status="published")
            db.add(Comment(post_id=post.id, comment_id="c9", author="Needle",
                           content="needle comment", reply_status="pending"))
            db.add(Topic(agent_id=1, title="needle topic", status="new"))
            db.commit()
            result = global_search(db, user_id=1, query="needle")
        self.assertEqual(result["groups"]["posts"][0]["title"],
                         "needle in a post")
        self.assertEqual(result["groups"]["comments"][0]["title"],
                         "needle comment")
        self.assertEqual(result["groups"]["topics"][0]["title"],
                         "needle topic")
        self.assertGreaterEqual(result["total"], 3)

    # -- cron tick budget ---------------------------------------------------

    def test_cron_tick_reports_timings_deferred_and_budget(self):
        from backend.api.routes import cron
        from config.settings import settings

        publish_calls = []

        def publish():
            publish_calls.append(1)
            if len(publish_calls) == 1:
                return {"ok": False, "error": "publish_deadline_exceeded",
                        "still_running": True}
            return {"published": {"enqueued": 0}}

        patches = [
            patch.object(cron, "_publish_due_phase", side_effect=publish),
            patch.object(cron, "_active_agent_ids", return_value=[11, 12]),
            patch("backend.workers.tasks.scheduler_tick",
                  return_value={"ok": True,
                                "ensured": {"generation_slots_used": 0}}),
            patch("backend.workers.tasks.run_agent_cycle",
                  return_value={"ok": True, "state": {}}),
            patch("backend.workers.tasks.engagement_run_for_agent",
                  return_value={"ok": True}),
            patch("backend.workers.tasks.analytics_tick",
                  return_value={"ok": True}),
            patch("backend.workers.jobs.recover", return_value={"ok": True}),
            patch.object(settings, "cron_tick_budget_s", 240),
            patch.object(settings, "cron_tick_max_generation_slots", 2),
            patch.object(settings, "orchestrator_enabled", True),
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        results = cron._run_tick_work()
        # Still-running publish is not immediately re-entered, but the
        # post-agents phase retries for real: 2 calls, not 3.
        self.assertEqual(len(publish_calls), 2)
        self.assertEqual(results["publish_due_after_scheduler"],
                         {"skipped": "publish_already_running"})
        self.assertIn("publish_due", results["phase_ms"])
        self.assertIn("scheduler", results["phase_ms"])
        self.assertIn("agent_11", results["phase_ms"]["agent_cycles"])
        self.assertEqual(results["agent_cycles_deferred"], 0)
        self.assertEqual(results["engagement_deferred"], 0)
        self.assertGreater(results["budget_remaining_s"], 0)
        self.assertLessEqual(results["budget_remaining_s"], 240)

    def test_active_agent_ids_are_ints(self):
        from backend.api.routes import cron

        with patch("backend.db.session.SessionLocal", self.sessions):
            self.assertEqual(cron._active_agent_ids(), [1, 2, 3, 4, 5, 6])

    # -- indexes --------------------------------------------------------------

    def test_wave44_indexes_in_models_and_migration(self):
        from backend.db.migrate import PERF_INDEXES

        expected = {
            "idx_posts_status_id", "idx_posts_agent_status_times",
            "idx_comments_like_id", "idx_drafts_status_id",
            "idx_notifications_user_kind_severity",
            "idx_instagram_metrics_post_timestamp",
        }
        model_indexes = {
            index.name
            for table in Base.metadata.tables.values()
            for index in table.indexes
        }
        self.assertTrue(expected <= model_indexes, expected - model_indexes)
        migration = "\n".join(PERF_INDEXES)
        for name in expected:
            self.assertIn(name, migration)


if __name__ == "__main__":
    unittest.main()
