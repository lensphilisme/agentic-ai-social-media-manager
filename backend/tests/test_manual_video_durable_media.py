"""Studio-manual AI-video durable media + carousel missing-slide guard.

Manual renders used to stamp the absolute ephemeral ``video_path``
onto the draft Post (Facebook file_url, Instagram unsignable, dead
after a redeploy). Stamping now ingests through the same
``store_rendered_video`` helper as the autonomous wire; the job row /
preview payload prefer the durable ``/media-files/...`` path; and
publishing a saved carousel draft whose slide file is gone fails
clearly before anything is queued.
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/test_manual_video_durable.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.manual import service as manual_service
from backend.manual.video_service import _stamp_video_post
from backend.media_engine.storage.base import MediaQuotaExceededError
from backend.models.agent import Agent
from backend.models.ai_video_job import AiVideoJob
from backend.models.base import Base
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from config.settings import settings


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._old_media = settings.media_local_dir
        settings.media_local_dir = self.tmp.name
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        with self.sessions() as db:
            db.add(User(id=1, email="one@test.local", password="x",
                        plan="admin"))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="one",
                        access_token="x"))
            db.flush()
            db.add(Agent(id=3, user_id=1, page_id=1, name="Anna",
                         description="space", niche="space"))
            db.commit()

    def tearDown(self):
        settings.media_local_dir = self._old_media
        self.engine.dispose()
        self.tmp.cleanup()

    def _video_file(self) -> str:
        path = Path(self.tmp.name) / "video_generate" / "abc" / "video.mp4"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"fake-mp4-bytes")
        return str(path)


class StampVideoPostTests(_Base):
    def test_stamp_ingests_to_agent_owned_media_files(self):
        stored = {}

        def put_bytes(*, key, data, content_type):
            stored.update(key=key, data=data, content_type=content_type)
            return f"/media-files/{key}"

        fake = SimpleNamespace(put_bytes=put_bytes)
        with self.sessions() as db, patch(
                "backend.media_engine.storage.get_media_storage",
                return_value=fake):
            post = _stamp_video_post(
                db=db, agent=db.get(Agent, 3), page_id=1,
                video_path=self._video_file(), content="caption",
                template_key="bold_pop", ab_test_id=None)
            self.assertTrue(post.media_url.startswith(
                "/media-files/agent_3/motion_video/video-bold_pop-"))
            self.assertTrue(post.media_url.endswith(".mp4"))
            self.assertEqual(post.media_urls, [post.media_url])
            self.assertEqual(post.post_status, "draft")
        self.assertTrue(stored["key"].startswith(
            "agent_3/motion_video/video-bold_pop-"))
        self.assertEqual(stored["data"], b"fake-mp4-bytes")
        self.assertEqual(stored["content_type"], "video/mp4")

    def test_missing_render_file_creates_no_draft(self):
        with self.sessions() as db:
            with self.assertRaises(RuntimeError) as ctx:
                _stamp_video_post(
                    db=db, agent=db.get(Agent, 3), page_id=1,
                    video_path="/tmp/definitely-missing-manual-video.mp4",
                    content="caption", template_key="bold_pop",
                    ab_test_id=None)
            self.assertIn("missing on the server", str(ctx.exception))
            self.assertIn("no draft post was created", str(ctx.exception))
            self.assertEqual(db.query(Post).count(), 0)

    def test_storage_cap_creates_no_draft(self):
        def boom(*, key, data, content_type):
            raise MediaQuotaExceededError(
                "Database media storage is full (350 MiB of 350 MiB used).")

        with self.sessions() as db, patch(
                "backend.media_engine.storage.get_media_storage",
                return_value=SimpleNamespace(put_bytes=boom)):
            with self.assertRaises(MediaQuotaExceededError) as ctx:
                _stamp_video_post(
                    db=db, agent=db.get(Agent, 3), page_id=1,
                    video_path=self._video_file(), content="caption",
                    template_key="bold_pop", ab_test_id=None)
            self.assertIn("storage is full", str(ctx.exception))
            self.assertEqual(db.query(Post).count(), 0)

    def test_already_durable_path_passes_through(self):
        with self.sessions() as db, patch(
                "backend.media_engine.storage.get_media_storage",
                side_effect=AssertionError("storage must not be called")):
            post = _stamp_video_post(
                db=db, agent=db.get(Agent, 3), page_id=1,
                video_path="/media-files/agent_3/motion_video/v.mp4",
                content="caption", template_key="bold_pop", ab_test_id=None)
            self.assertEqual(
                post.media_url, "/media-files/agent_3/motion_video/v.mp4")


class JobPreviewTests(_Base):
    def test_job_row_stores_durable_media_url(self):
        from backend.workers.ai_video_tasks import run_ai_video_job

        with self.sessions() as db:
            job = AiVideoJob(user_id=1, agent_id=3, status="pending",
                             provider="fake", request_json="{}")
            db.add(job)
            db.commit()
            job_id = job.id
        result = {
            "video_path": "/media-files/agent_3/motion_video/video-x.mp4",
            "media_url": "/media-files/agent_3/motion_video/video-x.mp4",
            "post_id": None, "estimated_cost_usd": 0.0,
        }
        with patch("backend.db.session.SessionLocal", self.sessions), \
                patch("backend.manual.video_service.generate_ai_video",
                      return_value=result):
            summary = run_ai_video_job(job_id)
        self.assertTrue(summary["ok"], summary)
        self.assertEqual(
            summary["video_path"],
            "/media-files/agent_3/motion_video/video-x.mp4")
        with self.sessions() as db:
            self.assertEqual(
                db.get(AiVideoJob, job_id).video_path,
                "/media-files/agent_3/motion_video/video-x.mp4")

    def test_payload_prefers_durable_result_over_ephemeral_job_path(self):
        from backend.api.routes.manual import _ai_video_job_payload

        job = SimpleNamespace(
            id=7, agent_id=3, status="done", progress=100, provider="fake",
            video_template="zack-d-style",
            video_path="/srv/media/video_generate/abc/video.mp4",
            post_id=11, estimated_cost_usd=0.0, error=None,
            result_json=json.dumps({
                "video_path": "/srv/media/video_generate/abc/video.mp4",
                "media_url": "/media-files/agent_3/motion_video/video-x.mp4",
            }),
            created_at=None, updated_at=None)
        payload = _ai_video_job_payload(job)
        self.assertEqual(
            payload["video_path"],
            "/media-files/agent_3/motion_video/video-x.mp4")
        self.assertTrue(payload["can_preview"])


class CarouselPublishDraftMediaTests(_Base):
    def _carousel_draft(self, media_urls) -> int:
        with self.sessions() as db:
            post = Post(agent_id=3, page_id=1, content="caption",
                        content_type="carousel", media_urls=media_urls,
                        media_url=media_urls[0] if media_urls else None,
                        post_status="draft", approved=False)
            db.add(post)
            db.commit()
            return post.id

    def test_missing_slide_fails_clearly_and_stays_draft(self):
        post_id = self._carousel_draft([
            "/media-files/manual_uploads/user_1/carousel-x/slide-1.png",
            "/media-files/manual_uploads/user_1/carousel-x/slide-2.png",
        ])
        with self.sessions() as db, patch.object(
                manual_service, "dispatch_post") as dispatch:
            with self.assertRaises(HTTPException) as ctx:
                manual_service.publish_draft_posts(
                    db, agent=db.get(Agent, 3), post_ids=[post_id],
                    publish_now=True, scheduled_time=None,
                    expected_content_type="carousel")
            self.assertEqual(ctx.exception.status_code, 400)
            self.assertIn("missing media file", ctx.exception.detail)
            self.assertIn("Nothing was published", ctx.exception.detail)
            dispatch.assert_not_called()
            post = db.get(Post, post_id)
            self.assertEqual(post.post_status, "draft")
            self.assertFalse(post.approved)

    def test_present_slides_schedule_as_before(self):
        urls = []
        for i in (1, 2):
            rel = f"manual_uploads/user_1/carousel-y/slide-{i}.png"
            path = Path(self.tmp.name) / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"\x89PNG")
            urls.append(f"/media-files/{rel}")
        post_id = self._carousel_draft(urls)
        when = datetime.now(timezone.utc) + timedelta(days=1)
        with self.sessions() as db:
            posts = manual_service.publish_draft_posts(
                db, agent=db.get(Agent, 3), post_ids=[post_id],
                publish_now=False, scheduled_time=when,
                expected_content_type="carousel")
            self.assertEqual(posts[0].post_status, "scheduled")

    def test_remote_slides_are_left_to_publish_path(self):
        post_id = self._carousel_draft([
            "https://example.com/slide-1.png",
            "https://example.com/slide-2.png",
        ])
        when = datetime.now(timezone.utc) + timedelta(days=1)
        with self.sessions() as db:
            posts = manual_service.publish_draft_posts(
                db, agent=db.get(Agent, 3), post_ids=[post_id],
                publish_now=False, scheduled_time=when,
                expected_content_type="carousel")
            self.assertEqual(posts[0].post_status, "scheduled")


if __name__ == "__main__":
    unittest.main()
