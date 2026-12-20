"""Wave 10-C gateway resilience: fair claim order, batch limits,
plain-language timeout copy, and hook-health visibility.

Local only. The broker must not let one user starve others, must reject
over-size image/video batches before they queue, must never surface
developer wording for a timeout, and must report hook health honestly
(unknown/stale) without leaking prompts, ids, or secrets.
"""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


class GatewayResilienceTests(unittest.TestCase):
    def setUp(self) -> None:
        from backend.models.base import Base
        from backend.models.gateway_request import GatewayRequest  # noqa: F401

        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        patcher = patch("backend.api.routes.gateway.SessionLocal", self.Session)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.db = self.Session()
        self.addCleanup(self.db.close)

    def _enqueue(self, user_id=None, kind="text", params=None, age_s=0,
                 prompt=None):
        from backend.gateway import service
        from backend.models.gateway_request import GatewayRequest

        row = service.enqueue(
            self.db, kind=kind,
            prompt=prompt or {"p": "secret-prompt-text"},
            params=params or {}, user_id=user_id,
        )
        if age_s:
            when = datetime.now(timezone.utc) - timedelta(seconds=age_s)
            self.db.query(GatewayRequest).filter(GatewayRequest.id == row.id).update(
                {GatewayRequest.created_at: when}, synchronize_session=False
            )
            self.db.commit()
            self.db.expire_all()
            row = self.db.get(GatewayRequest, row.id)
        return row

    # -- 1. queue fairness ---------------------------------------------

    def test_fair_order_round_robin_unit(self) -> None:
        from backend.gateway.service import fair_order

        t0 = datetime.now(timezone.utc)
        pending = [
            ("a1", 1, t0), ("a2", 1, t0 + timedelta(seconds=1)),
            ("a3", 1, t0 + timedelta(seconds=2)),
            ("b1", 2, t0 + timedelta(seconds=3)),
            ("c1", None, t0 + timedelta(seconds=4)),
        ]
        self.assertEqual(fair_order(pending), ["a1", "b1", "c1", "a2", "a3"])
        # A user already being served yields to a fresh user.
        self.assertEqual(
            fair_order(pending, {1: 2}), ["b1", "c1", "a1", "a2", "a3"]
        )

    def test_claim_does_not_starve_other_users(self) -> None:
        from backend.gateway import service

        # Distinct prompts: identical work now dedupes at enqueue
        # (ai_cache), so a fairness flood must be distinct requests.
        flood = [self._enqueue(user_id=1, age_s=100 - i,
                               prompt={"p": f"flood-{i}"}) for i in range(5)]
        other = self._enqueue(user_id=2, age_s=10, prompt={"p": "other"})
        system = self._enqueue(user_id=None, age_s=5, prompt={"p": "sys"})
        claimed = service.claim(self.db, limit=3)
        self.assertEqual(
            [r.id for r in claimed], [flood[0].id, other.id, system.id]
        )
        # Next claim continues round-robin with the flooder's next row.
        claimed = service.claim(self.db, limit=3)
        self.assertEqual([r.id for r in claimed], [r.id for r in flood[1:4]])

    def test_claim_accounts_for_in_flight_work(self) -> None:
        from backend.gateway import service

        busy = [self._enqueue(user_id=1, age_s=100 - i,
                              prompt={"p": f"busy-{i}"}) for i in range(3)]
        service.claim(self.db, limit=2)  # user 1 now has 2 processing
        fresh = self._enqueue(user_id=2, age_s=1, prompt={"p": "fresh"})
        claimed = service.claim(self.db, limit=1)
        self.assertEqual([r.id for r in claimed], [fresh.id])
        self.assertNotEqual(claimed[0].id, busy[2].id)

    # -- 2. batch limits ------------------------------------------------

    def test_batch_limits_match_enforcing_code(self) -> None:
        from backend.gateway import service
        from config.settings import settings

        limits = service.batch_limits()
        self.assertEqual(limits["images_per_batch"], 4)
        self.assertEqual(limits["art_images_per_video"], 6)
        self.assertEqual(limits["clips_per_video"], settings.fal_max_clips)
        self.assertEqual(
            limits["active_per_user"], settings.muse_gateway_max_pending_per_user
        )

    def test_over_size_batches_rejected_before_queueing(self) -> None:
        from backend.gateway import service
        from backend.models.gateway_request import GatewayRequest

        for kind, params in (
            ("image", {"number_of_images": 5}),
            ("image", {"count": 0}),
            ("video", {"art_images": 7}),
            ("video", {"clip_count": 10_000}),
            ("video", {"clips": ["x"] * 25}),
        ):
            with self.assertRaises(service.GatewayValidationError) as ctx:
                self._enqueue(user_id=1, kind=kind, params=params)
            self.assertIn("at a time", str(ctx.exception))
        self.assertEqual(self.db.query(GatewayRequest).count(), 0)
        # At-limit batches still queue.
        self._enqueue(user_id=1, kind="image", params={"number_of_images": 4})
        self._enqueue(user_id=1, kind="video", params={"art_images": 6, "clip_count": 24})

    # -- 3. timeout / plain copy ----------------------------------------

    def test_status_payload_plain_timeout_copy(self) -> None:
        from backend.gateway import service

        row = self._enqueue(user_id=1, kind="image")
        row.status = "expired"
        row.error = "gateway wait timed out before claim (timeout)"
        payload = service.status_payload(row)
        self.assertIn("took too long", payload["message"])
        self.assertIn("try again", payload["message"].lower())
        self.assertTrue(payload["retry_guidance"])
        for dev_word in ("gateway", "queue", row.id):
            self.assertNotIn(dev_word, payload["message"])

    def test_wait_timeout_plain_but_fallback_marker_kept(self) -> None:
        from backend.gateway import service
        from backend.models.gateway_request import GatewayRequest

        row = self._enqueue(user_id=1)
        self.db.query(GatewayRequest).filter(GatewayRequest.id == row.id).update(
            {GatewayRequest.status: "expired",
             GatewayRequest.error: "internal detail with prompt"},
            synchronize_session=False,
        )
        self.db.commit()
        with self.assertRaises(service.GatewayError) as ctx:
            service.wait_for_result(self.db, request_id=row.id, timeout_s=5, poll_s=0.01)
        message = str(ctx.exception)
        self.assertIn("took too long", message)
        self.assertIn("timeout", message)  # FallbackProvider marker
        self.assertNotIn("internal detail", message)
        self.assertNotIn(row.id, message)

    def test_queue_full_copy_is_plain(self) -> None:
        from backend.gateway import service
        from config.settings import settings

        with patch.object(settings, "muse_gateway_max_pending_per_user", 1):
            self._enqueue(user_id=9)
            # Distinct prompt: identical work dedupes, it does not queue.
            with self.assertRaises(service.GatewayQueueFull) as ctx:
                self._enqueue(user_id=9, prompt={"p": "different-work"})
        message = str(ctx.exception)
        self.assertIn("try again", message.lower())
        self.assertNotIn("gateway", message.lower())
        self.assertNotIn("cap", message.lower())

    # -- 4. hook health ---------------------------------------------------

    def test_hook_health_unknown_then_waiting_then_idle(self) -> None:
        from backend.gateway import service

        health = service.hook_health(self.db)
        self.assertEqual(health["status"], "unknown")
        self.assertEqual((health["pending"], health["processing"]), (0, 0))
        self.assertIsNone(health["last_activity_at"])

        row = self._enqueue(user_id=3)
        health = service.hook_health(self.db)
        self.assertEqual(health["status"], "waiting")
        self.assertEqual(health["pending"], 1)
        self.assertIsNotNone(health["oldest_pending_age_s"])

        claimed = service.claim(self.db, limit=1)
        service.respond(self.db, request_id=claimed[0].id, response_text="ok")
        health = service.hook_health(self.db)
        self.assertEqual(health["status"], "idle")
        self.assertIsNotNone(health["last_claimed_at"])
        self.assertIsNotNone(health["last_answered_at"])
        self.assertEqual(row.id, claimed[0].id)

    def test_hook_health_stale_and_no_leaks(self) -> None:
        from backend.gateway import service
        from config.settings import settings

        self._enqueue(user_id=4, age_s=settings.muse_gateway_timeout_s + 600)
        health = service.hook_health(self.db)
        self.assertEqual(health["status"], "stale")
        self.assertGreater(
            health["oldest_pending_age_s"], settings.muse_gateway_timeout_s
        )
        blob = repr(health)
        self.assertNotIn("secret-prompt-text", blob)
        for forbidden in ("prompt", "user_id", "response_text", "secret"):
            self.assertNotIn(forbidden, health)

    def test_health_and_limits_endpoints_require_sign_in(self) -> None:
        from fastapi.testclient import TestClient

        from backend.api.main import app
        from backend.models.auth_session import AuthSession
        from backend.models.user import User
        from backend.security.auth import token_digest
        from config.settings import settings

        user = User(email="health@local", password="x" * 12)
        self.db.add(user)
        self.db.flush()
        self.db.add(AuthSession(
            token_hash=token_digest("health-token"), user_id=user.id,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ))
        self.db.commit()
        self._enqueue(user_id=user.id)
        with patch.object(settings, "proxy_shared_secret", ""):
            client = TestClient(app, raise_server_exceptions=False)
            self.assertIn(client.get("/gateway/health").status_code, (401, 403))
            headers = {"Authorization": "Bearer health-token"}
            with patch("backend.db.session.SessionLocal", self.Session):
                health = client.get("/gateway/health", headers=headers)
                limits = client.get("/gateway/limits", headers=headers)
        self.assertEqual(health.status_code, 200, health.text)
        self.assertEqual(health.json()["health"]["pending"], 1)
        self.assertNotIn("secret-prompt-text", health.text)
        self.assertEqual(limits.status_code, 200, limits.text)
        self.assertEqual(limits.json()["limits"]["images_per_batch"], 4)
        self.assertEqual(limits.json()["limits"]["art_images_per_video"], 6)


if __name__ == "__main__":
    unittest.main()
