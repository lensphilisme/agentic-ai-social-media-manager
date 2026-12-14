"""Phase 3 (mobile audit item 20): a 429 must not look like a logout.

Root cause chain: the per-account limit was 120 req/min for everything,
but one server-rendered page fans out dozens of GETs (templates page
~49 thumbnails), so normal browsing hit 429 — and the frontend treated
any failed session check as "signed out", bouncing to /login.

Backend half asserted here: GET/HEAD draw from a separate, larger read
budget; writes keep the strict per-minute limit. (Frontend half: only
401/403 mean signed out; 429s retry with backoff + toast.)
"""
from __future__ import annotations

import unittest
from unittest.mock import patch


class ReadRateLimitTests(unittest.TestCase):
    def _client(self):
        from fastapi.testclient import TestClient

        from backend.api.main import create_app
        from config.settings import settings

        patchers = [
            patch.object(settings, "rate_limit_per_minute", 2),
            patch.object(settings, "proxy_shared_secret", ""),
        ]
        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)
        return TestClient(create_app(), raise_server_exceptions=False)

    def test_reads_exceeding_write_limit_are_not_rate_limited(self) -> None:
        client = self._client()
        # Unauthenticated reads 401 — the point is they never turn 429
        # at the strict 2/min write budget.
        statuses = [client.get("/niches").status_code for _ in range(5)]
        self.assertNotIn(429, statuses)

    def test_writes_keep_the_strict_limit(self) -> None:
        client = self._client()
        statuses = [
            client.post("/pages/connect", json={}).status_code for _ in range(3)
        ]
        self.assertEqual(statuses[-1], 429)


if __name__ == "__main__":
    unittest.main()
