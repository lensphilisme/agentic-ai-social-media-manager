"""Multi-page agents (Phase A): unified selection, per-page queue, publish fix."""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import backend.models  # noqa: F401
from backend import publishing
from backend.api.routes.agents import create_agent, list_agents, update_agent
from backend.api.routes.posts import create_post
from backend.api.schemas.agent import AgentCreateRequest, AgentUpdateRequest
from backend.api.schemas.post import PostCreateRequest
from backend.models.agent import Agent
from backend.models.base import Base
from backend.models.page import Page
from backend.models.post import Post
from backend.models.topic import Topic
from backend.models.user import User
from backend.page_selection import selected_page_ids, selected_pages
from backend.workers import tasks


class MultiPageAgentTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.factory()
        self.user = User(email="owner@local", password="x")
        self.other = User(email="other@local", password="x")
        self.db.add_all([self.user, self.other])
        self.db.flush()
        self.pages = []
        for i in range(3):
            page = Page(
                user_id=self.user.id, platform="facebook", page_id=f"fb-{i}",
                page_name=f"Page {i}", access_token="x",
                instagram_username=f"ig{i}" if i == 0 else None,
            )
            self.db.add(page)
            self.pages.append(page)
        self.foreign = Page(user_id=self.other.id, platform="facebook", page_id="fb-x", access_token="x")
        self.db.add(self.foreign)
        self.db.commit()
        for page in self.pages:
            self.db.refresh(page)
        self.db.refresh(self.foreign)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def make_agent(self, page_ids, **overrides):
        payload = AgentCreateRequest(
            user_id=self.user.id, page_ids=page_ids, name="Multi", **overrides
        )
        return create_agent(payload, db=self.db)

    # -- creation / selection ------------------------------------------------

    def test_create_with_page_ids_fills_m2m_primary_first(self):
        resp = self.make_agent([self.pages[1].id, self.pages[0].id, self.pages[2].id])
        self.assertEqual(resp.page_id, self.pages[1].id)
        self.assertEqual(resp.page_ids, [self.pages[1].id, self.pages[0].id, self.pages[2].id])
        agent = self.db.get(Agent, resp.id)
        self.assertEqual({p.id for p in agent.pages}, {p.id for p in self.pages})

    def test_create_legacy_single_page_id_still_works_and_fills_m2m(self):
        payload = AgentCreateRequest(user_id=self.user.id, page_id=self.pages[0].id, name="Legacy")
        resp = create_agent(payload, db=self.db)
        self.assertEqual(resp.page_ids, [self.pages[0].id])
        agent = self.db.get(Agent, resp.id)
        self.assertEqual([p.id for p in agent.pages], [self.pages[0].id])

    def test_create_rejects_foreign_and_missing_pages(self):
        with self.assertRaises(HTTPException) as ctx:
            self.make_agent([self.pages[0].id, self.foreign.id])
        self.assertEqual(ctx.exception.status_code, 403)
        with self.assertRaises(HTTPException) as ctx:
            self.make_agent([999999])
        self.assertEqual(ctx.exception.status_code, 400)

    def test_create_requires_a_page(self):
        with self.assertRaises(Exception):
            AgentCreateRequest(user_id=self.user.id, name="NoPage")

    def test_update_replaces_selection_and_primary(self):
        resp = self.make_agent([self.pages[0].id])
        updated = update_agent(
            resp.id,
            AgentUpdateRequest(page_ids=[self.pages[2].id, self.pages[1].id]),
            db=self.db,
        )
        self.assertEqual(updated.page_id, self.pages[2].id)
        self.assertEqual(updated.page_ids, [self.pages[2].id, self.pages[1].id])
        with self.assertRaises(HTTPException):
            update_agent(resp.id, AgentUpdateRequest(page_ids=[]), db=self.db)

    def test_list_reports_page_ids_with_legacy_fallback(self):
        # Legacy agent: M2M empty, only primary page_id set.
        legacy = Agent(user_id=self.user.id, page_id=self.pages[0].id, name="Old")
        self.db.add(legacy)
        self.db.commit()
        listed = {a.id: a for a in list_agents(user_id=self.user.id, db=self.db)}
        self.assertEqual(listed[legacy.id].page_ids, [self.pages[0].id])
        self.assertEqual(selected_page_ids(self.db, legacy), {self.pages[0].id})
        self.assertEqual([p.id for p in selected_pages(self.db, legacy)], [self.pages[0].id])

    # -- publishing ----------------------------------------------------------

    def _publish_setup(self):
        resp = self.make_agent([self.pages[0].id, self.pages[1].id])
        client = MagicMock()
        client.post_to_facebook = AsyncMock(return_value={"id": "fb-post"})
        patchers = [
            patch.object(publishing, "SessionLocal", self.factory),
            patch.object(publishing, "build_facebook_mcp_client", return_value=client),
        ]
        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)
        return resp, client

    def _queued_post(self, agent_id, page_id):
        post = Post(
            agent_id=agent_id, page_id=page_id, content="Hello",
            approved=True, post_status="queued",
        )
        self.db.add(post)
        self.db.commit()
        return post

    def test_publish_allowed_to_secondary_selected_page(self):
        resp, client = self._publish_setup()
        post = self._queued_post(resp.id, self.pages[1].id)
        result = publishing.publish_prepared_post(post.id)
        self.assertTrue(result["ok"], result)
        client.post_to_facebook.assert_awaited_once()

    def test_publish_blocked_to_unselected_page_with_clear_error(self):
        resp, client = self._publish_setup()
        post = self._queued_post(resp.id, self.pages[2].id)
        result = publishing.publish_prepared_post(post.id)
        self.assertFalse(result["ok"])
        self.assertIn("not selected for the agent", result["error"])
        client.post_to_facebook.assert_not_called()

    def test_create_post_route_allows_selected_blocks_unselected(self):
        resp = self.make_agent([self.pages[0].id, self.pages[1].id])
        ok = create_post(
            PostCreateRequest(agent_id=resp.id, page_id=self.pages[1].id, content="Hi"),
            db=self.db,
        )
        self.assertEqual(ok.page_id, self.pages[1].id)
        with self.assertRaises(HTTPException) as ctx:
            create_post(
                PostCreateRequest(agent_id=resp.id, page_id=self.pages[2].id, content="Hi"),
                db=self.db,
            )
        self.assertIn("not selected for the agent", ctx.exception.detail)

    # -- scheduler queue -----------------------------------------------------

    def test_queue_creates_buffer_per_selected_page(self):
        resp = self.make_agent([self.pages[0].id, self.pages[1].id],
                               content_mix={"text": 100})
        agent = self.db.get(Agent, resp.id)
        agent.status = "active"
        topics = [Topic(agent_id=agent.id, title=f"T{i}", status="new") for i in range(6)]
        self.db.add_all(topics)
        self.db.commit()

        slots = [datetime.now(timezone.utc) + timedelta(hours=h) for h in (1, 2, 3)]
        bundle_calls = {"n": 0}

        def fake_bundle(db, agent_id, batch_limit=20, max_selected=4):
            topic = topics[bundle_calls["n"]]
            bundle_calls["n"] += 1
            return SimpleNamespace(
                selected=[topic], bundle_text=topic.title,
                claimed_selected_ids=[topic.id],
            )

        engine = MagicMock()
        engine.generate.return_value = SimpleNamespace(
            output={"hook": "Hook", "body": "Body", "hashtags": []}
        )
        with patch.object(tasks, "SessionLocal", self.factory), \
             patch.object(tasks, "ContentGenerationEngine", return_value=engine), \
             patch.object(tasks, "MediaGenerationEngine"), \
             patch.object(tasks, "compute_next_slots", return_value=slots), \
             patch("backend.topics.service.claim_and_bundle_latest", side_effect=fake_bundle), \
             patch("backend.topics.service.mark_topics_used", return_value=1), \
             patch("backend.topics.service.release_topics", return_value=0):
            result = tasks.ensure_scheduled_queue(agent_id=agent.id, buffer_posts=2)

        self.assertEqual(result["created"], 4, result)
        self.db.expire_all()
        scheduled = (
            self.db.query(Post)
            .filter(Post.agent_id == agent.id, Post.post_status == "scheduled")
            .all()
        )
        by_page = {}
        for post in scheduled:
            by_page.setdefault(post.page_id, []).append(post)
        self.assertEqual(set(by_page), {self.pages[0].id, self.pages[1].id})
        self.assertEqual(len(by_page[self.pages[0].id]), 2)
        self.assertEqual(len(by_page[self.pages[1].id]), 2)
        # Same slot times on both pages, distinct generation keys.
        keys = [p.generation_key for p in scheduled]
        self.assertEqual(len(set(keys)), 4)
        self.assertTrue(all(f":{p.page_id}:" in p.generation_key for p in scheduled))

    def test_queue_legacy_agent_falls_back_to_primary(self):
        legacy = Agent(
            user_id=self.user.id, page_id=self.pages[0].id, name="Old",
            status="active", content_mix={"text": 100},
        )
        self.db.add(legacy)
        self.db.flush()
        topic = Topic(agent_id=legacy.id, title="T", status="new")
        self.db.add(topic)
        self.db.commit()
        slot = datetime.now(timezone.utc) + timedelta(hours=1)
        bundle = SimpleNamespace(selected=[topic], bundle_text="T", claimed_selected_ids=[topic.id])
        engine = MagicMock()
        engine.generate.return_value = SimpleNamespace(output={"hook": "H", "body": "B", "hashtags": []})
        with patch.object(tasks, "SessionLocal", self.factory), \
             patch.object(tasks, "ContentGenerationEngine", return_value=engine), \
             patch.object(tasks, "MediaGenerationEngine"), \
             patch.object(tasks, "compute_next_slots", return_value=[slot]), \
             patch("backend.topics.service.claim_and_bundle_latest", return_value=bundle), \
             patch("backend.topics.service.mark_topics_used", return_value=1), \
             patch("backend.topics.service.release_topics", return_value=0):
            result = tasks.ensure_scheduled_queue(agent_id=legacy.id, buffer_posts=1)
        self.assertEqual(result["created"], 1, result)
        self.db.expire_all()
        post = self.db.query(Post).filter(Post.agent_id == legacy.id).one()
        self.assertEqual(post.page_id, self.pages[0].id)


if __name__ == "__main__":
    unittest.main()
