"""Wave 92: RSS/topics ingestion soak.

Fake feeds only (no network): duplicates across feeds, malformed XML,
huge feeds, slow/timeout feeds, redirect chains to private IPs,
stale/starved feeds, topic claiming races, keyword actions, OPML
import/export roundtrip. Asserts dedupe exactness, backoff respected,
no starvation, no SSRF fetch, honest feed-health states.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch
from xml.sax.saxutils import escape as xml_escape

import feedparser
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.api.routes import topics as topics_route
from backend.api.schemas.topic import OpmlImportRequest
from backend.engagement.keyword_actions import (
    attempt_keyword_reply, create_keyword_action, live_keywords,
    update_keyword_action,
)
from backend.models.agent import Agent
from backend.models.base import Base
from backend.models.keyword_action import KeywordAction
from backend.models.page import Page
from backend.models.topic import Topic
from backend.models.topic_source import TopicSource
from backend.models.user import User
from backend.security import http as http_guard
from backend.topics import rss as rss_module
from backend.topics.rss import _link_key, _title_key, feed_error_message
from backend.topics.service import claim_next_topic, claim_topic_batch
from backend.topics.urls import FeedUrlError, normalize_feed_url

NOW = datetime.now(timezone.utc)


def _feed(entries, title="Feed", bozo=False):
    return SimpleNamespace(
        entries=[SimpleNamespace(**e) for e in entries],
        feed=SimpleNamespace(title=title), bozo=bozo)


class _Base(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.factory()
        user = User(email="w92@local", password="unused")
        self.db.add(user)
        self.db.flush()
        page = Page(user_id=user.id, platform="facebook", page_id="p1",
                    access_token="fake")
        self.db.add(page)
        self.db.flush()
        self.agent = Agent(user_id=user.id, page_id=page.id, name="Wave92")
        self.db.add(self.agent)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def source(self, url, **kw):
        src = TopicSource(agent_id=self.agent.id, kind=kw.pop("kind", "rss"),
                          config={"url": url} if url else {},
                          enabled=kw.pop("enabled", True), **kw)
        self.db.add(src)
        self.db.commit()
        return src

    def ingest(self, src, feed, **kw):
        with patch.object(rss_module, "fetch_feed", return_value=feed):
            return rss_module.ingest_rss_for_source(
                db=self.db, source=src, **kw)


class DedupeExactTests(_Base):
    def test_link_key_variants_are_one_story(self):
        base = _link_key("https://example.com/story?id=7")
        for variant in [
            "http://example.com/story?id=7",
            "https://www.example.com/story?id=7&utm_source=feed",
            "https://example.com/story/?id=7#comments",
            "https://EXAMPLE.com:443/story?id=7&fbclid=abc",
            "https://example.com/story?gclid=x&id=7",
        ]:
            self.assertEqual(_link_key(variant), base, variant)
        self.assertEqual(
            _link_key("https://example.com/a?b=2&a=1"),
            _link_key("https://example.com/a?a=1&b=2"))
        self.assertEqual(
            _link_key("https://example.com/%7Euser/%41"),
            _link_key("https://example.com/~user/A"))
        # Real differences stay different.
        self.assertNotEqual(base, _link_key("https://example.com/story?id=8"))
        self.assertNotEqual(base, _link_key("https://example.com/Story?id=7"))
        self.assertNotEqual(
            _link_key("https://example.com/a%2Fb"),
            _link_key("https://example.com/a/b"))

    def test_cross_feed_duplicates_inserted_once(self):
        s1 = self.source("https://a.example.com/feed")
        s2 = self.source("https://b.example.com/feed")
        self.assertEqual(self.ingest(s1, _feed([
            {"title": "Story", "link": "http://x.example.com/a?b=2&a=1"},
        ])), 1)
        self.assertEqual(self.ingest(s2, _feed([
            {"title": "Story", "link": "https://www.x.example.com/a?a=1&b=2&utm_source=z"},
            {"title": "Story (updated)", "link": "https://x.example.com/a?a=1&b=2"},
            {"title": "Different", "link": "https://x.example.com/other"},
        ])), 1)
        self.assertEqual(self.db.query(Topic).count(), 2)

    def test_title_only_whitespace_and_case_variants_dedupe(self):
        self.assertEqual(_title_key("Hello   World"), _title_key("hello world"))
        self.assertEqual(_title_key("Hello\u00a0World"), _title_key("HELLO WORLD"))
        src = self.source("https://c.example.com/feed")
        self.assertEqual(self.ingest(src, _feed([
            {"title": "Hello   World", "link": ""},
            {"title": "hello world", "link": ""},
            {"title": "Hello\u00a0World", "link": ""},
            {"title": "Hello World!", "link": ""},
        ])), 2)

    def test_guid_permalink_fallback_and_unsafe_links_dropped(self):
        src = self.source("https://g.example.com/feed")
        self.assertEqual(self.ingest(src, _feed([
            {"title": "Guid only", "link": "", "id": "https://g.example.com/1"},
            {"title": "Guid only dup", "link": "https://g.example.com/1"},
            {"title": "Evil", "link": "javascript:alert(1)"},
            {"title": "Urn guid", "link": "", "id": "urn:uuid:1234"},
        ])), 3)
        urls = [t.url for t in self.db.query(Topic).order_by(Topic.id)]
        self.assertEqual(urls, ["https://g.example.com/1", None, None])


class MalformedAndHugeTests(_Base):
    def _real(self, doc: bytes):
        parsed = feedparser.parse(doc)
        return parsed

    def test_malformed_xml_states(self):
        src = self.source("https://m.example.com/feed")
        # Garbage: bozo, no entries, no title -> honest per-feed error.
        with patch.object(rss_module, "fetch_feed",
                          return_value=self._real(b"<html><body>hi")), \
             patch("backend.topics.discovery.discover_feeds",
                   return_value=("https://m.example.com/feed", [])):
            with self.assertRaises(rss_module.FeedIngestError):
                rss_module.ingest_rss_for_source(db=self.db, source=src)
        self.assertEqual(src.consecutive_failures, 1)
        self.assertIn("valid RSS/Atom", src.last_error)
        # Truncated but parseable entries still ingest.
        truncated = (b'<?xml version="1.0"?><rss version="2.0"><channel>'
                     b"<title>T</title><item><title>A</title>"
                     b"<link>https://m.example.com/1</link>")
        self.assertEqual(
            self.ingest(src, self._real(truncated), force=True), 1)
        self.assertEqual(src.consecutive_failures, 0)
        self.assertIsNone(src.last_error)

    def test_valid_empty_feed_no_discovery_no_url_rewrite(self):
        # Starved/quiet feed: valid, zero entries. Must not trigger a
        # discovery scan or have its URL rewritten to another feed.
        src = self.source("https://quiet.example.com/feed")
        empty = self._real(
            b'<?xml version="1.0"?><rss version="2.0"><channel>'
            b"<title>Quiet</title></channel></rss>")
        with patch.object(rss_module, "fetch_feed", return_value=empty), \
             patch("backend.topics.discovery.discover_feeds") as discover:
            self.assertEqual(
                rss_module.ingest_rss_for_source(db=self.db, source=src), 0)
        discover.assert_not_called()
        self.assertEqual(src.config["url"], "https://quiet.example.com/feed")
        self.assertIsNotNone(src.last_success_at)

    def test_discovery_candidate_must_validate(self):
        src = self.source("https://site.example.com/news")
        bad = SimpleNamespace(url="http://127.0.0.1/feed", entries=5, title="x")
        with patch.object(rss_module, "fetch_feed",
                          return_value=_feed([], title="", bozo=True)) as fetch, \
             patch("backend.topics.discovery.discover_feeds",
                   return_value=("https://site.example.com/news", [bad])), \
             patch("backend.topics.discovery.pick_best_feed",
                   return_value=bad.url):
            with self.assertRaises(rss_module.FeedIngestError):
                rss_module.ingest_rss_for_source(db=self.db, source=src)
        # Only the original URL was ever fetched; private candidate never.
        self.assertEqual([c.args[0] for c in fetch.call_args_list],
                         ["https://site.example.com/news"])
        self.assertEqual(src.config["url"], "https://site.example.com/news")

    def test_huge_feed_caps_and_scans_past_known(self):
        src = self.source("https://h.example.com/feed")
        big = _feed([{"title": f"T{i}", "link": f"https://h.example.com/{i}"}
                     for i in range(5000)])
        self.assertEqual(self.ingest(src, big), 30)
        # Next ingest reaches past the known 30 instead of starving.
        self.assertEqual(self.ingest(src, big), 30)
        self.assertEqual(self.db.query(Topic).count(), 60)
        # Absurd max_items clamps to 100; negative clamps to 1.
        self.assertEqual(self.ingest(src, big, max_items=10 ** 9), 100)
        src2 = self.source("https://h2.example.com/feed")
        # Negative max_items clamps to exactly 1 (never slices from end).
        self.assertEqual(self.ingest(src2, big, max_items=-5), 1)

    def test_huge_title_truncated_future_date_dropped(self):
        src = self.source("https://t.example.com/feed")
        entry = {"title": "A" * 100_000, "link": "https://t.example.com/1",
                 "published_parsed": (2999, 1, 1, 0, 0, 0, 0, 1, 0)}
        self.assertEqual(self.ingest(src, _feed([entry])), 1)
        topic = self.db.query(Topic).one()
        self.assertEqual(len(topic.title), 500)
        self.assertIsNone(topic.published_at)


class BackoffAndHealthTests(_Base):
    def test_backoff_progression_skip_and_auto_disable(self):
        src = self.source("https://bad.example.com/feed")
        calls = []

        def boom(url):
            calls.append(url)
            raise RuntimeError("503 Server Error for url")

        with patch.object(rss_module, "fetch_feed", side_effect=boom):
            for failures, minutes in [(1, 15), (2, 30), (3, 60), (4, 120)]:
                with self.assertRaises(RuntimeError):
                    rss_module.ingest_rss_for_source(
                        db=self.db, source=src, force=True)
                self.assertEqual(src.consecutive_failures, failures)
                retry = src.next_retry_at
                if retry.tzinfo is None:
                    retry = retry.replace(tzinfo=timezone.utc)
                delta = (retry - datetime.now(timezone.utc)).total_seconds() / 60
                self.assertAlmostEqual(delta, minutes, delta=2)
                self.assertTrue(src.enabled)
            # Automatic tick inside backoff: no fetch at all.
            before = len(calls)
            self.assertEqual(
                rss_module.ingest_rss_for_source(db=self.db, source=src), 0)
            self.assertEqual(len(calls), before)
            # Fifth consecutive failure auto-disables.
            with self.assertRaises(RuntimeError):
                rss_module.ingest_rss_for_source(
                    db=self.db, source=src, force=True)
            self.assertFalse(src.enabled)
            self.assertIn("server returned an error", src.last_error)
            # Disabled source is never fetched, even forced.
            before = len(calls)
            self.assertEqual(rss_module.ingest_rss_for_source(
                db=self.db, source=src, force=True), 0)
            self.assertEqual(len(calls), before)

    def test_success_resets_backoff_and_error(self):
        src = self.source("https://ok.example.com/feed",
                          consecutive_failures=3, last_error="x",
                          next_retry_at=NOW + timedelta(hours=2))
        self.assertEqual(self.ingest(
            src, _feed([{"title": "S", "link": "https://ok.example.com/1"}]),
            force=True), 1)
        self.assertEqual(src.consecutive_failures, 0)
        self.assertIsNone(src.last_error)
        self.assertIsNone(src.next_retry_at)
        self.assertIsNotNone(src.last_success_at)

    def test_feed_error_messages_honest(self):
        self.assertIn("timed out", feed_error_message(
            RuntimeError("Outbound request deadline exceeded")))
        self.assertIn("rate-limiting", feed_error_message(
            RuntimeError("429 Client Error")))
        self.assertIn("blocked our reader", feed_error_message(
            RuntimeError("403 Client Error")))

    def test_health_states_matrix(self):
        cases = {
            "never_fetched": self.source("https://n.example.com/f"),
            "healthy": self.source("https://h.example.com/f",
                                   last_success_at=NOW - timedelta(hours=1)),
            "stale": self.source("https://st.example.com/f",
                                 last_success_at=NOW - timedelta(days=7)),
            "failing": self.source("https://fa.example.com/f",
                                   last_success_at=NOW,
                                   consecutive_failures=1, last_error="x"),
            "disabled": self.source("https://di.example.com/f", enabled=False,
                                    consecutive_failures=5, last_error="x"),
        }
        for state, src in cases.items():
            self.assertEqual(topics_route._source_state(src, NOW), state)
        out = topics_route.sources_health(agent_id=self.agent.id, db=self.db)
        self.assertEqual(out["summary"]["total"], 5)
        self.assertFalse(out["truncated"])
        self.assertEqual(out["listed"], 5)

    def test_health_summary_covers_beyond_list_cap(self):
        for i in range(506):
            self.db.add(TopicSource(agent_id=self.agent.id, kind="rss",
                                    config={"url": f"https://f{i}.example.com/f"},
                                    enabled=True))
        self.db.commit()
        out = topics_route.sources_health(agent_id=self.agent.id, db=self.db)
        self.assertEqual(out["summary"]["total"], 506)
        self.assertEqual(out["summary"]["never_fetched"], 506)
        self.assertEqual(out["listed"], 500)
        self.assertTrue(out["truncated"])

    def test_one_bad_feed_never_starves_others(self):
        good1 = self.source("https://g1.example.com/feed")
        bad = self.source("https://bad.example.com/feed")
        good2 = self.source("https://g2.example.com/feed")

        def fake(url):
            if "bad" in url:
                raise RuntimeError("connection refused")
            return _feed([{"title": url, "link": url + "/s"}])

        with patch.object(rss_module, "fetch_feed", side_effect=fake):
            res = topics_route.ingest_rss(agent_id=self.agent.id, db=self.db)
        self.assertEqual((res["inserted"], res["failed"]), (2, 1))
        self.assertTrue(good1.last_success_at and good2.last_success_at)
        self.assertEqual(bad.consecutive_failures, 1)


class SsrfTests(unittest.TestCase):
    def _dns(self, mapping):
        def fake(host, port, type=None):
            ip = mapping.get(host, "93.184.216.34")
            ips = ip if isinstance(ip, list) else [ip]
            return [(2, 1, 6, "", (x, port)) for x in ips]
        return fake

    def _session(self, handler, requested):
        class Resp:
            def __init__(self, status, headers=None, body=b""):
                self.status_code, self.headers, self._body = status, headers or {}, body
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
            def iter_content(self, n):
                yield self._body
            def raise_for_status(self):
                pass

        class FakeSession:
            trust_env = True
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
            def mount(self, *a):
                pass
            def request(self, method, url, **kw):
                requested.append(url)
                return handler(url, Resp)
        return FakeSession

    def test_redirect_chain_to_private_never_fetched(self):
        requested = []
        session = self._session(
            lambda url, Resp: Resp(302, {"location": "http://169.254.169.254/latest/meta-data/"}),
            requested)
        with patch.object(http_guard.socket, "getaddrinfo",
                          side_effect=self._dns({"169.254.169.254": "169.254.169.254"})), \
             patch.object(http_guard.requests, "Session", session):
            with self.assertRaises(RuntimeError):
                http_guard.safe_get("https://good.example.com/feed", timeout=5)
        self.assertEqual(requested, ["https://good.example.com/feed"])

    def test_direct_private_mixed_dns_and_nat64_blocked(self):
        for url, mapping in [
            ("http://127.0.0.1/feed", {"127.0.0.1": "127.0.0.1"}),
            ("http://[::1]/feed", {"::1": "::1"}),
            ("https://good.example.com/feed",
             {"good.example.com": ["93.184.216.34", "10.0.0.5"]}),
            ("https://good.example.com/feed",
             {"good.example.com": "64:ff9b::a9fe:a9fe"}),  # NAT64 metadata
        ]:
            requested = []
            session = self._session(lambda url, Resp: Resp(200, body=b"x"),
                                    requested)
            with patch.object(http_guard.socket, "getaddrinfo",
                              side_effect=self._dns(mapping)), \
                 patch.object(http_guard.requests, "Session", session):
                with self.assertRaises(RuntimeError, msg=url):
                    http_guard.safe_get(url, timeout=5)
            self.assertEqual(requested, [], url)
        with self.assertRaises(FeedUrlError):
            normalize_feed_url("https://[64:ff9b::7f00:1]/feed")

    def test_redirect_loop_and_slow_drip_bounded(self):
        requested = []
        session = self._session(
            lambda url, Resp: Resp(302, {"location": "https://good.example.com/feed"}),
            requested)
        with patch.object(http_guard.socket, "getaddrinfo",
                          side_effect=self._dns({})), \
             patch.object(http_guard.requests, "Session", session):
            with self.assertRaises(RuntimeError):
                http_guard.safe_get("https://good.example.com/feed", timeout=5)
        self.assertLessEqual(len(requested), 5)

        def slow(url, Resp):
            resp = Resp(200)
            def gen(n):
                for _ in range(100):
                    time.sleep(0.05)
                    yield b"x" * 1000
            resp.iter_content = gen
            return resp
        session = self._session(slow, [])
        with patch.object(http_guard.socket, "getaddrinfo",
                          side_effect=self._dns({})), \
             patch.object(http_guard.requests, "Session", session):
            start = time.monotonic()
            with self.assertRaises(RuntimeError):
                http_guard.safe_get("https://good.example.com/feed", timeout=0.3)
            self.assertLess(time.monotonic() - start, 2)

    def test_huge_body_bounded(self):
        session = self._session(
            lambda url, Resp: Resp(200, body=b"x" * (3 * 1024 * 1024)), [])
        with patch.object(http_guard.socket, "getaddrinfo",
                          side_effect=self._dns({})), \
             patch.object(http_guard.requests, "Session", session):
            with self.assertRaises(RuntimeError):
                rss_module.fetch_feed("https://good.example.com/feed")


class ClaimRaceTests(unittest.TestCase):
    """Real threads on a file DB: losers must get the next topic."""

    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.engine = create_engine(
            f"sqlite:///{self.path}",
            connect_args={"check_same_thread": False, "timeout": 30})

        @event.listens_for(self.engine, "connect")
        def _prag(dbapi, _):
            cur = dbapi.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA busy_timeout=30000")
            cur.close()

        Base.metadata.create_all(self.engine)
        self.factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        db = self.factory()
        user = User(email="race@local", password="unused")
        db.add(user)
        db.flush()
        page = Page(user_id=user.id, platform="facebook", page_id="p",
                    access_token="fake")
        db.add(page)
        db.flush()
        agent = Agent(user_id=user.id, page_id=page.id, name="Race")
        db.add(agent)
        db.commit()
        self.agent_id = agent.id
        for i in range(16):
            db.add(Topic(agent_id=agent.id, title=f"t{i}", status="new",
                         published_at=NOW - timedelta(minutes=i)))
        db.commit()
        db.close()

    def tearDown(self):
        self.engine.dispose()
        for suffix in ("", "-wal", "-shm"):
            if os.path.exists(self.path + suffix):
                os.unlink(self.path + suffix)

    def _run(self, fn, workers):
        barrier = threading.Barrier(workers)
        results, errors = [], []

        def work():
            db = self.factory()
            try:
                barrier.wait(timeout=10)
                results.append(fn(db))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{type(exc).__name__}: {exc}")
            finally:
                db.close()

        threads = [threading.Thread(target=work) for _ in range(workers)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        self.assertEqual(errors, [])
        return results

    def test_claim_next_race_no_false_empty(self):
        results = self._run(
            lambda db: (claim_next_topic(db=db, agent_id=self.agent_id) or
                        SimpleNamespace(id=None)).id, 8)
        self.assertNotIn(None, results)
        self.assertEqual(len(set(results)), 8)

    def test_claim_batch_race_refills(self):
        results = self._run(
            lambda db: [t.id for t in claim_topic_batch(
                db=db, agent_id=self.agent_id, limit=2)], 4)
        flat = [i for batch in results for i in batch]
        self.assertEqual(len(flat), 8)
        self.assertEqual(len(set(flat)), 8)
        self.assertTrue(all(len(b) == 2 for b in results))


class KeywordActionTests(_Base):
    def test_empty_dm_create_starts_paused_not_live(self):
        row = create_keyword_action(self.db, agent_id=self.agent.id,
                                    keyword="guide", dm_text="")
        self.assertFalse(row.active)
        self.assertEqual(live_keywords(self.agent.id, db=self.db), [])
        # Adding DM text then activating works.
        update_keyword_action(self.db, row=row, active=True,
                              dm_text="Here: https://x.example.com/g")
        self.assertTrue(row.active)
        self.assertEqual(live_keywords(self.agent.id, db=self.db), ["GUIDE"])

    def test_resave_blank_keeps_dm_and_reactivates(self):
        row = create_keyword_action(self.db, agent_id=self.agent.id,
                                    keyword="GUIDE", dm_text="the guide")
        update_keyword_action(self.db, row=row, active=False)
        again = create_keyword_action(self.db, agent_id=self.agent.id,
                                      keyword="guide")
        self.assertEqual(again.id, row.id)
        self.assertTrue(again.active)
        self.assertEqual(again.dm_text, "the guide")

    def test_post_specific_plus_global_no_crash_no_dup_live(self):
        create_keyword_action(self.db, agent_id=self.agent.id,
                              keyword="GUIDE", dm_text="global")
        # post_id FK target need not exist for this lookup test.
        self.db.add(KeywordAction(agent_id=self.agent.id, keyword="GUIDE",
                                  action="dm_guide", reply_text="",
                                  dm_text="for this post", post_id=None,
                                  active=True))
        self.db.commit()
        self.assertEqual(live_keywords(self.agent.id, db=self.db), ["GUIDE"])
        # Honest not-sendable error, never MultipleResultsFound.
        with self.assertRaises(RuntimeError) as ctx:
            attempt_keyword_reply(self.db, agent=self.agent, keyword="GUIDE")
        self.assertIn("not sendable", str(ctx.exception))


class OpmlRoundtripTests(_Base):
    def _export_opml(self, sources):
        """Mirror of frontend buildOpml (topic-opml.ts) output shape."""
        outlines = []
        for src in sources:
            if src.kind != "rss":
                continue
            url = str((src.config or {}).get("url") or "").strip()
            if url:
                outlines.append(
                    f'    <outline type="rss" text="feed" title="feed" '
                    f'xmlUrl="{xml_escape(url, {chr(34): "&quot;"})}"/>')
        return "\n".join([
            '<?xml version="1.0" encoding="UTF-8"?>', '<opml version="2.0">',
            "  <head><title>Agentic AI feeds</title></head>", "  <body>",
            *outlines, "  </body>", "</opml>", ""])

    def test_import_export_reimport_roundtrip(self):
        opml = """<?xml version="1.0"?>
        <opml version="2.0"><body>
          <outline text="News"><outline xmlUrl="https://a.example.com/feed?x=1&amp;y=2"/></outline>
          <outline xmlUrl="https://b.example.com/rss"/>
          <outline xmlUrl="http://A.example.com/feed/?x=1&amp;y=2"/>
          <outline htmlUrl="https://not-a-feed.example.com/"/>
          <outline xmlUrl="javascript:alert(1)"/>
        </body></opml>"""
        out = topics_route.import_opml(
            OpmlImportRequest(agent_id=self.agent.id, opml=opml), db=self.db)
        self.assertEqual((out.created, out.duplicates, out.errors), (2, 1, 1))
        self.assertFalse(out.ok)
        # Export what was stored, import into a fresh agent: exact set.
        other = Agent(user_id=self.agent.user_id, page_id=self.agent.page_id,
                      name="Other")
        self.db.add(other)
        self.db.commit()
        stored = self.db.query(TopicSource).filter_by(
            agent_id=self.agent.id).all()
        exported = self._export_opml(stored)
        out2 = topics_route.import_opml(
            OpmlImportRequest(agent_id=other.id, opml=exported), db=self.db)
        self.assertEqual((out2.created, out2.duplicates, out2.errors), (2, 0, 0))
        self.assertTrue(out2.ok)
        urls = {str((s.config or {}).get("url")) for s in
                self.db.query(TopicSource).filter_by(agent_id=other.id)}
        self.assertEqual(urls, {"https://a.example.com/feed?x=1&y=2",
                                "https://b.example.com/rss"})
        # Re-importing the export into the same agent: all duplicates.
        out3 = topics_route.import_opml(
            OpmlImportRequest(agent_id=other.id, opml=exported), db=self.db)
        self.assertEqual((out3.created, out3.duplicates, out3.errors), (0, 2, 0))

    def test_opml_over_cap_is_honest_not_silent(self):
        opml = "<opml><body>" + "".join(
            f'<outline xmlUrl="https://f{i}.example.com/feed"/>'
            for i in range(520)) + "</body></opml>"
        out = topics_route.import_opml(
            OpmlImportRequest(agent_id=self.agent.id, opml=opml), db=self.db)
        self.assertEqual(out.created, 500)
        self.assertEqual(out.errors, 20)
        self.assertFalse(out.ok)
        self.assertIn("500 feeds at a time", out.results[-1].error)
        self.assertEqual(
            self.db.query(TopicSource).filter_by(agent_id=self.agent.id).count(),
            500)


if __name__ == "__main__":
    unittest.main()
