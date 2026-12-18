"""IG crosspost retry: POST /posts/{id}/retry-instagram.

Mock Graph/IG only — nothing leaves the machine, Facebook is never
re-sent. Covers success, failure-again, 409 states, ownership, the CAS
double-retry guard, and the honest media-missing error.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend import publishing
from backend.api.routes import posts as posts_routes
from backend.integrations.instagram import InstagramPublishError
from backend.models.agent import Agent
from backend.models.agent_action_log import AgentActionLog
from backend.models.base import Base
from backend.models.notification import Notification
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.security.crypto import encrypt_token
from config.settings import settings
from cryptography.fernet import Fernet

settings.token_encryption_key = Fernet.generate_key().decode()
UTC = timezone.utc


def _request(user_id=1):
    return SimpleNamespace(
        state=SimpleNamespace(user=SimpleNamespace(id=user_id, timezone="UTC")),
        method="POST", headers={})


class IgRetryTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.factory()
        for uid in (1, 2):
            self.db.add(User(id=uid, email=f"u{uid}@local", password="unused"))
            self.db.flush()
            self.db.add(Page(id=uid, user_id=uid, platform="facebook",
                             page_id=f"11{uid}", access_token=encrypt_token("fake"),
                             page_name=f"Page {uid}", instagram_id=f"900{uid}"))
            self.db.flush()
            self.db.add(Agent(id=uid, user_id=uid, page_id=uid, name=f"Agent {uid}"))
        self.db.commit()
        self.ig = MagicMock()
        self.ig.publish_feed.return_value = {"id": "ig-retry-1", "kind": "reel"}
        self.fb = MagicMock()
        self.patchers = [
            patch("backend.integrations.instagram.InstagramClient", return_value=self.ig),
            patch.object(publishing, "build_facebook_mcp_client", return_value=self.fb),
        ]
        for p in self.patchers:
            p.start()

    def tearDown(self):
        for p in self.patchers:
            p.stop()
        self.db.close()
        self.engine.dispose()

    def _post(self, **kw):
        values = dict(agent_id=1, page_id=1, content="Valid content",
                      approved=True, post_status="published",
                      platform_post_id="fb-1",
                      published_time=datetime(2026, 12, 16, tzinfo=UTC),
                      instagram_status="failed",
                      error_message="Facebook published. Instagram cross-post failed: x",
                      media_url="https://example.com/clip.mp4",
                      media_urls=["https://example.com/clip.mp4"],
                      content_type="video")
        values.update(kw)
        post = Post(**values)
        self.db.add(post)
        self.db.commit()
        return post

    def test_retry_success_never_resends_facebook(self):
        post = self._post()
        result = posts_routes.retry_instagram(post.id, _request(), db=self.db)
        self.assertTrue(result["ok"])
        self.assertEqual(result["instagram_status"], "published")
        self.assertEqual(result["instagram_media_id"], "ig-retry-1")
        self.ig.publish_feed.assert_called_once_with(
            media_urls=["https://example.com/clip.mp4"], caption="Valid content")
        self.fb.assert_not_called()  # FB client never even built
        self.db.expire_all()
        stored = self.db.get(Post, post.id)
        self.assertEqual(stored.platform_post_id, "fb-1")
        self.assertIsNone(stored.error_message)
        actions = [r.action_type for r in self.db.query(AgentActionLog).all()]
        self.assertEqual(actions, ["publish_instagram"])
        notes = self.db.query(Notification).all()
        self.assertEqual([(n.kind, n.user_id) for n in notes],
                         [("instagram_crosspost_published", 1)])

    def test_retry_failure_again_records_state_and_notification(self):
        self.ig.publish_feed.side_effect = InstagramPublishError("IG still down")
        post = self._post()
        result = posts_routes.retry_instagram(post.id, _request(), db=self.db)
        self.assertFalse(result["ok"])
        self.assertIn("IG still down", result["error"])
        self.db.expire_all()
        stored = self.db.get(Post, post.id)
        self.assertEqual(stored.instagram_status, "failed")  # retryable again
        self.assertIn("Facebook published. Instagram cross-post failed: IG still down",
                      stored.error_message)
        actions = [r.action_type for r in self.db.query(AgentActionLog).all()]
        self.assertEqual(actions, ["publish_instagram_failed"])
        notes = self.db.query(Notification).all()
        self.assertEqual([n.kind for n in notes], ["instagram_crosspost_failed"])
        self.assertIn("IG still down", notes[0].body)

    def test_409_when_already_published_skipped_or_never_attempted(self):
        for status in ("published", "skipped", None):
            post = self._post(instagram_status=status,
                              instagram_media_id="ig-1" if status == "published" else None)
            with self.assertRaises(HTTPException) as ctx:
                posts_routes.retry_instagram(post.id, _request(), db=self.db)
            self.assertEqual(ctx.exception.status_code, 409, status)
        self.ig.publish_feed.assert_not_called()

    def test_409_when_facebook_not_published(self):
        post = self._post(post_status="scheduled", platform_post_id=None)
        with self.assertRaises(HTTPException) as ctx:
            posts_routes.retry_instagram(post.id, _request(), db=self.db)
        self.assertEqual(ctx.exception.status_code, 409)
        self.ig.publish_feed.assert_not_called()

    def test_foreign_post_is_404(self):
        post = self._post(agent_id=2, page_id=2)
        with self.assertRaises(HTTPException) as ctx:
            posts_routes.retry_instagram(post.id, _request(1), db=self.db)
        self.assertEqual(ctx.exception.status_code, 404)
        self.ig.publish_feed.assert_not_called()

    def test_concurrent_retry_claim_blocks_second(self):
        # A fresh "retrying" claim (another request in flight) 409s.
        post = self._post(instagram_status="retrying",
                          publish_started_at=datetime.now(UTC))
        with self.assertRaises(HTTPException) as ctx:
            posts_routes.retry_instagram(post.id, _request(), db=self.db)
        self.assertEqual(ctx.exception.status_code, 409)
        self.assertIn("already running", ctx.exception.detail)
        self.ig.publish_feed.assert_not_called()

    def test_stale_retry_claim_is_reclaimed(self):
        post = self._post(instagram_status="retrying",
                          publish_started_at=datetime.now(UTC) - timedelta(hours=2))
        result = posts_routes.retry_instagram(post.id, _request(), db=self.db)
        self.assertTrue(result["ok"])
        self.ig.publish_feed.assert_called_once()

    def test_missing_local_media_is_honest_error_without_graph_call(self):
        post = self._post(media_url="/media-files/agent_1/gone.mp4",
                          media_urls=["/media-files/agent_1/gone.mp4"])
        with patch("backend.security.media.stat_media",
                   side_effect=HTTPException(404, "Media not found")):
            result = posts_routes.retry_instagram(post.id, _request(), db=self.db)
        self.assertFalse(result["ok"])
        self.assertIn("media file is missing", result["error"])
        self.ig.publish_feed.assert_not_called()
        self.db.expire_all()
        self.assertEqual(self.db.get(Post, post.id).instagram_status, "failed")

    def test_replacement_media_from_reupload_retries(self):
        post = self._post(media_url="/media-files/manual_uploads/user_1/gone.mp4",
                          media_urls=["/media-files/manual_uploads/user_1/gone.mp4"])
        payload = posts_routes.InstagramRetryRequest(
            replacement_media_url="/media-files/manual_uploads/user_1/new-clip.mp4")
        with patch("backend.security.media.stat_media", return_value={}):
            result = posts_routes.retry_instagram(post.id, _request(), payload, db=self.db)
        self.assertTrue(result["ok"])
        self.ig.publish_feed.assert_called_once_with(
            media_urls=["/media-files/manual_uploads/user_1/new-clip.mp4"],
            caption="Valid content")
        self.db.expire_all()
        self.assertEqual(self.db.get(Post, post.id).media_url,
                         "/media-files/manual_uploads/user_1/new-clip.mp4")

    def test_foreign_replacement_media_rejected(self):
        post = self._post()
        payload = posts_routes.InstagramRetryRequest(
            replacement_media_url="/media-files/manual_uploads/user_2/clip.mp4")
        result = posts_routes.retry_instagram(post.id, _request(), payload, db=self.db)
        self.assertFalse(result["ok"])
        self.assertIn("your own re-uploaded file", result["error"])
        self.ig.publish_feed.assert_not_called()

    def test_no_linked_instagram_anymore_is_honest_error(self):
        page = self.db.get(Page, 1)
        page.instagram_id = None
        self.db.commit()
        post = self._post()
        result = posts_routes.retry_instagram(post.id, _request(), db=self.db)
        self.assertFalse(result["ok"])
        self.assertIn("No Instagram account is linked", result["error"])
        self.ig.publish_feed.assert_not_called()

    def test_second_retry_after_success_is_409_noop(self):
        post = self._post()
        self.assertTrue(posts_routes.retry_instagram(post.id, _request(), db=self.db)["ok"])
        with self.assertRaises(HTTPException) as ctx:
            posts_routes.retry_instagram(post.id, _request(), db=self.db)
        self.assertEqual(ctx.exception.status_code, 409)
        self.ig.publish_feed.assert_called_once()  # idempotent: one IG send total


if __name__ == "__main__":
    unittest.main()
