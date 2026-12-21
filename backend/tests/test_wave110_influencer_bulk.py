"""Wave 110: POST /influencers/bulk pause/start (Wave 107 residual).

Tenant scoping (foreign == missing, never touched), dedupe/order,
per-item start blockers (same gate as PATCH status=active),
idempotent already-in-state items, validation caps, and the
single-commit atomicity: a commit failure rolls the whole batch
back instead of leaving a half-applied batch.
"""
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave110_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.api.main import create_app
from backend.models.agent import Agent
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.page import Page
from backend.models.user import User
from backend.security.auth import token_digest


class Wave110InfluencerBulkTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                               poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.sessions = sessionmaker(engine, autoflush=False)
        self.now = datetime.now(timezone.utc)
        for target in ("backend.db.session.SessionLocal",
                       "backend.api.routes.auth.SessionLocal"):
            patcher = patch(target, self.sessions)
            patcher.start()
            self.addCleanup(patcher.stop)
        with self.sessions() as db:
            for uid in (1, 2):
                db.add(User(id=uid, email=f"w110-{uid}@example.test",
                            password="x",
                            daily_text_limit=10, daily_image_limit=4))
                db.flush()
                db.add(Page(id=uid, user_id=uid, platform="facebook",
                            page_id=f"pg-{uid}", page_name=f"Page {uid}",
                            access_token="tok"))
                db.add(AuthSession(user_id=uid,
                                   token_hash=token_digest(f"w110-{uid}"),
                                   expires_at=self.now + timedelta(hours=1)))
            db.add(Page(id=3, user_id=1, platform="facebook", page_id="pg-3",
                        page_name="Broken", access_token="tok",
                        credential_issue_at=self.now))
            db.flush()
            db.add_all([
                Agent(id=1, user_id=1, page_id=1, name="Alpha", status="active"),
                Agent(id=2, user_id=1, page_id=1, name="Beta", status="paused"),
                Agent(id=3, user_id=1, page_id=3, name="Gamma", status="paused"),
                Agent(id=4, user_id=2, page_id=2, name="Foreign", status="active"),
            ])
            db.commit()
        self.client = TestClient(create_app(), raise_server_exceptions=False)
        self.addCleanup(self.client.close)
        self.one = {"Authorization": "Bearer w110-1"}
        self.two = {"Authorization": "Bearer w110-2"}

    def _status(self, agent_id):
        with self.sessions() as db:
            return db.get(Agent, agent_id).status

    def test_bulk_pause_dedupes_and_isolates_foreign(self):
        res = self.client.post("/influencers/bulk", headers=self.one, json={
            "action": "pause", "influencer_ids": [1, 2, 1, 4, 999]})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual((body["succeeded"], body["failed"]), (2, 2))
        self.assertFalse(body["ok"])
        self.assertEqual([r["id"] for r in body["results"]], [1, 2, 4, 999])
        # Foreign and missing read identically; neither leaks a name.
        self.assertEqual(body["results"][2]["error"], "Influencer not found")
        self.assertEqual(body["results"][2]["error"], body["results"][3]["error"])
        self.assertNotIn("name", body["results"][2])
        self.assertEqual(self._status(1), "paused")
        self.assertEqual(self._status(2), "paused")  # already paused: ok
        self.assertEqual(self._status(4), "active")  # foreign untouched

    def test_bulk_start_reports_blocker_per_item(self):
        with patch("backend.user_ai.provider_configured", return_value=True):
            res = self.client.post("/influencers/bulk", headers=self.one, json={
                "action": "start", "influencer_ids": [2, 3, 1]})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual((body["succeeded"], body["failed"]), (2, 1))
        self.assertIn("Page connection", body["results"][1]["error"])
        self.assertEqual(self._status(2), "active")
        self.assertEqual(self._status(3), "paused")
        self.assertEqual(self._status(1), "active")  # already active: ok

    def test_bulk_start_without_provider_blocked(self):
        with patch("backend.user_ai.provider_configured", return_value=False):
            res = self.client.post("/influencers/bulk", headers=self.one, json={
                "action": "start", "influencer_ids": [2]})
        self.assertEqual(res.json()["failed"], 1)
        self.assertIn("provider", res.json()["results"][0]["error"])
        self.assertEqual(self._status(2), "paused")

    def test_bulk_commit_failure_rolls_back_whole_batch(self):
        with patch.object(Session, "commit", side_effect=RuntimeError("boom")):
            res = self.client.post("/influencers/bulk", headers=self.one, json={
                "action": "pause", "influencer_ids": [1]})
        self.assertEqual(res.status_code, 500, res.text)
        self.assertIn("Nothing was changed", res.text)
        self.assertEqual(self._status(1), "active")

    def test_bulk_validation_caps_and_auth(self):
        for payload in ({"action": "pause", "influencer_ids": []},
                        {"action": "pause", "influencer_ids": list(range(51))},
                        {"action": "clone", "influencer_ids": [1]},
                        {"action": "pause", "influencer_ids": [True]}):
            res = self.client.post("/influencers/bulk", headers=self.one,
                                   json=payload)
            self.assertEqual(res.status_code, 422, (payload, res.text))
        res = self.client.post("/influencers/bulk", json={
            "action": "pause", "influencer_ids": [1]})
        self.assertIn(res.status_code, (401, 403), res.text)
        self.assertEqual(self._status(1), "active")


if __name__ == "__main__":
    unittest.main()
