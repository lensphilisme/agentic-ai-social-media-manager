"""Live Muse gateway: queue flow, secret auth, provider wait/timeout.

The app queues text/image/video model calls; Muse claims and answers
them over secret-authenticated internal endpoints. Pending-count is
public (count only, for the hook detector). Unset secret -> 503,
wrong secret -> 401, and the internal routes bypass the gateway HMAC
on their own secret alone.
"""
from __future__ import annotations

import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

SECRET = "test-gateway-secret-0123456789abcdef"


class GatewayTests(unittest.TestCase):
    def setUp(self) -> None:
        from backend.models.base import Base
        from backend.models.gateway_request import GatewayRequest  # noqa: F401

        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        for target in (
            "backend.api.routes.gateway.SessionLocal",
            "backend.content_engine.providers.muse_provider.SessionLocal",
        ):
            patcher = patch(target, self.Session)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _client(self, *, cron_secret=SECRET, proxy_secret="proxy-secret-for-tests-0123456789"):
        from fastapi.testclient import TestClient

        from backend.api.main import app
        from config.settings import settings

        for attr, value in (
            ("cron_secret", cron_secret),
            ("proxy_shared_secret", proxy_secret),
        ):
            patcher = patch.object(settings, attr, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        return TestClient(app, raise_server_exceptions=False)

    def _enqueue(self, kind="text", prompt=None):
        from backend.gateway import service

        db = self.Session()
        try:
            return service.enqueue(
                db, kind=kind, prompt=prompt or {"system_prompt": "s", "user_prompt": "u"}
            )
        finally:
            db.close()

    # -- auth / public count -------------------------------------------

    def test_pending_count_public_count_only(self) -> None:
        self._enqueue()
        client = self._client()
        res = client.get("/internal/gateway/pending-count")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {"pending": 1})

    def test_unset_secret_is_503_never_open(self) -> None:
        client = self._client(cron_secret=None)
        res = client.post(
            "/internal/gateway/claim", json={}, headers={"x-cron-secret": "anything"}
        )
        self.assertEqual(res.status_code, 503)

    def test_wrong_or_missing_secret_is_401(self) -> None:
        client = self._client()
        self.assertEqual(client.post("/internal/gateway/claim", json={}).status_code, 401)
        res = client.post(
            "/internal/gateway/claim", json={}, headers={"x-cron-secret": "wrong"}
        )
        self.assertEqual(res.status_code, 401)

    # -- claim / respond / fail flow ------------------------------------

    def test_claim_respond_flow_without_gateway_signature(self) -> None:
        row = self._enqueue()
        client = self._client()
        # Unsigned non-gateway route still 403s (production-like).
        self.assertEqual(client.get("/niches").status_code, 403)
        res = client.post(
            "/internal/gateway/claim",
            json={"limit": 5},
            headers={"x-cron-secret": SECRET},
        )
        self.assertEqual(res.status_code, 200)
        requests = res.json()["requests"]
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0]["id"], row.id)
        self.assertEqual(requests[0]["prompt"]["user_prompt"], "u")
        # Claimed -> no longer pending.
        self.assertEqual(client.get("/internal/gateway/pending-count").json(), {"pending": 0})

        res = client.post(
            "/internal/gateway/respond",
            json={"id": row.id, "response_text": '{"caption": "hi"}'},
            headers={"x-cron-secret": SECRET},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["request"]["status"], "done")
        self.assertEqual(res.json()["request"]["response_text"], '{"caption": "hi"}')

    def test_fail_and_unknown_id(self) -> None:
        row = self._enqueue(kind="image", prompt={"prompt": "a cat"})
        client = self._client()
        res = client.post(
            "/internal/gateway/fail",
            json={"id": row.id, "error": "cannot generate"},
            headers={"x-cron-secret": SECRET},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["request"]["status"], "failed")
        res = client.post(
            "/internal/gateway/respond",
            json={"id": "nope", "response_text": "x"},
            headers={"x-cron-secret": SECRET},
        )
        self.assertEqual(res.status_code, 404)

    def test_media_respond_multipart_stores_file(self) -> None:
        import tempfile

        from config.settings import settings

        row = self._enqueue(kind="image", prompt={"prompt": "a cat"})
        client = self._client()
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(settings, "media_local_dir", tmp), patch.object(
                settings, "media_storage", "local"
            ):
                res = client.post(
                    "/internal/gateway/respond",
                    data={"id": row.id},
                    files={"file": ("cat.png", b"\x89PNG\r\n\x1a\nfake", "image/png")},
                    headers={"x-cron-secret": SECRET},
                )
        self.assertEqual(res.status_code, 200)
        media_url = res.json()["request"]["media_url"]
        self.assertTrue(media_url.startswith(f"/media-files/gateway/image/{row.id}"))
        self.assertTrue(media_url.endswith(".png"))

    # -- service behavior ------------------------------------------------

    def test_expiry_sweep_and_queue_full(self) -> None:
        from backend.gateway import service
        from backend.models.gateway_request import GatewayRequest
        from config.settings import settings

        row = self._enqueue()
        db = self.Session()
        try:
            stored = db.get(GatewayRequest, row.id)
            stored.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            db.commit()
            self.assertEqual(service.pending_count(db), 0)
            # Wave 14: pending_count is read-only (public hook poll);
            # the expiry transition happens on write paths.
            self.assertEqual(db.get(GatewayRequest, row.id).status, "pending")
            service.sweep_expired(db)
            db.expire_all()
            self.assertEqual(db.get(GatewayRequest, row.id).status, "expired")
        finally:
            db.close()

        with patch.object(settings, "muse_gateway_max_pending", 1):
            self._enqueue()
            # Distinct prompt: an identical one now dedupes onto the
            # pending row instead of consuming a second queue slot.
            with self.assertRaises(service.GatewayError):
                self._enqueue(prompt={"system_prompt": "s2",
                                      "user_prompt": "u2"})

    def test_provider_waits_and_returns_json(self) -> None:
        from backend.content_engine.providers.muse_provider import MuseGatewayProvider
        from backend.gateway import service

        def answer_soon() -> None:
            time.sleep(0.3)
            db = self.Session()
            try:
                rows = service.claim(db, limit=1)
                service.respond(
                    db, request_id=rows[0].id, response_text='{"caption": "hello"}'
                )
            finally:
                db.close()

        threading.Thread(target=answer_soon, daemon=True).start()
        out = MuseGatewayProvider().generate_json(system_prompt="s", user_prompt="u")
        self.assertEqual(out, {"caption": "hello"})

    def test_provider_timeout_raises_for_fallback(self) -> None:
        from backend.content_engine.providers.fallback_provider import _should_fallback
        from backend.content_engine.providers.muse_provider import MuseGatewayProvider
        from config.settings import settings

        with patch.object(settings, "muse_gateway_timeout_s", 1):
            with self.assertRaises(RuntimeError) as ctx:
                MuseGatewayProvider().generate_json(system_prompt="s", user_prompt="u")
        self.assertIn("timeout", str(ctx.exception).lower())
        self.assertTrue(_should_fallback(ctx.exception))

    def test_ai_provider_muse_builds_gateway_first(self) -> None:
        from backend.content_engine.engine import _build_provider
        from backend.content_engine.providers.fallback_provider import FallbackProvider
        from backend.content_engine.providers.muse_provider import MuseGatewayProvider
        from config.settings import settings

        with patch.object(settings, "ai_provider", "muse"), patch.object(
            settings, "gemini_api_key", None
        ), patch.object(settings, "openai_api_key", None), patch.object(
            settings, "anthropic_api_key", None
        ):
            provider = _build_provider()
        self.assertIsInstance(provider, MuseGatewayProvider)

        with patch.object(settings, "ai_provider", "muse"), patch.object(
            settings, "gemini_api_key", "test-key"
        ):
            provider = _build_provider()
        self.assertIsInstance(provider, FallbackProvider)

    # -- Wave 2B: CAS transitions, validation, caps, ownership --------

    def _expire(self, row_id):
        from backend.models.gateway_request import GatewayRequest

        db = self.Session()
        try:
            row = db.get(GatewayRequest, row_id)
            row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            db.commit()
        finally:
            db.close()

    def test_respond_after_expiry_409_and_no_orphan_file(self) -> None:
        import os
        import tempfile

        from config.settings import settings

        row = self._enqueue(kind="image", prompt={"prompt": "a cat"})
        self._expire(row.id)
        client = self._client()
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(settings, "media_local_dir", tmp), patch.object(
                settings, "media_storage", "local"
            ):
                res = client.post(
                    "/internal/gateway/respond",
                    data={"id": row.id},
                    files={"file": ("cat.png", b"\x89PNG\r\n\x1a\nfake", "image/png")},
                    headers={"x-cron-secret": SECRET},
                )
                self.assertEqual(res.status_code, 409, res.text)
                written = [f for _, _, files in os.walk(tmp) for f in files]
                self.assertEqual(written, [], "rejected respond left an orphan file")
        # JSON respond / fail after expiry are 409 too, not silent 200s.
        res = client.post(
            "/internal/gateway/respond",
            json={"id": row.id, "media_url": "https://cdn.example/x.png"},
            headers={"x-cron-secret": SECRET},
        )
        self.assertEqual(res.status_code, 409)
        res = client.post(
            "/internal/gateway/fail",
            json={"id": row.id, "error": "late"},
            headers={"x-cron-secret": SECRET},
        )
        self.assertEqual(res.status_code, 409)

    def test_terminal_transitions_are_409(self) -> None:
        row = self._enqueue()
        client = self._client()
        ok = client.post(
            "/internal/gateway/respond",
            json={"id": row.id, "response_text": "done"},
            headers={"x-cron-secret": SECRET},
        )
        self.assertEqual(ok.status_code, 200)
        again = client.post(
            "/internal/gateway/respond",
            json={"id": row.id, "response_text": "overwrite"},
            headers={"x-cron-secret": SECRET},
        )
        self.assertEqual(again.status_code, 409)
        fail = client.post(
            "/internal/gateway/fail",
            json={"id": row.id, "error": "late fail"},
            headers={"x-cron-secret": SECRET},
        )
        self.assertEqual(fail.status_code, 409)

    def test_empty_and_bad_media_url_respond_rejected(self) -> None:
        text_row = self._enqueue()
        image_row = self._enqueue(kind="image", prompt={"prompt": "x"})
        client = self._client()
        for payload in (
            {"id": text_row.id},
            {"id": text_row.id, "response_text": "   "},
            {"id": text_row.id, "media_url": "https://cdn.example/x.png"},
            {"id": image_row.id, "response_text": "no media"},
            {"id": image_row.id, "media_url": "javascript:alert(1)"},
            {"id": image_row.id, "media_url": "data:image/png;base64,AAAA"},
            {"id": image_row.id, "media_url": "file:///etc/passwd"},
            {"id": image_row.id, "media_url": "//evil.example/x.png"},
            {"id": image_row.id, "media_url": "/etc/passwd"},
        ):
            res = client.post(
                "/internal/gateway/respond", json=payload,
                headers={"x-cron-secret": SECRET},
            )
            self.assertEqual(res.status_code, 422, (payload, res.text))
        # Rows are untouched and a valid https media_url still works.
        res = client.post(
            "/internal/gateway/respond",
            json={"id": image_row.id, "media_url": "https://cdn.example/x.png"},
            headers={"x-cron-secret": SECRET},
        )
        self.assertEqual(res.status_code, 200, res.text)

    def test_per_user_queue_cap_and_params_size_cap(self) -> None:
        from backend.gateway import service
        from config.settings import settings

        with patch.object(settings, "muse_gateway_max_pending_per_user", 2):
            db = self.Session()
            try:
                service.enqueue(db, kind="text", prompt={"p": "1"}, user_id=41)
                service.enqueue(db, kind="text", prompt={"p": "2"}, user_id=41)
                with self.assertRaises(service.GatewayQueueFull):
                    service.enqueue(db, kind="text", prompt={"p": "3"}, user_id=41)
                # Another user is not blocked by user 41's cap.
                service.enqueue(db, kind="text", prompt={"p": "x"}, user_id=42)
            finally:
                db.close()
        with patch.object(settings, "muse_gateway_max_params_bytes", 32):
            db = self.Session()
            try:
                with self.assertRaises(service.GatewayValidationError):
                    service.enqueue(
                        db, kind="image", prompt={"prompt": "x"},
                        params={"blob": "y" * 200}, user_id=41,
                    )
            finally:
                db.close()

    def test_concurrent_claims_are_disjoint(self) -> None:
        import tempfile

        from sqlalchemy import create_engine as _create
        from sqlalchemy.orm import sessionmaker as _sm

        from backend.gateway import service
        from backend.models.base import Base

        with tempfile.TemporaryDirectory() as tmp:
            engine = _create(
                f"sqlite:///{tmp}/gw.db",
                connect_args={"check_same_thread": False, "timeout": 30},
            )
            Base.metadata.create_all(engine)
            factory = _sm(bind=engine, autoflush=False, autocommit=False)
            db = factory()
            try:
                ids = {
                    service.enqueue(db, kind="text", prompt={"p": str(i)}).id
                    for i in range(6)
                }
            finally:
                db.close()
            barrier = threading.Barrier(3)
            claimed: list[list[str]] = [[], [], []]
            errors: list[Exception] = []

            def claimer(index: int) -> None:
                session = factory()
                try:
                    barrier.wait(timeout=10)
                    rows = service.claim(session, limit=3)
                    claimed[index] = [r.id for r in rows]
                except Exception as exc:  # noqa: BLE001 - asserted below
                    errors.append(exc)
                finally:
                    session.close()

            threads = [threading.Thread(target=claimer, args=(i,)) for i in range(3)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=30)
            self.assertEqual(errors, [])
            flat = [i for part in claimed for i in part]
            self.assertEqual(len(flat), len(set(flat)), f"double claim: {claimed}")
            self.assertEqual(set(flat), ids)
            engine.dispose()

    def test_text_provider_row_carries_user_id(self) -> None:
        from backend.content_engine.providers.muse_provider import MuseGatewayProvider
        from backend.gateway import service

        seen = {}

        def answer_soon() -> None:
            time.sleep(0.3)
            db = self.Session()
            try:
                rows = service.claim(db, limit=1)
                seen["user_id"] = rows[0].user_id
                seen["kind"] = rows[0].kind
                service.respond(
                    db, request_id=rows[0].id, response_text='{"caption": "hi"}'
                )
            finally:
                db.close()

        threading.Thread(target=answer_soon, daemon=True).start()
        out = MuseGatewayProvider().generate_json(
            system_prompt="s", user_prompt="u", user_id=77
        )
        self.assertEqual(out, {"caption": "hi"})
        self.assertEqual(seen, {"user_id": 77, "kind": "text"})

    def test_status_ownership_strict_including_system_rows(self) -> None:
        from backend.gateway import service
        from backend.models.auth_session import AuthSession
        from backend.models.user import User
        from backend.security.auth import token_digest

        db = self.Session()
        try:
            owner = User(email="owner@local", password="x" * 12)
            other = User(email="other@local", password="x" * 12)
            db.add_all([owner, other])
            db.flush()
            db.add(AuthSession(
                token_hash=token_digest("owner-token"), user_id=owner.id,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ))
            db.commit()
            owner_id, other_id = owner.id, other.id
            mine = service.enqueue(db, kind="image", prompt={"prompt": "a"},
                                   user_id=owner_id)
            theirs = service.enqueue(db, kind="image", prompt={"prompt": "b"},
                                     user_id=other_id)
            system = service.enqueue(db, kind="text", prompt={"p": "sys"})
            mine_id, theirs_id, system_id = mine.id, theirs.id, system.id
        finally:
            db.close()
        client = self._client(proxy_secret="")
        headers = {"Authorization": "Bearer owner-token"}
        with patch("backend.db.session.SessionLocal", self.Session):
            self.assertEqual(
                client.get(f"/gateway/requests/{mine_id}", headers=headers).status_code,
                200,
            )
            self.assertEqual(
                client.get(f"/gateway/requests/{theirs_id}", headers=headers).status_code,
                404,
            )
            self.assertEqual(
                client.get(f"/gateway/requests/{system_id}", headers=headers).status_code,
                404,
            )


if __name__ == "__main__":
    unittest.main()
