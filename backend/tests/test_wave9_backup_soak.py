"""Wave 9 child C: backup/restore drill + load/soak simulation.

Drill: seed a workspace (user, pages, agents, posts, comments, durable
media blobs, a second tenant for isolation), export through the real
``export_workspace`` path to a JSON file, wipe to a brand-new database
with a *different* user id, reconnect the Pages (tokens never travel),
import with ``restore_posts=True``, and verify counts, key fields,
media sha256, key remapping and the media owner gate. Re-importing the
same file must be a no-op. Export+import wall time is the measured
RTO for this fixture size (printed; see docs/BACKUP_RESTORE.md).

Soak: seven simulated autonomous days, three agents/pages, reusing
the e2e simulation's FakeGraph/FakeProvider at the same transport
seams. Each day: cron tick (RSS ingest -> generate -> judge -> queue
-> publish due), a repeat tick (must create/publish nothing), one
audience comment + auto-reply pipeline (rerun must not re-reply).
Asserts no duplicate publishes, buffer refill every day, bounded
memory growth (tracemalloc + ru_maxrss, reported), sane DB row/size
growth. Daily quota rows are reset each simulated midnight.

Media quota: DbMediaStorage at its caps refuses with the clear
413/507 errors, existing bytes stay intact, replacing with smaller
bytes frees quota (honest refusal design; no silent eviction).
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import hashlib
import importlib.util
import json
import random
import resource
import socket
import tempfile
import time
import tracemalloc
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import requests
from cryptography.fernet import Fernet
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend import publishing, workspace_features as features
from backend.engagement.comment_intelligence import pipeline
from backend.integrations.facebook.mcp_client import FacebookMCPClient
from backend.media_engine.storage.base import (
    MediaQuotaExceededError, MediaTooLargeError)
from backend.media_engine.storage.db import DbMediaStorage
from backend.models.agent import Agent
from backend.models.base import Base
from backend.models.comment import Comment
from backend.models.media_blob import MediaBlob
from backend.models.operations import GenerationUsage
from backend.models.page import Page
from backend.models.post import Post
from backend.models.topic import Topic
from backend.models.topic_source import TopicSource
from backend.models.user import User
from backend.models.user_workspace import CaptionStylePreset
from backend.security.crypto import encrypt_token
from backend.workers import tasks
from config.settings import settings

UTC = timezone.utc
REPO = Path(__file__).resolve().parents[2]
SECRET = "EAAB-drill-secret-token"


def _load_e2e():
    spec = importlib.util.spec_from_file_location(
        "wave9_e2e_sim", REPO / "backend/tests/test_e2e_simulation.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _blob(key, owner, data, content_type="image/png"):
    return MediaBlob(key=key, owner_user_id=owner, content_type=content_type,
                     size_bytes=len(data),
                     sha256=hashlib.sha256(data).hexdigest(), data=data)


class BackupRestoreDrillTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _engine(self, name):
        engine = create_engine(f"sqlite:///{Path(self.tmp.name) / name}")
        Base.metadata.create_all(engine)
        self.addCleanup(engine.dispose)
        return engine, sessionmaker(engine, expire_on_commit=False)

    def _seed_source(self, factory):
        self.media = {
            "agent_20/quote.png": b"\x89PNG-quote-" + bytes(range(64)),
            "manual_uploads/user_2/upload.png": b"\x89PNG-upload-" * 8,
            "user_2/misc/notes.bin": b"notes-bytes" * 4,
        }
        with factory() as db:
            db.add_all([
                User(id=2, email="drill@test", password="x", plan="free",
                     timezone="America/New_York", daily_text_limit=7,
                     daily_image_limit=5),
                User(id=3, email="other@test", password="x", plan="free"),
            ])
            db.flush()
            db.add_all([
                Page(id=10, user_id=2, platform="facebook", page_id="111",
                     access_token=SECRET, page_name="Mine",
                     instagram_id="9001", instagram_username="mine.ig"),
                Page(id=11, user_id=2, platform="facebook", page_id="222",
                     access_token=SECRET, page_name="Second"),
                Page(id=12, user_id=3, platform="facebook", page_id="333",
                     access_token="other-secret", page_name="Theirs"),
            ])
            db.flush()
            db.add_all([
                Agent(id=20, user_id=2, page_id=10, name="Alpha",
                      status="active", niche="money", tone="bold",
                      permanent_hashtags=["#MoneyMindset"],
                      preferred_templates=[],
                      posting_schedule={"type": "frequency"}),
                Agent(id=21, user_id=2, page_id=11, name="Beta",
                      status="paused", niche="fitness",
                      preferred_templates=[],
                      posting_schedule={"type": "frequency"}),
                Agent(id=22, user_id=3, page_id=12, name="Theirs",
                      status="active"),
            ])
            db.flush()
            now = datetime.now(UTC)
            db.add_all([
                Post(id=100, agent_id=20, page_id=10, content="live post",
                     post_status="published", approved=True,
                     platform_post_id="fb_100", instagram_media_id="ig_100",
                     instagram_status="published",
                     media_url="/media-files/agent_20/quote.png",
                     published_time=now - timedelta(days=1),
                     generation_key="20:10:slot-a"),
                Post(id=101, agent_id=20, page_id=10, content="queued post",
                     post_status="scheduled", approved=True,
                     scheduled_time=now + timedelta(hours=3),
                     generation_key="20:10:slot-b"),
                Post(id=102, agent_id=21, page_id=11, content="draft post",
                     post_status="draft"),
                Post(id=103, agent_id=21, page_id=11, content="failed post",
                     post_status="failed", error_message="Meta said no"),
                Post(id=104, agent_id=22, page_id=12, content="their post",
                     post_status="published", platform_post_id="fb_theirs"),
            ])
            db.flush()
            db.add_all([
                Comment(id=200, post_id=100, comment_id="c-1", author="Fan",
                        content="Great, how?", reply_status="replied",
                        suggested_reply="Like this.", platform_reply_id="r-1",
                        like_count=4),
                Comment(id=201, post_id=100, comment_id="c-2", author="Fan2",
                        content="When is next?", reply_status="pending",
                        suggested_reply="Tuesday."),
                Comment(id=202, post_id=100, comment_id="c-3", author="Spam",
                        content="free crypto", reply_status="skipped",
                        category="spam"),
                Comment(id=203, post_id=104, comment_id="c-theirs",
                        content="their comment", reply_status="pending"),
            ])
            for key, data in self.media.items():
                db.add(_blob(key, 2, data))
            db.add(_blob("agent_22/theirs.png", 3, b"their-bytes"))
            db.add(CaptionStylePreset(user_id=2, name="Mine",
                                      override={"fill": "#FFE500"}))
            db.commit()

    def test_drill_export_wipe_import_integrity_and_rto(self):
        _engine, factory = self._engine("source.db")
        self._seed_source(factory)

        started = time.perf_counter()
        with factory() as db:
            export = features.export_workspace(db, db.get(User, 2))
        export_path = Path(self.tmp.name) / "backup.json"
        export_path.write_text(json.dumps(export))
        blob = export_path.read_text()
        self.assertNotIn(SECRET, blob)
        self.assertNotIn("access_token", blob)
        self.assertNotIn("Theirs", blob)       # other tenant isolated
        self.assertNotIn("their-bytes", blob)
        self.assertEqual(export["manifest"], {
            "agents": 2, "pages": 2, "posts": 4, "comments": 3,
            "keyword_actions": 0, "topic_sources": 0,
            # Wave 88 sections (empty in this fixture).
            "content_series": 0, "content_ideas": 0,
            "template_preferences": 0, "user_template_styles": 0,
            "topics": 0, "media_pool_items": 0, "media_assets": 0,
            "media_entries": 3,
            "media_bytes_included": sum(len(d) for d in self.media.values()),
            "media_omitted": 0,
            "note": export["manifest"]["note"]})
        self.assertTrue(all(e["data_b64"] for e in export["media"]))

        # Wipe: fresh DB, new user id 7, Pages reconnected (new tokens).
        _e2, fresh = self._engine("fresh.db")
        with fresh() as db:
            db.add(User(id=7, email="drill@test", password="x", plan="free"))
            db.flush()
            db.add_all([
                Page(id=1, user_id=7, platform="facebook", page_id="111",
                     access_token="new-token", page_name="Mine"),
                Page(id=2, user_id=7, platform="facebook", page_id="222",
                     access_token="new-token", page_name="Second"),
            ])
            db.commit()
            payload = json.loads(export_path.read_text())
            result = features.import_workspace(
                db, db.get(User, 7), payload, restore_posts=True)
        rto = time.perf_counter() - started
        print(f"\n[wave9 drill] export+wipe+import RTO {rto:.2f}s, "
              f"backup file {export_path.stat().st_size} bytes, "
              f"result agents={result['agents_created']} "
              f"posts={result['posts_created']} "
              f"comments={result['comments_created']} "
              f"media={result['media_restored']}")
        self.assertLess(rto, 30)
        self.assertEqual(
            (result["agents_created"], result["posts_created"],
             result["comments_created"], result["media_restored"]),
            (2, 4, 3, 3), result)

        with fresh() as db:
            user = db.get(User, 7)
            self.assertEqual(user.timezone, "America/New_York")
            agents = {a.name: a for a in db.query(Agent).all()}
            self.assertEqual(set(agents), {"Alpha", "Beta"})
            self.assertTrue(all(a.status == "paused"
                                for a in agents.values()))
            self.assertEqual(agents["Alpha"].permanent_hashtags,
                             ["#MoneyMindset"])
            self.assertEqual(agents["Alpha"].page_id, 1)  # re-linked
            self.assertEqual(
                db.query(CaptionStylePreset).filter_by(user_id=7).count(), 1)

            posts = {p.content: p for p in db.query(Post).all()}
            self.assertEqual(len(posts), 4)
            live = posts["live post"]
            self.assertEqual(
                (live.post_status, live.platform_post_id,
                 live.instagram_media_id),
                ("published", "fb_100", "ig_100"))
            # Media URL remapped to the new agent id, bytes identical.
            new_key = f"agent_{agents['Alpha'].id}/quote.png"
            self.assertEqual(live.media_url, f"/media-files/{new_key}")
            # Scheduled queue demoted: a restore never re-fires it.
            queued = posts["queued post"]
            self.assertEqual((queued.post_status, queued.approved),
                             ("draft", False))
            self.assertEqual(posts["draft post"].post_status, "draft")
            self.assertEqual(posts["failed post"].error_message,
                             "Meta said no")

            comments = {c.comment_id: c for c in db.query(Comment).all()}
            self.assertEqual(set(comments), {"c-1", "c-2", "c-3"})
            self.assertEqual(comments["c-1"].reply_status, "replied")
            self.assertEqual(comments["c-1"].platform_reply_id, "r-1")
            self.assertEqual(comments["c-2"].reply_status, "review")
            self.assertEqual(comments["c-3"].reply_status, "skipped")
            self.assertTrue(all(c.post_id == live.id
                                for c in comments.values()))

            blobs = {b.key: b for b in db.query(MediaBlob).all()}
            self.assertEqual(set(blobs), {
                new_key, "manual_uploads/user_7/upload.png",
                "user_7/misc/notes.bin"})
            originals = {hashlib.sha256(d).hexdigest()
                         for d in self.media.values()}
            self.assertEqual({b.sha256 for b in blobs.values()}, originals)
            for row in blobs.values():
                self.assertEqual(row.owner_user_id, 7)
                self.assertEqual(
                    hashlib.sha256(bytes(row.data)).hexdigest(), row.sha256)
            # Restored keys pass the real serving owner gate for user 7.
            from backend.security.media import check_media_owner
            for key in blobs:
                check_media_owner(db, key, 7)

            # Idempotent re-import: nothing doubles.
            again = features.import_workspace(
                db, db.get(User, 7), json.loads(export_path.read_text()),
                restore_posts=True)
            self.assertEqual(
                (again["agents_created"], again["posts_created"],
                 again["comments_created"]), (0, 0, 0), again)
            self.assertEqual(db.query(Post).count(), 4)
            self.assertEqual(db.query(Comment).count(), 3)
            self.assertEqual(db.query(MediaBlob).count(), 3)

    def test_restore_posts_off_by_default_media_still_restores(self):
        _e, factory = self._engine("source2.db")
        self._seed_source(factory)
        with factory() as db:
            export = features.export_workspace(db, db.get(User, 2))
        _e2, fresh = self._engine("fresh2.db")
        with fresh() as db:
            db.add(User(id=7, email="d@test", password="x", plan="free"))
            db.flush()
            db.add(Page(id=1, user_id=7, platform="facebook", page_id="111",
                        access_token="t", page_name="Mine"))
            db.add(Page(id=2, user_id=7, platform="facebook", page_id="222",
                        access_token="t", page_name="Second"))
            db.commit()
            result = features.import_workspace(db, db.get(User, 7), export)
            self.assertEqual(result["posts_created"], 0)
            self.assertEqual(result["media_restored"], 3)
            self.assertEqual(db.query(Post).count(), 0)
            self.assertEqual(db.query(MediaBlob).count(), 3)

    def test_media_export_cap_manifest_and_import_guards(self):
        _e, factory = self._engine("cap.db")
        with factory() as db:
            db.add(User(id=2, email="c@test", password="x", plan="free"))
            db.flush()
            db.add(Page(id=10, user_id=2, platform="facebook", page_id="111",
                        access_token="t", page_name="Mine"))
            db.flush()
            db.add(Agent(id=20, user_id=2, page_id=10, name="Alpha",
                         status="paused", preferred_templates=[]))
            db.flush()
            db.add(_blob("agent_20/a.png", 2, b"a" * 100))
            db.add(_blob("agent_20/b.png", 2, b"b" * 3000))
            db.add(_blob("agent_20/c.png", 2, b"c" * 5000))
            db.commit()
            with patch.object(features, "EXPORT_MEDIA_MAX_TOTAL_BYTES", 4096):
                export = features.export_workspace(db, db.get(User, 2))
        by_key = {e["key"]: e for e in export["media"]}
        self.assertTrue(by_key["agent_20/a.png"]["data_b64"])
        self.assertTrue(by_key["agent_20/b.png"]["data_b64"])
        omitted = by_key["agent_20/c.png"]
        self.assertIsNone(omitted["data_b64"])
        self.assertIn("export media cap", omitted["omitted_reason"])
        self.assertEqual(omitted["sha256"],
                         hashlib.sha256(b"c" * 5000).hexdigest())
        self.assertEqual(export["manifest"]["media_omitted"], 1)

        # Tampered bytes (sha mismatch) and unowned-agent media skip;
        # pre-existing different bytes are never overwritten.
        _e2, fresh = self._engine("cap-fresh.db")
        with fresh() as db:
            db.add(User(id=7, email="c@test", password="x", plan="free"))
            db.flush()
            db.add(Page(id=1, user_id=7, platform="facebook", page_id="111",
                        access_token="t", page_name="Mine"))
            db.commit()
            payload = json.loads(json.dumps(export))
            payload["media"][0]["sha256"] = "0" * 64  # tamper a.png
            payload["media"].append({
                "key": "agent_999/ghost.png", "content_type": "image/png",
                "size_bytes": 3,
                "sha256": hashlib.sha256(b"gho").hexdigest(),
                "data_b64": "Z2hv", "omitted_reason": None})
            result = features.import_workspace(db, db.get(User, 7), payload)
            self.assertEqual(result["media_restored"], 1, result)  # b only
            self.assertGreaterEqual(result["media_skipped"], 3)
            joined = " ".join(result["warnings"])
            self.assertIn("sha256 mismatch", joined)
            self.assertIn("ownership cannot be proven", joined)
            keys = [b.key for b in db.query(MediaBlob).all()]
            self.assertEqual(len(keys), 1)
            self.assertTrue(keys[0].endswith("/b.png"))
            # Now plant different bytes at b's key and re-import clean
            # export: overwrite must be refused, planted bytes intact.
            row = db.query(MediaBlob).one()
            row.data, row.size_bytes = b"planted", 7
            row.sha256 = hashlib.sha256(b"planted").hexdigest()
            db.commit()
            result2 = features.import_workspace(
                db, db.get(User, 7), json.loads(json.dumps(export)))
            self.assertIn("never overwrites", " ".join(result2["warnings"]))
            planted = (db.query(MediaBlob)
                       .filter(MediaBlob.key.like("%/b.png")).one())
            self.assertEqual(bytes(planted.data), b"planted")


class MediaQuotaAtCapTests(unittest.TestCase):
    def test_cap_refusal_is_clear_and_non_destructive(self):
        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(engine)
        self.addCleanup(engine.dispose)
        factory = sessionmaker(bind=engine)
        store = DbMediaStorage(factory, max_file_bytes=1000,
                               max_total_bytes=200, max_owner_bytes=120)
        store.put_bytes(key="manual_uploads/user_7/a.png", data=b"a" * 120,
                        content_type="image/png")  # exactly at owner cap
        with self.assertRaises(MediaQuotaExceededError) as ctx:
            store.put_bytes(key="manual_uploads/user_7/b.png",
                            data=b"b" * 1, content_type="image/png")
        self.assertEqual(ctx.exception.status_code, 507)
        self.assertIn("MEDIA_DB_MAX_OWNER_BYTES", str(ctx.exception))
        # No corruption, no silent eviction of the oldest file.
        self.assertEqual(store.get_bytes(key="manual_uploads/user_7/a.png"),
                         (b"a" * 120, "image/png"))
        self.assertEqual(store.total_bytes(), 120)
        with self.assertRaises(MediaTooLargeError) as ctx:
            store.put_bytes(key="manual_uploads/user_7/big.mp4",
                            data=b"x" * 1001, content_type="video/mp4")
        self.assertEqual(ctx.exception.status_code, 413)
        # Total cap bites a different owner; shrinking frees quota.
        with self.assertRaises(MediaQuotaExceededError):
            store.put_bytes(key="manual_uploads/user_8/c.png",
                            data=b"c" * 81, content_type="image/png")
        store.put_bytes(key="manual_uploads/user_7/a.png", data=b"a" * 10,
                        content_type="image/png")
        store.put_bytes(key="manual_uploads/user_7/b.png", data=b"b" * 50,
                        content_type="image/png")
        self.assertEqual(store.total_bytes(), 60)


class SevenDaySoakTests(unittest.TestCase):
    def setUp(self):
        e2e = _load_e2e()
        self.graph = e2e.FakeGraph()
        self.provider = e2e.FakeProvider()
        self._feed_xml = e2e._feed_xml
        self._FakeResponse = e2e._FakeResponse
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        rng_state = random.getstate()
        random.seed(20261220)
        self.addCleanup(random.setstate, rng_state)
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.addCleanup(self.engine.dispose)
        self.factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.now = datetime.now(UTC).replace(second=0, microsecond=0)
        self.slots: list[datetime] = []
        self.dispatched: list[int] = []
        self.feed_calls: dict[str, int] = {}
        with self.factory() as db:
            db.add(User(id=1, email="soak@local", password="x" * 12,
                        timezone="UTC", daily_text_limit=30,
                        daily_image_limit=30))
            db.flush()
            for i in (1, 2, 3):
                db.add(Page(id=i, user_id=1, platform="facebook",
                            page_id=f"100{i}", page_name=f"Page {i}",
                            access_token="placeholder"))
            db.flush()
            for i in (1, 2, 3):
                db.add(Agent(
                    id=i, user_id=1, page_id=i, name=f"Agent{i}",
                    status="active", content_mix={"text": 100},
                    guardrails={}, hashtags_per_post=2,
                    story_enabled=False, instagram_crosspost_enabled=False,
                    auto_reply_enabled=True, max_replies_per_hour=50,
                    auto_reply_rules={"enabled": True,
                                      "categories": ["positive", "question"],
                                      "min_confidence": 0.5}))
                db.add(TopicSource(agent_id=i, kind="rss",
                                   config={"url": f"https://feeds.fake/{i}.xml"},
                                   enabled=True))
            db.commit()
        self._install_fakes()

    def _install_fakes(self):
        graph, factory = self.graph, self.factory

        def fake_safe_get(url, **kwargs):
            batch = self.feed_calls.get(url, 0) + 1
            self.feed_calls[url] = batch
            # Diverse headlines: near-identical ones get bundled into
            # a single post by claim_and_bundle_latest (by design).
            subjects = [
                "Solar storms light up northern skies",
                "Ocean robots map deep coral gardens",
                "City libraries lend tools and seeds",
                "Mountain trails reopen after winter repairs",
                "Bakery ovens bake sourdough at dawn",
                "River ferries carry commuters across town",
                "Desert telescopes photograph distant nebulae",
                "Coral nurseries shelter young reef fish",
            ]
            items = [(f"{subjects[(batch + n) % len(subjects)]} "
                      f"in edition {batch} part {n}",
                      # Distinct paths: fragment-only links canonicalize
                      # to one URL and dedupe to a single topic.
                      f"{url}/{batch}-{n}") for n in range(6)]
            return self._FakeResponse({}, content=self._feed_xml(items))

        def fake_dispatch(post_id: int) -> bool:
            self.dispatched.append(post_id)
            publishing.publish_prepared_post(post_id)
            return True

        async def fake_mcp(client, tool, arguments=None):
            return await graph.mcp_call(client._cfg.page_id, tool,
                                        arguments or {})

        def no_socket(*args, **kwargs):
            raise AssertionError("network access attempted in soak")

        patchers = [
            patch.object(settings, "media_local_dir", self.tmp.name),
            patch.object(settings, "media_storage", "local"),
            patch.object(settings, "celery_always_eager", True),
            patch.object(settings, "require_human_approval", False),
            patch.object(settings, "token_encryption_key",
                         Fernet.generate_key().decode()),
            patch("backend.orchestrator.approval._settings_file",
                  lambda: Path(self.tmp.name) / "no-settings.json"),
            patch("backend.db.session.SessionLocal", factory),
            patch.object(tasks, "SessionLocal", factory),
            patch.object(publishing, "SessionLocal", factory),
            patch.object(pipeline, "SessionLocal", factory),
            patch("backend.analytics.collector.SessionLocal", factory),
            patch("backend.content_engine.engine.SessionLocal", factory),
            patch("backend.media_engine.engine.SessionLocal", factory),
            patch.object(tasks, "compute_next_slots",
                         lambda cfg, now_utc, horizon_hours: list(self.slots)),
            patch.object(publishing, "dispatch_post", fake_dispatch),
            patch.object(FacebookMCPClient, "_call_tool", fake_mcp),
            patch.object(requests, "post",
                         lambda url, **kw: graph.http("POST", url, **kw)),
            patch.object(requests, "get",
                         lambda url, **kw: graph.http("GET", url, **kw)),
            patch.object(requests, "request",
                         lambda m, url, **kw: graph.http(m, url, **kw)),
            patch("backend.topics.rss.safe_get", fake_safe_get),
            patch("backend.user_ai.build_provider_for_user",
                  return_value=self.provider),
            patch.object(socket, "create_connection", no_socket),
        ]
        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)
        with factory() as db:
            for page in db.query(Page).all():
                page.access_token = encrypt_token(f"fake-token-{page.id}")
            db.commit()

    def test_seven_day_autonomous_soak(self):
        base = self.now - timedelta(days=8)
        buffer_slot = self.now + timedelta(hours=2)
        ticks = 0
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        mem_after_day0 = rss_after_day0 = None
        for day in range(7):
            # Simulated midnight: daily quota counters reset.
            with self.factory() as db:
                db.query(GenerationUsage).delete()
                db.commit()
            self.slots = [base + timedelta(days=day, hours=h)
                          for h in (9, 13, 17)] + [buffer_slot]
            tick = tasks.scheduler_tick(user_id=1)
            ticks += 1
            self.assertTrue(tick["ok"], tick)
            # Buffer refills: new posts every day (12 on day 0 incl.
            # the future buffer slot, 9/day after), buffer stays full.
            self.assertEqual(tick["ensured"]["created"],
                             12 if day == 0 else 9, (day, tick))
            self.assertEqual(tick["ensured"]["generation_errors"], 0)
            with self.factory() as db:
                for agent_id in (1, 2, 3):
                    scheduled = (db.query(Post)
                                 .filter_by(agent_id=agent_id,
                                            post_status="scheduled").count())
                    self.assertEqual(scheduled, 1, (day, agent_id))
            # Repeat tick, same slots/feeds: zero duplicates.
            fb_before = self.graph.count("fb-post")
            again = tasks.scheduler_tick(user_id=1)
            ticks += 1
            self.assertEqual(again["ensured"]["created"], 0, (day, again))
            self.assertEqual(self.graph.count("fb-post"), fb_before)
            # One audience comment/day on agent 1's newest post.
            with self.factory() as db:
                latest = (db.query(Post)
                          .filter_by(agent_id=1, post_status="published")
                          .order_by(Post.id.desc()).first())
                fb_id = latest.platform_post_id
            self.graph.seed_comment(
                fb_id, f"soak-c-{day}",
                "Great update, thank you! How did you measure the "
                "42 sites?")
            run = pipeline.run_comment_pipeline_for_agent(agent_id=1)
            self.assertEqual((run.fetched, run.replied), (1, 1), (day, run))
            rerun = pipeline.run_comment_pipeline_for_agent(agent_id=1)
            self.assertEqual((rerun.fetched, rerun.replied), (0, 0))
            if day == 0:  # warm-up done; measure growth from here
                mem_after_day0 = tracemalloc.get_traced_memory()[0]
                rss_after_day0 = resource.getrusage(
                    resource.RUSAGE_SELF).ru_maxrss

        current, peak = tracemalloc.get_traced_memory()
        rss_now = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        with self.factory() as db:
            posts = db.query(Post).all()
            published = [p for p in posts if p.post_status == "published"]
            scheduled = [p for p in posts if p.post_status == "scheduled"]
            topics = db.query(Topic).count()
            comments = db.query(Comment).count()
            page_size = db.execute(text("PRAGMA page_size")).scalar()
            page_count = db.execute(text("PRAGMA page_count")).scalar()
            gen_keys = [p.generation_key for p in posts if p.generation_key]
            platform_ids = [p.platform_post_id for p in published]
        db_bytes = int(page_size) * int(page_count)
        print(f"\n[wave9 soak] ticks={ticks} posts={len(posts)} "
              f"published={len(published)} buffer_scheduled={len(scheduled)} "
              f"topics={topics} comments={comments} "
              f"replies={len(self.graph.replies)} "
              f"db_bytes={db_bytes} "
              f"tracemalloc_growth={(current - mem_after_day0) / 1048576:.2f}MiB "
              f"tracemalloc_peak={peak / 1048576:.2f}MiB "
              f"rss_growth_kb={rss_now - rss_after_day0}")
        # 3 agents x (3 due/day x 7 + 1 buffer) = 66; 63 published.
        self.assertEqual((len(posts), len(published), len(scheduled)),
                         (66, 63, 3))
        self.assertEqual(self.graph.count("fb-post"), 63)
        self.assertEqual(len(platform_ids), len(set(platform_ids)))
        self.assertEqual(len(gen_keys), len(set(gen_keys)))
        self.assertEqual(len(self.dispatched), 63)
        self.assertEqual(comments, 7)
        self.assertEqual(len(self.graph.replies), 7)
        # Row growth sane: topics only from the fake feeds (<=4/agent/
        # tick-fetch), DB stays small for a week of text posts.
        self.assertLessEqual(topics, 3 * 6 * 14)
        self.assertLess(db_bytes, 20 * 1024 * 1024)
        # Memory growth bounded after warm-up (generous, non-flaky).
        self.assertLess(current - mem_after_day0, 32 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
