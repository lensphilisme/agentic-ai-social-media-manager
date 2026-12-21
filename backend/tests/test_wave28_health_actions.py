"""Wave 28: agent bulk pause/start/clone + alert acknowledge-all."""
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave28_test__.db")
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
from backend.models.operations import AlertAcknowledgement
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.security.auth import token_digest


class Wave28Tests(unittest.TestCase):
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
                db.add(User(id=uid, email=f"w28-{uid}@example.test",
                            password="x" * 12, timezone="America/New_York",
                            daily_text_limit=10, daily_image_limit=4))
                db.flush()
                db.add(Page(id=uid, user_id=uid, platform="facebook",
                            page_id=f"pg-{uid}", page_name=f"Page {uid}",
                            access_token="tok"))
                db.add(AuthSession(user_id=uid,
                                   token_hash=token_digest(f"w28-{uid}"),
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
            db.flush()
            db.add_all([
                Post(id=11, agent_id=1, page_id=1, content="a",
                     post_status="failed"),
                Post(id=12, agent_id=1, page_id=1, content="b",
                     post_status="failed"),
                Post(id=13, agent_id=4, page_id=2, content="c",
                     post_status="failed"),
            ])
            db.commit()
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)
        self.one = {"Authorization": "Bearer w28-1"}
        self.two = {"Authorization": "Bearer w28-2"}

    def _status(self, agent_id):
        with self.sessions() as db:
            return db.get(Agent, agent_id).status

    def test_bulk_pause_dedupes_and_isolates_foreign(self):
        res = self.client.post("/agents/bulk", headers=self.one, json={
            "action": "pause", "agent_ids": [1, 2, 1, 4, 999]})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual((body["succeeded"], body["failed"]), (2, 2))
        self.assertEqual([r["id"] for r in body["results"]], [1, 2, 4, 999])
        self.assertEqual(self._status(1), "paused")
        self.assertEqual(self._status(4), "active")  # foreign untouched

    def test_bulk_start_reports_blocker_per_item(self):
        with patch("backend.user_ai.provider_configured", return_value=True):
            res = self.client.post("/agents/bulk", headers=self.one, json={
                "action": "start", "agent_ids": [2, 3]})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual((body["succeeded"], body["failed"]), (1, 1))
        self.assertIn("Page connection", body["results"][1]["error"])
        self.assertEqual(self._status(2), "active")
        self.assertEqual(self._status(3), "paused")

    def test_bulk_start_without_provider_blocked(self):
        with patch("backend.user_ai.provider_configured", return_value=False):
            res = self.client.post("/agents/bulk", headers=self.one, json={
                "action": "start", "agent_ids": [2]})
        self.assertEqual(res.json()["failed"], 1)
        self.assertIn("provider", res.json()["results"][0]["error"])
        self.assertEqual(self._status(2), "paused")

    def test_bulk_clone_starts_paused_distinct_names(self):
        res = self.client.post("/agents/bulk", headers=self.one, json={
            "action": "clone", "agent_ids": [1, 2, 4]})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual((body["succeeded"], body["failed"]), (2, 1))
        names = [r["name"] for r in body["results"][:2]]
        self.assertEqual(names, ["Alpha copy", "Beta copy"])
        for r in body["results"][:2]:
            self.assertEqual(self._status(r["new_id"]), "paused")

    def test_bulk_validation_caps(self):
        for payload in ({"action": "pause", "agent_ids": []},
                        {"action": "pause", "agent_ids": list(range(51))},
                        {"action": "delete", "agent_ids": [1]},
                        {"action": "pause", "agent_ids": [True]}):
            res = self.client.post("/agents/bulk", headers=self.one, json=payload)
            self.assertEqual(res.status_code, 422, (payload, res.text))

    def test_acknowledge_all_validates_live_alerts(self):
        alerts = self.client.get(
            "/operations/alerts?unacknowledged_only=true",
            headers=self.one).json()["items"]
        ids = [a["id"] for a in alerts]
        self.assertGreaterEqual(len(ids), 2, ids)  # 2 failed posts (+credential)
        res = self.client.post("/operations/alerts/acknowledge-all",
                               headers=self.one,
                               json={"alert_ids": ids + ["post:999:failed:0"]})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["acknowledged"], len(ids))
        self.assertEqual(body["not_found"], ["post:999:failed:0"])
        again = self.client.post("/operations/alerts/acknowledge-all",
                                 headers=self.one, json={"alert_ids": ids})
        self.assertEqual(again.json()["acknowledged"], 0)
        self.assertEqual(again.json()["already_acknowledged"], len(ids))
        remaining = self.client.get(
            "/operations/alerts?unacknowledged_only=true",
            headers=self.one).json()["items"]
        self.assertEqual(remaining, [])
        # Foreign user cannot acknowledge user 1's alerts (none left live
        # for them / ids not in their sources).
        foreign = self.client.post("/operations/alerts/acknowledge-all",
                                   headers=self.two, json={"alert_ids": ids})
        self.assertEqual(foreign.json()["acknowledged"], 0)
        with self.sessions() as db:
            self.assertEqual(
                db.query(AlertAcknowledgement).filter_by(user_id=2).count(), 0)


if __name__ == "__main__":
    unittest.main()
