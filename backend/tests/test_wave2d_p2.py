"""WAVE 2D P2: scheduled-time policy, pagination, dispatch CAS,
analytics retention/timezone, error sanitizing, URL scheme, media
ownership prefixes, approval default/DB persistence."""
from __future__ import annotations

import os
os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.models.base import Base
from backend.errors import safe_error_message
from backend.validation import validate_http_url, validate_pagination, validate_scheduled_time


class ScheduledTimeTests(unittest.TestCase):
    def test_naive_is_utc_not_500(self):
        future = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1)
        self.assertEqual(validate_scheduled_time(future).tzinfo, timezone.utc)

    def test_past_rejected_everywhere(self):
        past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        from backend.api.schemas.post import PostCreateRequest, PostUpdateRequest
        from backend.api.schemas.draft import DraftApproveRequest
        from backend.api.routes.manual import ManualPostRequest, CarouselPublishDraftRequest
        for make in (
            lambda: PostCreateRequest(agent_id=1, page_id=1, content="x", scheduled_time=past),
            lambda: PostUpdateRequest(scheduled_time=past),
            lambda: DraftApproveRequest(variant_id=1, scheduled_time=past),
            lambda: ManualPostRequest(agent_id=1, text="x", scheduled_time=past),
            lambda: CarouselPublishDraftRequest(agent_id=1, post_ids=[1], scheduled_time=past),
        ):
            with self.assertRaises(ValidationError):
                make()

    def test_naive_future_accepted_by_schema(self):
        from backend.api.schemas.post import PostCreateRequest
        when = (datetime.now(timezone.utc) + timedelta(days=1)).replace(tzinfo=None).isoformat()
        req = PostCreateRequest(agent_id=1, page_id=1, content="x", scheduled_time=when)
        self.assertIsNotNone(req.scheduled_time.tzinfo)


class ValidationTests(unittest.TestCase):
    def test_pagination_bounds(self):
        self.assertEqual(validate_pagination(50, 0), (50, 0))
        for limit, offset in [(0, 0), (-5, 0), (201, 0), (50, -1), (50, 100001)]:
            with self.assertRaises(ValueError):
                validate_pagination(limit, offset)

    def test_target_url_scheme(self):
        self.assertEqual(validate_http_url("https://example.com/x"), "https://example.com/x")
        for bad in ["javascript:alert(1)", "data:text/html,x", "file:///etc/passwd", "//example.com", "https://"]:
            with self.assertRaises(ValueError):
                validate_http_url(bad)
        from backend.api.schemas.engagement_task import EngagementTaskCreateRequest
        with self.assertRaises(ValidationError):
            EngagementTaskCreateRequest(user_id=1, agent_id=1, action_type="like", target_url="javascript:alert(1)")

    def test_error_sanitizing(self):
        self.assertEqual(safe_error_message(ValueError("Unknown template 'x'"), "fallback"), "Unknown template 'x'")
        for raw in ["/home/user/secret/file.py exploded", '{"error": {"message": "provider body"}}',
                    "api_key=abc123 failed", "x" * 300, "line1\nline2"]:
            self.assertEqual(safe_error_message(RuntimeError(raw), "fallback"), "fallback")


class DbTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        from backend.models.user import User
        with self.sessions() as db:
            db.add_all([User(id=1, email="a@test.local", password="x", timezone="America/New_York"),
                        User(id=2, email="b@test.local", password="x")])
            db.commit()

    def tearDown(self):
        self.engine.dispose()

    def test_dispatch_cas_prevents_duplicate_and_releases_on_failure(self):
        from backend.jobs import dispatch_job
        from backend.models.operations import Job
        with self.sessions() as db:
            job = Job(user_id=1, kind="content", payload={}, fingerprint="f")
            db.add(job); db.commit(); job_id = job.id
        with patch("backend.db.session.SessionLocal", self.sessions), \
             patch("backend.workers.jobs.execute_job.apply_async") as enqueue:
            self.assertTrue(dispatch_job(job_id))
            self.assertFalse(dispatch_job(job_id))  # duplicate dispatch claimed already
            enqueue.assert_called_once()
        with self.sessions() as db:
            job = db.get(Job, job_id)
            self.assertIsNotNone(job.dispatched_at)
            job.dispatched_at = datetime.now(timezone.utc) - timedelta(minutes=10)  # stale: reclaimable
            db.commit()
        with patch("backend.db.session.SessionLocal", self.sessions), \
             patch("backend.workers.jobs.execute_job.apply_async", side_effect=RuntimeError("broker down")):
            self.assertFalse(dispatch_job(job_id))
        with self.sessions() as db:
            self.assertIsNone(db.get(Job, job_id).dispatched_at)  # released for sweep

    def test_approval_flag_db_persisted_and_default(self):
        from backend.orchestrator import approval
        with patch("backend.db.session.SessionLocal", self.sessions):
            self.assertFalse(approval.DEFAULT_REQUIRE_HUMAN_APPROVAL)
            self.assertFalse(approval.effective_require_human_approval({}))
            self.assertTrue(approval.set_global_require_human_approval(True))
            self.assertTrue(approval.get_global_require_human_approval())
            self.assertFalse(approval.effective_require_human_approval({"preview_mode": False}))
            approval.set_global_require_human_approval(False)

    def test_media_owned_prefixes(self):
        from backend.models.caption_job import CaptionJob
        from backend.models.gateway_request import GatewayRequest
        from backend.models.operations import Job
        from backend.security.media import check_media_owner
        with self.sessions() as db:
            db.add_all([
                GatewayRequest(id="req-12345678", kind="image", user_id=1),
                CaptionJob(id=7, user_id=1, source_path="/media/captions/up1.mp4"),
                Job(id="job-12345678", user_id=1, kind="long_to_shorts", payload={}, fingerprint="f"),
            ])
            db.commit()
            for key in ["gateway/image/req-12345678.png", "captions/7_captioned.mp4",
                        "captions/up1.mp4", "video_pipeline/job-12345678/clip-1.mp4",
                        "video_pipeline/user_1/abc/clip-1.mp4", "captions/user_1/x.mp4"]:
                self.assertIsNone(check_media_owner(db, key, 1), key)
                with self.assertRaises(HTTPException, msg=key):
                    check_media_owner(db, key, 2)

    def test_analytics_timezone_day_bucket(self):
        from backend.analytics.queries import follower_growth_over_time
        from backend.models.page import Page
        from backend.models.page_metric import PageMetric
        with self.sessions() as db:
            page = Page(user_id=1, platform="facebook", page_id="p", access_token="x")
            db.add(page); db.flush()
            # 02:00 UTC Jan 2 = 21:00 EST Jan 1.
            db.add(PageMetric(page_id=page.id, fan_count=10,
                              timestamp=datetime(2026, 1, 2, 2, tzinfo=timezone.utc)))
            db.commit()
            rows = follower_growth_over_time(db=db, page_id=page.id, days=3650, timezone_name="America/New_York")
            self.assertEqual(rows[0]["day"], "2026-01-01")


    def test_collector_keeps_likes_comments_without_impressions(self):
        from backend.analytics.collector import collect_post_metrics
        from backend.models.agent import Agent
        from backend.models.analytics import Analytics
        from backend.models.page import Page
        from backend.models.post import Post
        with self.sessions() as db:
            page = Page(user_id=1, platform="facebook", page_id="p", access_token="x")
            db.add(page); db.flush()
            agent = Agent(user_id=1, page_id=page.id, name="a")
            db.add(agent); db.flush()
            post = Post(agent_id=agent.id, page_id=page.id, content="x", post_status="published",
                        platform_post_id="123", published_time=datetime.now(timezone.utc))
            db.add(post); db.commit()

            class FakeClient:
                async def get_post_share_count(self, _id): return 2
                async def get_post_reactions_breakdown(self, _id): return {"post_reactions_like_total": 9}
                async def get_number_of_comments(self, _id): return 4
                async def get_post_impressions(self, _id): return {"data": []}

            with patch("backend.analytics.collector.build_facebook_mcp_client", return_value=FakeClient()):
                sampled, written = collect_post_metrics(db=db)
            self.assertEqual((sampled, written), (1, 1))
            row = db.query(Analytics).one()
            self.assertEqual((row.likes, row.comments, row.shares, row.impressions), (9, 4, 2, 0))


if __name__ == "__main__":
    unittest.main()
