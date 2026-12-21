"""Wave 22 backend round: HMAC v2, DNS bound, cron soak, fixtures.

1. Gateway HMAC body-binding v2 (coordinated frontend signer in
   frontend/web/src/lib/gateway.ts + backend verify): v2 binds
   sha256(body) + single-use nonce; v1 accepted only inside the
   compat window (GATEWAY_HMAC_REQUIRE_V2 off); a declared-v2
   request never falls back to v1. Unit + real-app middleware.
2. DNS timeout bound: public_destination resolution cannot pin a
   worker past dns_timeout_s; resolver saturation fails fast;
   private answers still blocked.
3. Cron/orchestrator soak simulation, one week at the real 5-min
   cadence (2,016 ticks) through _run_tick_work with faked step
   seams and injected failures: publish-first every tick, slot/
   render caps never widened, budget exhaustion skips optional
   work but never publish, no tick raises.
4. DB migration upgrade fixtures round 2: partial/interrupted
   schema, duplicate unique-key legacy data (generation_key,
   request_key, page ref), unknown table/column preserved,
   file-backed DB, row checksums preserved, rerun idempotent.
5. Backup/restore drill round 2: parts imported out of order,
   corrupt/wrong-version payloads refused, mid-import failure is
   atomic (nothing half-restored), larger fixture manifest/RTO.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave22_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import hashlib
import hmac as hmac_mod
import json
import socket
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend import workspace_features as features
from backend.db import migrate
from backend.models.agent import Agent
from backend.models.base import Base
from backend.models.comment import Comment
from backend.models.media_blob import MediaBlob
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.security import gateway as gw
from backend.security import http as sec_http
from config.settings import settings

UTC = timezone.utc
SECRET = "wave22-gateway-secret-" * 2


def _sign_v1(method, path, identity, stamp=None):
    stamp = stamp or str(int(time.time()))
    sig = hmac_mod.new(SECRET.encode(),
                       "\n".join((stamp, method, path, identity)).encode(),
                       hashlib.sha256).hexdigest()
    return {"x-agentic-timestamp": stamp, "x-agentic-client": identity,
            "x-agentic-signature": sig}


def _sign_v2(method, path, identity, body=b"", nonce=None, stamp=None):
    stamp = stamp or str(int(time.time()))
    nonce = nonce or hashlib.sha256(
        f"{identity}-{time.time_ns()}".encode()).hexdigest()[:32]
    digest = hashlib.sha256(body).hexdigest()
    sig = hmac_mod.new(
        SECRET.encode(),
        "\n".join(("v2", stamp, method.upper(), path, identity,
                   nonce, digest)).encode(),
        hashlib.sha256).hexdigest()
    return {"x-agentic-timestamp": stamp, "x-agentic-client": identity,
            "x-agentic-signature": sig,
            "x-agentic-signature-version": "2",
            "x-agentic-nonce": nonce, "x-agentic-body-sha256": digest}


def _request(method, path, headers):
    parts = urlsplit(path)
    return SimpleNamespace(
        method=method, headers=headers,
        url=SimpleNamespace(path=parts.path, query=parts.query))


class HmacV2UnitTests(unittest.TestCase):
    def setUp(self):
        for attr, value in (("proxy_shared_secret", SECRET),
                            ("gateway_hmac_require_v2", False)):
            patcher = patch.object(settings, attr, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_v2_binds_body(self):
        body = b'{"amount":1}'
        headers = _sign_v2("POST", "/agents", "client-a", body)
        req = _request("POST", "/agents", headers)
        self.assertEqual(gw.verified_client(req, body), "client-a")
        # Substituted body with the captured signature: refused.
        headers2 = _sign_v2("POST", "/agents", "client-a", body)
        req2 = _request("POST", "/agents", headers2)
        self.assertIsNone(gw.verified_client(req2, b'{"amount":999}'))

    def test_v2_exact_replay_refused_by_nonce(self):
        headers = _sign_v2("POST", "/agents", "client-b", b"{}")
        req = _request("POST", "/agents", headers)
        self.assertEqual(gw.verified_client(req, b"{}"), "client-b")
        self.assertIsNone(gw.verified_client(req, b"{}"))  # replay

    def test_v2_never_falls_back_to_v1(self):
        # A valid v1 signature relabelled as v2 (downgrade attempt
        # after tampering) must not verify through either path.
        headers = _sign_v1("POST", "/agents", "client-c")
        headers.update({"x-agentic-signature-version": "2",
                        "x-agentic-nonce": "a" * 32,
                        "x-agentic-body-sha256":
                            hashlib.sha256(b"{}").hexdigest()})
        req = _request("POST", "/agents", headers)
        self.assertIsNone(gw.verified_client(req, b"{}"))

    def test_v2_without_body_fails_closed(self):
        headers = _sign_v2("POST", "/agents", "client-d", b"{}")
        req = _request("POST", "/agents", headers)
        self.assertIsNone(gw.verified_client(req, None))

    def test_v1_compat_window_and_require_v2(self):
        headers = _sign_v1("GET", "/niches", "client-e")
        req = _request("GET", "/niches", headers)
        self.assertEqual(gw.verified_client(req, b""), "client-e")
        with patch.object(settings, "gateway_hmac_require_v2", True):
            self.assertIsNone(gw.verified_client(req, b""))
            v2 = _request("GET", "/niches",
                          _sign_v2("GET", "/niches", "client-e", b""))
            self.assertEqual(gw.verified_client(v2, b""), "client-e")

    def test_unknown_version_and_stale_stamp_fail_closed(self):
        headers = _sign_v2("GET", "/niches", "client-f", b"")
        headers["x-agentic-signature-version"] = "3"
        self.assertIsNone(gw.verified_client(
            _request("GET", "/niches", headers), b""))
        stale = _sign_v2("GET", "/niches", "client-f", b"",
                         stamp=str(int(time.time()) - 3600))
        self.assertIsNone(gw.verified_client(
            _request("GET", "/niches", stale), b""))

    def test_forged_nonce_not_burned(self):
        # A forged request carrying a victim's nonce must not claim
        # it: the legit request afterwards still verifies.
        nonce = "b" * 32
        forged = _sign_v2("POST", "/agents", "client-g", b"{}", nonce=nonce)
        forged["x-agentic-signature"] = "0" * 64
        self.assertIsNone(gw.verified_client(
            _request("POST", "/agents", forged), b"{}"))
        legit = _sign_v2("POST", "/agents", "client-g", b"{}", nonce=nonce)
        self.assertEqual(gw.verified_client(
            _request("POST", "/agents", legit), b"{}"), "client-g")

    def test_query_string_bound(self):
        headers = _sign_v2("GET", "/posts?limit=1", "client-h", b"")
        self.assertIsNone(gw.verified_client(
            _request("GET", "/posts?limit=999", headers), b""))


class HmacV2MiddlewareTests(unittest.TestCase):
    """Real app: v2 write passes the gate, tampered/replayed 403."""

    def setUp(self):
        from fastapi.testclient import TestClient

        from backend.api.main import app
        for attr, value in (("proxy_shared_secret", SECRET),
                            ("gateway_hmac_require_v2", False)):
            patcher = patch.object(settings, attr, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = TestClient(app, raise_server_exceptions=False)
        self.identity = hashlib.sha256(
            f"wave22-{time.time_ns()}".encode()).hexdigest()

    def test_v2_write_passes_tampered_and_replay_403(self):
        body = b"{}"
        headers = _sign_v2("POST", "/auth/login", self.identity, body)
        headers["content-type"] = "application/json"
        res = self.client.post("/auth/login", content=body, headers=headers)
        # Past the gateway gate: login validation answers, not 403.
        self.assertNotEqual(res.status_code, 403, res.text)
        # Exact replay (same nonce) is refused at the gate.
        res = self.client.post("/auth/login", content=body, headers=headers)
        self.assertEqual(res.status_code, 403)
        # Tampered body under a fresh signature for other bytes.
        headers2 = _sign_v2("POST", "/auth/login", self.identity, body)
        headers2["content-type"] = "application/json"
        res = self.client.post(
            "/auth/login", content=b'{"email":"x@y.z","password":"p"}',
            headers=headers2)
        self.assertEqual(res.status_code, 403)

    def test_v1_still_accepted_in_compat_window(self):
        headers = _sign_v1("GET", "/niches", self.identity)
        res = self.client.get("/niches", headers=headers)
        self.assertNotEqual(res.status_code, 403, res.text)
        with patch.object(settings, "gateway_hmac_require_v2", True):
            headers = _sign_v1("GET", "/niches", self.identity)
            res = self.client.get("/niches", headers=headers)
            self.assertEqual(res.status_code, 403)


class DnsBoundTests(unittest.TestCase):
    def test_hung_resolver_times_out_bounded(self):
        def hung(host, port, type=None):
            time.sleep(3)
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "",
                     ("93.184.216.34", port))]

        started = time.monotonic()
        with patch.object(sec_http.socket, "getaddrinfo", hung):
            with self.assertRaises(RuntimeError) as ctx:
                sec_http.public_destination(
                    "https://slow.example/", dns_timeout=0.3)
        elapsed = time.monotonic() - started
        self.assertIn("DNS timeout", str(ctx.exception))
        self.assertLess(elapsed, 1.5)

    def test_normal_and_private_answers(self):
        def fake(host, port, type=None):
            ip = "10.0.0.5" if host.startswith("private") \
                else "93.184.216.34"
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]

        with patch.object(sec_http.socket, "getaddrinfo", fake):
            host, port, ip = sec_http.public_destination(
                "https://example.com/path", dns_timeout=2)
            self.assertEqual((host, port, ip),
                             ("example.com", 443, "93.184.216.34"))
            with self.assertRaises(RuntimeError):
                sec_http.public_destination(
                    "https://private.example/", dns_timeout=2)

    def test_resolver_saturation_fails_fast_not_forever(self):
        release = threading.Event()

        def hung(host, port, type=None):
            release.wait(timeout=10)
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "",
                     ("93.184.216.34", port))]

        results = []

        def lookup(name):
            try:
                sec_http.public_destination(
                    f"https://{name}.example/", dns_timeout=0.4)
                results.append("ok")
            except RuntimeError as exc:
                results.append(str(exc))

        with patch.object(sec_http.socket, "getaddrinfo", hung):
            threads = [threading.Thread(target=lookup, args=(f"h{i}",))
                       for i in range(sec_http._DNS_WORKERS + 4)]
            started = time.monotonic()
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=5)
            elapsed = time.monotonic() - started
            release.set()
        self.assertFalse(any(t.is_alive() for t in threads))
        self.assertLess(elapsed, 3)
        self.assertEqual(len(results), sec_http._DNS_WORKERS + 4)
        self.assertTrue(all("resolve" in r for r in results), results)

    def test_timeout_clamped(self):
        self.assertEqual(sec_http._dns_timeout(0), 0.1)
        self.assertEqual(sec_http._dns_timeout(9999), 30.0)
        self.assertEqual(sec_http._dns_timeout(float("nan")), 5.0)
        self.assertEqual(sec_http._dns_timeout("junk"), 5.0)  # type: ignore[arg-type]


class CronOrchestratorSoakWeekTests(unittest.TestCase):
    """2,016 ticks (7 days x 5-min cadence) through the real tick
    composition with faked step seams + injected failures.

    Wave 9 soaked scheduler_tick directly; the cron composition
    layer (publish-first ordering, slot/render accounting across
    scheduler + agent cycles, budget skipping, failure isolation)
    had no week-scale simulation. This is that layer.
    """

    def setUp(self):
        from backend.api.routes import cron
        from backend.workers import tasks

        self.cron = cron
        self.tasks = tasks
        self.events: list[str] = []
        self.tick_no = 0
        self.slot_offers: list[int] = []
        self.render_offers: list[int] = []
        self.publish_phases = 0
        for attr, value in (("orchestrator_enabled", True),
                            ("cron_tick_budget_s", 240),
                            ("cron_tick_max_generation_slots", 2)):
            patcher = patch.object(settings, attr, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self._patch_steps()

    def _patch_steps(self):
        cron, tasks = self.cron, self.tasks

        def publish():
            self.publish_phases += 1
            self.events.append("publish")
            # Occasionally the publish deadline is exceeded; the
            # tick must carry on regardless.
            if self.tick_no % 211 == 0 and self.tick_no:
                return {"ok": False, "error": "publish_deadline_exceeded",
                        "still_running": True}
            return {"published": 1}

        def scheduler_tick(**kwargs):
            self.events.append("scheduler")
            self.slot_offers.append(kwargs["max_generation_slots"])
            self.render_offers.append(kwargs["max_renders"])
            if self.tick_no % 97 == 0 and self.tick_no:
                raise RuntimeError("scheduler exploded (injected)")
            # Report slot usage cycling 0..over-cap: over-reporting
            # must read as cap-exhausted, never widen later offers.
            used = [0, 1, 2, 5][self.tick_no % 4]
            return {"ensured": {"generation_slots_used": used,
                                "renders_used": used}}

        def agent_cycle(agent_id, **kwargs):
            self.events.append(f"agent_{agent_id}")
            self.slot_offers.append(kwargs["max_generation_slots"])
            self.render_offers.append(kwargs["max_renders"])
            if agent_id == 2 and 1000 <= self.tick_no < 1010:
                raise RuntimeError("agent cycle exploded (injected)")
            # Negative/huge garbage reports must be clamped.
            garbage = -3 if self.tick_no % 5 == 0 else 99999
            return {"state": {"generation": {
                "generation_slots_used": garbage if agent_id == 1 else 1,
                "renders_used": 0}}}

        def engagement(agent_id):
            self.events.append(f"engagement_{agent_id}")
            if self.tick_no % 331 == 0 and self.tick_no:
                raise RuntimeError("engagement exploded (injected)")
            return {"ok": True}

        patchers = [
            patch.object(cron, "_publish_due_phase", publish),
            patch.object(cron, "_active_agent_ids", lambda: [1, 2, 3]),
            patch.object(tasks, "scheduler_tick", scheduler_tick),
            patch.object(tasks, "run_agent_cycle", agent_cycle),
            patch.object(tasks, "engagement_run_for_agent", engagement),
            patch.object(tasks, "analytics_tick",
                         lambda: self.events.append("analytics") or {"ok": True}),
            patch("backend.workers.jobs.recover",
                  lambda: self.events.append("recover") or {"ok": True}),
            patch("backend.manual.carousel_cleanup."
                  "cleanup_orphan_carousel_drafts_tick",
                  lambda: {"ok": True}),
            patch("backend.external_access.process_due_deliveries",
                  lambda db, limit=20: {"delivered": 0}),
            patch("backend.db.session.SessionLocal",
                  lambda: _NullSession()),
        ]
        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_one_week_of_ticks(self):
        started = time.monotonic()
        failures = 0
        for tick in range(7 * 24 * 12):  # 2,016 ticks, 5-min cadence
            self.tick_no = tick
            self.events = []
            result = self.cron._run_tick_work()  # must never raise
            self.assertEqual(result["generation_slots_cap"], 2)
            self.assertLessEqual(result["generation_slots_used"], 2)
            self.assertLessEqual(result["renders_used"], 1)
            # Publish-due is always the first thing a tick does, and
            # runs again after scheduler + after agent cycles. When
            # the first phase reports still_running (injected every
            # 211 ticks), the after-scheduler phase is recorded as
            # skipped instead of re-entering the held publish lock;
            # the after-agents phase retries for real.
            self.assertEqual(self.events[0], "publish", tick)
            if tick and tick % 211 == 0:
                self.assertEqual(self.events.count("publish"), 2, tick)
                self.assertEqual(
                    result["publish_due_after_scheduler"],
                    {"skipped": "publish_already_running"}, tick)
            else:
                self.assertEqual(self.events.count("publish"), 3, tick)
            if isinstance(result.get("scheduler"), dict) \
                    and result["scheduler"].get("ok") is False:
                failures += 1
        elapsed = time.monotonic() - started
        print(f"\n[wave22 soak] 2016 ticks in {elapsed:.2f}s, "
              f"publish phases={self.publish_phases}, "
              f"scheduler failures absorbed={failures}")
        skipped = sum(1 for t in range(2016) if t and t % 211 == 0)
        self.assertEqual(self.publish_phases, 2016 * 3 - skipped)
        self.assertGreater(failures, 0)  # injections really fired
        # Caps were never widened by over/negative reporting.
        self.assertTrue(all(0 <= offer <= 2 for offer in self.slot_offers))
        self.assertTrue(all(0 <= offer <= 1 for offer in self.render_offers))
        self.assertLess(elapsed, 60)

    def test_budget_exhaustion_skips_optional_never_publish(self):
        clock = SimpleNamespace(now=1000.0)
        fake_time = SimpleNamespace(monotonic=lambda: clock.now,
                                    time=lambda: clock.now)

        def slow_scheduler(**kwargs):
            clock.now += 10_000  # blow the whole tick budget
            return {"ensured": {"generation_slots_used": 0,
                                "renders_used": 0}}

        with patch.object(self.cron, "time", fake_time), \
                patch.object(self.tasks, "scheduler_tick", slow_scheduler):
            result = self.cron._run_tick_work()
        # Optional steps after the budget died are skipped...
        self.assertEqual(result["agent_cycles"]["agent_1"],
                         {"skipped": "budget_exhausted"})
        self.assertEqual(result["analytics"], {"skipped": "budget_exhausted"})
        # ...but every publish phase still ran.
        self.assertEqual(self.events.count("publish"), 3)


class _NullSession:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


# Mid-era / interrupted schema: some later columns already present
# (a previous migration died halfway), legacy duplicates in every
# unique-indexed column, an unknown table + unknown column from a
# newer/older branch that must survive untouched.
PARTIAL_SCHEMA = {
    "users": ("id INTEGER PRIMARY KEY, email VARCHAR(255),"
              " password VARCHAR(255), legacy_flag TEXT"),
    "pages": ("id INTEGER PRIMARY KEY, user_id INTEGER,"
              " platform VARCHAR(50), page_id VARCHAR(128),"
              " access_token TEXT, page_name VARCHAR(255),"
              " instagram_id VARCHAR(128)"),
    "agents": ("id INTEGER PRIMARY KEY, user_id INTEGER,"
               " page_id INTEGER, name VARCHAR(255),"
               " status VARCHAR(50) DEFAULT 'active',"
               " caption_language VARCHAR(16) DEFAULT 'ht'"),
    "posts": ("id INTEGER PRIMARY KEY, agent_id INTEGER,"
              " page_id INTEGER, content TEXT,"
              " content_type VARCHAR(50) DEFAULT 'text_post',"
              " post_status VARCHAR(50) DEFAULT 'draft',"
              " platform_post_id VARCHAR(128),"
              " generation_key VARCHAR(128), request_key VARCHAR(192),"
              " scheduled_time TIMESTAMP, published_time TIMESTAMP"),
    "comments": ("id INTEGER PRIMARY KEY, post_id INTEGER,"
                 " comment_id VARCHAR(128), content TEXT,"
                 " reply_status VARCHAR(50) DEFAULT 'pending',"
                 " created_at TIMESTAMP, like_count INTEGER DEFAULT 0"),
    "topics": ("id INTEGER PRIMARY KEY, agent_id INTEGER, title TEXT,"
               " status VARCHAR(50) DEFAULT 'new', created_at TIMESTAMP"),
    "topic_sources": ("id INTEGER PRIMARY KEY, agent_id INTEGER,"
                      " kind VARCHAR(50), config TEXT DEFAULT '{}',"
                      " enabled INTEGER DEFAULT 1, created_at TIMESTAMP"),
    "drafts": ("id INTEGER PRIMARY KEY, agent_id INTEGER,"
               " page_id INTEGER, topic TEXT,"
               " status VARCHAR(50) DEFAULT 'pending',"
               " created_at TIMESTAMP"),
    "draft_variants": ("id INTEGER PRIMARY KEY, draft_id INTEGER,"
                       " variant_index INTEGER DEFAULT 0, content TEXT,"
                       " created_at TIMESTAMP"),
    "engagement_tasks": ("id INTEGER PRIMARY KEY, user_id INTEGER,"
                         " agent_id INTEGER, action_type VARCHAR(50),"
                         " target_url TEXT,"
                         " status VARCHAR(50) DEFAULT 'proposed',"
                         " created_at TIMESTAMP"),
    "agent_action_logs": ("id INTEGER PRIMARY KEY, agent_id INTEGER,"
                          " action_type VARCHAR(50), target_id TEXT,"
                          " created_at TIMESTAMP"),
    "page_metrics": ("id INTEGER PRIMARY KEY, page_id INTEGER,"
                     " fan_count INTEGER, timestamp TIMESTAMP"),
    "analytics": "id INTEGER PRIMARY KEY, post_id INTEGER, timestamp TIMESTAMP",
    "auth_sessions": ("token_hash VARCHAR(128) PRIMARY KEY,"
                      " user_id INTEGER, expires_at TIMESTAMP,"
                      " created_at TIMESTAMP"),
    "jobs": ("id INTEGER PRIMARY KEY, kind VARCHAR(64),"
             " status VARCHAR(32) DEFAULT 'pending', created_at TIMESTAMP"),
    "legacy_notes": "id INTEGER PRIMARY KEY, note TEXT",
    "schema_revisions": ("revision VARCHAR(64) PRIMARY KEY,"
                         " applied_at TIMESTAMP NOT NULL"
                         " DEFAULT CURRENT_TIMESTAMP"),
}


def _partial_engine(url="sqlite://"):
    kwargs = {} if url != "sqlite://" else {
        "connect_args": {"check_same_thread": False},
        "poolclass": StaticPool}
    engine = create_engine(url, **kwargs)
    with engine.begin() as conn:
        for table, cols in PARTIAL_SCHEMA.items():
            conn.execute(text(f"CREATE TABLE {table} ({cols})"))
        conn.execute(text(
            "INSERT INTO users VALUES (1, 'a@test', 'hash', 'keep-me')"))
        # Duplicate page ref (unique index target) + duplicate
        # generation_key / request_key / platform_post_id.
        conn.execute(text(
            "INSERT INTO pages VALUES"
            " (1, 1, 'facebook', '111', 'tok', 'P', 'ig1'),"
            " (2, 1, 'facebook', '111', 'tok2', 'P dup', NULL)"))
        conn.execute(text(
            "INSERT INTO agents VALUES (1, 1, 1, 'A', 'active', 'ht')"))
        conn.execute(text(
            "INSERT INTO posts (id, agent_id, page_id, content,"
            " post_status, platform_post_id, generation_key,"
            " request_key) VALUES"
            " (1, 1, 1, 'one', 'published', 'fb_1', 'gen-1', 'req-1'),"
            " (2, 1, 1, 'two', 'published', 'fb_1', 'gen-1', 'req-1'),"
            " (3, 1, 1, '   ', 'scheduled', NULL, NULL, NULL),"
            " (4, 1, 1, 'four', 'draft', NULL, 'gen-4', 'req-4')"))
        for i in range(5, 55):  # bulk rows for checksum preservation
            conn.execute(text(
                "INSERT INTO posts (id, agent_id, page_id, content,"
                " post_status, generation_key) VALUES"
                f" ({i}, 1, 1, 'bulk-{i}', 'draft', 'gen-{i}')"))
        conn.execute(text(
            "INSERT INTO comments (id, post_id, comment_id, content)"
            " VALUES (1, 1, 'c1', 'hi')"))
        conn.execute(text(
            "INSERT INTO legacy_notes VALUES (1, 'do not drop')"))
        # Interrupted previous run: only the first revision stamped.
        conn.execute(text(
            "INSERT INTO schema_revisions (revision)"
            " VALUES ('001_core_additive')"))
    return engine


def _posts_checksum(engine):
    with engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT id, content, platform_post_id, generation_key,"
            " request_key FROM posts ORDER BY id")).fetchall()
    return hashlib.sha256(repr(rows).encode()).hexdigest(), len(rows)


class MigrationFixturesRound2Tests(unittest.TestCase):
    def setUp(self):
        self.engine = _partial_engine()
        self.addCleanup(self.engine.dispose)

    def _migrate(self, engine=None):
        with patch.object(migrate, "engine", engine or self.engine):
            migrate.run_migrations()

    def test_partial_schema_with_all_duplicate_kinds_upgrades(self):
        checksum_before, count_before = _posts_checksum(self.engine)
        with self.assertLogs(level="WARNING") as logs:
            self._migrate()
        joined = "\n".join(logs.output)
        # Every duplicate-blocked unique index is named, none bricks.
        for index in ("uq_posts_generation_key",
                      "uq_posts_platform_post_id",
                      "uq_posts_request_key",
                      "uq_pages_user_platform_page_id"):
            self.assertIn(index, joined)
        checksum_after, count_after = _posts_checksum(self.engine)
        self.assertEqual((checksum_before, count_before),
                         (checksum_after, count_after))
        with self.engine.connect() as conn:
            # Unknown table/column and their data survive untouched.
            self.assertEqual(conn.execute(text(
                "SELECT note FROM legacy_notes WHERE id = 1")).scalar(),
                "do not drop")
            self.assertEqual(conn.execute(text(
                "SELECT legacy_flag FROM users WHERE id = 1")).scalar(),
                "keep-me")
            # Pre-existing later column keeps its value (not reset).
            self.assertEqual(conn.execute(text(
                "SELECT caption_language FROM agents WHERE id = 1"
            )).scalar(), "ht")
            # Whitespace-only scheduled post failed by safety update.
            self.assertEqual(conn.execute(text(
                "SELECT post_status FROM posts WHERE id = 3")).scalar(),
                "failed")
            # Interrupted revision stamps converge to all three.
            self.assertEqual(conn.execute(text(
                "SELECT count(*) FROM schema_revisions")).scalar(), 3)
        # Schema converged to the models.
        inspector = inspect(self.engine)
        for name, table in Base.metadata.tables.items():
            have = {c["name"] for c in inspector.get_columns(name)}
            self.assertEqual({c.name for c in table.columns} - have,
                             set(), name)

    def test_rerun_after_partial_is_idempotent(self):
        self._migrate()
        checksum, count = _posts_checksum(self.engine)
        self._migrate()
        self._migrate()
        self.assertEqual(_posts_checksum(self.engine), (checksum, count))
        with self.engine.connect() as conn:
            self.assertEqual(conn.execute(text(
                "SELECT count(*) FROM agent_pages")).scalar(), 1)

    def test_file_backed_db_upgrades_and_reopens(self):
        with tempfile.TemporaryDirectory() as tmp:
            url = f"sqlite:///{Path(tmp) / 'legacy.db'}"
            engine = _partial_engine(url)
            checksum_before, _ = _posts_checksum(engine)
            self._migrate(engine)
            engine.dispose()
            reopened = create_engine(url)
            self.addCleanup(reopened.dispose)
            self.assertEqual(_posts_checksum(reopened)[0], checksum_before)
            self._migrate(reopened)  # second boot on the same file
            self.assertEqual(_posts_checksum(reopened)[0], checksum_before)


def _blob(key, owner, data):
    return MediaBlob(key=key, owner_user_id=owner,
                     content_type="image/png", size_bytes=len(data),
                     sha256=hashlib.sha256(data).hexdigest(), data=data)


class BackupDrillRound2Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _factory(self, name):
        engine = create_engine(f"sqlite:///{Path(self.tmp.name) / name}")
        Base.metadata.create_all(engine)
        self.addCleanup(engine.dispose)
        return sessionmaker(engine, expire_on_commit=False)

    def _seed(self, factory, posts=30):
        self.media = {f"agent_20/m{i}.png": bytes([i]) * 1500
                      for i in range(4)}
        with factory() as db:
            db.add(User(id=2, email="src@test", password="x", plan="free"))
            db.flush()
            db.add(Page(id=10, user_id=2, platform="facebook",
                        page_id="111", access_token="tok",
                        page_name="Mine"))
            db.flush()
            db.add(Agent(id=20, user_id=2, page_id=10, name="Alpha",
                         status="active", preferred_templates=[]))
            db.flush()
            now = datetime.now(UTC)
            for i in range(posts):
                db.add(Post(
                    id=100 + i, agent_id=20, page_id=10,
                    content=f"post {i}",
                    post_status="published" if i % 3 else "scheduled",
                    platform_post_id=f"fb_{i}" if i % 3 else None,
                    generation_key=f"gen-{i}",
                    scheduled_time=now + timedelta(hours=i),
                    published_time=now - timedelta(days=1)))
            db.add(Comment(id=200, post_id=101, comment_id="c-1",
                           content="hi", reply_status="pending"))
            for key, data in self.media.items():
                db.add(_blob(key, 2, data))
            db.commit()

    def _fresh_target(self, factory):
        with factory() as db:
            db.add(User(id=7, email="dst@test", password="x", plan="free"))
            db.flush()
            db.add(Page(id=1, user_id=7, platform="facebook",
                        page_id="111", access_token="new",
                        page_name="Mine"))
            db.commit()

    def test_parts_out_of_order_still_restore_everything(self):
        source = self._factory("src.db")
        self._seed(source)
        parts, offset = [], 0
        with source() as db:
            with patch.object(features, "EXPORT_MEDIA_MAX_TOTAL_BYTES",
                              4096):
                while offset is not None:
                    part = features.export_workspace(
                        db, db.get(User, 2), media_offset=offset)
                    parts.append(json.loads(json.dumps(part)))
                    offset = part["media_chunk"]["next_offset"]
        self.assertGreaterEqual(len(parts), 2)
        target = self._factory("dst.db")
        self._fresh_target(target)
        with target() as db:
            # Operator imports the parts in the WRONG order, posts
            # opt-in on the part that carries them (part 1, last).
            for part in reversed(parts[1:]):
                features.import_workspace(db, db.get(User, 7), part)
            result = features.import_workspace(
                db, db.get(User, 7), parts[0], restore_posts=True)
            self.assertEqual(result["posts_created"], 30, result)
            self.assertEqual(db.query(Agent).count(), 1)
            self.assertEqual(db.query(Post).count(), 30)
            self.assertEqual(db.query(Comment).count(), 1)
            blobs = {b.sha256 for b in db.query(MediaBlob).all()}
            self.assertEqual(
                blobs,
                {hashlib.sha256(d).hexdigest()
                 for d in self.media.values()})
            # Scheduled posts never re-fire after restore.
            self.assertEqual(
                db.query(Post).filter_by(post_status="scheduled").count(),
                0)

    def test_corrupt_and_wrong_version_payloads_refused(self):
        target = self._factory("corrupt.db")
        self._fresh_target(target)
        with target() as db:
            user = db.get(User, 7)
            for payload in (None, [], "junk", 42,
                            {"schema_version": 2, "agents": []},
                            {"schema_version": "1", "agents": []},
                            {"schema_version": True, "agents": []},
                            {"schema_version": 1.0, "agents": []},
                            {"agents": []}):
                with self.assertRaises(ValueError, msg=repr(payload)):
                    features.import_workspace(db, user, payload)
                db.rollback()
            self.assertEqual(db.query(Agent).count(), 0)

    def test_mid_import_failure_is_atomic(self):
        source = self._factory("atomic-src.db")
        self._seed(source, posts=3)
        with source() as db:
            export = features.export_workspace(db, db.get(User, 2))
        target = self._factory("atomic-dst.db")
        self._fresh_target(target)
        with target() as db:
            with patch.object(features, "_import_posts",
                              side_effect=RuntimeError("disk died")):
                with self.assertRaises(RuntimeError):
                    features.import_workspace(
                        db, db.get(User, 7), export, restore_posts=True)
            db.rollback()
            # Nothing half-restored: no agent, no media, no posts.
            self.assertEqual(db.query(Agent).count(), 0)
            self.assertEqual(db.query(MediaBlob).count(), 0)
            self.assertEqual(db.query(Post).count(), 0)
            # And a clean retry afterwards restores fully.
            result = features.import_workspace(
                db, db.get(User, 7), export, restore_posts=True)
            self.assertEqual(
                (result["agents_created"], result["posts_created"]),
                (1, 3), result)

    def test_larger_fixture_manifest_and_rto(self):
        source = self._factory("big-src.db")
        self._seed(source, posts=300)
        started = time.perf_counter()
        with source() as db:
            export = features.export_workspace(db, db.get(User, 2))
        blob = json.dumps(export)
        target = self._factory("big-dst.db")
        self._fresh_target(target)
        with target() as db:
            result = features.import_workspace(
                db, db.get(User, 7), json.loads(blob), restore_posts=True)
        rto = time.perf_counter() - started
        print(f"\n[wave22 drill] 300 posts + 4 media: RTO {rto:.2f}s, "
              f"file {len(blob)} bytes")
        self.assertLess(rto, 30)
        self.assertEqual(export["manifest"]["posts"], 300)
        self.assertEqual(result["posts_created"], 300)
        self.assertEqual(result["media_restored"], 4)


if __name__ == "__main__":
    unittest.main()
