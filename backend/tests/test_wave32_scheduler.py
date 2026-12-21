"""Wave 32: scheduler/calendar/evergreen/series speed + correctness.

Bulk dry-run preview (conflicts incl. self/approval-draft, no writes),
bulk cancel, post-move conflict reporting, calendar neighbour/draft
conflicts + malformed slot times + bounded content, evergreen bulk +
remix preview, series schedule preview == apply.
"""
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave32_test__.db")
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


class Wave32Tests(unittest.TestCase):
    def setUp(self):
        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.sessions = sessionmaker(engine, autoflush=False)
        self.now = datetime.now(timezone.utc).replace(microsecond=0)
        for target in ("backend.db.session.SessionLocal",
                       "backend.api.routes.auth.SessionLocal"):
            patcher = patch(target, self.sessions)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.base = self.now + timedelta(days=2)
        with self.sessions() as db:
            for uid in (1, 2):
                db.add(User(id=uid, email=f"w32-{uid}@example.test",
                            password="x", timezone="UTC",
                            daily_text_limit=10, daily_image_limit=4))
                db.flush()
                db.add(Page(id=uid, user_id=uid, platform="facebook",
                            page_id=f"pg-{uid}", page_name=f"Page {uid}",
                            access_token="x"))
                db.flush()
                db.add(Agent(
                    id=uid, user_id=uid, page_id=uid, name=f"Agent {uid}",
                    status="active",
                    posting_schedule={
                        "type": "custom",
                        # malformed entries must not 500 the calendar
                        "times": ["9:00", "bad", "25:99", 17, "17:30"],
                        "timezone": "UTC"}))
                db.add(AuthSession(
                    user_id=uid, token_hash=token_digest(f"w32-{uid}"),
                    expires_at=self.now + timedelta(hours=1)))
            db.add_all([
                # queue anchor + approval draft holding a slot nearby
                Post(id=11, agent_id=1, page_id=1, content="anchor",
                     post_status="scheduled", approved=True,
                     scheduled_time=self.base),
                Post(id=12, agent_id=1, page_id=1, content="approval draft",
                     post_status="draft", approved=False,
                     scheduled_time=self.base + timedelta(hours=3)),
                Post(id=13, agent_id=1, page_id=1, content="movable",
                     post_status="scheduled", approved=True,
                     scheduled_time=self.base + timedelta(days=1)),
                Post(id=14, agent_id=1, page_id=1, content="x" * 900,
                     post_status="published", approved=True,
                     published_time=self.now - timedelta(hours=1),
                     platform_post_id="fb-14", evergreen=True,
                     evergreen_cooldown_days=30, evergreen_max_recycles=6,
                     evergreen_vary_caption=True),
                Post(id=15, agent_id=1, page_id=1, content="candidate",
                     post_status="published", approved=True,
                     published_time=self.now - timedelta(hours=2),
                     platform_post_id="fb-15"),
                Post(id=21, agent_id=2, page_id=2, content="foreign",
                     post_status="published", approved=True,
                     published_time=self.now - timedelta(hours=1),
                     platform_post_id="fb-21"),
            ])
            db.commit()
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)
        self.one = {"Authorization": "Bearer w32-1"}
        self.two = {"Authorization": "Bearer w32-2"}

    def _post(self, post_id):
        with self.sessions() as db:
            post = db.get(Post, post_id)
            return (post.post_status, post.approved,
                    post.scheduled_time.replace(tzinfo=timezone.utc)
                    if post.scheduled_time else None,
                    bool(post.evergreen))

    # -- bulk preview / cancel -------------------------------------------
    def test_bulk_shift_preview_conflicts_and_no_writes(self):
        # Move #13 back 1 day onto the anchor: conflict with #11.
        r = self.client.post("/posts/bulk", headers=self.one, json={
            "action": "shift", "ids": [13], "shift_minutes": -1440,
            "dry_run": True})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertTrue(body["dry_run"])
        self.assertEqual(body["conflict_count"], 1)
        self.assertEqual(body["results"][0]["conflicts_with"], [11])
        # Nothing moved.
        self.assertEqual(self._post(13)[2], self.base + timedelta(days=1))

    def test_bulk_preview_sees_approval_draft_and_self_conflicts(self):
        # Schedule #13 + a second movable 10 min apart (stagger) onto
        # the approval draft's slot: draft conflict + self conflict.
        with self.sessions() as db:
            db.add(Post(id=16, agent_id=1, page_id=1, content="second",
                        post_status="draft", approved=False))
            db.commit()
        target = self.base + timedelta(hours=3)
        r = self.client.post("/posts/bulk", headers=self.one, json={
            "action": "schedule", "ids": [13, 16],
            "scheduled_time": target.isoformat(), "stagger_minutes": 10,
            "dry_run": True})
        body = r.json()
        by_id = {x["id"]: x for x in body["results"]}
        self.assertIn(12, by_id[13]["conflicts_with"])  # approval draft
        self.assertIn(16, by_id[13]["conflicts_with"])  # self-batch
        self.assertIn(13, by_id[16]["conflicts_with"])
        self.assertEqual(self._post(13)[2], self.base + timedelta(days=1))

    def test_bulk_apply_reports_conflicts_and_cancel(self):
        r = self.client.post("/posts/bulk", headers=self.one, json={
            "action": "shift", "ids": [13], "shift_minutes": -1440})
        body = r.json()
        self.assertEqual(body["conflict_count"], 1)
        self.assertEqual(body["results"][0]["conflicts_with"], [11])
        # Cancel keeps the record, unapproves; published/foreign refuse.
        r = self.client.post("/posts/bulk", headers=self.one, json={
            "action": "cancel", "ids": [13, 14, 21]})
        body = r.json()
        self.assertEqual((body["succeeded"], body["failed"]), (1, 2))
        self.assertEqual(self._post(13)[:2], ("canceled", False))
        # Dry-run cancel writes nothing.
        r = self.client.post("/posts/bulk", headers=self.one, json={
            "action": "cancel", "ids": [11], "dry_run": True})
        self.assertTrue(r.json()["results"][0]["ok"])
        self.assertEqual(self._post(11)[0], "scheduled")

    # -- calendar ---------------------------------------------------------
    def test_calendar_neighbour_draft_conflicts_slots_and_preview(self):
        # Window starts after the anchor: #12 (draft, +3h) is inside,
        # its conflict partner... use status=draft,scheduled window
        # around #11/#13 edge instead: window [base+10m, base+2d)
        # contains #12 and #13; #11 sits 10m before the window and
        # must still flag... #12 is 3h from #11, so instead move #13
        # via bulk onto base+20m first (inside window, anchor outside).
        with self.sessions() as db:
            post = db.get(Post, 13)
            post.scheduled_time = self.base + timedelta(minutes=20)
            db.commit()
        start = (self.base + timedelta(minutes=10)).isoformat()
        end = (self.base + timedelta(days=1)).isoformat()
        r = self.client.get("/calendar", headers=self.one, params={
            "from_iso": start, "to_iso": end,
            "status": "scheduled,draft,published"})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        by_id = {i["id"]: i for i in body["items"]}
        self.assertNotIn(11, by_id)
        self.assertIn(11, by_id[13]["conflicts_with"])  # neighbour outside
        # Malformed slot times normalised/ignored, never a 500.
        self.assertEqual(body["queue_slots"][0]["times"], ["09:00", "17:30"])
        # Published long caption is a bounded preview.
        start = (self.now - timedelta(days=1)).isoformat()
        end = (self.now + timedelta(days=1)).isoformat()
        r = self.client.get("/calendar", headers=self.one, params={
            "from_iso": start, "to_iso": end})
        item = {i["id"]: i for i in r.json()["items"]}[14]
        self.assertEqual(len(item["content"]), 280)
        self.assertTrue(item["content_truncated"])

    # -- evergreen --------------------------------------------------------
    def test_evergreen_bulk_and_remix_preview(self):
        r = self.client.get("/evergreen", headers=self.one)
        self.assertEqual(r.status_code, 200, r.text)
        item = {i["post_id"]: i for i in r.json()["items"]}[14]
        self.assertTrue(item["content_truncated"])
        self.assertEqual(len(item["content"]), 500)
        self.assertTrue(item["remix_preview"])
        self.assertNotEqual(item["remix_preview"].strip(),
                            ("x" * 900).strip())
        # Bulk mark candidate + foreign + unpublished in one call.
        r = self.client.post("/evergreen/bulk", headers=self.one, json={
            "ids": [15, 21, 13], "evergreen": True, "cooldown_days": 14,
            "max_recycles": 3, "vary_caption": True})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual((body["succeeded"], body["failed"]), (1, 2))
        self.assertTrue(self._post(15)[3])
        self.assertFalse(self._post(21)[3])
        # Bulk turn off.
        r = self.client.post("/evergreen/bulk", headers=self.one, json={
            "ids": [14, 15], "evergreen": False})
        self.assertEqual(r.json()["succeeded"], 2)
        self.assertFalse(self._post(14)[3])

    # -- series -----------------------------------------------------------
    def test_series_preview_matches_apply_with_conflicts(self):
        start = self.base + timedelta(minutes=15)  # conflicts anchor #11
        r = self.client.post("/series", headers=self.one, json={
            "title": "Wave32 series", "agent_id": 1, "part_count": 2,
            "cadence_hours": 24,
            "parts": [{"title": "One", "body": "first body"},
                      {"title": "Two", "body": "second body"}],
            "schedule": False})
        self.assertEqual(r.status_code, 200, r.text)
        series_id = r.json()["series"]["id"]
        r = self.client.post(
            f"/series/{series_id}/schedule-preview", headers=self.one,
            json={"start_at": start.isoformat(), "cadence_hours": 24})
        self.assertEqual(r.status_code, 200, r.text)
        preview = r.json()
        self.assertEqual(len(preview["planned"]), 2)
        self.assertEqual(preview["planned"][0]["conflicts_with"], [11])
        # Part 2 (+24h) lands 15m after movable #13.
        self.assertEqual(preview["planned"][1]["conflicts_with"], [13])
        self.assertEqual(preview["conflict_count"], 2)
        # Preview wrote nothing.
        r = self.client.get(f"/series/{series_id}", headers=self.one)
        self.assertEqual(r.json()["series"]["scheduled_count"], 0)
        # Apply lands exactly where preview said, conflicts reported.
        r = self.client.post(
            f"/series/{series_id}/schedule", headers=self.one,
            json={"start_at": start.isoformat(), "cadence_hours": 24})
        self.assertEqual(r.status_code, 200, r.text)
        applied = r.json()
        self.assertEqual(
            [row["scheduled_time"] for row in applied["scheduled"]],
            [row["scheduled_time"] for row in preview["planned"]])
        self.assertEqual(applied["scheduled"][0]["conflicts_with"], [11])
        self.assertEqual(applied["conflict_count"], 2)
        # Foreign preview 404s.
        r = self.client.post(
            f"/series/{series_id}/schedule-preview", headers=self.two,
            json={})
        self.assertEqual(r.status_code, 404)


if __name__ == "__main__":
    unittest.main()
