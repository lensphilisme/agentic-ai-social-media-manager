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
                    files={"file": ("cat.png", b"\x89PNG-fake", "image/png")},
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
            self.assertEqual(db.get(GatewayRequest, row.id).status, "expired")
        finally:
            db.close()

        with patch.object(settings, "muse_gateway_max_pending", 1):
            self._enqueue()
            with self.assertRaises(service.GatewayError):
                self._enqueue()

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


if __name__ == "__main__":
    unittest.main()
