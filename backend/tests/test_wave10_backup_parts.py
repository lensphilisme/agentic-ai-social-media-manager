"""Wave 10-A: chunked (in-parts) backup export + restore-summary counts.

The Backup panel now sends ``restore_posts`` from an explicit opt-in
checkbox and shows restored/skipped/deduped/media-omitted counts; a
media library over the 3 MiB single-file cap can be downloaded in
parts (``export_workspace(media_offset=...)``) and imported part by
part. These tests pin: greedy part packing (every file that fits a
part travels exactly once, a single oversize file is listed omitted
and cannot block later parts), part-by-part import restoring all
media + posts, and the additive deduped/omitted result counts.
Local only; no Meta, no network.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave10_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import backend.models  # noqa: F401
from backend import workspace_features as features
from backend.models.agent import Agent
from backend.models.base import Base
from backend.models.comment import Comment
from backend.models.media_blob import MediaBlob
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User

UTC = timezone.utc
CAP = 4096  # patched export/import cap so fixtures stay tiny


def _blob(key, owner, data):
    return MediaBlob(key=key, owner_user_id=owner,
                     content_type="image/png", size_bytes=len(data),
                     sha256=hashlib.sha256(data).hexdigest(), data=data)


class ChunkedBackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _factory(self, name):
        engine = create_engine(f"sqlite:///{Path(self.tmp.name) / name}")
        Base.metadata.create_all(engine)
        self.addCleanup(engine.dispose)
        return sessionmaker(engine, expire_on_commit=False)

    def _seed_source(self, factory):
        # Sizes vs CAP=4096: a(3000) fills part 1 alone (b would
        # overflow); part 2 packs b(3000) + c(100), with big(5000)
        # listed omitted between them — it must not block c.
        self.media = {
            "agent_20/a.png": b"a" * 3000,
            "agent_20/b.png": b"b" * 3000,
            "agent_20/big.png": b"B" * 5000,
            "agent_20/c.png": b"c" * 100,
        }
        with factory() as db:
            db.add(User(id=2, email="src@test", password="x", plan="free"))
            db.flush()
            db.add(Page(id=10, user_id=2, platform="facebook",
                        page_id="111", access_token="tok",
                        page_name="Mine"))
            db.flush()
            db.add(Agent(id=20, user_id=2, page_id=10, name="Alpha",
                         status="active", preferred_templates=[]))
            db.flush()
            now = datetime.now(UTC)
            db.add_all([
                Post(id=100, agent_id=20, page_id=10, content="live",
                     post_status="published", approved=True,
                     platform_post_id="fb_100",
                     published_time=now - timedelta(days=1)),
                Post(id=101, agent_id=20, page_id=10, content="queued",
                     post_status="scheduled", approved=True,
                     scheduled_time=now + timedelta(hours=3)),
            ])
            db.flush()
            db.add(Comment(id=200, post_id=100, comment_id="c-1",
                           author="Fan", content="hi",
                           reply_status="pending"))
            for key, data in self.media.items():
                db.add(_blob(key, 2, data))
            db.commit()

    def _export_parts(self, factory):
        parts, offset = [], 0
        with factory() as db:
            user = db.get(User, 2)
            with patch.object(features, "EXPORT_MEDIA_MAX_TOTAL_BYTES", CAP):
                while offset is not None:
                    part = features.export_workspace(
                        db, user, media_offset=offset)
                    parts.append(json.loads(json.dumps(part)))
                    offset = part["media_chunk"]["next_offset"]
                    self.assertLessEqual(len(parts), 10)
        return parts

    def test_parts_pack_every_fitting_file_exactly_once(self):
        factory = self._factory("src.db")
        self._seed_source(factory)
        parts = self._export_parts(factory)
        self.assertEqual(len(parts), 2, [p["media_chunk"] for p in parts])
        self.assertEqual([p["media_chunk"]["offset"] for p in parts],
                         [0, 1])
        self.assertEqual(parts[0]["media_chunk"]["total_entries"], 4)
        self.assertIsNone(parts[-1]["media_chunk"]["next_offset"])
        carried = [e["key"] for p in parts for e in p["media"]
                   if e["data_b64"]]
        self.assertEqual(carried, ["agent_20/a.png", "agent_20/b.png",
                                   "agent_20/c.png"])
        omitted = [e for p in parts for e in p["media"]
                   if e["omitted_reason"]]
        self.assertEqual([e["key"] for e in omitted],
                         ["agent_20/big.png"])
        self.assertIn("single file larger", omitted[0]["omitted_reason"])
        self.assertEqual(
            omitted[0]["sha256"],
            hashlib.sha256(self.media["agent_20/big.png"]).hexdigest())
        for part in parts:  # every part respects the byte cap
            self.assertLessEqual(
                part["manifest"]["media_bytes_included"], CAP)

    def test_import_parts_in_order_restores_media_and_posts(self):
        factory = self._factory("src.db")
        self._seed_source(factory)
        parts = self._export_parts(factory)
        # Panel behaviour: posts/comments only in part 1.
        for part in parts[1:]:
            part["posts"], part["comments"] = [], []

        fresh = self._factory("fresh.db")
        with fresh() as db:
            db.add(User(id=7, email="dst@test", password="x", plan="free"))
            db.flush()
            db.add(Page(id=1, user_id=7, platform="facebook",
                        page_id="111", access_token="tok2",
                        page_name="Mine"))
            db.commit()
            user = db.get(User, 7)
            results = []
            with patch.object(features, "IMPORT_MEDIA_MAX_TOTAL_BYTES", CAP):
                for index, part in enumerate(parts):
                    results.append(features.import_workspace(
                        db, user, part, restore_posts=(index == 0)))
            # Part 1: agent + posts (published history, queued ->
            # unapproved draft) + comment demoted to review.
            self.assertEqual(results[0]["agents_created"], 1)
            self.assertEqual(results[0]["posts_created"], 2)
            self.assertEqual(results[0]["comments_created"], 1)
            self.assertTrue(results[0]["restore_posts"])
            self.assertEqual(results[0]["media_omitted"], 0)
            # Later parts: duplicate agent skipped, media still lands.
            self.assertEqual(results[1]["agents_created"], 0)
            self.assertEqual(results[1]["media_restored"], 2)  # b + c
            self.assertEqual(results[1]["media_omitted"], 1)  # big.png
            posts = {p.content: p for p in db.query(Post).all()}
            self.assertEqual(posts["live"].post_status, "published")
            self.assertEqual(posts["queued"].post_status, "draft")
            self.assertFalse(posts["queued"].approved)
            self.assertEqual(db.query(Comment).one().reply_status,
                             "review")
            blobs = {b.key: b for b in db.query(MediaBlob).all()}
            self.assertEqual(len(blobs), 3)
            for key, data in self.media.items():
                if key.endswith("big.png"):
                    continue
                restored = [b for b in blobs.values()
                            if b.key.endswith("/" + key.split("/")[1])]
                self.assertEqual(len(restored), 1, key)
                self.assertEqual(bytes(restored[0].data), data)
                self.assertNotIn("agent_20/", restored[0].key)

            # Re-importing part 1 (opt-in on) dedupes everything.
            with patch.object(features, "IMPORT_MEDIA_MAX_TOTAL_BYTES", CAP):
                again = features.import_workspace(
                    db, user, parts[0], restore_posts=True)
            self.assertEqual(again["posts_created"], 0)
            self.assertEqual(again["posts_deduped"], 2)
            self.assertEqual(again["comments_created"], 0)
            self.assertEqual(again["comments_deduped"], 1)
            self.assertEqual(again["media_deduped"], 1)
            self.assertEqual(db.query(Post).count(), 2)

    def test_default_export_shape_unchanged(self):
        factory = self._factory("src2.db")
        self._seed_source(factory)
        with factory() as db:
            export = features.export_workspace(db, db.get(User, 2))
        self.assertNotIn("media_chunk", export)
        self.assertEqual(export["manifest"]["media_entries"], 4)


if __name__ == "__main__":
    unittest.main()
