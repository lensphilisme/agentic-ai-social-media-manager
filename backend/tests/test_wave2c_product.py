"""Wave 2C product fixes: quota, influencer ownership, page disconnect,
upload cap, IG crosspost, font-add, long-to-shorts ownership."""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from cryptography.fernet import Fernet
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.models.agent import Agent
from backend.models.ai_video_job import AiVideoJob
from backend.models.base import Base
from backend.models.caption_job import CaptionJob
from backend.models.operations import GenerationUsage, Job
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.security.crypto import encrypt_token
from config.settings import settings

settings.token_encryption_key = Fernet.generate_key().decode()


def req(user):
    return SimpleNamespace(state=SimpleNamespace(user=user), headers={}, method="POST")


class Wave2CBase(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False, expire_on_commit=False)
        self.db = self.sessions()
        self.admin = User(id=1, email="a@test", password="x", plan="admin", daily_text_limit=5, daily_image_limit=5)
        self.user = User(id=2, email="u@test", password="x", plan="free", daily_text_limit=5, daily_image_limit=5)
        self.other = User(id=3, email="o@test", password="x", plan="free")
        self.db.add_all([self.admin, self.user, self.other])
        self.db.flush()
        self.page = Page(id=10, user_id=2, platform="facebook", page_id="111",
                         access_token=encrypt_token("tok"), page_name="Mine",
                         instagram_id="9001", instagram_username="mine.ig")
        self.other_page = Page(id=11, user_id=3, platform="facebook", page_id="222",
                               access_token=encrypt_token("tok2"), page_name="Theirs")
        self.db.add_all([self.page, self.other_page])
        self.db.flush()
        self.agent = Agent(id=20, user_id=2, page_id=10, name="Mine", status="active",
                           instagram_crosspost_enabled=None)
        self.other_agent = Agent(id=21, user_id=3, page_id=11, name="Theirs", status="active")
        self.db.add_all([self.agent, self.other_agent])
        self.db.commit()
        self.patches = [
            patch("backend.db.session.SessionLocal", self.sessions),
            patch("backend.api.routes.captions.SessionLocal", self.sessions),
            # Wave 105: transcribe/burn-in now call recover_stale_burning
            # in captions.service, which binds its own SessionLocal —
            # patch every binding the captions code can reach.
            patch("backend.captions.service.SessionLocal", self.sessions),
            patch("backend.api.routes.gateway.SessionLocal", self.sessions),
            patch("backend.publishing.SessionLocal", self.sessions),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.db.close()
        self.engine.dispose()


class QuotaTests(Wave2CBase):
    def test_non_admin_cannot_raise_limits_but_can_lower(self):
        from backend.api.routes.account import SettingsRequest, update_settings

        self.db.info["tenant_id"] = 2
        with self.assertRaises(HTTPException) as ctx:
            update_settings(SettingsRequest(timezone="UTC", daily_text_limit=999, daily_image_limit=5), db=self.db)
        self.assertEqual(ctx.exception.status_code, 403)
        update_settings(SettingsRequest(timezone="UTC", daily_text_limit=2, daily_image_limit=5), db=self.db)
        self.assertEqual(self.db.get(User, 2).daily_text_limit, 2)
        self.db.info["tenant_id"] = 1
        update_settings(SettingsRequest(timezone="UTC", daily_text_limit=999, daily_image_limit=5), db=self.db)
        self.assertEqual(self.db.get(User, 1).daily_text_limit, 999)

    def test_ai_video_enqueue_reserves_and_concurrency(self):
        from backend.api.routes.manual import AiVideoJobRequest, manual_ai_video_enqueue

        payload = AiVideoJobRequest(agent_id=20, prompt="hi", video_template="x")
        with patch("backend.video_pipeline.ai_video.list_providers", return_value={"fal": object}), \
             patch("backend.video_pipeline.ai_video.get_provider", return_value=object()), \
             patch("backend.api.routes.manual._dispatch_ai_video_job") as task:
            out = manual_ai_video_enqueue(payload, req(self.user), db=self.db)
            self.assertTrue(out["ok"])
            task.assert_called_once()
            usage = self.db.query(GenerationUsage).filter_by(user_id=2, kind="image").one()
            self.assertEqual(usage.count, 1)
            # Fill concurrency (default cap 2): one pending from above + one more.
            self.db.add(AiVideoJob(user_id=2, agent_id=20, status="running"))
            self.db.commit()
            with self.assertRaises(HTTPException) as ctx:
                manual_ai_video_enqueue(payload, req(self.user), db=self.db)
            self.assertEqual(ctx.exception.status_code, 429)

    def test_captions_quota_and_burn_in(self):
        from backend.api.routes.captions import BurnInRequest, TranscribeRequest, burn_in, transcribe

        job = CaptionJob(id=50, user_id=2, source_path="/tmp/x.mp4", status="done")
        self.db.add(job)
        self.db.commit()
        self.user.daily_text_limit = 0
        self.db.commit()
        with self.assertRaises(HTTPException) as ctx:
            transcribe(TranscribeRequest(source_path="/tmp/x.mp4"), req(self.user))
        self.assertEqual(ctx.exception.status_code, 429)
        with self.assertRaises(HTTPException):
            burn_in(50, BurnInRequest(), req(self.user))

    def test_gateway_media_quota(self):
        from backend.api.routes.gateway import MediaBody, request_media

        self.user.daily_image_limit = 0
        self.db.commit()
        with self.assertRaises(HTTPException) as ctx:
            request_media(MediaBody(kind="image", prompt="cat"), req(self.user))
        self.assertEqual(ctx.exception.status_code, 429)

    def test_long_to_shorts_quota_concurrency_ownership(self):
        from backend.video_pipeline.job_tracking import (
            enqueue_long_to_shorts, owned_long_to_shorts_job)

        payload = {"source_url": None, "source_path": "/tmp/long.mp4",
                   "own_or_licensed": True, "topic": None, "top_n": 3}
        with patch("backend.video_pipeline.tasks.long_to_shorts_task") as task, \
             patch("backend.workers.celery_app.celery_app") as celery:
            celery.AsyncResult.return_value = SimpleNamespace(
                state="SUCCESS", ready=lambda: True, successful=lambda: True,
                result={"ok": True, "clips": []})
            job = enqueue_long_to_shorts(self.db, user_id=2, payload=payload)
            self.assertEqual(job.user_id, 2)
            self.assertEqual(job.status, "done")
            task.apply_async.assert_called_once()
            self.assertEqual(task.apply_async.call_args.kwargs["task_id"], job.id)
            # Owner forced through enqueue so clips are owner-namespaced
            # even though the caller payload omitted user_id.
            self.assertEqual(
                task.apply_async.call_args.kwargs["kwargs"]["user_id"], 2)
            with self.assertRaises(HTTPException) as ctx:
                owned_long_to_shorts_job(self.db, task_id=job.id, user_id=3)
            self.assertEqual(ctx.exception.status_code, 404)
            usage = self.db.query(GenerationUsage).filter_by(user_id=2, kind="image").one()
            self.assertEqual(usage.count, 1)


class InfluencerOwnershipTests(Wave2CBase):
    def test_non_admin_own_crud_other_404(self):
        from backend.api.routes.influencers import (
            create_influencer, delete_influencer, get_influencer, update_influencer)
        from backend.api.schemas.influencer import InfluencerCreateRequest, InfluencerUpdateRequest

        created = create_influencer(
            InfluencerCreateRequest(user_id=2, name="New", page_ids=[10]), req(self.user), db=self.db)
        self.assertEqual(created.instagram_crosspost_enabled, True)  # new = ON
        updated = update_influencer(20, InfluencerUpdateRequest(name="Renamed"), req(self.user), db=self.db)
        self.assertEqual(updated.name, "Renamed")
        with self.assertRaises(HTTPException) as ctx:
            get_influencer(21, req(self.user), db=self.db)
        self.assertEqual(ctx.exception.status_code, 404)
        with self.assertRaises(HTTPException):
            update_influencer(21, InfluencerUpdateRequest(name="Hijack"), req(self.user), db=self.db)
        with self.assertRaises(HTTPException):
            delete_influencer(21, req(self.user), db=self.db)
        self.assertTrue(delete_influencer(created.id, req(self.user), db=self.db)["ok"])


class PageDisconnectTests(Wave2CBase):
    def test_disconnect_deletes_token_pauses_cancels(self):
        from backend.api.routes.pages import disconnect_page

        self.agent.pages = [self.page]
        self.db.add_all([
            Post(id=30, agent_id=20, page_id=10, content="queued", post_status="queued", approved=True),
            Post(id=31, agent_id=20, page_id=10, content="sched", post_status="scheduled", approved=True),
            Post(id=32, agent_id=20, page_id=10, content="live", post_status="published"),
        ])
        self.db.commit()
        self.db.info["tenant_id"] = 2
        out = disconnect_page(10, db=self.db)
        self.assertEqual(out["agents_paused"], 1)
        self.assertEqual(out["posts_cancelled"], 2)
        page = self.db.get(Page, 10)
        self.assertEqual(page.access_token, "")
        self.assertIsNone(page.instagram_id)
        self.assertEqual(self.db.get(Agent, 20).status, "paused")
        self.assertEqual(self.db.get(Post, 30).post_status, "canceled")
        self.assertEqual(self.db.get(Post, 32).post_status, "published")
        with self.assertRaises(HTTPException) as ctx:
            disconnect_page(11, db=self.db)
        self.assertEqual(ctx.exception.status_code, 404)


class UploadCapTests(Wave2CBase):
    def test_caps_aligned_16mb(self):
        from backend.api.routes.captions import MAX_UPLOAD_BYTES as cap_cap
        from backend.api.routes.manual import MAX_UPLOAD_BYTES as man_cap

        for cap in (cap_cap, man_cap):
            self.assertLessEqual(cap, 16 * 1024 * 1024)
            self.assertGreater(cap, 15 * 1024 * 1024)


class InstagramTests(Wave2CBase):
    def _client(self, get):
        from backend.integrations.instagram import InstagramClient

        return InstagramClient(self.page, http_post=MagicMock(), http_get=get, sleep=lambda s: None)

    def test_wait_finished_http_4xx_fails_fast(self):
        from backend.integrations.instagram import InstagramPublishError

        calls = []
        def get(url, params=None, **kw):
            calls.append(url)
            return SimpleNamespace(status_code=403, json=lambda: {"error": {"code": 10}})

        with self.assertRaises(InstagramPublishError) as ctx:
            self._client(get)._wait_finished("c1")
        self.assertIn("403", str(ctx.exception))
        self.assertEqual(len(calls), 1)  # no polling to timeout

    def test_caption_truncation_surfaced(self):
        from backend.integrations.instagram import InstagramClient

        def post(url, data=None, files=None, **kw):
            return SimpleNamespace(status_code=200, json=lambda: {"id": "x1"})
        def get(url, params=None, **kw):
            if (params or {}).get("fields") == "images":
                return SimpleNamespace(status_code=200, json=lambda: {"images": [{"source": "https://cdn/i.jpg"}]})
            return SimpleNamespace(status_code=200, json=lambda: {"status_code": "FINISHED"})

        client = InstagramClient(self.page, http_post=post, http_get=get, sleep=lambda s: None)
        result = client.publish_feed(media_urls=["https://example.com/p.jpg"], caption="x" * 3000)
        self.assertTrue(result["caption_truncated"])

    def _publish(self, toggle):
        from backend import publishing

        self.agent.instagram_crosspost_enabled = toggle
        self.agent.status = "active"
        post = Post(id=40, agent_id=20, page_id=10, content="y" * 3000,
                    media_urls=["https://example.com/p.jpg"],
                    post_status="queued", approved=True)
        self.db.add(post)
        self.db.commit()
        fb = MagicMock()
        fb.post_image_to_facebook = AsyncMock(return_value={"id": "fb-1"})
        ig = MagicMock()
        ig.publish_feed.return_value = {"id": "ig-9", "kind": "image", "caption_truncated": True}
        with patch.object(publishing, "build_facebook_mcp_client", return_value=fb), \
             patch("backend.integrations.instagram.InstagramClient", return_value=ig):
            out = publishing.publish_prepared_post(40)
        self.db.expire_all()
        return out, self.db.get(Post, 40), ig

    def test_existing_agent_null_toggle_skips_and_persists(self):
        out, post, ig = self._publish(None)
        ig.publish_feed.assert_not_called()
        self.assertEqual(post.instagram_status, "skipped")
        self.assertIsNone(post.instagram_media_id)

    def test_explicit_on_persists_media_id_status_truncation(self):
        out, post, ig = self._publish(True)
        ig.publish_feed.assert_called_once()
        self.assertEqual(post.instagram_media_id, "ig-9")
        self.assertEqual(post.instagram_status, "published")
        self.assertTrue(post.instagram_caption_truncated)
        self.assertIn("truncated", post.error_message)


class FontTests(Wave2CBase):
    def test_add_font_admin_only(self):
        from backend.api.routes.captions import AddFontRequest, add_caption_font

        with self.assertRaises(HTTPException) as ctx:
            add_caption_font(AddFontRequest(name="Bebas Neue"), req(self.user))
        self.assertEqual(ctx.exception.status_code, 403)

    def test_filename_basename_and_size_cap(self):
        from backend.captions.fonts import MAX_FONT_BYTES, _validate_font_filename, add_google_font

        for bad in ("../evil.ttf", "sub/evil.ttf", "evil.exe", "..\\evil.ttf", ""):
            with self.assertRaises(ValueError):
                _validate_font_filename(bad)
        self.assertEqual(_validate_font_filename("BebasNeue-Regular.ttf"), "BebasNeue-Regular.ttf")

        metadata = b'license: "OFL"\nfonts { filename: "../evil.ttf" name: "Evil" style: "normal" weight: 400 }'
        with self.assertRaises(ValueError):
            add_google_font("Evil Font XYZ", http_get=lambda url: metadata)
        metadata = b'license: "OFL"\nfonts { filename: "Big-Regular.ttf" name: "Big" style: "normal" weight: 400 }'
        def get(url):
            return metadata if url.endswith("METADATA.pb") else b"\x00\x01\x00\x00" + b"x" * MAX_FONT_BYTES
        with self.assertRaises(ValueError) as ctx:
            add_google_font("Big Font XYZ", http_get=get)
        self.assertIn("cap", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
