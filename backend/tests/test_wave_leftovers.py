"""God-level wave item 3 — audited leftovers (items 1-6).

1 screenshot preview-then-publish reuses the capture; 2 AI-video
resume/preview CTAs; 3 shorts -> draft; 4 carousel orphan cleanup;
5 analytics stale/unmeasured labels; 6 IG-failure notification.
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.api.routes.manual import router as manual_router
from backend.models.agent import Agent
from backend.models.ai_video_job import AiVideoJob
from backend.models.analytics import Analytics
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.channel_asset import ChannelAsset
from backend.models.notification import Notification
from backend.models.operations import Job
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.security.auth import require_user, token_digest
from config.settings import settings

NOW = datetime.now(timezone.utc)
FUTURE = (NOW + timedelta(days=2)).isoformat()


class LeftoversBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                               poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.sessions = sessionmaker(engine, autoflush=False)
        for target, value in (("backend.db.session.SessionLocal", self.sessions),):
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        media_patch = patch.object(settings, "media_local_dir", self.tmp.name)
        media_patch.start()
        self.addCleanup(media_patch.stop)
        with self.sessions() as db:
            db.add_all([User(id=1, email="one@test.local", password="x", plan="admin"),
                        User(id=2, email="two@test.local", password="x")])
            db.flush()
            db.add_all([Page(id=1, user_id=1, platform="facebook", page_id="one",
                             access_token="t", page_name="Anna FB"),
                        Page(id=2, user_id=2, platform="facebook", page_id="two",
                             access_token="t")])
            db.flush()
            agent = Agent(id=1, user_id=1, page_id=1, name="Anna", niche="space")
            agent.pages = [db.get(Page, 1)]
            db.add(agent)
            agent2 = Agent(id=2, user_id=2, page_id=2, name="Bob")
            agent2.pages = [db.get(Page, 2)]
            db.add(agent2)
            db.add(AuthSession(token_hash=token_digest("one-token"), user_id=1,
                               # Wave 25: import-time NOW + 1h — a whole-suite run
                               # imports every module up front, so this session
                               # would expire mid-suite once runtime passes 1h.
                               expires_at=NOW + timedelta(days=2)))
            db.commit()

    def client(self):
        app = FastAPI()
        app.include_router(manual_router, prefix="/manual",
                           dependencies=[Depends(require_user)])
        client = TestClient(app)
        client.headers["Authorization"] = "Bearer one-token"
        return client

    def add_post(self, **kw):
        defaults = dict(agent_id=1, page_id=1, content="hello", post_status="draft")
        defaults.update(kw)
        with self.sessions() as db:
            post = Post(**defaults)
            db.add(post)
            db.commit()
            db.refresh(post)
            return post.id


class ScreenshotPublishDraftTests(LeftoversBase):
    def test_publish_reuses_exact_previewed_capture_no_new_post(self):
        preview = "/media-files/screenshots/user_1/abc123.png"
        post_id = self.add_post(content_type="screenshot_repost",
                                media_url=preview, media_urls=[preview])
        with patch("backend.manual.service.dispatch_post") as dispatch:
            res = self.client().post("/manual/screenshot-repost/publish-draft", json={
                "agent_id": 1, "post_ids": [post_id], "publish_now": True})
        self.assertEqual(res.status_code, 200, res.text)
        dispatch.assert_called_once_with(post_id)
        with self.sessions() as db:
            posts = db.query(Post).all()
            self.assertEqual(len(posts), 1)  # no duplicate draft
            self.assertEqual(posts[0].media_urls, [preview])  # exact capture
            self.assertEqual(posts[0].post_status, "queued")

    def test_schedule_and_wrong_type_and_foreign(self):
        post_id = self.add_post(content_type="screenshot_repost",
                                media_urls=["/media-files/screenshots/user_1/a.png"])
        res = self.client().post("/manual/screenshot-repost/publish-draft", json={
            "agent_id": 1, "post_ids": [post_id], "scheduled_time": FUTURE})
        self.assertEqual(res.status_code, 200, res.text)
        carousel_id = self.add_post(content_type="carousel", media_urls=["/m.png"])
        res = self.client().post("/manual/screenshot-repost/publish-draft", json={
            "agent_id": 1, "post_ids": [carousel_id], "publish_now": True})
        self.assertEqual(res.status_code, 400)
        foreign_id = self.add_post(agent_id=2, page_id=2,
                                   content_type="screenshot_repost", media_urls=["/m.png"])
        res = self.client().post("/manual/screenshot-repost/publish-draft", json={
            "agent_id": 1, "post_ids": [foreign_id], "publish_now": True})
        self.assertEqual(res.status_code, 404)


class AiVideoJobCtaTests(LeftoversBase):
    def setUp(self):
        super().setUp()
        now = datetime.now(timezone.utc)  # fresh: stale threshold is 10 min
        with self.sessions() as db:
            db.add_all([
                AiVideoJob(id=1, user_id=1, agent_id=1, status="failed", error="boom",
                           updated_at=now),
                AiVideoJob(id=2, user_id=1, agent_id=1, status="done", progress=100,
                           video_path="/media-files/v.mp4", updated_at=now),
                AiVideoJob(id=3, user_id=1, agent_id=1, status="running",
                           updated_at=now - timedelta(hours=3)),
                AiVideoJob(id=4, user_id=1, agent_id=1, status="running", updated_at=now),
                AiVideoJob(id=5, user_id=2, agent_id=2, status="failed", updated_at=now),
            ])
            db.commit()

    def test_list_flags_and_ownership(self):
        res = self.client().get("/manual/ai-video/jobs")
        self.assertEqual(res.status_code, 200, res.text)
        jobs = {j["job_id"]: j for j in res.json()["jobs"]}
        self.assertEqual(set(jobs), {1, 2, 3, 4})
        self.assertTrue(jobs[1]["can_resume"])
        self.assertTrue(jobs[2]["can_preview"])
        self.assertFalse(jobs[2]["can_resume"])
        self.assertTrue(jobs[3]["interrupted"] and jobs[3]["can_resume"])
        self.assertFalse(jobs[4]["can_resume"])

    def test_resume_failed_and_interrupted_not_done_or_foreign(self):
        with patch("backend.api.routes.manual._dispatch_ai_video_job") as task, \
                patch("backend.security.quotas.reserve_generation"), \
                patch("backend.security.quotas.check_generation_concurrency"):
            res = self.client().post("/manual/ai-video/jobs/1/resume", json={})
            self.assertEqual(res.status_code, 202, res.text)
            task.assert_called_once_with(1)
            res = self.client().post("/manual/ai-video/jobs/3/resume", json={})
            self.assertEqual(res.status_code, 202, res.text)
            res = self.client().post("/manual/ai-video/jobs/2/resume", json={})
            self.assertEqual(res.status_code, 409)
            res = self.client().post("/manual/ai-video/jobs/4/resume", json={})
            self.assertEqual(res.status_code, 409)
            res = self.client().post("/manual/ai-video/jobs/5/resume", json={})
            self.assertEqual(res.status_code, 404)


class ShortsToDraftTests(LeftoversBase):
    def _job(self, clip_path, user_id=1, job_id="job-1"):
        with self.sessions() as db:
            db.add(Job(id=job_id, user_id=user_id, kind="long_to_shorts",
                       payload={"topic": "Space facts"}, fingerprint="f",
                       status="done",
                       result={"ok": True, "clips": [
                           {"index": 1, "path": str(clip_path), "reason": "hook"}]}))
            db.commit()
        return job_id

    def test_clip_becomes_draft(self):
        clip = Path(self.tmp.name) / "video_pipeline" / "user_1" / "job-1" / "clip-1.mp4"
        clip.parent.mkdir(parents=True)
        clip.write_bytes(b"mp4")
        self._job(clip)
        with patch("backend.video_pipeline.job_tracking.sync_long_to_shorts_status",
                   return_value={"state": "SUCCESS", "result": {"clips": [
                       {"index": 1, "path": str(clip)}]}}):
            res = self.client().post("/manual/long-to-shorts/job-1/draft", json={
                "agent_id": 1, "page_id": 1, "clip_index": 1})
        self.assertEqual(res.status_code, 200, res.text)
        with self.sessions() as db:
            post = db.query(Post).one()
            self.assertEqual(post.post_status, "draft")
            self.assertFalse(post.approved)
            self.assertEqual(post.media_urls,
                             ["/media-files/video_pipeline/user_1/job-1/clip-1.mp4"])
            self.assertEqual(post.content, "Space facts")

    def test_foreign_job_and_foreign_clip_path_refused(self):
        clip = Path(self.tmp.name) / "video_pipeline" / "user_2" / "job-2" / "clip-1.mp4"
        clip.parent.mkdir(parents=True)
        clip.write_bytes(b"mp4")
        self._job(clip, user_id=2, job_id="job-2")
        res = self.client().post("/manual/long-to-shorts/job-2/draft", json={
            "agent_id": 1, "page_id": 1, "clip_index": 1})
        self.assertEqual(res.status_code, 404)
        # Own job but clip path escapes into another user's dir.
        self._job(clip, user_id=1, job_id="job-3")
        with patch("backend.video_pipeline.job_tracking.sync_long_to_shorts_status",
                   return_value={"state": "SUCCESS", "result": {"clips": [
                       {"index": 1, "path": str(clip)}]}}):
            res = self.client().post("/manual/long-to-shorts/job-3/draft", json={
                "agent_id": 1, "page_id": 1, "clip_index": 1})
        self.assertEqual(res.status_code, 404)


class BugHuntPass2Tests(LeftoversBase):
    def test_approve_waiting_draft_with_slot_becomes_scheduled(self):
        from backend.api.routes.posts import approve_post

        post_id = self.add_post(
            post_status="draft", approved=False,
            scheduled_time=NOW + timedelta(hours=2),
            media_url="/media-files/agent_1/motion_video/m.mp4",
            media_urls=["/media-files/agent_1/motion_video/m.mp4"])
        with self.sessions() as db:
            result = approve_post(post_id, db=db)
            self.assertEqual(result["post_status"], "scheduled")
            post = db.get(Post, post_id)
            self.assertTrue(post.approved)
            self.assertEqual(post.post_status, "scheduled")
        # A plain draft (no slot) stays a draft when approved.
        plain_id = self.add_post(post_status="draft", approved=False)
        with self.sessions() as db:
            self.assertEqual(approve_post(plain_id, db=db)["post_status"],
                             "draft")

    def test_resume_twice_charges_and_runs_once(self):
        with self.sessions() as db:
            db.add(AiVideoJob(id=9, user_id=1, agent_id=1, status="failed",
                              error="boom", updated_at=datetime.now(timezone.utc)))
            db.commit()
        with patch("backend.api.routes.manual._dispatch_ai_video_job") as task, \
                patch("backend.security.quotas.reserve_generation") as reserve, \
                patch("backend.security.quotas.check_generation_concurrency"):
            first = self.client().post("/manual/ai-video/jobs/9/resume", json={})
            second = self.client().post("/manual/ai-video/jobs/9/resume", json={})
        self.assertEqual(first.status_code, 202, first.text)
        self.assertEqual(second.status_code, 409, second.text)
        task.assert_called_once_with(9)
        reserve.assert_called_once()

    def test_shorts_missing_clip_file_refused_410(self):
        clip = (Path(self.tmp.name) / "video_pipeline" / "user_1"
                / "job-9" / "clip-1.mp4")  # never written (redeploy loss)
        with self.sessions() as db:
            db.add(Job(id="job-9", user_id=1, kind="long_to_shorts",
                       payload={"topic": "Space"}, fingerprint="f9",
                       status="done",
                       result={"ok": True, "clips": [
                           {"index": 1, "path": str(clip)}]}))
            db.commit()
        with patch("backend.video_pipeline.job_tracking.sync_long_to_shorts_status",
                   return_value={"state": "SUCCESS", "result": {"clips": [
                       {"index": 1, "path": str(clip)}]}}):
            res = self.client().post("/manual/long-to-shorts/job-9/draft", json={
                "agent_id": 1, "page_id": 1, "clip_index": 1})
        self.assertEqual(res.status_code, 410, res.text)
        with self.sessions() as db:
            self.assertEqual(db.query(Post).count(), 0)


class CarouselCleanupTests(LeftoversBase):
    def test_only_true_orphans_and_abandoned_deleted(self):
        from backend.manual.carousel_cleanup import cleanup_orphan_carousel_drafts

        slides = {"kind": "carousel", "slides": [{"role": "cover"}]}
        orphan = self.add_post(content_type="carousel", media_urls=[], content_json=None)
        healthy = self.add_post(content_type="carousel", media_urls=["/m.png"],
                                content_json=slides, created_at=NOW)
        abandoned = self.add_post(content_type="carousel", media_urls=["/m.png"],
                                  content_json=slides,
                                  created_at=NOW - timedelta(days=120))
        unknown_age = self.add_post(content_type="carousel", media_urls=["/m.png"],
                                    content_json=slides, created_at=None)
        scheduled = self.add_post(content_type="carousel", media_urls=[],
                                  post_status="scheduled",
                                  scheduled_time=NOW + timedelta(days=1))
        referenced = self.add_post(content_type="carousel", media_urls=[])
        other_user = self.add_post(agent_id=2, page_id=2, content_type="carousel",
                                   media_urls=[])
        with self.sessions() as db:
            db.add(ChannelAsset(user_id=1, agent_id=1, post_id=referenced,
                                platform="facebook", page_id=1, form="carousel",
                                media_path="/m.png", text="x", source="carousel",
                                status="scheduled"))
            db.commit()
            dry = cleanup_orphan_carousel_drafts(db, user_id=1, dry_run=True, now=NOW)
            self.assertEqual(set(dry["post_ids"]), {orphan, abandoned})
            self.assertEqual(dry["deleted"], 0)
            result = cleanup_orphan_carousel_drafts(db, user_id=1, now=NOW)
            self.assertEqual(result["deleted"], 2)
            remaining = {p.id for p in db.query(Post).all()}
        self.assertEqual(remaining,
                         {healthy, unknown_age, scheduled, referenced, other_user})


class AnalyticsLabelTests(LeftoversBase):
    def test_unmeasured_and_stale_labels(self):
        from backend.analytics.queries import engagement_rate_per_post

        fresh = self.add_post(post_status="published", published_time=NOW,
                              platform_post_id="fb-1")
        stale = self.add_post(post_status="published", published_time=NOW,
                              platform_post_id="fb-2")
        unmeasured = self.add_post(post_status="published", published_time=NOW,
                                   platform_post_id="fb-3")
        with self.sessions() as db:
            db.add_all([
                Analytics(post_id=fresh, likes=5, timestamp=NOW),
                Analytics(post_id=stale, likes=7, timestamp=NOW - timedelta(days=3)),
            ])
            db.commit()
            rows = {r["post_id"]: r for r in
                    engagement_rate_per_post(db=db, user_id=1)}
        self.assertTrue(rows[fresh]["measured"] and not rows[fresh]["stale"])
        self.assertTrue(rows[stale]["stale"])
        self.assertTrue(rows[stale]["freshness_label"].startswith("stale as of "))
        self.assertFalse(rows[unmeasured]["measured"])
        self.assertEqual(rows[unmeasured]["freshness_label"], "not measured yet")
        self.assertIsNone(rows[unmeasured]["measured_at"])


class IgNotificationTests(LeftoversBase):
    def test_reason_post_link_and_dedupe(self):
        from backend.notifications import sync_notifications

        post_id = self.add_post(
            post_status="published", approved=True, published_time=NOW,
            platform_post_id="fb-9", instagram_status="failed",
            content="Moon facts",
            error_message="Facebook published. Instagram cross-post failed: "
                          "media rejected")
        with self.sessions() as db:
            user = db.get(User, 1)
            sync_notifications(db, user, now=NOW)
            sync_notifications(db, user, now=NOW)  # re-sync: no duplicate spam
            rows = db.query(Notification).filter(
                Notification.kind == "instagram_crosspost_failed").all()
        self.assertEqual(len(rows), 1)
        self.assertIn("media rejected", rows[0].body)
        self.assertIn(f"post_id={post_id}", rows[0].href)


if __name__ == "__main__":
    unittest.main()
