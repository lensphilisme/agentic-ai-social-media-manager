"""Wave 4 audit pass: bulk approve/CAS, gateway quota refund, upload magic."""
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.api.main import create_app
from backend.models.agent import Agent
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.security.auth import token_digest


class Wave4AuditTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                               poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.sessions = sessionmaker(engine, autoflush=False)
        self.now = datetime.now(timezone.utc)
        for target in ("backend.db.session.SessionLocal",
                       "backend.api.routes.auth.SessionLocal",
                       "backend.api.routes.gateway.SessionLocal",
                       "backend.security.auth.SessionLocal"):
            try:
                patcher = patch(target, self.sessions)
                patcher.start()
                self.addCleanup(patcher.stop)
            except AttributeError:
                pass
        with self.sessions() as db:
            db.add(User(id=1, email="w4@example.test", password="x",
                        timezone="America/New_York",
                        daily_text_limit=10, daily_image_limit=4))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="pg-1",
                        page_name="Page 1", access_token="x"))
            db.flush()
            db.add(Agent(id=1, user_id=1, page_id=1, name="Agent 1", status="active"))
            db.add(AuthSession(user_id=1, token_hash=token_digest("w4-token"),
                               expires_at=self.now + timedelta(hours=1)))
            db.add_all([
                # Approval-waiting scheduler draft: carries its slot time.
                Post(id=11, agent_id=1, page_id=1, content="waiting draft",
                     post_status="draft", scheduled_time=self.now + timedelta(days=1)),
                Post(id=12, agent_id=1, page_id=1, content="plain draft",
                     post_status="draft"),
            ])
            db.commit()
        self.client = TestClient(create_app(), raise_server_exceptions=False)
        self.addCleanup(self.client.close)
        self.auth = {"Authorization": "Bearer w4-token"}

    def test_bulk_approve_moves_slot_draft_to_scheduled(self):
        res = self.client.post("/posts/bulk", headers=self.auth,
                               json={"action": "approve", "ids": [11, 12]})
        self.assertEqual(res.status_code, 200, res.text)
        results = {r["id"]: r for r in res.json()["results"]}
        self.assertTrue(results[11]["ok"], results)
        self.assertEqual(results[11]["post_status"], "scheduled")
        self.assertTrue(results[12]["ok"], results)
        self.assertEqual(results[12]["post_status"], "draft")
        with self.sessions() as db:
            self.assertEqual(db.get(Post, 11).post_status, "scheduled")
            self.assertTrue(db.get(Post, 11).approved)

    def test_gateway_media_enqueue_failure_refunds_quota(self):
        from backend.gateway import service as gateway

        with patch("backend.security.quotas.reserve_generation") as reserve, \
                patch("backend.security.quotas.refund_generation") as refund, \
                patch("backend.security.quotas.check_generation_concurrency"), \
                patch.object(gateway, "enqueue",
                             side_effect=gateway.GatewayQueueFull("full")):
            res = self.client.post("/gateway/media", headers=self.auth,
                                   json={"kind": "image", "prompt": "a cat"})
        self.assertEqual(res.status_code, 429, res.text)
        reserve.assert_called_once_with(1, "image")
        # Wave 61: refund carries the reservation token (exactly-once).
        refund.assert_called_once_with(1, "image", token=reserve.return_value)

    def test_gateway_respond_invalid_json_is_422_not_500(self):
        from config.settings import settings

        with patch.object(settings, "cron_secret", "w4-secret"):
            res = self.client.post(
                "/internal/gateway/respond",
                headers={"X-Cron-Secret": "w4-secret",
                         "Content-Type": "application/json"},
                content=b"not json")
        self.assertEqual(res.status_code, 422, res.text)

    def test_upload_magic_bytes(self):
        from backend.api.routes.manual import _upload_magic_ok

        self.assertTrue(_upload_magic_ok(".png", b"\x89PNG\r\n\x1a\nrest"))
        self.assertFalse(_upload_magic_ok(".png", b"<html>nope</html>"))
        self.assertTrue(_upload_magic_ok(".jpg", b"\xff\xd8\xff\xe0rest"))
        self.assertFalse(_upload_magic_ok(".jpg", b"\x89PNG\r\n\x1a\n"))
        self.assertTrue(_upload_magic_ok(".mp4", b"\x00\x00\x00\x18ftypmp42"))
        self.assertTrue(_upload_magic_ok(".webm", b"\x1a\x45\xdf\xa3rest"))
        self.assertFalse(_upload_magic_ok(".webp", b"RIFFxxxxAVI "))


if __name__ == "__main__":
    unittest.main()
