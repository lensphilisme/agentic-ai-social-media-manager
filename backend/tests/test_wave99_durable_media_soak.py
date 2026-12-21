"""Wave 99 — durable media storage soak.

Caps exact (32MiB/file, 350MiB total, 175MiB/owner defaults),
concurrent uploads racing the cap, delete frees space, signed URL
expiry/tamper, orphan blob cleanup, pool dedupe, export omission
honesty, corrupt blob reads, no cross-tenant read.
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import hashlib
import io
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from fastapi import HTTPException
from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend import media_pools
from backend.media_engine.storage.base import (
    MediaQuotaExceededError, MediaTooLargeError)
from backend.media_engine.storage.db import DbMediaStorage
from backend.models.base import Base
from backend.models.media_blob import MediaBlob
from backend.models.user import User
from backend.security.media import check_media_owner
from config.settings import settings


def make_storage(**caps):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False},
        poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine)
    return DbMediaStorage(factory, **caps), factory


def png_bytes(color=(255, 0, 0)):
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (300, 300), color).save(buf, "PNG")
    return buf.getvalue()


class CapExactnessTests(unittest.TestCase):
    def test_default_caps_are_32_350_175_mib(self):
        self.assertEqual(settings.media_db_max_file_bytes, 32 * 1024 * 1024)
        self.assertEqual(settings.media_db_max_total_bytes, 350 * 1024 * 1024)
        self.assertEqual(settings.media_db_max_owner_bytes, 175 * 1024 * 1024)

    def test_exact_boundaries_and_delete_frees(self):
        store, _f = make_storage(max_file_bytes=100, max_total_bytes=150,
                                 max_owner_bytes=150)
        # Exactly at per-file cap: allowed. One byte over: rejected.
        store.put_bytes(key="user_1/misc/a.bin", data=b"a" * 100,
                        content_type="application/octet-stream")
        with self.assertRaises(MediaTooLargeError):
            store.put_bytes(key="user_1/misc/b.bin", data=b"b" * 101,
                            content_type="application/octet-stream")
        # Fill total exactly, then +1 rejected with nothing stored.
        store.put_bytes(key="user_2/misc/c.bin", data=b"c" * 50,
                        content_type="application/octet-stream")
        self.assertEqual(store.total_bytes(), 150)
        with self.assertRaises(MediaQuotaExceededError):
            store.put_bytes(key="user_2/misc/d.bin", data=b"d",
                            content_type="application/octet-stream")
        self.assertIsNone(store.get_bytes(key="user_2/misc/d.bin"))
        # Delete frees exactly its bytes; the +1 now fits.
        store.delete(key="user_2/misc/c.bin")
        self.assertEqual(store.total_bytes(), 100)
        store.put_bytes(key="user_2/misc/d.bin", data=b"d" * 50,
                        content_type="application/octet-stream")
        self.assertEqual(store.total_bytes(), 150)
        # Deleting a missing key is a no-op, not an error.
        store.delete(key="user_2/misc/nope.bin")
        self.assertEqual(store.total_bytes(), 150)

    def test_concurrent_uploads_racing_total_cap(self):
        # File-backed SQLite: separate connections per thread, like
        # production threads (no PG advisory lock on this dialect).
        with tempfile.TemporaryDirectory() as tmp:
            engine = create_engine(
                f"sqlite:///{Path(tmp) / 'm.db'}",
                connect_args={"check_same_thread": False, "timeout": 30})
            Base.metadata.create_all(bind=engine)
            store = DbMediaStorage(sessionmaker(bind=engine),
                                   max_file_bytes=1000, max_total_bytes=100,
                                   max_owner_bytes=1000)
            results = []

            def upload(i):
                try:
                    store.put_bytes(key=f"user_{i}/misc/a.png",
                                    data=bytes([i]) * 60,
                                    content_type="image/png")
                    results.append("ok")
                except MediaQuotaExceededError:
                    results.append("quota")

            threads = [threading.Thread(target=upload, args=(i,))
                       for i in range(1, 9)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            # Exactly one 60B upload fits a 100B cap; never over.
            self.assertEqual(sorted(results), ["ok"] + ["quota"] * 7)
            self.assertEqual(store.total_bytes(), 60)

    def test_concurrent_same_key_replacement_is_coherent(self):
        store, factory = make_storage(max_file_bytes=1000,
                                      max_total_bytes=1000,
                                      max_owner_bytes=1000)
        payloads = [bytes([i]) * (40 + i) for i in range(1, 9)]

        def upload(data):
            store.put_bytes(key="user_1/misc/x.bin", data=data,
                            content_type="application/octet-stream")

        threads = [threading.Thread(target=upload, args=(d,))
                   for d in payloads]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        data, _ct = store.get_bytes(key="user_1/misc/x.bin")
        self.assertIn(data, payloads)
        self.assertEqual(store.total_bytes(), len(data))
        with factory() as db:
            rows = db.execute(select(MediaBlob)).scalars().all()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].sha256, hashlib.sha256(data).hexdigest())


class OwnerAttributionTests(unittest.TestCase):
    def test_stale_owner_cleared_on_ownerless_reput(self):
        store, factory = make_storage()
        store.put_bytes(key="channel_assets/x.png", data=b"a" * 10,
                        content_type="image/png")
        with factory() as db:
            db.execute(update(MediaBlob).values(owner_user_id=7))
            db.commit()
        # New bytes under an ownerless key: old owner must not keep
        # read access to bytes they never owned.
        store.put_bytes(key="channel_assets/x.png", data=b"b" * 10,
                        content_type="image/png")
        with factory() as db:
            owner = db.execute(select(MediaBlob.owner_user_id)).scalar_one()
            self.assertIsNone(owner)
            with self.assertRaises(HTTPException):
                check_media_owner(db, "channel_assets/x.png", 7)

    def test_idempotent_reput_reattributes_moved_owner(self):
        store, factory = make_storage()
        store.put_bytes(key="manual_uploads/user_7/y.png", data=b"c" * 10,
                        content_type="image/png")
        with factory() as db:  # simulate stale attribution
            db.execute(update(MediaBlob).values(owner_user_id=99))
            db.commit()
        store.put_bytes(key="manual_uploads/user_7/y.png", data=b"c" * 10,
                        content_type="image/png")
        with factory() as db:
            self.assertEqual(
                db.execute(select(MediaBlob.owner_user_id)).scalar_one(), 7)

    def test_owner_cap_charged_full_size_on_transfer(self):
        store, factory = make_storage(max_file_bytes=1000,
                                      max_total_bytes=1000,
                                      max_owner_bytes=100)
        store.put_bytes(key="manual_uploads/user_8/own.png", data=b"o" * 50,
                        content_type="image/png")
        with factory() as db:  # x.png currently charged to user 7
            db.add(MediaBlob(
                key="manual_uploads/user_8/x.png", owner_user_id=7,
                content_type="image/png", size_bytes=90,
                sha256=hashlib.sha256(b"x" * 90).hexdigest(),
                data=b"x" * 90))
            db.commit()
        # Smaller replacement (90 -> 60) still moves 60B onto user 8,
        # who already holds 50 of a 100 cap: must reject, blob intact.
        with self.assertRaises(MediaQuotaExceededError):
            store.put_bytes(key="manual_uploads/user_8/x.png",
                            data=b"y" * 60, content_type="image/png")
        self.assertEqual(
            store.get_bytes(key="manual_uploads/user_8/x.png")[0], b"x" * 90)

    def test_cross_tenant_read_denied(self):
        store, factory = make_storage()
        store.put_bytes(key="manual_uploads/user_7/secret.png",
                        data=b"s" * 10, content_type="image/png")
        with factory() as db:
            check_media_owner(db, "manual_uploads/user_7/secret.png", 7)
            with self.assertRaises(HTTPException) as ctx:
                check_media_owner(db, "manual_uploads/user_7/secret.png", 8)
            self.assertEqual(ctx.exception.status_code, 404)


class CorruptBlobTests(unittest.TestCase):
    def test_corrupt_blob_refused_and_accounting_uses_actual_bytes(self):
        store, factory = make_storage(max_file_bytes=1000,
                                      max_total_bytes=100,
                                      max_owner_bytes=100)
        store.put_bytes(key="user_1/misc/a.png", data=b"A" * 100,
                        content_type="image/png")
        with factory() as db:
            # Bytes shrunk, size_bytes lies smaller still, sha wrong.
            db.execute(update(MediaBlob).values(
                data=b"B" * 10, size_bytes=5, sha256="0" * 64))
            db.commit()
        self.assertIsNone(store.get_bytes(key="user_1/misc/a.png"))
        self.assertEqual(store.stat(key="user_1/misc/a.png"),
                         (10, "image/png"))
        self.assertEqual(store.total_bytes(), 10)
        chunk, _mime, total = store.get_range(
            key="user_1/misc/a.png", start=0, end=None)
        self.assertEqual((chunk, total), (b"B" * 10, 10))
        # Quota counts actual bytes: 10 used, 91 more exceeds 100.
        with self.assertRaises(MediaQuotaExceededError):
            store.put_bytes(key="user_1/misc/b.png", data=b"b" * 91,
                            content_type="image/png")
        # Re-putting the key heals it.
        store.put_bytes(key="user_1/misc/a.png", data=b"C" * 10,
                        content_type="image/png")
        self.assertEqual(store.get_bytes(key="user_1/misc/a.png")[0],
                         b"C" * 10)


class SignedUrlTests(unittest.TestCase):
    def _mint(self, ttl=3600):
        from backend.security.signed_media import signed_media_url
        with patch.object(settings, "public_base_url",
                          "https://example.com"), \
                patch.object(settings, "token_encryption_key", "k" * 32):
            return signed_media_url(
                "/media-files/manual_uploads/user_7/a.png", ttl_seconds=ttl)

    def test_tamper_expiry_and_ttl_bounds(self):
        from backend.security.signed_media import (
            _signature, _signing_key, verify_signed_media)
        key = "manual_uploads/user_7/a.png"
        with patch.object(settings, "token_encryption_key", "k" * 32):
            url = self._mint()
            query = parse_qs(urlsplit(url).query)
            expires, sig = query["expires"][0], query["sig"][0]
            self.assertTrue(verify_signed_media(key, expires, sig))
            # Tamper: other tenant's key, extended expiry, flipped sig.
            self.assertFalse(verify_signed_media(
                "manual_uploads/user_8/a.png", expires, sig))
            self.assertFalse(verify_signed_media(
                key, str(int(expires) + 3600), sig))
            flipped = ("0" if sig[0] != "0" else "1") + sig[1:]
            self.assertFalse(verify_signed_media(key, expires, flipped))
            self.assertFalse(verify_signed_media(key, expires, "zz" * 32))
            self.assertFalse(verify_signed_media(key, "not-a-time", sig))
            self.assertFalse(verify_signed_media(key, None, sig))
            # Expired and far-future (even with a valid HMAC) rejected.
            now = int(time.time())
            for when in (now - 1, now + 10 * 86400):
                self.assertFalse(verify_signed_media(
                    key, str(when),
                    _signature(key, when, _signing_key())))
            # TTL capped at 24h; non-positive TTL mints nothing.
            query = parse_qs(urlsplit(self._mint(ttl=365 * 86400)).query)
            self.assertLessEqual(int(query["expires"][0]), now + 24 * 3600 + 5)
            self.assertIsNone(self._mint(ttl=0))
            self.assertIsNone(self._mint(ttl=-3600))


class PoolDedupeOrphanTests(unittest.TestCase):
    def test_dedupe_same_user_not_across_users(self):
        store, factory = make_storage()
        data = png_bytes()
        with factory() as db:
            first = media_pools.add_pool_item(
                db, user_id=1, kind="product", filename="p.png",
                data=data, label="one", storage=store)
            again = media_pools.add_pool_item(
                db, user_id=1, kind="product", filename="copy.png",
                data=data, label="renamed", storage=store)
            # Same item returned, quota charged once.
            self.assertEqual(first.id, again.id)
            self.assertEqual(again.label, "renamed")
            self.assertEqual(store.total_bytes(), len(data))
            other = media_pools.add_pool_item(
                db, user_id=2, kind="product", filename="p.png",
                data=data, storage=store)
            self.assertNotEqual(other.id, first.id)
            self.assertEqual(store.total_bytes(), 2 * len(data))

    def test_failed_row_commit_leaves_no_orphan_blob(self):
        store, factory = make_storage()
        data = png_bytes((0, 255, 0))

        class CommitFails:
            def __init__(self, db):
                self._db = db

            def __getattr__(self, name):
                return getattr(self._db, name)

            def commit(self):
                raise RuntimeError("db down")

        with factory() as db:
            with self.assertRaises(media_pools.MediaPoolError):
                media_pools.add_pool_item(
                    CommitFails(db), user_id=1, kind="product",
                    filename="p.png", data=data, storage=store)
            db.rollback()
            self.assertEqual(store.total_bytes(), 0)
            self.assertEqual(media_pools.pool_counts(db, 1)["product"], 0)

    def test_delete_frees_and_failed_delete_keeps_row_for_retry(self):
        store, factory = make_storage()
        data = png_bytes((0, 0, 255))
        with factory() as db:
            item = media_pools.add_pool_item(
                db, user_id=1, kind="product", filename="p.png",
                data=data, storage=store)
            # Another user's delete is a no-op False, bytes intact.
            self.assertFalse(media_pools.delete_pool_item(
                db, user_id=2, kind="product", item_id=item.id,
                storage=store))
            self.assertEqual(store.total_bytes(), len(data))

            class BadDelete:
                def delete(self, key):
                    raise RuntimeError("storage down")

            with self.assertRaises(media_pools.MediaPoolError):
                media_pools.delete_pool_item(
                    db, user_id=1, kind="product", item_id=item.id,
                    storage=BadDelete())
            # Row + blob both survive for a retry; nothing orphaned.
            self.assertEqual(media_pools.pool_counts(db, 1)["product"], 1)
            self.assertEqual(store.total_bytes(), len(data))
            self.assertTrue(media_pools.delete_pool_item(
                db, user_id=1, kind="product", item_id=item.id,
                storage=store))
            self.assertEqual(store.total_bytes(), 0)


class ExportOmissionTests(unittest.TestCase):
    def _seed(self, factory):
        with factory() as db:
            user = User(email="a@example.com", password="x")
            other = User(email="b@example.com", password="x")
            db.add_all([user, other])
            db.commit()
            return user.id, other.id

    def test_size_lie_and_sha_corruption_omitted_honestly(self):
        from backend.workspace_features import (
            EXPORT_MEDIA_MAX_TOTAL_BYTES, _export_media)
        _store, factory = make_storage()
        uid, other_id = self._seed(factory)
        big = b"Z" * (EXPORT_MEDIA_MAX_TOTAL_BYTES + 1024)
        with factory() as db:
            # size_bytes understates a blob bigger than the whole cap.
            db.add(MediaBlob(
                key=f"user_{uid}/misc/big.png", owner_user_id=uid,
                content_type="image/png", size_bytes=10,
                sha256=hashlib.sha256(big).hexdigest(), data=big))
            db.add(MediaBlob(
                key=f"user_{uid}/misc/corrupt.png", owner_user_id=uid,
                content_type="image/png", size_bytes=3,
                sha256="0" * 64, data=b"abc"))
            db.add(MediaBlob(
                key=f"user_{uid}/misc/ok.png", owner_user_id=uid,
                content_type="image/png", size_bytes=3,
                sha256=hashlib.sha256(b"ok!").hexdigest(), data=b"ok!"))
            db.commit()
            user = db.get(User, uid)
            entries, info = _export_media(db, user, [])
            by_key = {e["key"].rsplit("/", 1)[-1]: e for e in entries}
            self.assertIsNone(by_key["big.png"]["data_b64"])
            self.assertIn("size check", by_key["big.png"]["omitted_reason"])
            self.assertIn("sha256", by_key["corrupt.png"]["omitted_reason"])
            self.assertIsNotNone(by_key["ok.png"]["data_b64"])
            self.assertEqual(info["omitted"], 2)
            self.assertEqual(info["included_bytes"], 3)
            self.assertLessEqual(info["included_bytes"],
                                 EXPORT_MEDIA_MAX_TOTAL_BYTES)
            # No cross-tenant export.
            entries, _info = _export_media(db, db.get(User, other_id), [])
            self.assertEqual(entries, [])


if __name__ == "__main__":
    unittest.main()
