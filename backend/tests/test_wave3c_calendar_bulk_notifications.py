"""WAVE 3C: content calendar, bulk post actions, notifications centre."""
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///./__wave3c_test__.db")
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
from backend.models.comment import Comment
from backend.models.notification import Notification
from backend.models.operations import GenerationUsage
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.security.auth import token_digest


class Wave3cTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.sessions = sessionmaker(engine, autoflush=False)
        self.now = datetime.now(timezone.utc)
        for target in ("backend.db.session.SessionLocal", "backend.api.routes.auth.SessionLocal"):
            patcher = patch(target, self.sessions)
            patcher.start()
            self.addCleanup(patcher.stop)
        with self.sessions() as db:
            for uid in (1, 2):
                db.add(User(id=uid, email=f"w3c-{uid}@example.test", password="x",
                            timezone="America/New_York",
                            daily_text_limit=10, daily_image_limit=4))
                db.flush()
                db.add(Page(id=uid, user_id=uid, platform="facebook", page_id=f"pg-{uid}",
                            page_name=f"Page {uid}", access_token="enc",
                            credential_issue_at=self.now if uid == 1 else None))
                db.flush()
                db.add(Agent(id=uid, user_id=uid, page_id=uid, name=f"Agent {uid}", status="active",
                             posting_schedule={"type": "custom", "times": ["09:00", "17:30"],
                                               "timezone": "America/New_York"}))
                db.add(AuthSession(user_id=uid, token_hash=token_digest(f"w3c-{uid}"),
                                   expires_at=self.now + timedelta(hours=1)))
            # Owner 1 posts: two conflicting scheduled, one draft, one published
            # with IG failure, one failed. Owner 2: one scheduled (isolation).
            base = (self.now + timedelta(days=2)).replace(hour=14, minute=0, second=0, microsecond=0)
            self.base = base
            db.add_all([
                Post(id=11, agent_id=1, page_id=1, content="A", post_status="scheduled",
                     approved=True, scheduled_time=base),
                Post(id=12, agent_id=1, page_id=1, content="B", post_status="scheduled",
                     approved=True, scheduled_time=base + timedelta(minutes=10)),
                Post(id=13, agent_id=1, page_id=1, content="C draft", post_status="draft"),
                Post(id=14, agent_id=1, page_id=1, content="D published", post_status="published",
                     approved=True, published_time=self.now - timedelta(hours=2),
                     platform_post_id="fb-14", instagram_status="failed"),
                Post(id=15, agent_id=1, page_id=1, content="E failed", post_status="failed",
                     approved=True, scheduled_time=self.now - timedelta(hours=1),
                     publish_started_at=self.now - timedelta(hours=1),
                     error_message="Graph error"),
                Post(id=21, agent_id=2, page_id=2, content="other", post_status="scheduled",
                     approved=True, scheduled_time=base),
            ])
            db.flush()
            db.add(Comment(id=31, post_id=14, comment_id="c-31", author="Ana",
                           content="What time?", reply_status="pending",
                           created_at=self.now - timedelta(minutes=30)))
            from zoneinfo import ZoneInfo
            day = self.now.astimezone(ZoneInfo("America/New_York")).date().isoformat()
            db.add(GenerationUsage(user_id=1, day=day, kind="text", count=10))
            db.commit()
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)
        self.one = {"Authorization": "Bearer w3c-1"}
        self.two = {"Authorization": "Bearer w3c-2"}

    # -- calendar ---------------------------------------------------------
    def test_calendar_timezone_conflicts_and_slots(self):
        start = (self.base - timedelta(days=1)).isoformat()
        end = (self.base + timedelta(days=1)).isoformat()
        r = self.client.get("/calendar", params={"from_iso": start, "to_iso": end}, headers=self.one)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["timezone"], "America/New_York")
        ids = [i["id"] for i in body["items"]]
        self.assertEqual(ids, [11, 12])  # owner 2's post excluded
        first = body["items"][0]
        # 14:00 UTC is 09:00 or 10:00 in New York depending on DST; the
        # server-computed local fields must agree with ZoneInfo either way.
        from zoneinfo import ZoneInfo
        local = self.base.astimezone(ZoneInfo("America/New_York"))
        self.assertEqual(first["local_date"], local.date().isoformat())
        self.assertEqual(first["local_time"], local.strftime("%H:%M"))
        self.assertEqual(first["conflicts_with"], [12])
        self.assertTrue(any("Conflict" in h for h in first["hints"]))
        self.assertTrue(body["queue_slots"])
        self.assertEqual(body["queue_slots"][0]["times"], ["09:00", "17:30"])

    def test_calendar_rejects_bad_and_oversized_ranges(self):
        r = self.client.get("/calendar", params={
            "from_iso": self.now.isoformat(),
            "to_iso": (self.now + timedelta(days=90)).isoformat()}, headers=self.one)
        self.assertEqual(r.status_code, 422)
        r = self.client.get("/calendar", params={
            "from_iso": "nope", "to_iso": self.now.isoformat()}, headers=self.one)
        self.assertEqual(r.status_code, 422)

    def test_reschedule_past_time_rejected_shared_policy(self):
        past = (self.now - timedelta(days=1)).isoformat()
        r = self.client.patch("/posts/11", json={"scheduled_time": past}, headers=self.one)
        self.assertEqual(r.status_code, 422, r.text)
        r = self.client.post("/posts/bulk", json={
            "action": "schedule", "ids": [11], "scheduled_time": past}, headers=self.one)
        self.assertEqual(r.status_code, 422, r.text)

    # -- bulk -------------------------------------------------------------
    def test_bulk_approve_schedule_delete_per_item(self):
        future = (self.now + timedelta(days=3)).replace(microsecond=0)
        r = self.client.post("/posts/bulk", json={
            "action": "schedule", "ids": [13, 14, 21, 999],
            "scheduled_time": future.isoformat(), "stagger_minutes": 60}, headers=self.one)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual((body["succeeded"], body["failed"]), (1, 3))
        by_id = {x["id"]: x for x in body["results"]}
        self.assertTrue(by_id[13]["ok"])
        self.assertEqual(by_id[13]["post_status"], "scheduled")
        self.assertFalse(by_id[14]["ok"])   # published
        self.assertFalse(by_id[21]["ok"])   # other owner's, reported as missing
        self.assertEqual(by_id[21]["error"], "Post not found")
        self.assertFalse(by_id[999]["ok"])
        with self.sessions() as db:
            self.assertTrue(db.get(Post, 13).approved)
            self.assertEqual(db.get(Post, 21).scheduled_time.replace(tzinfo=timezone.utc), self.base)

        r = self.client.post("/posts/bulk", json={
            "action": "approve", "ids": [11, 14]}, headers=self.one)
        self.assertEqual([x["ok"] for x in r.json()["results"]], [True, False])

        r = self.client.post("/posts/bulk", json={
            "action": "delete", "ids": [12, 14]}, headers=self.one)
        self.assertEqual([x["ok"] for x in r.json()["results"]], [True, False])
        with self.sessions() as db:
            self.assertIsNone(db.get(Post, 12))
            self.assertIsNotNone(db.get(Post, 14))

    def test_bulk_stagger_and_validation(self):
        future = (self.now + timedelta(days=3)).replace(microsecond=0)
        r = self.client.post("/posts/bulk", json={
            "action": "schedule", "ids": [11, 12],
            "scheduled_time": future.isoformat(), "stagger_minutes": 30}, headers=self.one)
        results = r.json()["results"]
        times = [datetime.fromisoformat(x["scheduled_time"]) for x in results]
        self.assertEqual(times[1] - times[0], timedelta(minutes=30))
        self.assertEqual(self.client.post("/posts/bulk", json={
            "action": "schedule", "ids": [11]}, headers=self.one).status_code, 422)
        self.assertEqual(self.client.post("/posts/bulk", json={
            "action": "approve", "ids": []}, headers=self.one).status_code, 422)

    # -- notifications ----------------------------------------------------
    def test_notifications_generated_idempotent_and_read_state(self):
        r = self.client.get("/notifications", headers=self.one)
        self.assertEqual(r.status_code, 200, r.text)
        kinds = {i["kind"] for i in r.json()["items"]}
        self.assertTrue({
            "publish_success", "publish_failed", "instagram_crosspost_failed",
            "comment_needs_reply", "quota", "token_issue",
        } <= kinds, kinds)
        unread = r.json()["unread_count"]
        self.assertGreaterEqual(unread, 6)

        # Re-reading does not duplicate.
        again = self.client.get("/notifications", headers=self.one).json()
        self.assertEqual(again["unread_count"], unread)
        self.assertEqual(len(again["items"]), len(r.json()["items"]))

        # Owner 2 sees none of owner 1's notifications.
        other = self.client.get("/notifications", headers=self.two).json()
        self.assertEqual(other["items"], [])
        self.assertEqual(other["unread_count"], 0)

        # Mark one read; it stays read after another sync.
        target = r.json()["items"][0]["id"]
        marked = self.client.post(f"/notifications/{target}/read", headers=self.one)
        self.assertEqual(marked.json()["unread_count"], unread - 1)
        self.assertEqual(
            self.client.post(f"/notifications/{target}/read", headers=self.two).status_code, 404)
        after = self.client.get("/notifications", params={"unread_only": True},
                                headers=self.one).json()
        self.assertEqual(after["unread_count"], unread - 1)
        self.assertNotIn(target, [i["id"] for i in after["items"]])

        # Read all.
        done = self.client.post("/notifications/read-all", headers=self.one).json()
        self.assertEqual(done["unread_count"], 0)
        self.assertEqual(self.client.get("/notifications/unread-count",
                                         headers=self.one).json()["unread_count"], 0)
        with self.sessions() as db:
            self.assertTrue(all(n.read_at for n in db.query(Notification).all()))


if __name__ == "__main__":
    unittest.main()
