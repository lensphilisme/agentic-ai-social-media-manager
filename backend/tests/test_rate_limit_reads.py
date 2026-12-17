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


class NamespaceAndTrustedHeaderTests(unittest.TestCase):
    def test_redis_keys_namespaced_per_limiter(self) -> None:
        """Read and write limiters must not alias in Redis: the same
        client key draws from independent counters (previously both
        hashed "global:<client>" into one api-rate key)."""
        from backend.security.rate_limit import FixedWindowRateLimiter

        class FakeRedis:
            def __init__(self):
                self.counts: dict[str, int] = {}
                self.keys: list[str] = []

            def eval(self, _script, _numkeys, key):
                self.keys.append(key)
                self.counts[key] = self.counts.get(key, 0) + 1
                return self.counts[key]

        fake = FakeRedis()
        read = FixedWindowRateLimiter(max_per_minute=2, namespace="read")
        write = FixedWindowRateLimiter(max_per_minute=2, namespace="write")
        read._redis = fake
        write._redis = fake
        self.assertTrue(read.allow("global:client"))
        self.assertTrue(read.allow("global:client"))
        self.assertFalse(read.allow("global:client"))  # read budget spent
        # Write budget for the same client is untouched.
        self.assertTrue(write.allow("global:client"))
        self.assertTrue(write.allow("global:client"))
        self.assertFalse(write.allow("global:client"))
        self.assertTrue(any(":read:" in k for k in fake.keys))
        self.assertTrue(any(":write:" in k for k in fake.keys))

    def test_601_gets_then_post_still_ok(self) -> None:
        from fastapi.testclient import TestClient

        from backend.api.main import create_app
        from config.settings import settings

        patchers = [
            patch.object(settings, "rate_limit_per_minute", 120),
            patch.object(settings, "proxy_shared_secret", ""),
        ]
        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)
        client = TestClient(create_app(), raise_server_exceptions=False)
        statuses = [client.get("/niches").status_code for _ in range(601)]
        # Read budget is 600/min: the 601st GET is the first 429.
        self.assertNotIn(429, statuses[:600])
        self.assertEqual(statuses[600], 429)
        # The write budget (and gateway-write budget) is separate.
        post = client.post("/pages/connect", json={})
        self.assertNotEqual(post.status_code, 429, post.text)

    def test_trusted_client_ip_header_validation(self) -> None:
        from backend.security.production import validate_trusted_client_ip_header

        self.assertIsNone(validate_trusted_client_ip_header(None))
        self.assertIsNone(validate_trusted_client_ip_header("  "))
        self.assertEqual(
            validate_trusted_client_ip_header(" X-Real-IP "), "x-real-ip")
        self.assertEqual(
            validate_trusted_client_ip_header("cf-connecting-ip"),
            "cf-connecting-ip")
        for bad in ("x forwarded for", "a,b", "cookie", "authorization",
                    "x-agentic-client", "x-cron-secret", "-bad", "x" * 65):
            with self.assertRaises(RuntimeError, msg=bad):
                validate_trusted_client_ip_header(bad)


if __name__ == "__main__":
    unittest.main()
