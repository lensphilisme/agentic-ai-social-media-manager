"""Wave 33: feed health actions, OPML import, topic -> draft/idea/skip,
ideas bulk import/action + true facet counts. No network (ingest mocked)."""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.api.routes import ideas as ideas_route
from backend.api.routes import topics as topics_route
from backend.api.schemas.topic import (
    BulkSourceActionRequest, BulkTopicIdsRequest, OpmlImportRequest,
    SeedTopicsRequest, TopicStatusRequest)
from backend.models.agent import Agent
from backend.models.base import Base
from backend.models.page import Page
from backend.models.post import Post
from backend.models.topic import Topic
from backend.models.topic_source import TopicSource
from backend.models.user import User
from backend.models.wave4 import ContentIdea


def req(user):
    return SimpleNamespace(state=SimpleNamespace(user=user), headers={},
                           method="POST")


class Wave33Base(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(self.engine, autoflush=False,
                               expire_on_commit=False)()
        self.user = User(id=2, email="u@test", password="x", plan="free",
                         timezone="America/New_York")
        self.other = User(id=3, email="o@test", password="x", plan="free")
        self.db.add_all([self.user, self.other])
        self.db.flush()
        self.page = Page(id=10, user_id=2, platform="facebook",
                         page_id="111", access_token="t")
        self.db.add(self.page)
        self.db.flush()
        self.agent = Agent(id=20, user_id=2, page_id=10, name="Mine",
                           status="paused", niche="hvac")
        self.db.add(self.agent)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def source(self, url, **kw):
        row = TopicSource(agent_id=20, kind=kw.pop("kind", "rss"),
                          config={"url": url} if url else {},
                          enabled=kw.pop("enabled", True), **kw)
        self.db.add(row)
        self.db.commit()
        return row

    def topic(self, title, **kw):
        row = Topic(agent_id=20, title=title, status=kw.pop("status", "new"),
                    **kw)
        self.db.add(row)
        self.db.commit()
        return row


class FeedHealthTests(Wave33Base):
    def test_health_states_and_topic_yield(self):
        now = datetime.now(timezone.utc)
        healthy = self.source("https://a.example.com/feed",
                              last_success_at=now)
        self.source("https://b.example.com/feed", consecutive_failures=2,
                    last_error="HTTP 404")
        self.source("https://c.example.com/feed", enabled=False)
        self.source("https://d.example.com/feed")
        self.source("https://e.example.com/feed",
                    last_success_at=now - timedelta(days=9))
        self.topic("From A", source_id=healthy.id)
        self.topic("Used A", source_id=healthy.id, status="used")
        out = topics_route.sources_health(agent_id=20, db=self.db)
        self.assertEqual(out["summary"], {
            "total": 5, "healthy": 1, "failing": 1, "disabled": 1,
            "never_fetched": 1, "stale": 1})
        row = next(r for r in out["sources"]
                   if r["source_id"] == healthy.id)
        self.assertEqual((row["topic_count"], row["new_topic_count"]), (2, 1))
        with self.assertRaises(HTTPException):
            topics_route.sources_health(agent_id=999, db=self.db)

    def test_bulk_action_enable_disable_delete_and_foreign(self):
        a = self.source("https://a.example.com/feed", enabled=False,
                        consecutive_failures=5, last_error="dead")
        b = self.source("https://b.example.com/feed")
        out = topics_route.bulk_source_action(
            BulkSourceActionRequest(agent_id=20, source_ids=[a.id, 999],
                                    action="enable"), db=self.db)
        self.assertEqual((out["succeeded"], out["failed"]), (1, 1))
        self.db.refresh(a)
        self.assertTrue(a.enabled)
        self.assertEqual(a.consecutive_failures, 0)
        self.assertIsNone(a.last_error)
        out = topics_route.bulk_source_action(
            BulkSourceActionRequest(agent_id=20, source_ids=[b.id, b.id],
                                    action="delete"), db=self.db)
        self.assertEqual(out["succeeded"], 1)  # deduped
        self.assertIsNone(self.db.get(TopicSource, b.id))
        with self.assertRaises(HTTPException):
            topics_route.bulk_source_action(
                BulkSourceActionRequest(agent_id=20, source_ids=[a.id],
                                        action="explode"), db=self.db)

    def test_bulk_retry_reenables_and_reports_per_feed(self):
        dead = self.source("https://dead.example.com/feed", enabled=False,
                           consecutive_failures=5, last_error="HTTP 404")
        seed = self.source("", kind="seed")
        good = self.source("https://good.example.com/feed")

        def fake_ingest(*, db, source, max_items, force):
            if "dead" in source.config["url"]:
                raise RuntimeError("HTTP 404")
            return 3

        with patch.object(topics_route, "ingest_rss_for_source",
                          side_effect=fake_ingest):
            out = topics_route.bulk_source_action(
                BulkSourceActionRequest(
                    agent_id=20, source_ids=[dead.id, seed.id, good.id],
                    action="retry"), db=self.db)
        self.assertEqual((out["succeeded"], out["failed"]), (1, 2))
        by_id = {r["source_id"]: r for r in out["results"]}
        self.assertEqual(by_id[good.id]["inserted"], 3)
        self.assertIn("Only RSS", by_id[seed.id]["error"])
        self.db.refresh(dead)
        self.assertTrue(dead.enabled)  # explicit retry re-enables

    def test_opml_import_dedupes_and_rejects_garbage(self):
        self.source("https://a.example.com/feed")
        opml = """<?xml version="1.0"?>
        <opml version="2.0"><body>
          <outline text="A" xmlUrl="https://a.example.com/feed"/>
          <outline text="Folder">
            <outline text="B" xmlUrl="https://b.example.com/rss?a=1&amp;b=2"/>
          </outline>
          <outline text="Bad" xmlUrl="javascript:alert(1)"/>
          <outline text="No feed" htmlUrl="https://c.example.com/"/>
        </body></opml>"""
        out = topics_route.import_opml(
            OpmlImportRequest(agent_id=20, opml=opml), db=self.db)
        self.assertEqual((out.created, out.duplicates, out.errors), (1, 1, 1))
        for bad in ["", "not xml at all", "<opml><body/></opml>"]:
            with self.assertRaises(HTTPException) as ctx:
                topics_route.import_opml(
                    OpmlImportRequest(agent_id=20, opml=bad), db=self.db)
            self.assertEqual(ctx.exception.status_code, 400)


class TopicActionTests(Wave33Base):
    def test_topic_to_draft_is_idempotent_and_marks_used(self):
        topic = self.topic("Boiler efficiency myths",
                           url="https://example.com/boiler")
        first = topics_route.topic_to_draft_post(topic.id, agent_id=20,
                                                 db=self.db)
        second = topics_route.topic_to_draft_post(topic.id, agent_id=20,
                                                  db=self.db)
        self.assertEqual(first["post_id"], second["post_id"])
        post = self.db.get(Post, first["post_id"])
        self.assertEqual(post.post_status, "draft")
        self.assertIn("Boiler efficiency myths", post.content)
        self.db.refresh(topic)
        self.assertEqual(topic.status, "used")
        with self.assertRaises(HTTPException):  # wrong agent scope
            topics_route.topic_to_draft_post(topic.id, agent_id=999,
                                             db=self.db)

    def test_topic_to_idea_dedupes_and_bulk(self):
        a = self.topic("Idea A", url="https://example.com/a")
        b = self.topic("Idea B")
        out = topics_route.topic_to_idea(a.id, agent_id=20, db=self.db)
        self.assertFalse(out["duplicate"])
        again = topics_route.topic_to_idea(a.id, agent_id=20, db=self.db)
        self.assertTrue(again["duplicate"])
        self.assertEqual(again["idea"]["id"], out["idea"]["id"])
        bulk = topics_route.bulk_topics_to_ideas(
            BulkTopicIdsRequest(agent_id=20, topic_ids=[a.id, b.id, 999]),
            db=self.db)
        self.assertEqual((bulk["saved"], bulk["duplicates"],
                          bulk["failed"]), (1, 1, 1))
        self.assertEqual(self.db.query(ContentIdea).count(), 2)

    def test_skip_restore_and_seed_duplicate_count(self):
        topic = self.topic("Skip me")
        out = topics_route.set_topic_status(
            topic.id, TopicStatusRequest(agent_id=20, status="skipped"),
            db=self.db)
        self.assertEqual(out["status"], "skipped")
        with self.assertRaises(HTTPException):
            topics_route.set_topic_status(
                topic.id, TopicStatusRequest(agent_id=20, status="used"),
                db=self.db)
        seeded = topics_route.seed_topics(
            SeedTopicsRequest(agent_id=20,
                              topics=["Skip me", "Fresh topic"]),
            db=self.db)
        self.assertEqual((seeded["inserted"],
                          seeded["skipped_duplicates"]), (1, 1))


class IdeaBulkTests(Wave33Base):
    def item(self, title, **kw):
        return ideas_route.IdeaRequest(title=title, agent_id=20, **kw)

    def test_bulk_import_dedupes_by_title_and_link(self):
        ideas_route.create_idea(self.item("Existing"), req(self.user),
                                self.db)
        out = ideas_route.bulk_create_ideas(
            ideas_route.BulkIdeasRequest(items=[
                self.item("Existing"),
                self.item("New one", source_type="link",
                          source_url="https://example.com/x"),
                self.item("Same link again", source_type="link",
                          source_url="https://example.com/x"),
                self.item("Bad link", source_type="link",
                          source_url="notaurl"),
                self.item("After the error"),
            ]), req(self.user), self.db)
        self.assertEqual((out["created"], out["duplicates"],
                          out["errors"]), (2, 2, 1))
        self.assertEqual([r["status"] for r in out["results"]],
                         ["duplicate", "created", "duplicate", "error",
                          "created"])

    def test_bulk_action_and_foreign_ids(self):
        a = ideas_route.create_idea(self.item("A"), req(self.user),
                                    self.db)["idea"]
        b = ideas_route.create_idea(self.item("B"), req(self.user),
                                    self.db)["idea"]
        out = ideas_route.bulk_idea_action(
            ideas_route.BulkIdeaActionRequest(ids=[a["id"], b["id"], 999],
                                              action="archive"),
            req(self.user), self.db)
        self.assertEqual((out["succeeded"], out["failed"]), (2, 1))
        # Another user cannot touch them.
        out = ideas_route.bulk_idea_action(
            ideas_route.BulkIdeaActionRequest(ids=[a["id"]],
                                              action="delete"),
            req(self.other), self.db)
        self.assertEqual(out["failed"], 1)
        out = ideas_route.bulk_idea_action(
            ideas_route.BulkIdeaActionRequest(ids=[a["id"], b["id"]],
                                              action="delete"),
            req(self.user), self.db)
        self.assertEqual(out["succeeded"], 2)
        self.assertEqual(self.db.query(ContentIdea).count(), 0)

    def test_list_counts_and_facets_cover_all_ideas(self):
        for i in range(3):
            ideas_route.create_idea(
                self.item(f"Idea {i}", tags=[f"tag{i}"], niche="HVAC"),
                req(self.user), self.db)
        archived = ideas_route.create_idea(self.item("Old"),
                                           req(self.user), self.db)["idea"]
        ideas_route.archive_idea(archived["id"], req(self.user), self.db)
        out = ideas_route.list_ideas(req(self.user), status="active", tag="",
                                     niche="", q="", limit=1, db=self.db)
        self.assertEqual(len(out["ideas"]), 1)  # page is small…
        self.assertEqual(out["counts"],
                         {"active": 3, "archived": 1, "converted": 0,
                          "all": 4})  # …counts are not
        self.assertEqual(out["tags"], ["tag0", "tag1", "tag2"])

    def test_create_reports_duplicate_of(self):
        first = ideas_route.create_idea(
            self.item("Same", source_type="link",
                      source_url="https://example.com/same"),
            req(self.user), self.db)
        self.assertIsNone(first["duplicate_of"])
        second = ideas_route.create_idea(
            self.item("Different title", source_type="link",
                      source_url="https://example.com/same"),
            req(self.user), self.db)
        self.assertEqual(second["duplicate_of"], first["idea"]["id"])


if __name__ == "__main__":
    unittest.main()
