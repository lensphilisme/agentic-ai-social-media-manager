"""Wave 4: global search + agent health + evergreen recycling.

Owner-scoping is the point: every fixture has a second tenant with
matching text, and none of it may leak. AI caption variation is
mocked; nothing posts live.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.agent_health import agent_health
from backend.evergreen import evergreen_status, recycle_due_evergreen
from backend.global_search import global_search
from backend.models.agent import Agent
from backend.models.base import Base
from backend.models.comment import Comment
from backend.models.operations import GenerationUsage
from backend.models.orchestrator_run import OrchestratorRun
from backend.models.page import Page
from backend.models.post import Post
from backend.models.topic import Topic
from backend.models.user import User

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)


class Wave4Base(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(self.engine, autoflush=False,
                               expire_on_commit=False)()
        self.db.add_all([
            User(id=2, email="u@test", password="x" * 12, plan="free",
                 timezone="America/New_York",
                 daily_text_limit=10, daily_image_limit=5),
            User(id=3, email="o@test", password="x" * 12, plan="free"),
        ])
        self.db.flush()
        self.db.add_all([
            Page(id=10, user_id=2, platform="facebook", page_id="111",
                 page_name="Sunrise Bakery", access_token="t"),
            Page(id=11, user_id=3, platform="facebook", page_id="222",
                 page_name="Sunrise Theirs", access_token="t"),
        ])
        self.db.flush()
        self.agent = Agent(id=20, user_id=2, page_id=10, name="Sunrise Agent",
                           niche="bakery sunrise tips", status="active",
                           posting_frequency=2, guardrails={},
                           posting_schedule={"type": "custom",
                                             "times": ["09:00", "17:00"],
                                             "timezone": "UTC"})
        self.other_agent = Agent(id=21, user_id=3, page_id=11,
                                 name="Sunrise Other", status="active")
        self.db.add_all([self.agent, self.other_agent])
        self.db.flush()
        self.post = Post(id=30, agent_id=20, page_id=10,
                         content="Sunrise sourdough guide",
                         platform_post_id="fb-1", post_status="published",
                         published_time=NOW - timedelta(days=40))
        self.other_post = Post(id=31, agent_id=21, page_id=11,
                               content="Sunrise sourdough theirs",
                               platform_post_id="fb-2",
                               post_status="published",
                               published_time=NOW - timedelta(days=40))
        self.db.add_all([self.post, self.other_post])
        self.db.add_all([
            Topic(id=40, agent_id=20, title="Sunrise baking trends"),
            Topic(id=41, agent_id=21, title="Sunrise their topic"),
            Comment(id=50, post_id=30, comment_id="c50",
                    author="Ana", content="Love this sunrise loaf"),
            Comment(id=51, post_id=31, comment_id="c51",
                    author="Bob", content="Sunrise their comment"),
        ])
        self.db.commit()
        self.db.info["tenant_id"] = 2

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def _unscoped(self, fn):
        tenant = self.db.info.pop("tenant_id", None)
        try:
            return fn()
        finally:
            if tenant is not None:
                self.db.info["tenant_id"] = tenant


class SearchTests(Wave4Base):
    def test_grouped_owner_scoped(self):
        result = global_search(self.db, user_id=2, query="sunrise")
        groups = result["groups"]
        self.assertEqual([i["id"] for i in groups["agents"]], [20])
        self.assertEqual([i["id"] for i in groups["pages"]], [10])
        self.assertEqual([i["id"] for i in groups["posts"]], [30])
        self.assertEqual([i["id"] for i in groups["topics"]], [40])
        self.assertEqual([i["id"] for i in groups["comments"]], [50])
        self.assertEqual(groups["posts"][0]["href"], "/studio?post=30")
        # The other tenant searching the same word sees only theirs.
        theirs = self._unscoped(
            lambda: global_search(self.db, user_id=3, query="sunrise"))
        self.assertEqual([i["id"] for i in theirs["groups"]["posts"]], [31])

    def test_templates_and_wildcard_escape(self):
        result = global_search(self.db, user_id=2, query="quote")
        self.assertTrue(result["groups"]["templates"])
        self.assertTrue(all(i["href"] == "/templates"
                            for i in result["groups"]["templates"]))
        # %/_ are literal, not wildcards: "%sunrise" matches nothing
        # even though "sunrise" alone matches plenty.
        self.assertEqual(
            global_search(self.db, user_id=2, query="%sunrise")["total"], 0)
        self.assertEqual(
            global_search(self.db, user_id=2, query="sun_ise")["groups"]["posts"],
            [])
        self.assertEqual(
            global_search(self.db, user_id=2, query="  ")["total"], 0)

    def test_limit_per_group(self):
        for i in range(5):
            self.db.add(Post(agent_id=20, page_id=10,
                             content=f"sunrise extra {i}",
                             post_status="draft"))
        self.db.commit()
        result = global_search(self.db, user_id=2, query="sunrise",
                               limit_per_group=2)
        self.assertEqual(len(result["groups"]["posts"]), 2)


class HealthTests(Wave4Base):
    def test_health_fields_and_plain_status(self):
        self.db.add_all([
            Post(agent_id=20, page_id=10, content="queued one",
                 post_status="scheduled", approved=True,
                 scheduled_time=NOW + timedelta(hours=5)),
            Post(agent_id=20, page_id=10, content="broken",
                 post_status="failed", error_message="Graph said no"),
            OrchestratorRun(agent_id=20, user_id=2, thread_id="t1",
                            status="failed", error="run blew up",
                            created_at=NOW - timedelta(hours=2)),
            GenerationUsage(user_id=2, day="2026-12-15", kind="text",
                            count=3),
        ])
        self.db.commit()
        data = agent_health(self.db, user_id=2, now=NOW)
        self.assertEqual(len(data["agents"]), 1)  # other tenant excluded
        item = data["agents"][0]
        self.assertEqual(item["queue_depth"], 1)
        self.assertEqual(item["failures"]["failed_posts"], 1)
        self.assertEqual(item["failures"]["failed_runs_7d"], 1)
        self.assertEqual(item["failures"]["last_error"], "run blew up")
        self.assertEqual(item["token_status"], "connected")
        self.assertEqual(item["quota"]["text_used"], 3)
        self.assertEqual(item["quota"]["text_limit"], 10)
        self.assertEqual(item["quota"]["scope"], "account")
        self.assertIsNotNone(item["last_run_at"])
        self.assertIsNotNone(item["next_scheduled_post_at"])
        self.assertIsNotNone(item["next_posting_slot_at"])
        self.assertEqual(item["plain_status"], "needs_attention")
        self.assertEqual(data["summary"]["needs_attention"], 1)

    def test_paused_and_token_issue(self):
        self.agent.status = "paused"
        self.db.commit()
        item = agent_health(self.db, user_id=2, now=NOW)["agents"][0]
        self.assertEqual(item["plain_status"], "paused")
        self.assertIsNone(item["next_posting_slot_at"])

        self.agent.status = "active"
        page = self.db.get(Page, 10)
        page.credential_issue_at = NOW
        self.db.commit()
        item = agent_health(self.db, user_id=2, now=NOW)["agents"][0]
        self.assertEqual(item["token_status"], "needs_reconnect")
        self.assertIn("reconnect", item["plain_detail"])


class EvergreenTests(Wave4Base):
    def _mark(self, **kw):
        self.post.evergreen = True
        for key, value in kw.items():
            setattr(self.post, key, value)
        self.db.commit()

    def test_default_off_never_recycles(self):
        self.assertFalse(self.post.evergreen)
        result = recycle_due_evergreen(self.db, user_id=2, now=NOW)
        self.assertEqual(result["created_post_ids"], [])

    def test_due_recycles_once_then_dedupes_and_cools_down(self):
        self._mark(evergreen_cooldown_days=30, evergreen_max_recycles=6)
        self.assertEqual(evergreen_status(self.post, now=NOW), "due")
        result = recycle_due_evergreen(self.db, user_id=2, now=NOW)
        self.assertEqual(len(result["created_post_ids"]), 1)
        variant = self.db.get(Post, result["created_post_ids"][0])
        self.assertEqual(variant.evergreen_source_id, 30)
        self.assertFalse(variant.evergreen)
        self.assertEqual(variant.post_status, "scheduled")
        self.assertTrue(variant.approved)
        self.assertGreater(
            variant.scheduled_time.replace(tzinfo=timezone.utc), NOW)
        self.assertEqual(variant.content, self.post.content)
        # Cap/cooldown are consumed on publish, not creation: a pending
        # variant dedupes the second tick, status stays due.
        again = recycle_due_evergreen(self.db, user_id=2, now=NOW)
        self.assertEqual(again["created_post_ids"], [])
        self.assertEqual(again["skipped"].get("variant_already_pending"), 1)
        self.assertEqual(self.post.evergreen_recycle_count, 0)
        # After cooldown but variant still pending: dedupe holds.
        later = NOW + timedelta(days=31)
        blocked = recycle_due_evergreen(self.db, user_id=2, now=later)
        self.assertEqual(blocked["created_post_ids"], [])
        self.assertEqual(blocked["skipped"].get("variant_already_pending"), 1)
        # Variant published -> next recycle allowed, count increments.
        variant.post_status = "published"
        self.db.commit()
        third = recycle_due_evergreen(self.db, user_id=2, now=later)
        self.assertEqual(len(third["created_post_ids"]), 1)
        # Count increments in publishing.py when a variant publishes;
        # manual status flip here bypasses that hook.
        self.assertEqual(self.post.evergreen_recycle_count, 0)

    def test_cap_and_paused_agent_and_owner_scope(self):
        self._mark(evergreen_cooldown_days=1, evergreen_max_recycles=1,
                   evergreen_recycle_count=1)
        self.assertEqual(evergreen_status(self.post, now=NOW), "exhausted")
        result = recycle_due_evergreen(self.db, user_id=2, now=NOW)
        self.assertEqual(result["created_post_ids"], [])

        self._mark(evergreen_max_recycles=6, evergreen_recycle_count=0)
        self.agent.status = "paused"
        self.db.commit()
        result = recycle_due_evergreen(self.db, user_id=2, now=NOW)
        self.assertEqual(result["skipped"].get("agent_not_active"), 1)
        # Other owner cannot recycle my post via their scope.
        self.agent.status = "active"
        self.db.commit()
        result = self._unscoped(
            lambda: recycle_due_evergreen(self.db, user_id=3, now=NOW))
        self.assertEqual(result["created_post_ids"], [])

    def test_preview_mode_variant_is_draft(self):
        self.agent.guardrails = {"preview_mode": True}
        self.db.commit()
        self._mark(evergreen_cooldown_days=1)
        result = recycle_due_evergreen(self.db, user_id=2, now=NOW)
        variant = self.db.get(Post, result["created_post_ids"][0])
        self.assertEqual(variant.post_status, "draft")
        self.assertFalse(variant.approved)
        self.assertIsNone(variant.scheduled_time)

    def test_vary_caption_optional_with_fallback(self):
        self._mark(evergreen_cooldown_days=1, evergreen_vary_caption=True)
        with patch("backend.evergreen._varied_caption",
                   return_value="Fresh sunrise words") as varied:
            result = recycle_due_evergreen(self.db, user_id=2, now=NOW)
        varied.assert_called_once()
        variant = self.db.get(Post, result["created_post_ids"][0])
        self.assertEqual(variant.content, "Fresh sunrise words")

    def test_route_toggle_rejects_unpublished_and_other_owner(self):
        from fastapi import HTTPException

        from backend.api.routes.wave4 import (
            EvergreenUpdateRequest, list_evergreen, update_evergreen)

        class Req:
            pass

        with patch("backend.api.routes.wave4.require_user",
                   return_value=type("U", (), {"id": 2})()):
            item = update_evergreen(
                30, EvergreenUpdateRequest(evergreen=True, cooldown_days=14),
                Req(), db=self.db)
            self.assertTrue(item["evergreen"])
            self.assertEqual(item["cooldown_days"], 14)
            listing = list_evergreen(Req(), db=self.db)
            self.assertEqual([i["post_id"] for i in listing["items"]], [30])
            draft = Post(agent_id=20, page_id=10, content="draft",
                         post_status="draft")
            self.db.add(draft)
            self.db.commit()
            with self.assertRaises(HTTPException):
                update_evergreen(
                    draft.id, EvergreenUpdateRequest(evergreen=True),
                    Req(), db=self.db)
        with patch("backend.api.routes.wave4.require_user",
                   return_value=type("U", (), {"id": 3})()):
            with self.assertRaises(HTTPException) as ctx:
                self._unscoped(lambda: update_evergreen(
                    30, EvergreenUpdateRequest(evergreen=False),
                    Req(), db=self.db))
            self.assertEqual(ctx.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
