"""WAVE 50 payload trimming round 2 (local).

Contracts pinned here:
- GET /operations/activity|alerts?summary=true deduplicates agent/
  Page names into id->name maps, interns repeated detail sentences
  in ``details`` behind ``detail_ref``, omits null keys and
  ``acknowledged: false``; ids/order/total match the default shape,
  which is unchanged (nulls, inline names/details, offset/limit).
- GET /agent-health?summary=true drops the per-agent quota copy
  (top-level quota stays), queue draft/published, Page id/platform,
  derivable token_status and nulls; default shape unchanged.
- GET /agent-health?quota_only=true returns only generated_at+quota
  (QuotaBar no longer downloads every agent's health).
- agents/new lazy config is frontend wiring over the Wave 46
  summary list + GET /agents/{id}; covered by Playwright, with the
  byte contract re-asserted here on fat seeded config.
"""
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

import backend.models  # noqa: F401
import backend.models.instagram_metric  # noqa: F401
from backend.api.main import create_app
from backend.models.agent import Agent
from backend.models.agent_action_log import AgentActionLog
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.comment import Comment
from backend.models.operations import Job, SecurityEvent
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.security.auth import token_digest

UTC = timezone.utc
FAT = "config " * 400


class Wave50PayloadTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        self.now = datetime.now(UTC)
        for target in ("backend.db.session.SessionLocal",
                       "backend.api.routes.auth.SessionLocal"):
            patcher = patch(target, self.sessions)
            patcher.start()
            self.addCleanup(patcher.stop)
        with self.sessions() as db:
            db.add(User(id=1, email="w50@example.test", password="x",
                        timezone="America/New_York",
                        daily_text_limit=100, daily_image_limit=20))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook",
                        page_id="pg-1", page_name="Beauty Page",
                        access_token="enc"))
            db.add(Page(id=2, user_id=1, platform="facebook",
                        page_id="pg-2", page_name="Broken Page",
                        access_token="enc",
                        credential_issue_at=self.now))
            db.flush()
            for aid in range(1, 4):
                db.add(Agent(
                    id=aid, user_id=1, page_id=1, name=f"Agent {aid}",
                    description="desc", personality="bold", tone="warm",
                    writing_style=FAT, instructions=FAT, status="active",
                    posting_frequency=3, hashtag_bank=["#a"] * 100,
                    posting_schedule={"type": "custom",
                                      "times": ["09:00"],
                                      "timezone": "America/New_York"}))
            db.flush()
            for i in range(6):
                db.add(Post(id=i + 1, agent_id=(i % 3) + 1, page_id=1,
                            content="caption", content_type="text",
                            post_status="failed" if i % 2 else "published",
                            published_time=self.now - timedelta(minutes=i)))
            db.flush()
            for i in range(3):
                db.add(Comment(id=i + 1, post_id=i + 1,
                               comment_id=f"c{i}", author="Fan",
                               content="hi", reply_status="failed",
                               created_at=self.now - timedelta(minutes=i)))
                db.add(Job(id=f"job-{i}", user_id=1,
                           kind="generate_post",
                           payload={"agent_id": 1},
                           fingerprint="f" * 64, status="failed",
                           created_at=self.now - timedelta(minutes=i),
                           finished_at=self.now - timedelta(minutes=i)))
                db.add(AgentActionLog(
                    agent_id=1, action_type="publish_post",
                    target_id=str(i + 1),
                    created_at=self.now - timedelta(minutes=i)))
                db.add(SecurityEvent(
                    user_id=1, event_type="login",
                    detail="Signed in from a new device",
                    created_at=self.now - timedelta(minutes=i)))
            db.add(AuthSession(user_id=1, token_hash=token_digest("w50"),
                               expires_at=self.now + timedelta(hours=1)))
            db.commit()
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)
        self.headers = {"Authorization": "Bearer w50"}

    # -- operations activity/alerts -------------------------------------

    def test_activity_summary_dedupes_default_unchanged(self):
        params = {"limit": 50, "include_total": "true"}
        full = self.client.get("/operations/activity", params=params,
                               headers=self.headers)
        self.assertEqual(full.status_code, 200, full.text)
        full_body = full.json()
        self.assertIn("offset", full_body)
        self.assertNotIn("details", full_body)
        self.assertTrue(any(i["agent_name"] == "Agent 1"
                            for i in full_body["items"]))
        self.assertTrue(any(i["agent_name"] is None
                            for i in full_body["items"]))

        summary = self.client.get(
            "/operations/activity",
            params={**params, "summary": "true"}, headers=self.headers)
        self.assertEqual(summary.status_code, 200, summary.text)
        body = summary.json()
        self.assertEqual(body["total"], full_body["total"])
        self.assertEqual([i["id"] for i in body["items"]],
                         [i["id"] for i in full_body["items"]])
        self.assertNotIn("offset", body)
        self.assertEqual(body["agents"]["1"], "Agent 1")
        self.assertEqual(body["pages"]["1"], "Beauty Page")
        for row in body["items"]:
            self.assertNotIn("agent_name", row)
            self.assertNotIn("page_name", row)
            self.assertTrue(all(v is not None for v in row.values()))
        # Every default detail is recoverable inline or via detail_ref.
        recovered = [
            row.get("detail") or body["details"][row["detail_ref"]]
            for row in body["items"]]
        self.assertEqual(recovered,
                         [i["detail"] for i in full_body["items"]])
        self.assertIn("Agent action recorded", body["details"])
        self.assertLess(len(summary.content), len(full.content))

    def test_alerts_summary_acknowledged_only_when_true(self):
        full = self.client.get("/operations/alerts", headers=self.headers)
        self.assertEqual(full.status_code, 200, full.text)
        self.assertTrue(full.json()["items"])
        self.assertTrue(all(i["acknowledged"] is False
                            for i in full.json()["items"]))
        alert_id = full.json()["items"][0]["id"]

        summary = self.client.get(
            "/operations/alerts", params={"summary": "true"},
            headers=self.headers)
        self.assertTrue(all("acknowledged" not in i
                            for i in summary.json()["items"]))
        self.assertLess(len(summary.content), len(full.content))

        ack = self.client.post(
            f"/operations/alerts/{alert_id}/acknowledge",
            headers=self.headers)
        self.assertEqual(ack.status_code, 200, ack.text)
        after = self.client.get(
            "/operations/alerts", params={"summary": "true"},
            headers=self.headers)
        acked = [i for i in after.json()["items"]
                 if i["id"] == alert_id]
        self.assertEqual(len(acked), 1)
        self.assertIs(acked[0]["acknowledged"], True)

    # -- agent health -----------------------------------------------------

    def test_agent_health_summary_and_quota_only(self):
        full = self.client.get("/agent-health", headers=self.headers)
        self.assertEqual(full.status_code, 200, full.text)
        item = full.json()["agents"][0]
        self.assertEqual(item["quota"], full.json()["quota"])
        self.assertIn("token_status", item)
        self.assertIn("draft", item["queue"])
        self.assertIn("platform", item["pages"][0])
        self.assertIn("last_run_status", item)

        summary = self.client.get("/agent-health",
                                  params={"summary": "true"},
                                  headers=self.headers)
        self.assertEqual(summary.status_code, 200, summary.text)
        body = summary.json()
        self.assertEqual(body["quota"], full.json()["quota"])
        self.assertEqual(body["summary"], full.json()["summary"])
        self.assertEqual(len(body["agents"]), 3)
        for row in body["agents"]:
            self.assertNotIn("quota", row)
            self.assertNotIn("token_status", row)
            self.assertEqual(set(row["queue"]),
                             {"scheduled", "queued", "overdue"})
            self.assertEqual(set(row["pages"][0]),
                             {"name", "token_status"})
            self.assertTrue(all(v is not None for v in row.values()))
        self.assertLess(len(summary.content), len(full.content))

        quota = self.client.get("/agent-health",
                                params={"quota_only": "true"},
                                headers=self.headers)
        self.assertEqual(quota.status_code, 200, quota.text)
        self.assertEqual(set(quota.json()), {"generated_at", "quota"})
        self.assertEqual(quota.json()["quota"], full.json()["quota"])
        self.assertLess(len(quota.content), len(full.content) // 4)

    # -- agents/new lazy config byte contract -----------------------------

    def test_agents_new_initial_list_is_summary_sized(self):
        full = self.client.get("/agents", params={"user_id": 1},
                               headers=self.headers)
        summary = self.client.get(
            "/agents", params={"user_id": 1, "summary": "true"},
            headers=self.headers)
        self.assertEqual(
            [(r["id"], r["name"]) for r in summary.json()],
            [(r["id"], r["name"]) for r in full.json()])
        self.assertLess(len(summary.content), len(full.content) // 4)
        # The lazy fetch still returns the full copyable config.
        one = self.client.get("/agents/1", headers=self.headers)
        self.assertEqual(one.json()["instructions"], FAT)


if __name__ == "__main__":
    unittest.main()
