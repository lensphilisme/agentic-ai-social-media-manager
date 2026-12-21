"""Wave 101: Muse gateway broker soak with a fake worker.

Claim races, duplicate claim/respond/fail, timeout + fallback,
dedupe, cache hits, quota refund on timeout/fail/expire, malformed
worker answers, stale-claim recovery, priority/fairness across
users, HMAC v1/v2 verify. Invariants: exactly-once answer, no
quota leak, honest errors.

Bugs this wave fixed (probe-first): stale processing claims were
never recovered (and pending_count hid them from the hook);
enqueue cap count-then-insert raced on SQLite (cap 4 -> 6 rows);
media quota was kept when the request later failed/expired;
ai_cache hit_count lost increments under concurrent hits
(16 -> 6) and concurrent puts dropped the loser's value;
non-ASCII HMAC/cron-secret headers raised TypeError (500)
instead of rejecting; cross-kind respond fields were stored;
an empty worker answer was mislabelled "(timeout)"; fairness
base undercounted processing + recently-done (max, not sum)
and counted failed claims against the user.
"""
from __future__ import annotations

import hashlib
import hmac as hmac_mod
import os
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave101_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from sqlalchemy import create_engine, event  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

import backend.models  # noqa: E402,F401
from backend import ai_cache  # noqa: E402
from backend.gateway import service as gw  # noqa: E402
from backend.models.base import Base  # noqa: E402
from backend.models.gateway_request import GatewayRequest  # noqa: E402
from config.settings import settings  # noqa: E402

if not settings.token_encryption_key:
    from cryptography.fernet import Fernet

    settings.token_encryption_key = Fernet.generate_key().decode()


class GatewaySoakTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        path = Path(self.tmp.name) / "gw.db"
        self.engine = create_engine(
            f"sqlite:///{path}", connect_args={"timeout": 30})

        @event.listens_for(self.engine, "connect")
        def _wal(conn, _rec):
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")

        Base.metadata.create_all(self.engine)
        self.addCleanup(self.engine.dispose)
        self.sessions = sessionmaker(
            self.engine, autoflush=False, expire_on_commit=False)
        for target in ("backend.db.session.SessionLocal",
                       "backend.api.routes.gateway.SessionLocal",
                       "backend.content_engine.providers.muse_provider.SessionLocal"):
            patcher = patch(target, self.sessions)
            patcher.start()
            self.addCleanup(patcher.stop)
        from backend.models.user import User

        with self.sessions() as db:
            for uid in (1, 2, 3, 42):
                db.add(User(id=uid, email=f"u{uid}@t.local",
                            password="x" * 8, daily_text_limit=50,
                            daily_image_limit=50))
            db.commit()

    # -- helpers ------------------------------------------------------
    def _enqueue(self, *, kind="text", prompt=None, user_id=1, **kw):
        with self.sessions() as db:
            return gw.enqueue(
                db, kind=kind,
                prompt=prompt or {"system_prompt": "s",
                                  "user_prompt": f"u-{time.time_ns()}"},
                user_id=user_id, **kw)

    def _row(self, rid):
        with self.sessions() as db:
            return db.get(GatewayRequest, rid)

    def _used(self, user_id=1, kind="image"):
        from backend.models.operations import GenerationUsage

        with self.sessions() as db:
            return sum(r.count for r in db.query(GenerationUsage)
                       .filter_by(user_id=user_id, kind=kind))

    def _age_claim(self, rid, *, claimed_s_ago, expires_in_s=None):
        now = datetime.now(timezone.utc)
        with self.sessions() as db:
            row = db.get(GatewayRequest, rid)
            row.claimed_at = now - timedelta(seconds=claimed_s_ago)
            if expires_in_s is not None:
                row.expires_at = now + timedelta(seconds=expires_in_s)
            db.commit()

    # -- claim races / exactly-once -----------------------------------
    def test_concurrent_claims_disjoint_exactly_once(self) -> None:
        rows = [self._enqueue(user_id=1 + (i % 3)) for i in range(10)]
        barrier = threading.Barrier(5)
        claimed: list[str] = []
        lock = threading.Lock()

        def worker():
            barrier.wait()
            with self.sessions() as db:
                got = gw.claim(db, limit=3)
            with lock:
                claimed.extend(r.id for r in got)

        threads = [threading.Thread(target=worker) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(claimed), sorted(r.id for r in rows))
        self.assertEqual(len(claimed), len(set(claimed)))
        with self.sessions() as db:
            self.assertEqual(gw.claim(db, limit=5), [])  # duplicate claim

    def test_respond_race_exactly_one_answer_stands(self) -> None:
        row = self._enqueue()
        with self.sessions() as db:
            gw.claim(db, limit=1)
        barrier = threading.Barrier(8)
        outcomes: list[str] = []
        lock = threading.Lock()

        def worker(i):
            barrier.wait()
            with self.sessions() as db:
                try:
                    gw.respond(db, request_id=row.id,
                               response_text=f'{{"winner": {i}}}')
                    outcome = "ok"
                except gw.GatewayConflict:
                    outcome = "conflict"
            with lock:
                outcomes.append(outcome)

        threads = [threading.Thread(target=worker, args=(i,))
                   for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(outcomes.count("ok"), 1)
        self.assertEqual(outcomes.count("conflict"), 7)
        final = self._row(row.id)
        self.assertEqual(final.status, "done")
        self.assertIn('"winner"', final.response_text)
        with self.sessions() as db:  # late fail cannot overwrite
            with self.assertRaises(gw.GatewayConflict):
                gw.fail(db, request_id=row.id, error="late")
        self.assertEqual(self._row(row.id).status, "done")

    def test_respond_vs_fail_race_one_terminal(self) -> None:
        row = self._enqueue()
        barrier = threading.Barrier(2)
        outcomes = []

        def do(fn, **kw):
            barrier.wait()
            with self.sessions() as db:
                try:
                    fn(db, request_id=row.id, **kw)
                    outcomes.append("ok")
                except gw.GatewayConflict:
                    outcomes.append("conflict")

        ts = [threading.Thread(target=do, args=(gw.respond,),
                               kwargs={"response_text": '{"a": 1}'}),
              threading.Thread(target=do, args=(gw.fail,),
                               kwargs={"error": "boom"})]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(sorted(outcomes), ["conflict", "ok"])
        self.assertIn(self._row(row.id).status, {"done", "failed"})

    # -- stale claim recovery -----------------------------------------
    def test_stale_claim_recovered_and_wakes_hook(self) -> None:
        row = self._enqueue(kind="image", prompt={"prompt": "cat"},
                            ttl_seconds=3600)
        with self.sessions() as db:
            self.assertEqual([r.id for r in gw.claim(db, limit=1)],
                             [row.id])
            self.assertEqual(gw.pending_count(db), 0)
        self._age_claim(row.id, claimed_s_ago=50 * 60)
        with self.sessions() as db:
            # Hook poll must see the recoverable work (read-only).
            self.assertEqual(gw.pending_count(db), 1)
            reclaimed = gw.claim(db, limit=1)
        self.assertEqual([r.id for r in reclaimed], [row.id])
        self.assertEqual(self._row(row.id).status, "processing")

    def test_fresh_claim_and_near_expiry_not_recovered(self) -> None:
        fresh = self._enqueue(kind="image", prompt={"prompt": "a"},
                              ttl_seconds=3600)
        dying = self._enqueue(kind="image", prompt={"prompt": "b"},
                              user_id=2, ttl_seconds=3600)
        with self.sessions() as db:
            gw.claim(db, limit=2)
        self._age_claim(dying.id, claimed_s_ago=50 * 60, expires_in_s=30)
        with self.sessions() as db:
            self.assertEqual(gw.recover_stale_claims(db), 0)
            self.assertEqual(gw.pending_count(db), 0)
        self.assertEqual(self._row(fresh.id).status, "processing")
        self.assertEqual(self._row(dying.id).status, "processing")

    # -- timeout / fallback / quota -----------------------------------
    def test_wait_timeout_expires_pending_and_refunds_once(self) -> None:
        from backend.security.quotas import reserve_generation

        token = reserve_generation(1, "image")
        self.assertEqual(self._used(), 1)
        row = self._enqueue(kind="image", prompt={"prompt": "cat"},
                            quota_token=token, quota_kind="image")
        with self.sessions() as db:
            with self.assertRaises(gw.GatewayError) as ctx:
                gw.wait_for_result(db, request_id=row.id,
                                   timeout_s=0.2, poll_s=0.05)
        self.assertIn("(timeout)", str(ctx.exception))
        self.assertEqual(self._row(row.id).status, "expired")
        self.assertEqual(self._used(), 0)
        # A later sweep must not steal a fresh reservation.
        reserve_generation(1, "image")
        with self.sessions() as db:
            gw.sweep_expired(db)
        self.assertEqual(self._used(), 1)

    def test_fail_and_sweep_expire_refund_done_does_not(self) -> None:
        from backend.security.quotas import reserve_generation

        rows = []
        for prompt in ("fail-me", "expire-me", "done-me"):
            token = reserve_generation(1, "image")
            rows.append(self._enqueue(
                kind="image", prompt={"prompt": prompt},
                quota_token=token, quota_kind="image",
                ttl_seconds=3600))
        self.assertEqual(self._used(), 3)
        with self.sessions() as db:
            gw.fail(db, request_id=rows[0].id, error="cannot")
            gw.respond(db, request_id=rows[2].id,
                       media_url="https://example.com/ok.png")
        self.assertEqual(self._used(), 2)  # fail refunded, done kept
        with self.sessions() as db:
            row = db.get(GatewayRequest, rows[1].id)
            row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            db.commit()
            gw.sweep_expired(db)
            gw.sweep_expired(db)  # exactly-once
        self.assertEqual(self._row(rows[1].id).status, "expired")
        self.assertEqual(self._used(), 1)

    def test_media_route_token_wired_expire_refunds(self) -> None:
        from fastapi.testclient import TestClient

        from backend.api.main import create_app
        from backend.models.auth_session import AuthSession
        from backend.security.auth import token_digest

        with self.sessions() as db:
            db.add(AuthSession(
                user_id=1, token_hash=token_digest("w101-token"),
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
            db.commit()
        client = TestClient(create_app(), raise_server_exceptions=False)
        self.addCleanup(client.close)
        res = client.post("/gateway/media",
                          headers={"Authorization": "Bearer w101-token"},
                          json={"kind": "image", "prompt": "a lighthouse"})
        self.assertEqual(res.status_code, 200, res.text)
        rid = res.json()["request"]["id"]
        self.assertEqual(self._used(), 1)
        # Token is broker-internal: never in the claim payload.
        payload = gw.request_payload(self._row(rid))
        self.assertNotIn("_quota_token", payload["params"])
        with self.sessions() as db:
            row = db.get(GatewayRequest, rid)
            row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            db.commit()
            gw.sweep_expired(db)
        self.assertEqual(self._used(), 0)

    def test_provider_timeout_falls_back(self) -> None:
        from backend.content_engine.providers.base import LLMProvider
        from backend.content_engine.providers.fallback_provider import (
            FallbackProvider)
        from backend.content_engine.providers.muse_provider import (
            MuseGatewayProvider)

        class FakeSecond(LLMProvider):
            name = "fake-second"

            def generate_json(self, **kw):
                return {"from": "fallback"}

        chain = FallbackProvider([MuseGatewayProvider(), FakeSecond()])
        with patch.object(settings, "muse_gateway_timeout_s", 1):
            result = chain.generate_json(system_prompt="s",
                                         user_prompt="never answered",
                                         user_id=1)
        self.assertEqual(result, {"from": "fallback"})
        with self.sessions() as db:
            statuses = [r.status for r in db.query(GatewayRequest).all()]
        self.assertEqual(statuses, ["expired"])

    # -- dedupe / caps / cache ----------------------------------------
    def test_concurrent_identical_enqueue_dedupes(self) -> None:
        barrier = threading.Barrier(8)
        ids: list[str] = []
        lock = threading.Lock()

        def worker():
            barrier.wait()
            row = self._enqueue(prompt={"system_prompt": "s",
                                        "user_prompt": "same"})
            with lock:
                ids.append(row.id)

        ts = [threading.Thread(target=worker) for _ in range(8)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(len(set(ids)), 1)
        with self.sessions() as db:
            self.assertEqual(db.query(GatewayRequest).count(), 1)

    def test_concurrent_enqueue_respects_per_user_cap(self) -> None:
        barrier = threading.Barrier(12)
        outcomes: list[str] = []
        lock = threading.Lock()

        def worker(i):
            barrier.wait()
            try:
                self._enqueue(user_id=42,
                              prompt={"system_prompt": "s",
                                      "user_prompt": f"u{i}"})
                outcome = "ok"
            except gw.GatewayQueueFull:
                outcome = "full"
            with lock:
                outcomes.append(outcome)

        with patch.object(settings, "muse_gateway_max_pending_per_user", 4), \
                patch.object(settings, "muse_gateway_max_pending", 100):
            ts = [threading.Thread(target=worker, args=(i,))
                  for i in range(12)]
            for t in ts:
                t.start()
            for t in ts:
                t.join()
        self.assertEqual(outcomes.count("ok"), 4)
        self.assertEqual(outcomes.count("full"), 8)

    def test_recent_done_dedupe_owner_scoped_creative_not_replayed(self) -> None:
        img = self._enqueue(kind="image", prompt={"prompt": "cat"})
        with self.sessions() as db:
            gw.respond(db, request_id=img.id,
                       media_url="https://example.com/cat.png")
        again = self._enqueue(kind="image", prompt={"prompt": "cat"})
        self.assertEqual(again.id, img.id)
        self.assertTrue(getattr(again, "_ai_cache_deduped", False))
        other = self._enqueue(kind="image", prompt={"prompt": "cat"},
                              user_id=2)
        self.assertNotEqual(other.id, img.id)
        txt = self._enqueue(prompt={"system_prompt": "s",
                                    "user_prompt": "creative"})
        with self.sessions() as db:
            gw.respond(db, request_id=txt.id, response_text='{"a": 1}')
        fresh = self._enqueue(prompt={"system_prompt": "s",
                                      "user_prompt": "creative"})
        self.assertNotEqual(fresh.id, txt.id)

    def test_cache_concurrent_hits_and_puts_exact(self) -> None:
        from backend.models.ai_cache import AiCacheEntry

        with self.sessions() as db:
            self.assertTrue(ai_cache.put_generation(
                db, system_prompt="s", user_prompt="u", purpose="script",
                result={"a": [1]}, user_id=1))
        barrier = threading.Barrier(16)
        hits = []

        def hit():
            barrier.wait()
            with self.sessions() as db:
                hits.append(ai_cache.get_generation(
                    db, system_prompt="s", user_prompt="u",
                    purpose="script", user_id=1))

        ts = [threading.Thread(target=hit) for _ in range(16)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertTrue(all(h == {"a": [1]} for h in hits))
        hits[0]["a"].append(99)  # deepcopy: cache not poisoned
        with self.sessions() as db:
            entry = db.query(AiCacheEntry).one()
            self.assertEqual(entry.hit_count, 16)
            self.assertEqual(entry.value_json, {"a": [1]})
            self.assertIsNone(ai_cache.get_generation(
                db, system_prompt="s", user_prompt="u",
                purpose="script", user_id=2))  # owner scope

        barrier2 = threading.Barrier(2)
        puts = []

        def put(value):
            barrier2.wait()
            with self.sessions() as db:
                puts.append(ai_cache.put_generation(
                    db, system_prompt="s2", user_prompt="u2",
                    purpose="script", result={"v": value}, user_id=1))

        ts = [threading.Thread(target=put, args=(i,)) for i in range(2)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(puts, [True, True])
        with self.sessions() as db:
            self.assertIn(ai_cache.get_generation(
                db, system_prompt="s2", user_prompt="u2",
                purpose="script", user_id=1), ({"v": 0}, {"v": 1}))

    # -- malformed worker answers -------------------------------------
    def test_malformed_respond_rejected_row_stays_active(self) -> None:
        row = self._enqueue()
        img = self._enqueue(kind="image", prompt={"prompt": "cat"},
                            user_id=2)
        with self.sessions() as db:
            for kwargs in ({"response_text": "   "},
                           {"response_text": None, "media_url": None},
                           {"media_url": "javascript:alert(1)"}):
                with self.assertRaises(gw.GatewayValidationError):
                    gw.respond(db, request_id=row.id, **kwargs)
            with self.assertRaises(gw.GatewayValidationError):
                gw.respond(db, request_id=img.id,
                           media_url="https://example.com/x.png ",
                           response_text="x")
            self.assertIsNone(gw.respond(db, request_id="nope",
                                         response_text="x"))
        self.assertEqual(self._row(row.id).status, "pending")
        self.assertEqual(self._row(img.id).status, "pending")

    def test_cross_kind_fields_not_stored(self) -> None:
        txt = self._enqueue()
        img = self._enqueue(kind="image", prompt={"prompt": "cat"},
                            user_id=2)
        with self.sessions() as db:
            done = gw.respond(db, request_id=txt.id,
                              response_text='{"a": 1}',
                              media_url="https://example.com/x.png")
            self.assertIsNone(done.media_url)
            done = gw.respond(db, request_id=img.id,
                              response_text="stray worker text",
                              media_url="https://example.com/y.png")
            self.assertIsNone(done.response_text)

    def test_provider_malformed_answers_honest_errors(self) -> None:
        from backend import provider_resilience
        from backend.content_engine.providers.muse_provider import (
            MuseGatewayProvider)

        provider = MuseGatewayProvider()
        for answer, expect_ok in (("not json", False), ("[1, 2]", False),
                                  ("", False),
                                  ('```json\n{"ok": true}\n```', True)):
            def fake_worker(ans=answer):
                for _ in range(100):
                    with self.sessions() as db:
                        claimed = gw.claim(db, limit=1)
                        if claimed:
                            if ans:
                                gw.respond(db, request_id=claimed[0].id,
                                           response_text=ans)
                            else:
                                # Legacy/corrupt done row, empty answer.
                                row = db.get(GatewayRequest, claimed[0].id)
                                row.status = "done"
                                row.response_text = "  "
                                db.commit()
                            return
                    time.sleep(0.05)

            t = threading.Thread(target=fake_worker)
            t.start()
            try:
                if expect_ok:
                    self.assertEqual(
                        provider.generate_json(
                            system_prompt="s",
                            user_prompt=f"case-{answer[:4]}", user_id=1),
                        {"ok": True})
                else:
                    with self.assertRaises(
                            provider_resilience.ProviderError) as ctx:
                        provider.generate_json(
                            system_prompt="s",
                            user_prompt=f"case-{answer[:4]}-{time.time_ns()}",
                            user_id=1)
                    self.assertEqual(ctx.exception.kind, "invalid_response")
                    self.assertNotIn("(timeout)", str(ctx.exception))
            finally:
                t.join()

    # -- fairness -------------------------------------------------------
    def test_fairness_flood_does_not_starve(self) -> None:
        flood = [self._enqueue(user_id=1) for _ in range(5)]
        other = self._enqueue(user_id=2)
        with self.sessions() as db:
            claimed = gw.claim(db, limit=3)
        self.assertIn(other.id, [r.id for r in claimed])
        self.assertEqual(claimed[0].id, flood[0].id)

    def test_fairness_processing_plus_recent_done_adds(self) -> None:
        # User 1: 2 processing + 2 recently done -> base 4, so a
        # fresh user's first request outranks user 1's next one
        # even though user 1's pending row is older.
        busy = [self._enqueue(user_id=1) for _ in range(4)]
        with self.sessions() as db:
            gw.claim(db, limit=4)
            gw.respond(db, request_id=busy[0].id, response_text='{"a":1}')
            gw.respond(db, request_id=busy[1].id, response_text='{"a":1}')
        queued = self._enqueue(user_id=1)
        fresh = self._enqueue(user_id=2)
        with self.sessions() as db:
            claimed = gw.claim(db, limit=1)
        self.assertEqual([r.id for r in claimed], [fresh.id])
        self.assertNotEqual(claimed[0].id, queued.id)

    def test_fairness_failed_claims_do_not_penalize(self) -> None:
        failed = self._enqueue(user_id=1)
        with self.sessions() as db:
            gw.claim(db, limit=1)
            gw.fail(db, request_id=failed.id, error="worker died")
        mine = self._enqueue(user_id=1)
        self._enqueue(user_id=2)
        with self.sessions() as db:
            claimed = gw.claim(db, limit=1)
        self.assertEqual([r.id for r in claimed], [mine.id])


class HmacVerifyTests(unittest.TestCase):
    SECRET = "w101-proxy-secret"

    def _req(self, headers, method="POST", path="/gateway/media",
             query=""):
        class Req:
            pass

        req = Req()
        req.method = method
        req.headers = headers

        class Url:
            pass

        req.url = Url()
        req.url.path = path
        req.url.query = query
        return req

    def _v1(self, stamp=None, identity="client-a", method="POST",
            path="/gateway/media"):
        stamp = stamp or str(int(time.time()))
        payload = "\n".join((stamp, method, path, identity))
        sig = hmac_mod.new(self.SECRET.encode(), payload.encode(),
                           hashlib.sha256).hexdigest()
        return {"x-agentic-timestamp": stamp,
                "x-agentic-client": identity,
                "x-agentic-signature": sig}

    def _v2(self, body=b"{}", nonce="nonce-0123456789abcd",
            identity="client-a"):
        stamp = str(int(time.time()))
        digest = hashlib.sha256(body).hexdigest()
        payload = "\n".join(("v2", stamp, "POST", "/gateway/media",
                             identity, nonce, digest))
        sig = hmac_mod.new(self.SECRET.encode(), payload.encode(),
                           hashlib.sha256).hexdigest()
        return {"x-agentic-timestamp": stamp,
                "x-agentic-client": identity,
                "x-agentic-signature": sig,
                "x-agentic-signature-version": "2",
                "x-agentic-nonce": nonce,
                "x-agentic-body-sha256": digest}

    def test_v1_valid_stale_tampered_and_require_v2(self) -> None:
        from backend.security.gateway import verified_client

        with patch.object(settings, "proxy_shared_secret", self.SECRET), \
                patch.object(settings, "gateway_hmac_require_v2", False):
            self.assertEqual(verified_client(self._req(self._v1()), b"{}"),
                             "client-a")
            stale = self._v1(stamp=str(int(time.time()) - 3600))
            self.assertIsNone(verified_client(self._req(stale), b"{}"))
            self.assertIsNone(verified_client(
                self._req(self._v1(), path="/other"), b"{}"))
            bad = self._v1()
            bad["x-agentic-signature"] = "é" * 64  # non-ASCII: no raise
            self.assertIsNone(verified_client(self._req(bad), b"{}"))
        with patch.object(settings, "proxy_shared_secret", self.SECRET), \
                patch.object(settings, "gateway_hmac_require_v2", True):
            self.assertIsNone(verified_client(self._req(self._v1()), b"{}"))

    def test_v2_body_binding_replay_downgrade_unknown(self) -> None:
        from backend.security.gateway import verified_client

        with patch.object(settings, "proxy_shared_secret", self.SECRET), \
                patch.object(settings, "gateway_hmac_require_v2", False):
            headers = self._v2()
            self.assertEqual(
                verified_client(self._req(headers), b"{}"), "client-a")
            # Exact replay: nonce already claimed.
            self.assertIsNone(verified_client(self._req(headers), b"{}"))
            # Tampered body under a fresh nonce.
            tampered = self._v2(nonce="nonce-0123456789abce")
            self.assertIsNone(
                verified_client(self._req(tampered), b'{"amount": 999}'))
            # v2 declared but v1 signature: no downgrade fallback.
            downgrade = self._v1()
            downgrade["x-agentic-signature-version"] = "2"
            downgrade["x-agentic-nonce"] = "nonce-0123456789abcf"
            downgrade["x-agentic-body-sha256"] = hashlib.sha256(
                b"{}").hexdigest()
            self.assertIsNone(verified_client(self._req(downgrade), b"{}"))
            unknown = self._v1()
            unknown["x-agentic-signature-version"] = "3"
            self.assertIsNone(verified_client(self._req(unknown), b"{}"))
            # v2 without body fails closed; non-ASCII sig no raise.
            self.assertIsNone(verified_client(
                self._req(self._v2(nonce="nonce-0123456789abc0")), None))
            bad = self._v2(nonce="nonce-0123456789abc1")
            bad["x-agentic-signature"] = "é" * 64
            self.assertIsNone(verified_client(self._req(bad), b"{}"))

    def test_cron_secret_non_ascii_is_401_not_500(self) -> None:
        from fastapi import HTTPException

        from backend.api.routes.gateway import _require_secret

        req = self._req({"x-cron-secret": "é" * 20})
        with patch.object(settings, "cron_secret", "real-secret"):
            with self.assertRaises(HTTPException) as ctx:
                _require_secret(req)
        self.assertEqual(ctx.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()
