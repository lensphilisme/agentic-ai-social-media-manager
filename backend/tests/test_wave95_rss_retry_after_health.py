"""Wave 95: RSS Retry-After + honest source health (Wave 92 residuals).

Fake feeds only (no network): Retry-After seconds/HTTP-date honored in
feed backoff (capped, never shortening the ladder), seed sources no
longer report never_fetched, future last_success_at is flagged
clock_skew instead of reading healthy.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from types import SimpleNamespace
from unittest.mock import patch

import requests
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.api.routes import topics as topics_route
from backend.models.agent import Agent
from backend.models.base import Base
from backend.models.page import Page
from backend.models.topic_source import TopicSource
from backend.models.user import User
from backend.topics import rss as rss_module

NOW = datetime(2026, 12, 21, 12, 0, 0, tzinfo=timezone.utc)


def _http_error(status=429, headers=None):
    exc = requests.exceptions.HTTPError(f"{status} Client Error")
    exc.response = SimpleNamespace(status_code=status, headers=headers or {})
    return exc


class _Base(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.factory()
        user = User(email="w95@local", password="x")
        self.db.add(user)
        self.db.flush()
        page = Page(user_id=user.id, platform="facebook", page_id="p1",
                    access_token="t")
        self.db.add(page)
        self.db.flush()
        self.agent = Agent(user_id=user.id, page_id=page.id, name="Wave95")
        self.db.add(self.agent)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def source(self, url="https://f.example.com/feed", **kw):
        src = TopicSource(agent_id=self.agent.id, kind=kw.pop("kind", "rss"),
                          config={"url": url} if url else {},
                          enabled=kw.pop("enabled", True), **kw)
        self.db.add(src)
        self.db.commit()
        return src

    def fail_ingest(self, src, exc):
        with patch.object(rss_module, "fetch_feed", side_effect=exc):
            with self.assertRaises(type(exc)):
                rss_module.ingest_rss_for_source(
                    db=self.db, source=src, force=True)
        retry = src.next_retry_at
        if retry is not None and retry.tzinfo is None:
            retry = retry.replace(tzinfo=timezone.utc)
        return (retry - datetime.now(timezone.utc)).total_seconds()


class ParseRetryAfterTests(unittest.TestCase):
    def test_seconds(self):
        self.assertEqual(rss_module.parse_retry_after("3600", NOW),
                         timedelta(hours=1))
        self.assertEqual(rss_module.parse_retry_after(" 120 ", NOW),
                         timedelta(seconds=120))
        self.assertEqual(rss_module.parse_retry_after(45, NOW),
                         timedelta(seconds=45))

    def test_zero_negative_garbage_ignored(self):
        for bad in ["0", "-30", "soon", "", None, "1.5h", "12x"]:
            self.assertIsNone(rss_module.parse_retry_after(bad, NOW), bad)

    def test_huge_seconds_capped_not_overflow(self):
        got = rss_module.parse_retry_after("999999999999999999", NOW)
        self.assertEqual(got, rss_module.MAX_RETRY_AFTER)
        self.assertLessEqual(got, timedelta(days=7))

    def test_http_date_future_and_past(self):
        future = format_datetime(NOW + timedelta(hours=3), usegmt=True)
        self.assertEqual(rss_module.parse_retry_after(future, NOW),
                         timedelta(hours=3))
        past = format_datetime(NOW - timedelta(hours=1), usegmt=True)
        self.assertIsNone(rss_module.parse_retry_after(past, NOW))
        far = format_datetime(NOW + timedelta(days=365), usegmt=True)
        self.assertEqual(rss_module.parse_retry_after(far, NOW),
                         rss_module.MAX_RETRY_AFTER)


class RetryAfterBackoffTests(_Base):
    def test_longer_retry_after_extends_backoff(self):
        src = self.source()
        delta = self.fail_ingest(src, _http_error(429, {"Retry-After": "7200"}))
        self.assertAlmostEqual(delta, 7200, delta=120)  # not 15m ladder
        self.assertIn("rate-limiting", src.last_error)
        # Automatic tick inside the honored window fetches nothing.
        with patch.object(rss_module, "fetch_feed",
                          side_effect=AssertionError("fetched")):
            self.assertEqual(rss_module.ingest_rss_for_source(
                db=self.db, source=src), 0)

    def test_shorter_retry_after_never_shortens_ladder(self):
        src = self.source()
        delta = self.fail_ingest(src, _http_error(503, {"Retry-After": "60"}))
        self.assertAlmostEqual(delta, 15 * 60, delta=120)

    def test_http_date_retry_after_honored_case_insensitive(self):
        src = self.source()
        when = datetime.now(timezone.utc) + timedelta(hours=5)
        delta = self.fail_ingest(src, _http_error(
            429, {"retry-after": format_datetime(when, usegmt=True)}))
        self.assertAlmostEqual(delta, 5 * 3600, delta=180)

    def test_garbage_retry_after_falls_back_to_ladder(self):
        src = self.source()
        delta = self.fail_ingest(src, _http_error(429, {"Retry-After": "soon"}))
        self.assertAlmostEqual(delta, 15 * 60, delta=120)

    def test_no_header_keeps_ladder(self):
        src = self.source()
        delta = self.fail_ingest(src, _http_error(500, {}))
        self.assertAlmostEqual(delta, 15 * 60, delta=120)

    def test_retry_after_on_wrapped_cause(self):
        src = self.source()
        inner = _http_error(429, {"Retry-After": "10800"})
        outer = RuntimeError("429 Client Error")
        outer.__cause__ = inner
        delta = self.fail_ingest(src, outer)
        self.assertAlmostEqual(delta, 10800, delta=120)

    def test_huge_retry_after_capped(self):
        src = self.source()
        delta = self.fail_ingest(
            src, _http_error(429, {"Retry-After": "999999999"}))
        self.assertLessEqual(
            delta, rss_module.MAX_RETRY_AFTER.total_seconds() + 120)
        self.assertGreater(delta, 24 * 3600)  # still beyond ladder max


class SourceHealthTests(_Base):
    def test_seed_is_not_never_fetched(self):
        seed = self.source("", kind="seed")
        self.assertEqual(topics_route._source_state(seed, NOW), "seed")
        out = topics_route.sources_health(agent_id=self.agent.id, db=self.db)
        self.assertEqual(out["summary"]["seed"], 1)
        self.assertEqual(out["summary"]["never_fetched"], 0)
        self.assertEqual(out["sources"][0]["state"], "seed")

    def test_disabled_seed_still_disabled(self):
        seed = self.source("", kind="seed", enabled=False)
        self.assertEqual(topics_route._source_state(seed, NOW), "disabled")

    def test_rss_never_fetched_unchanged(self):
        src = self.source()
        self.assertEqual(topics_route._source_state(src, NOW), "never_fetched")

    def test_future_last_success_flagged_not_healthy(self):
        src = self.source(last_success_at=NOW + timedelta(days=30))
        self.assertEqual(topics_route._source_state(src, NOW), "clock_skew")
        out = topics_route.sources_health(agent_id=self.agent.id, db=self.db)
        self.assertEqual(out["summary"]["clock_skew"], 1)
        self.assertEqual(out["summary"]["healthy"], 0)

    def test_small_clock_skew_tolerated(self):
        src = self.source(last_success_at=NOW + timedelta(minutes=5))
        self.assertEqual(topics_route._source_state(src, NOW), "healthy")

    def test_naive_future_last_success_flagged(self):
        src = self.source(
            last_success_at=(NOW + timedelta(days=2)).replace(tzinfo=None))
        self.assertEqual(topics_route._source_state(src, NOW), "clock_skew")

    def test_summary_keys_unchanged_without_seed_or_skew(self):
        self.source(last_success_at=datetime.now(timezone.utc)
                    - timedelta(hours=1))
        out = topics_route.sources_health(agent_id=self.agent.id, db=self.db)
        self.assertEqual(out["summary"], {
            "total": 1, "healthy": 1, "failing": 0, "disabled": 0,
            "never_fetched": 0, "stale": 0})


if __name__ == "__main__":
    unittest.main()
