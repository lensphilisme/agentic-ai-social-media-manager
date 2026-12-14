"""Free-cron tick endpoint: secret auth, gateway exemption, overlap guard.

Production has no Celery worker/beat, so an external free cron POSTs
/internal/cron/tick with X-Cron-Secret. The endpoint must never be open
(unset secret -> 503), must reject wrong secrets (401), must bypass the
gateway HMAC (external cron cannot sign), and must skip overlapping
ticks instead of stacking them.
"""
from __future__ import annotations

import threading
import unittest
from unittest.mock import patch

SECRET = "test-cron-secret-value-for-unit-tests-only"


class CronTickTests(unittest.TestCase):
    def _client(self, *, cron_secret=SECRET, proxy_secret="gateway-secret"):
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

    def test_unset_secret_is_503_never_open(self) -> None:
        client = self._client(cron_secret=None)
        res = client.post(
            "/internal/cron/tick", headers={"x-cron-secret": "anything"}
        )
        self.assertEqual(res.status_code, 503)

    def test_wrong_or_missing_secret_is_401(self) -> None:
        client = self._client()
        self.assertEqual(client.post("/internal/cron/tick").status_code, 401)
        res = client.post(
            "/internal/cron/tick", headers={"x-cron-secret": "wrong"}
        )
        self.assertEqual(res.status_code, 401)

    def test_correct_secret_runs_tick_without_gateway_signature(self) -> None:
        # proxy_shared_secret is set (production-like): an unsigned
        # request to any other route 403s, but the cron tick must pass
        # the gate on its own secret alone.
        client = self._client()
        self.assertEqual(client.get("/niches").status_code, 403)
        with patch(
            "backend.api.routes.cron._run_tick_work",
            return_value={"scheduler": {"ok": True}},
        ) as work:
            res = client.post(
                "/internal/cron/tick", headers={"x-cron-secret": SECRET}
            )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["results"]["scheduler"], {"ok": True})
        self.assertIn("duration_s", body)
        work.assert_called_once_with()

    def test_overlapping_tick_skips(self) -> None:
        client = self._client()
        started = threading.Event()
        release = threading.Event()

        def slow_work():
            started.set()
            release.wait(timeout=10)
            return {"scheduler": {"ok": True}}

        with patch("backend.api.routes.cron._run_tick_work", slow_work):
            first = {}

            def call_first():
                first["res"] = client.post(
                    "/internal/cron/tick", headers={"x-cron-secret": SECRET}
                )

            thread = threading.Thread(target=call_first)
            thread.start()
            try:
                self.assertTrue(started.wait(timeout=10))
                res = client.post(
                    "/internal/cron/tick", headers={"x-cron-secret": SECRET}
                )
                self.assertEqual(res.status_code, 200)
                self.assertEqual(res.json().get("skipped"), "already_running")
            finally:
                release.set()
                thread.join(timeout=10)
        self.assertEqual(first["res"].status_code, 200)


if __name__ == "__main__":
    unittest.main()
