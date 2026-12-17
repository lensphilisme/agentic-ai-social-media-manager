"""Acceptance: RSS ingestion at max — bulk add, validation, dedupe,
per-feed error states. No network: feed fetches are mocked."""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker

import backend.models  # noqa: F401
from backend.api.routes import topics as topics_route
from backend.api.schemas.topic import BulkRssSourcesRequest, TopicSourceCreateRequest
from backend.db.session import get_db
from backend.models.agent import Agent
from backend.models.base import Base
from backend.models.page import Page
from backend.models.topic import Topic
from backend.models.topic_source import TopicSource
from backend.models.user import User
from backend.topics import rss as rss_module
from backend.topics.urls import FeedUrlError, feed_url_key, normalize_feed_url


class FeedUrlTests(unittest.TestCase):
    def test_schemeless_upgraded_and_fragment_dropped(self):
        self.assertEqual(
            normalize_feed_url("Example.COM/feed.xml#top"),
            "https://example.com/feed.xml",
        )

    def test_rejects_bad_schemes_credentials_ports_and_local(self):
        for raw, needle in [
            ("javascript:alert(1)", "http/https"),
            ("ftp://example.com/feed", "http/https"),
            ("https://user:pass@example.com/feed", "credentials"),
            ("https://example.com:8080/feed", "standard ports"),
            ("http://localhost/feed", "Local"),
            ("http://127.0.0.1/feed", "Private"),
            ("http://192.168.1.5/feed", "Private"),
            ("https://example.com/feed with space", "spaces"),
            ("", "empty"),
            ("https://nodot/feed", "public website"),
        ]:
            with self.subTest(raw=raw):
                with self.assertRaises(FeedUrlError) as ctx:
                    normalize_feed_url(raw)
                self.assertIn(needle, str(ctx.exception))

    def test_dedupe_key_ignores_scheme_case_trailing_slash(self):
        self.assertEqual(
            feed_url_key("http://EXAMPLE.com/feed/"),
            feed_url_key("https://example.com/feed"),
        )
        self.assertNotEqual(
            feed_url_key("https://example.com/feed"),
            feed_url_key("https://example.com/other"),
        )


class BulkAddTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.factory()
        user = User(email="rss@local", password="unused")
        self.db.add(user)
        self.db.flush()
        page = Page(user_id=user.id, platform="facebook", page_id="p1", access_token="fake")
        self.db.add(page)
        self.db.flush()
        self.agent = Agent(user_id=user.id, page_id=page.id, name="Sofia Barca")
        self.db.add(self.agent)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_bulk_mixed_results_per_feed(self):
        # One already stored.
        topics_route.create_source(
            TopicSourceCreateRequest(agent_id=self.agent.id, kind="rss",
                                     config={"url": "https://a.example.com/feed"}),
            db=self.db)
        res = topics_route.create_rss_sources_bulk(
            BulkRssSourcesRequest(agent_id=self.agent.id, urls=[
                "https://b.example.com/rss",          # created
                "b.example.com/rss/",                  # duplicate in batch
                "http://a.example.com/feed",           # duplicate of stored
                "javascript:alert(1)",                 # error
                "https://c.example.com/atom.xml",      # created after error
                "   ",                                 # ignored blank
            ]), db=self.db)
        self.assertEqual((res.created, res.duplicates, res.errors), (2, 2, 1))
        self.assertEqual([r.status for r in res.results],
                         ["created", "duplicate", "duplicate", "error", "created"])
        self.assertIn("http/https", res.results[3].error)
        self.assertTrue(all(r.source_id for r in res.results if r.status != "error"))
        stored = self.db.query(TopicSource).filter_by(agent_id=self.agent.id).all()
        self.assertEqual(len(stored), 3)

    def test_bulk_unknown_agent_404(self):
        with self.assertRaises(HTTPException) as ctx:
            topics_route.create_rss_sources_bulk(
                BulkRssSourcesRequest(agent_id=999, urls=["https://a.example.com/feed"]),
                db=self.db)
        self.assertEqual(ctx.exception.status_code, 404)

    def test_single_add_validates_and_dedupes(self):
        with self.assertRaises(HTTPException) as ctx:
            topics_route.create_source(
                TopicSourceCreateRequest(agent_id=self.agent.id, kind="rss",
                                         config={"url": "ftp://a.example.com/feed"}),
                db=self.db)
        self.assertEqual(ctx.exception.status_code, 400)
        first = topics_route.create_source(
            TopicSourceCreateRequest(agent_id=self.agent.id, kind="rss",
                                     config={"url": "a.example.com/feed"}), db=self.db)
        again = topics_route.create_source(
            TopicSourceCreateRequest(agent_id=self.agent.id, kind="rss",
                                     config={"url": "http://A.example.com/feed/"}), db=self.db)
        self.assertEqual(first.id, again.id)
        self.assertEqual(first.config["url"], "https://a.example.com/feed")

    def test_bulk_endpoint_over_http(self):
        app = FastAPI()
        app.include_router(topics_route.router, prefix="/topics")
        app.dependency_overrides[get_db] = lambda: self.db
        client = TestClient(app, raise_server_exceptions=False)
        try:
            res = client.post("/topics/sources/bulk", json={
                "agent_id": self.agent.id,
                "urls": ["https://a.example.com/feed", "not a url"],
            })
            self.assertEqual(res.status_code, 200)
            body = res.json()
            self.assertEqual((body["created"], body["errors"]), (1, 1))
            too_many = client.post("/topics/sources/bulk", json={
                "agent_id": self.agent.id,
                "urls": [f"https://a{i}.example.com/feed" for i in range(101)],
            })
            self.assertEqual(too_many.status_code, 422)
        finally:
            client.close()


def _feed(entries, title="Feed", bozo=False):
    return SimpleNamespace(
        entries=[SimpleNamespace(**e) for e in entries],
        feed=SimpleNamespace(title=title),
        bozo=bozo,
    )


class IngestTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.factory()
        user = User(email="rss@local", password="unused")
        self.db.add(user)
        self.db.flush()
        page = Page(user_id=user.id, platform="facebook", page_id="p1", access_token="fake")
        self.db.add(page)
        self.db.flush()
        self.agent = Agent(user_id=user.id, page_id=page.id, name="Sofia Barca")
        self.db.add(self.agent)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def _source(self, url):
        src = TopicSource(agent_id=self.agent.id, kind="rss",
                          config={"url": url}, enabled=True)
        self.db.add(src)
        self.db.commit()
        return src

    def test_ingest_dedupes_tracking_params_and_repeats(self):
        src = self._source("https://a.example.com/feed")
        feed = _feed([
            {"title": "Story one", "link": "https://a.example.com/1?utm_source=x"},
            {"title": "Story one again", "link": "https://a.example.com/1#frag"},
            {"title": "Story two", "link": "https://a.example.com/2"},
            {"title": "No link", "link": ""},
            {"title": "No link", "link": ""},
        ])
        with patch.object(rss_module, "fetch_feed", return_value=feed):
            self.assertEqual(
                rss_module.ingest_rss_for_source(db=self.db, source=src), 3)
            # Second ingest inserts nothing new.
            self.assertEqual(
                rss_module.ingest_rss_for_source(db=self.db, source=src), 0)
        self.assertEqual(self.db.query(Topic).count(), 3)

    def test_non_feed_url_is_a_per_feed_error_not_silent_zero(self):
        src = self._source("https://a.example.com/about")
        with patch.object(rss_module, "fetch_feed",
                          return_value=_feed([], title="", bozo=True)), \
             patch("backend.topics.discovery.discover_feeds",
                   return_value=("https://a.example.com/about", [])):
            with self.assertRaises(rss_module.FeedIngestError):
                rss_module.ingest_rss_for_source(db=self.db, source=src)

    def test_valid_empty_feed_is_ok(self):
        src = self._source("https://a.example.com/feed")
        with patch.object(rss_module, "fetch_feed",
                          return_value=_feed([], title="Quiet feed")), \
             patch("backend.topics.discovery.discover_feeds",
                   return_value=("https://a.example.com/feed", [])):
            self.assertEqual(
                rss_module.ingest_rss_for_source(db=self.db, source=src), 0)

    def test_ingest_route_reports_each_feed_and_continues(self):
        good = self._source("https://good.example.com/feed")
        bad = self._source("https://bad.example.com/feed")
        good2 = self._source("https://good2.example.com/feed")

        def fake_fetch(url):
            if "bad" in url:
                raise RuntimeError("connection refused")
            return _feed([{"title": f"From {url}", "link": url + "/story"}])

        with patch.object(rss_module, "fetch_feed", side_effect=fake_fetch):
            res = topics_route.ingest_rss(agent_id=self.agent.id, db=self.db)
        self.assertEqual(res["sources"], 3)
        self.assertEqual(res["inserted"], 2)
        self.assertEqual(res["failed"], 1)
        by_id = {r["source_id"]: r for r in res["results"]}
        self.assertTrue(by_id[good.id]["ok"])
        self.assertFalse(by_id[bad.id]["ok"])
        self.assertIn("could not be fetched", by_id[bad.id]["error"])
        self.assertTrue(by_id[good2.id]["ok"])


if __name__ == "__main__":
    unittest.main()
