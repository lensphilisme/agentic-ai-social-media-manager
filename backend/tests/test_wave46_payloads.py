"""WAVE 46 frontend payload trimming (local).

Contracts pinned here:
- GET /agents?summary=true returns picker/list rows only (no editor
  config), trimmed schedule/guardrails, page_ids intact; the default
  list shape is unchanged and much larger with fat config seeded.
- GET /agents/{id} returns one agent's full config, owner-scoped
  (foreign/missing = 404), so the edit page stops downloading all.
- GET /calendar?summary=true trims preview to 120 chars, omits
  empty/null keys and the duplicated conflict sentence; default
  shape unchanged (280 preview, hints/conflicts keys present).
- Global search results are identical with substr-capped text columns
  and the cached template haystack index (incl. after catalog reset).
"""
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
import backend.models.instagram_metric  # noqa: F401
from backend import global_search as gs
from backend import template_catalog
from backend.api.main import create_app
from backend.models.agent import Agent
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.comment import Comment
from backend.models.page import Page
from backend.models.post import Post
from backend.models.topic import Topic
from backend.models.user import User
from backend.security.auth import token_digest

UTC = timezone.utc
FAT = "config " * 400  # ~2.8KB of editor-only text per agent


class Wave46PayloadTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        self.now = datetime.now(UTC)
        for target in ("backend.db.session.SessionLocal",
                       "backend.api.routes.auth.SessionLocal"):
            patcher = patch(target, self.sessions)
            patcher.start()
            self.addCleanup(patcher.stop)
        with self.sessions() as db:
            db.add(User(id=1, email="w46@example.test", password="x",
                        timezone="America/New_York",
                        daily_text_limit=10, daily_image_limit=4))
            db.add(User(id=2, email="other@example.test", password="x",
                        timezone="UTC",
                        daily_text_limit=10, daily_image_limit=4))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook",
                        page_id="pg-1", page_name="Page 1",
                        access_token="tok"))
            db.add(Page(id=2, user_id=2, platform="facebook",
                        page_id="pg-2", page_name="Page 2",
                        access_token="tok"))
            db.flush()
            for aid in range(1, 4):
                db.add(Agent(
                    id=aid, user_id=1, page_id=1, name=f"Agent {aid}",
                    description="desc", niche="space", personality="bold",
                    tone="warm", writing_style=FAT, instructions=FAT,
                    status="active", posting_frequency=3,
                    content_mix={"memes": 40}, template_mix={"quote": 1},
                    hashtag_bank=["#a"] * 100,
                    guardrails={"preview_mode": True, "other": FAT},
                    posting_schedule={"type": "custom",
                                      "times": ["09:00", "13:00"],
                                      "timezone": "America/New_York"}))
            db.add(Agent(id=9, user_id=2, page_id=2, name="Foreign",
                         status="active"))
            db.add(AuthSession(user_id=1, token_hash=token_digest("w46"),
                               expires_at=self.now + timedelta(hours=1)))
            db.commit()
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)
        self.headers = {"Authorization": "Bearer w46"}

    # -- agents summary --------------------------------------------------

    def test_agents_summary_shape_and_default_unchanged(self):
        full = self.client.get("/agents", params={"user_id": 1},
                               headers=self.headers)
        self.assertEqual(full.status_code, 200, full.text)
        self.assertEqual(full.json()[0]["instructions"], FAT)
        self.assertIn("hashtag_bank", full.json()[0])

        summary = self.client.get(
            "/agents", params={"user_id": 1, "summary": "true"},
            headers=self.headers)
        self.assertEqual(summary.status_code, 200, summary.text)
        rows = summary.json()
        self.assertEqual([r["id"] for r in rows], [1, 2, 3])
        row = rows[0]
        for gone in ("instructions", "writing_style", "content_mix",
                     "template_mix", "hashtag_bank", "permanent_hashtags",
                     "preferred_templates", "content_types",
                     "engagement_style", "hashtags_strategy"):
            self.assertNotIn(gone, row)
        self.assertEqual(row["name"], "Agent 1")
        self.assertEqual(row["niche"], "space")
        self.assertEqual(row["page_ids"], [1])
        self.assertEqual(row["posting_schedule"],
                         {"timezone": "America/New_York"})
        self.assertEqual(row["guardrails"], {"preview_mode": True})
        self.assertEqual(row["status"], "active")
        # Fat config seeded: summary is a fraction of the full list.
        self.assertLess(len(summary.content), len(full.content) // 4)

    def test_get_single_agent_owner_scoped(self):
        r = self.client.get("/agents/2", headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["name"], "Agent 2")
        self.assertEqual(r.json()["instructions"], FAT)
        self.assertEqual(r.json()["page_ids"], [1])
        # Foreign and missing are both 404, never the other setup.
        self.assertEqual(
            self.client.get("/agents/9", headers=self.headers).status_code,
            404)
        self.assertEqual(
            self.client.get("/agents/999", headers=self.headers).status_code,
            404)

    # -- calendar summary --------------------------------------------------

    def test_calendar_summary_trims_default_unchanged(self):
        start = (self.now + timedelta(days=1)).replace(
            hour=14, minute=0, second=0, microsecond=0)
        with self.sessions() as db:
            # Two same-Page posts 10 min apart: a conflict pair, plus
            # one lonely post with no hints/conflicts.
            for i, when in enumerate((start, start + timedelta(minutes=10),
                                      start + timedelta(days=1))):
                db.add(Post(agent_id=1, page_id=1,
                            content="caption " * 80,
                            post_status="scheduled", approved=True,
                            scheduled_time=when))
            db.commit()
        params = {
            "from_iso": (start - timedelta(days=1)).isoformat(),
            "to_iso": (start + timedelta(days=3)).isoformat(),
        }
        full = self.client.get("/calendar", params=params,
                               headers=self.headers)
        self.assertEqual(full.status_code, 200, full.text)
        items = full.json()["items"]
        self.assertEqual(len(items), 3)
        self.assertEqual(len(items[0]["content"]), 280)
        self.assertTrue(items[0]["conflicts_with"])
        self.assertTrue(any("Conflict:" in h for h in items[0]["hints"]))
        self.assertIn("published_time", items[0])
        self.assertIn("instagram_status", items[0])

        summary = self.client.get(
            "/calendar", params={**params, "summary": "true"},
            headers=self.headers)
        self.assertEqual(summary.status_code, 200, summary.text)
        s_items = summary.json()["items"]
        self.assertEqual(len(s_items), 3)
        self.assertEqual(len(s_items[0]["content"]), 120)
        self.assertTrue(s_items[0]["content_truncated"])
        # Conflict ids stay; the duplicated sentence goes.
        self.assertEqual(s_items[0]["conflicts_with"],
                         items[0]["conflicts_with"])
        self.assertFalse(any("Conflict:" in h
                             for h in s_items[0].get("hints", [])))
        # Null keys omitted; lonely post omits empty arrays.
        self.assertNotIn("published_time", s_items[0])
        self.assertNotIn("instagram_status", s_items[0])
        self.assertNotIn("conflicts_with", s_items[2])
        # Names deduplicated to feed-level maps; movable derivable.
        self.assertNotIn("agent_name", s_items[0])
        self.assertNotIn("movable", s_items[0])
        self.assertEqual(summary.json()["agents"], {"1": "Agent 1"})
        self.assertEqual(summary.json()["pages"], {"1": "Page 1"})
        self.assertNotIn("agents", full.json())
        self.assertLess(len(summary.content), len(full.content))

    # -- global search ------------------------------------------------------

    def test_search_substr_and_template_index(self):
        with self.sessions() as db:
            post = Post(agent_id=1, page_id=1,
                        content="needle " + "word " * 300,
                        post_status="draft")
            db.add(post)
            db.flush()
            db.add(Comment(post_id=post.id, comment_id="c1",
                           author="Needle Fan",
                           content="needle " + "great " * 300,
                           reply_status="pending"))
            db.add(Topic(agent_id=1, title="needle topic", status="new"))
            db.commit()
            result = gs.global_search(db, user_id=1, query="needle")
        self.assertEqual(len(result["groups"]["posts"]), 1)
        self.assertTrue(result["groups"]["posts"][0]["title"]
                        .startswith("needle"))
        self.assertLessEqual(len(result["groups"]["posts"][0]["title"]), 120)
        self.assertEqual(len(result["groups"]["comments"]), 1)
        self.assertEqual(len(result["groups"]["topics"]), 1)

        # Template index: same hits on repeat + after a catalog reset
        # (new families object must rebuild the haystacks).
        first = gs._template_results("quote", 6)
        self.assertTrue(first)
        self.assertEqual(first, gs._template_results("quote", 6))
        template_catalog.reset_template_catalog_cache()
        self.addCleanup(template_catalog.reset_template_catalog_cache)
        self.assertEqual(first, gs._template_results("quote", 6))
        # Readonly accessor must not hand out a copy (that was the cost).
        self.assertIs(template_catalog.picker_families_readonly(),
                      template_catalog.picker_families_readonly())


if __name__ == "__main__":
    unittest.main()
