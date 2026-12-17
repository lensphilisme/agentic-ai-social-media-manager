"""Durable DB media storage + PUBLIC_BASE_URL fallback (items 4+5).

Render's disk is ephemeral; media must survive redeploys in Postgres
(media_blobs) with caps, and Instagram video cross-posting must build
signed URLs from PUBLIC_BASE_URL or Render's RENDER_EXTERNAL_URL.
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import hashlib
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from cryptography.fernet import Fernet
from fastapi import HTTPException, Response
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401  (registers media_blobs)
from backend.media_engine.storage import resolved_media_storage_kind
from backend.media_engine.storage.base import MediaQuotaExceededError, MediaTooLargeError
from backend.media_engine.storage.db import DbMediaStorage, owner_user_id_for_key
from backend.media_engine.storage.migrate_local import import_local_media
from backend.models.base import Base
from config.settings import settings


def make_storage(**caps):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine)
    return DbMediaStorage(factory, **caps), factory, engine


class DbStorageTests(unittest.TestCase):
    def test_round_trip_stat_range_delete_and_owner(self):
        store, _factory, _engine = make_storage()
        data = b"\x89PNG" + bytes(range(256)) * 4
        url = store.put_bytes(
            key="manual_uploads/user_7/pic.png", data=data, content_type="image/png"
        )
        self.assertEqual(url, "/media-files/manual_uploads/user_7/pic.png")
        self.assertEqual(store.get_bytes(key="manual_uploads/user_7/pic.png"), (data, "image/png"))
        self.assertEqual(store.stat(key="manual_uploads/user_7/pic.png"), (len(data), "image/png"))
        self.assertEqual(
            store.sha_for_key("manual_uploads/user_7/pic.png"),
            hashlib.sha256(data).hexdigest(),
        )
        chunk, mime, total = store.get_range(key="manual_uploads/user_7/pic.png", start=10, end=19)
        self.assertEqual((chunk, mime, total), (data[10:20], "image/png", len(data)))
        chunk, _mime, _total = store.get_range(key="manual_uploads/user_7/pic.png", start=len(data) - 5, end=None)
        self.assertEqual(chunk, data[-5:])
        self.assertIsNone(store.get_bytes(key="manual_uploads/user_7/missing.png"))
        store.delete(key="manual_uploads/user_7/pic.png")
        self.assertIsNone(store.get_bytes(key="manual_uploads/user_7/pic.png"))
        self.assertEqual(owner_user_id_for_key("manual_uploads/user_7/pic.png"), 7)
        self.assertEqual(owner_user_id_for_key("user_3/misc/a.png"), 3)
        self.assertIsNone(owner_user_id_for_key("channel_assets/x.png"))

    def test_redeploy_survival_new_instance_reads_blob(self):
        store, factory, _engine = make_storage()
        store.put_png(key="agent_1/quote.png", png_bytes=b"png-bytes")
        # Simulate redeploy: brand-new storage instance/process state,
        # same database, local disk gone.
        fresh = DbMediaStorage(factory)
        self.assertEqual(fresh.get_bytes(key="agent_1/quote.png"), (b"png-bytes", "image/png"))

    def test_per_file_cap_clear_error(self):
        store, _f, _e = make_storage(max_file_bytes=10)
        with self.assertRaises(MediaTooLargeError) as ctx:
            store.put_bytes(key="user_1/misc/big.mp4", data=b"x" * 11, content_type="video/mp4")
        self.assertIn("MEDIA_DB_MAX_FILE_BYTES", str(ctx.exception))

    def test_total_and_owner_caps_and_idempotent_reput(self):
        store, _f, _e = make_storage(
            max_file_bytes=1000, max_total_bytes=100, max_owner_bytes=60
        )
        store.put_bytes(key="manual_uploads/user_7/a.png", data=b"a" * 50, content_type="image/png")
        # Identical re-put is a no-op, not double-charged.
        store.put_bytes(key="manual_uploads/user_7/a.png", data=b"a" * 50, content_type="image/png")
        self.assertEqual(store.total_bytes(), 50)
        # Owner cap: 50 + 20 > 60.
        with self.assertRaises(MediaQuotaExceededError) as ctx:
            store.put_bytes(key="manual_uploads/user_7/b.png", data=b"b" * 20, content_type="image/png")
        self.assertIn("MEDIA_DB_MAX_OWNER_BYTES", str(ctx.exception))
        # Total cap via a different owner: 50 + 60 > 100.
        with self.assertRaises(MediaQuotaExceededError) as ctx:
            store.put_bytes(key="manual_uploads/user_8/c.png", data=b"c" * 60, content_type="image/png")
        self.assertIn("MEDIA_DB_MAX_TOTAL_BYTES", str(ctx.exception))
        # Replacing with smaller bytes frees quota (delta accounting).
        store.put_bytes(key="manual_uploads/user_7/a.png", data=b"a" * 10, content_type="image/png")
        self.assertEqual(store.total_bytes(), 10)
        store.put_bytes(key="manual_uploads/user_7/b.png", data=b"b" * 20, content_type="image/png")
        self.assertEqual(store.total_bytes(), 30)


class FactoryResolutionTests(unittest.TestCase):
    def resolve(self, **overrides):
        base = dict(media_storage="auto", environment="local",
                    database_url="sqlite://", s3_bucket=None,
                    s3_access_key_id=None, s3_secret_access_key=None)
        base.update(overrides)
        with patch.multiple(settings, **base):
            return resolved_media_storage_kind()

    def test_auto_matrix(self):
        self.assertEqual(self.resolve(), "local")
        self.assertEqual(
            self.resolve(environment="production",
                         database_url="postgresql://u:p@host/db"), "db")
        self.assertEqual(
            self.resolve(environment="production",
                         database_url="postgresql://u:p@host/db",
                         s3_bucket="b", s3_access_key_id="k",
                         s3_secret_access_key="s"), "s3")
        self.assertEqual(self.resolve(media_storage="db"), "db")
        self.assertEqual(
            self.resolve(media_storage="local", environment="production",
                         database_url="postgresql://u:p@host/db"), "local")
        with self.assertRaises(RuntimeError):
            self.resolve(media_storage="carrier-pigeon")


class MigrationImportTests(unittest.TestCase):
    def test_import_idempotent_by_sha_and_dry_run(self):
        store, _f, _e = make_storage()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "agent_1").mkdir()
            (root / "agent_1" / "a.png").write_bytes(b"aaa")
            (root / "clip.mp4").write_bytes(b"video")
            (root / "orchestrator_settings.json").write_text("{}")
            dry = import_local_media(root, store, dry_run=True)
            self.assertEqual((dry.would_import, dry.imported, dry.skipped_non_media), (2, 0, 1))
            first = import_local_media(root, store)
            self.assertEqual((first.imported, first.skipped_identical, first.errors), (2, 0, []))
            second = import_local_media(root, store)
            self.assertEqual((second.imported, second.skipped_identical), (0, 2))
            self.assertEqual(store.get_bytes(key="agent_1/a.png"), (b"aaa", "image/png"))

    def test_import_reports_over_cap_not_silent(self):
        store, _f, _e = make_storage(max_file_bytes=2)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "big.mp4").write_bytes(b"12345")
            report = import_local_media(tmp, store)
            self.assertEqual(report.imported, 0)
            self.assertEqual(len(report.errors), 1)
            self.assertIn("big.mp4", report.errors[0])


class ServingTests(unittest.TestCase):
    """read_media against the app DB (sqlite) + a temp local dir."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.key = f"manual_uploads/user_7/{uuid.uuid4().hex}.png"
        self.store = DbMediaStorage()

    def tearDown(self):
        try:
            self.store.delete(key=self.key)
        except Exception:
            pass
        self.tmp.cleanup()

    def test_db_blob_served_when_local_disk_wiped(self):
        from backend.security.media import read_media, read_media_range

        self.store.put_bytes(key=self.key, data=b"durable", content_type="image/png")
        with patch.multiple(settings, media_storage="db", media_local_dir=self.tmp.name):
            self.assertEqual(read_media(self.key), (b"durable", "image/png"))
            self.assertEqual(read_media_range(self.key, 0, 3), (b"dura", "image/png", 7))

    def test_local_fallback_and_lazy_ingest(self):
        from backend.security.media import read_media

        path = Path(self.tmp.name) / self.key
        path.parent.mkdir(parents=True)
        path.write_bytes(b"local-first")
        self.assertIsNone(self.store.get_bytes(key=self.key))
        with patch.multiple(settings, media_storage="db", media_local_dir=self.tmp.name):
            self.assertEqual(read_media(self.key), (b"local-first", "image/png"))
        # Lazily ingested: now durable even if the local file vanishes.
        self.assertEqual(self.store.get_bytes(key=self.key), (b"local-first", "image/png"))

    def test_missing_everywhere_404(self):
        from backend.security.media import read_media

        with patch.multiple(settings, media_storage="db", media_local_dir=self.tmp.name):
            with self.assertRaises(HTTPException) as ctx:
                read_media(self.key)
            self.assertEqual(ctx.exception.status_code, 404)


class SignedUrlAndWarningTests(unittest.TestCase):
    def setUp(self):
        self._old_key = settings.token_encryption_key
        settings.token_encryption_key = Fernet.generate_key().decode()

    def tearDown(self):
        settings.token_encryption_key = self._old_key

    def test_render_external_url_fallback(self):
        from backend.security.signed_media import signed_media_url, verify_signed_media

        with patch.multiple(settings, public_base_url=None,
                            render_external_url="https://agentic-ai-backend-nffo.onrender.com"):
            url = signed_media_url("/media-files/agent_1/clip.mp4")
        self.assertTrue(url.startswith(
            "https://agentic-ai-backend-nffo.onrender.com/media-files/agent_1/clip.mp4?"))
        q = parse_qs(urlsplit(url).query)
        self.assertTrue(verify_signed_media("agent_1/clip.mp4", q["expires"][0], q["sig"][0]))

    def test_public_base_url_wins_over_render(self):
        with patch.multiple(settings, public_base_url="https://custom.example.com/",
                            render_external_url="https://agentic-ai-backend-nffo.onrender.com"):
            self.assertEqual(settings.resolved_public_base_url(), "https://custom.example.com")
        with patch.multiple(settings, public_base_url="not-a-url",
                            render_external_url="https://agentic-ai-backend-nffo.onrender.com"):
            self.assertEqual(
                settings.resolved_public_base_url(),
                "https://agentic-ai-backend-nffo.onrender.com")

    def test_warning_only_when_ig_enabled_and_no_base(self):
        from backend.security import signed_media

        with patch.multiple(settings, public_base_url=None, render_external_url=None), \
                patch.object(signed_media, "instagram_crosspost_enabled", return_value=True):
            warning = signed_media.public_base_url_warning()
            self.assertIn("PUBLIC_BASE_URL", warning)
            self.assertIn("https://agentic-ai-backend-nffo.onrender.com", warning)
        with patch.multiple(settings, public_base_url=None, render_external_url=None), \
                patch.object(signed_media, "instagram_crosspost_enabled", return_value=False):
            self.assertIsNone(signed_media.public_base_url_warning())
        with patch.multiple(settings, public_base_url="https://x.example.com",
                            render_external_url=None), \
                patch.object(signed_media, "instagram_crosspost_enabled", return_value=True):
            self.assertIsNone(signed_media.public_base_url_warning())

    def test_health_warnings_field_does_not_fail_health(self):
        from backend.api.routes.health import health

        with patch("backend.security.signed_media.public_base_url_warning",
                   return_value="PUBLIC_BASE_URL is not set"):
            response = Response()
            body = health(response)
        self.assertEqual(body["warnings"], ["PUBLIC_BASE_URL is not set"])
        self.assertIn(body["status"], {"ok", "unavailable"})  # warning alone never 503s


class PrivateMediaRouteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._old_key = settings.token_encryption_key
        settings.token_encryption_key = Fernet.generate_key().decode()
        path = Path(self.tmp.name) / "agent_1" / "clip.mp4"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"0123456789")

    def tearDown(self):
        settings.token_encryption_key = self._old_key
        self.tmp.cleanup()

    def _request(self, headers=None):
        from types import SimpleNamespace

        return SimpleNamespace(headers=headers or {}, cookies={},
                               state=SimpleNamespace(), method="GET")

    def test_signed_range_request_206_and_416(self):
        from backend.api.routes.private_media import preview
        from backend.security.signed_media import signed_media_url

        with patch.multiple(settings, media_storage="local",
                            media_local_dir=self.tmp.name,
                            public_base_url="https://backend.example.com",
                            render_external_url=None):
            url = signed_media_url("/media-files/agent_1/clip.mp4")
            q = parse_qs(urlsplit(url).query)
            resp = preview("agent_1/clip.mp4",
                           self._request({"range": "bytes=2-5"}),
                           expires=q["expires"][0], sig=q["sig"][0])
            self.assertEqual(resp.status_code, 206)
            self.assertEqual(resp.body, b"2345")
            self.assertEqual(resp.headers["content-range"], "bytes 2-5/10")
            with self.assertRaises(HTTPException) as ctx:
                preview("agent_1/clip.mp4", self._request({"range": "bytes=50-60"}),
                        expires=q["expires"][0], sig=q["sig"][0])
            self.assertEqual(ctx.exception.status_code, 416)

    def test_tampered_signature_falls_back_to_auth(self):
        from backend.api.routes.private_media import preview

        with patch.multiple(settings, media_storage="local",
                            media_local_dir=self.tmp.name,
                            public_base_url="https://backend.example.com",
                            render_external_url=None):
            with self.assertRaises(HTTPException) as ctx:
                preview("agent_1/clip.mp4", self._request(),
                        expires="9999999999", sig="deadbeef")
            self.assertEqual(ctx.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()
