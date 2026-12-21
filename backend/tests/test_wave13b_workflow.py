"""Wave 13B workflow speed: agent/influencer clone, calendar bulk shift,
notification kind filter + filtered mark-read."""
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave13b_test__.db")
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
from backend.models.keyword_action import KeywordAction
from backend.models.notification import Notification
from backend.models.page import Page
from backend.models.post import Post
from backend.models.topic_source import TopicSource
from backend.models.user import User
from backend.security.auth import token_digest


class Wave13bTests(unittest.TestCase):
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
                db.add(User(id=uid, email=f"w13b-{uid}@example.test", password="x" * 12,
                            timezone="America/New_York",
                            daily_text_limit=10, daily_image_limit=4))
                db.flush()
                db.add(Page(id=uid, user_id=uid, platform="facebook", page_id=f"pg-{uid}",
                            page_name=f"Page {uid}", access_token="t"))
                db.flush()
                db.add(AuthSession(user_id=uid, token_hash=token_digest(f"w13b-{uid}"),
                                   expires_at=self.now + timedelta(hours=1)))
            db.add(Page(id=3, user_id=1, platform="instagram", page_id="ig-1",
                        page_name="IG One", access_token="t"))
            db.flush()
            agent = Agent(
                id=1, user_id=1, page_id=1, name="Sofia", status="active",
                niche="what-if", persona={"username": "@sofia", "adjectives": ["curious"]},
                personality="bold", tone="viral", writing_style="punchy",
                instructions="playbook", posting_frequency=3,
                content_mix={"meme": 40, "educational": 60},
                posting_schedule={"type": "custom", "times": ["09:00"]},
                preferred_templates=["what-if"], caption_styles={"default": {"size_scale": 1.2}},
                template_colors={"accent": "#00D09E"}, watermark_text="@sofia",
                guardrails={"preview_mode": True, "forbidden_words": ["spam"]},
                recent_headlines=[{"title": "old"}],
            )
            agent.pages = [db.get(Page, 1), db.get(Page, 3)]
            db.add(agent)
            db.add(Agent(id=2, user_id=2, page_id=2, name="Other", status="active"))
            db.flush()
            db.add(TopicSource(agent_id=1, kind="rss", config={"url": "https://x.test/feed"},
                               enabled=True, consecutive_failures=3, last_error="boom"))
            db.add(KeywordAction(agent_id=1, keyword="GUIDE", reply_text="Sent!",
                                 dm_text="https://x.test/guide", post_id=None))
            db.add(Post(id=11, agent_id=1, page_id=1, content="history",
                        post_status="published", published_time=self.now))
            base = (self.now + timedelta(days=3)).replace(microsecond=0)
            self.base = base
            db.add_all([
                Post(id=21, agent_id=1, page_id=1, content="A", post_status="scheduled",
                     approved=True, scheduled_time=base),
                Post(id=22, agent_id=1, page_id=1, content="B", post_status="draft",
                     approved=False, scheduled_time=base + timedelta(hours=2)),
                Post(id=23, agent_id=1, page_id=1, content="C", post_status="published",
                     approved=True, scheduled_time=base, published_time=self.now),
                Post(id=24, agent_id=2, page_id=2, content="foreign",
                     post_status="scheduled", approved=True, scheduled_time=base),
            ])
            db.add_all([
                Notification(user_id=1, source_key="k1", kind="publish_failed",
                             severity="error", title="Failed", body="", href="/activity",
                             event_at=self.now),
                Notification(user_id=1, source_key="k2", kind="comment_needs_reply",
                             severity="info", title="Comment", body="", href="/comments",
                             event_at=self.now),
                Notification(user_id=1, source_key="k3", kind="publish_failed",
                             severity="error", title="Failed 2", body="", href="/activity",
                             event_at=self.now, read_at=self.now),
            ])
            db.commit()
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)
        self.one = {"Authorization": "Bearer w13b-1"}
        self.two = {"Authorization": "Bearer w13b-2"}

    # -- clone -----------------------------------------------------------
    def test_clone_agent_copies_config_not_history(self):
        res = self.client.post("/agents/1/clone", headers=self.one)
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["name"], "Sofia copy")
        self.assertEqual(body["status"], "paused")
        self.assertEqual(body["page_ids"], [1, 3])
        self.assertEqual(body["preferred_templates"], ["what-if"])
        self.assertEqual(body["guardrails"]["forbidden_words"], ["spam"])
        self.assertNotEqual(body["id"], 1)
        with self.sessions() as db:
            clone = db.get(Agent, body["id"])
            self.assertEqual(clone.persona["username"], "@sofia")
            self.assertEqual(clone.caption_styles["default"]["size_scale"], 1.2)
            self.assertEqual(clone.recent_headlines, [])
            sources = db.query(TopicSource).filter(TopicSource.agent_id == clone.id).all()
            self.assertEqual(len(sources), 1)
            self.assertEqual(sources[0].config["url"], "https://x.test/feed")
            self.assertEqual(sources[0].consecutive_failures, 0)
            self.assertIsNone(sources[0].last_error)
            kws = db.query(KeywordAction).filter(KeywordAction.agent_id == clone.id).all()
            self.assertEqual([k.keyword for k in kws], ["GUIDE"])
            posts = db.query(Post).filter(Post.agent_id == clone.id).count()
            self.assertEqual(posts, 0)
        # Second clone gets a distinct name.
        again = self.client.post("/agents/1/clone", headers=self.one)
        self.assertEqual(again.json()["name"], "Sofia copy 2")

    def test_clone_influencer_and_foreign_is_404(self):
        res = self.client.post("/influencers/1/clone", headers=self.one)
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["name"], "Sofia copy")
        self.assertEqual(res.json()["status"], "paused")
        self.assertEqual(res.json()["persona"]["username"], "@sofia")
        for path in ("/agents/1/clone", "/influencers/1/clone"):
            foreign = self.client.post(path, headers=self.two)
            self.assertEqual(foreign.status_code, 404, (path, foreign.text))

    # -- calendar bulk shift ---------------------------------------------
    def test_bulk_shift_preserves_approval_and_reports_per_item(self):
        res = self.client.post("/posts/bulk", headers=self.one, json={
            "action": "shift", "ids": [21, 22, 23, 24], "shift_minutes": 1440})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual((body["succeeded"], body["failed"]), (2, 2))
        with self.sessions() as db:
            a, b = db.get(Post, 21), db.get(Post, 22)
            self.assertTrue(a.approved)
            self.assertFalse(b.approved)  # shift must not approve
            self.assertEqual(b.post_status, "scheduled")
            for post, hours in ((a, 0), (b, 2)):
                when = post.scheduled_time
                if when.tzinfo is None:
                    when = when.replace(tzinfo=timezone.utc)
                self.assertEqual(when, self.base + timedelta(days=1, hours=hours))

    def test_bulk_shift_zero_and_into_past_refused(self):
        zero = self.client.post("/posts/bulk", headers=self.one, json={
            "action": "shift", "ids": [21], "shift_minutes": 0})
        self.assertEqual(zero.status_code, 422)
        past = self.client.post("/posts/bulk", headers=self.one, json={
            "action": "shift", "ids": [21], "shift_minutes": -60 * 24 * 10})
        self.assertEqual(past.json()["failed"], 1)
        with self.sessions() as db:
            when = db.get(Post, 21).scheduled_time
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            self.assertEqual(when, self.base)

    # -- notifications ----------------------------------------------------
    def test_notification_kind_filter_total_and_filtered_read_all(self):
        res = self.client.get("/notifications?kind=publish_failed", headers=self.one)
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["total"], 2)
        self.assertTrue(all(i["kind"] == "publish_failed" for i in body["items"]))
        unread_before = body["unread_count"]  # sync may materialise more
        self.assertGreaterEqual(unread_before, 2)
        marked = self.client.post("/notifications/read-all", headers=self.one,
                                  json={"kind": "publish_failed"})
        self.assertEqual(marked.status_code, 200, marked.text)
        self.assertEqual(marked.json()["marked_read"], 1)
        self.assertEqual(marked.json()["unread_count"], unread_before - 1)
        all_read = self.client.post("/notifications/read-all", headers=self.one, json={})
        self.assertEqual(all_read.json()["unread_count"], 0)


if __name__ == "__main__":
    unittest.main()
