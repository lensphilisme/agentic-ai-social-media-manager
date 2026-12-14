"""Regression guards for the 2026-12-12 production-only blockers.

1. Niche bank 500 in production: ``data/niches/bank.json`` was never
   copied into the Docker image, so ``GET /niches`` raised
   FileNotFoundError online while working locally.
2. Template previews "unavailable" in production: the templates page
   fetched thumbnails/previews server-side without the gateway HMAC
   signature, and production rejects unsigned requests with 403.
   (Frontend fix lives in ``frontend/web/src/lib/server-api.ts``
   ``apiGetDataUri``; the backend half — unsigned is rejected, signed
   is accepted — is asserted here so the contract can't silently flip.)
"""
from __future__ import annotations

import hashlib
import hmac
import os
import time
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[2]


class DockerImageContentsTests(unittest.TestCase):
    def test_dockerfile_copies_data_dir(self) -> None:
        dockerfile = (REPO_ROOT / "backend" / "Dockerfile").read_text()
        self.assertIn(
            "COPY data /app/data",
            dockerfile,
            "backend/Dockerfile must copy data/ — the niche bank "
            "(data/niches/bank.json) is loaded at request time and "
            "/niches 500s in production without it",
        )

    def test_niche_bank_file_exists_and_loads(self) -> None:
        from backend.niches.bank import BANK_PATH, load_bank

        self.assertTrue(BANK_PATH.is_file(), f"missing niche bank: {BANK_PATH}")
        niches = load_bank()
        self.assertGreaterEqual(len(niches), 30)


class GatewaySigningContractTests(unittest.TestCase):
    """Unsigned server-side fetches must 403 when a secret is configured;
    the same request with a valid HMAC signature must pass the gate."""

    SECRET = "test-gateway-secret-at-least-32-chars-long"

    def _client(self):
        from fastapi.testclient import TestClient

        from backend.api.main import app
        from config.settings import settings

        patcher = patch.object(settings, "proxy_shared_secret", self.SECRET)
        patcher.start()
        self.addCleanup(patcher.stop)
        return TestClient(app, raise_server_exceptions=False)

    def _signed_headers(self, method: str, path: str) -> dict[str, str]:
        stamp = str(int(time.time()))
        identity = hashlib.sha256(b"server-render").hexdigest()
        signature = hmac.new(
            self.SECRET.encode(),
            "\n".join([stamp, method, path, identity]).encode(),
            hashlib.sha256,
        ).hexdigest()
        return {
            "x-agentic-timestamp": stamp,
            "x-agentic-client": identity,
            "x-agentic-signature": signature,
        }

    def test_unsigned_thumbnail_fetch_rejected(self) -> None:
        client = self._client()
        res = client.get("/templates/video/what-if/thumbnail")
        self.assertEqual(res.status_code, 403)

    def test_signed_thumbnail_fetch_passes_gateway(self) -> None:
        client = self._client()
        path = "/templates/video/what-if/thumbnail"
        res = client.get(path, headers=self._signed_headers("GET", path))
        # Past the gateway the route itself answers: 200 (thumbnail),
        # 401 (no session), or 404 (unknown/unrendered) — never the
        # gateway's 403.
        self.assertNotEqual(res.status_code, 403)


if __name__ == "__main__":
    unittest.main()
