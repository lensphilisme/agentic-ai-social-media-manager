"""Best-time auto-scheduling: "auto" agent slots use the Page's own
proven best hours when analytics are sufficient, and fall back to the
existing default slots — labelled as such — when they are not.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.models.agent import Agent
from backend.models.analytics import Analytics
from backend.models.base import Base
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.scheduler.policy import ScheduleConfig, compute_next_slots, resolve_auto_slots

UTC = timezone.utc
NY = ZoneInfo("America/New_York")


class BestTimeSchedulingTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        with self.sessions() as db:
            db.add(User(id=1, email="u1@local", password="unused",
                        timezone="America/New_York"))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="111",
                        page_name="Page 1", access_token="fake"))
            db.flush()
            db.add(Agent(id=1, user_id=1, page_id=1, name="Agent 1",
                         posting_schedule={"type": "auto", "posts_per_day": 1}))
            db.commit()

    def tearDown(self):
        self.engine.dispose()

    def _measured(self, db, *, when, points):
        post = Post(agent_id=1, page_id=1, content="hello", content_type="text",
                    post_status="published", published_time=when,
                    engagement_points=points)
        db.add(post)
        db.commit()
        db.refresh(post)
        db.add(Analytics(post_id=post.id, likes=points, comments=0, shares=0,
                         impressions=1000, engagement_rate=0.05,
                         engagement_points=points,
                         timestamp=datetime(2026, 12, 2, tzinfo=UTC)))
        db.commit()

    def _seed_sufficient(self, db):
        # Tuesdays 14:00 UTC = 09:00 New York, strong (3 posts);
        # six weak posts at 20:00 UTC = 15:00 NY on other days.
        for week in range(3):
            self._measured(db, when=datetime(2026, 11, 3, 14, tzinfo=UTC)
                           + timedelta(weeks=week), points=100)
        for i in range(6):
            self._measured(db, when=datetime(2026, 11, 4 + i, 20, tzinfo=UTC),
                           points=5)

    def test_sufficient_data_picks_best_hour_in_schedule_timezone(self):
        cfg = ScheduleConfig(type="auto", timezone="America/New_York",
                             posts_per_day=1)
        now = datetime(2026, 12, 17, 12, tzinfo=UTC)  # 07:00 NY
        with self.sessions() as db:
            self._seed_sufficient(db)
            slots, basis = resolve_auto_slots(
                cfg, db=db, user_id=1, page_id=1, now_utc=now, horizon_hours=36)
        self.assertEqual(basis["source"], "best-time")
        self.assertEqual(basis["best_hours"], [9])
        self.assertEqual(basis["filled_from_default"], 0)
        self.assertEqual(basis["strongest_slot"]["weekday_label"], "Tuesday")
        self.assertTrue(slots)
        # Every slot is 09:00 New York wall-clock, whatever the UTC hour.
        self.assertTrue(all(s.astimezone(NY).hour == 9 for s in slots))
        self.assertEqual(slots[0], datetime(2026, 12, 17, 14, tzinfo=UTC))

    def test_insufficient_data_falls_back_to_defaults_honestly(self):
        cfg = ScheduleConfig(type="auto", timezone="America/New_York",
                             posts_per_day=3)
        now = datetime(2026, 12, 17, 12, tzinfo=UTC)
        with self.sessions() as db:
            self._measured(db, when=datetime(2026, 12, 1, 14, tzinfo=UTC), points=50)
            slots, basis = resolve_auto_slots(
                cfg, db=db, user_id=1, page_id=1, now_utc=now, horizon_hours=36)
        self.assertEqual(basis["source"], "default")
        self.assertIn("at least 8", basis["reason"])
        self.assertEqual(basis["posts_analyzed"], 1)
        expected = compute_next_slots(
            ScheduleConfig(type="frequency", timezone="America/New_York",
                           posts_per_day=3),
            now_utc=now, horizon_hours=36)
        self.assertEqual(slots, expected)
        self.assertEqual(sorted({s.astimezone(NY).hour for s in slots}), [9, 13, 17])

    def test_no_data_at_all_is_default_with_reason(self):
        cfg = ScheduleConfig(type="auto", timezone="UTC", posts_per_day=1)
        with self.sessions() as db:
            slots, basis = resolve_auto_slots(
                cfg, db=db, user_id=1, page_id=1,
                now_utc=datetime(2026, 12, 17, 12, tzinfo=UTC))
        self.assertEqual(basis["source"], "default")
        self.assertIn("No measured posts", basis["reason"])
        self.assertTrue(all(s.hour == 15 for s in slots))  # 1/day default

    def test_extra_daily_slots_fill_from_defaults_and_say_so(self):
        # Only hour 9 is proven strong; hour 15 has 6 weak posts (also
        # >= per-slot minimum, so it is the second proven hour). Asking
        # for 3/day fills the third from defaults, labelled.
        cfg = ScheduleConfig(type="auto", timezone="America/New_York",
                             posts_per_day=3)
        now = datetime(2026, 12, 17, 12, tzinfo=UTC)
        with self.sessions() as db:
            self._seed_sufficient(db)
            slots, basis = resolve_auto_slots(
                cfg, db=db, user_id=1, page_id=1, now_utc=now, horizon_hours=36)
        self.assertEqual(basis["source"], "best-time")
        self.assertEqual(basis["best_hours"], [9, 15])
        self.assertEqual(basis["filled_from_default"], 1)
        self.assertEqual(len(basis["hours"]), 3)
        self.assertIn(9, basis["hours"])

    def test_other_pages_data_does_not_leak_into_this_page(self):
        # Sufficient data exists, but for a different Page of the user:
        # this Page must still get honest defaults.
        cfg = ScheduleConfig(type="auto", timezone="America/New_York",
                             posts_per_day=1)
        with self.sessions() as db:
            db.add(Page(id=2, user_id=1, platform="facebook", page_id="222",
                        page_name="Page 2", access_token="fake"))
            db.commit()
            self._seed_sufficient(db)  # page 1 data
            slots, basis = resolve_auto_slots(
                cfg, db=db, user_id=1, page_id=2,
                now_utc=datetime(2026, 12, 17, 12, tzinfo=UTC))
        self.assertEqual(basis["source"], "default")
        self.assertEqual(basis["posts_analyzed"], 0)

    def test_auto_type_is_accepted_by_agent_schema_and_normalizer(self):
        from backend.api.schemas.agent import AgentUpdateRequest
        payload = AgentUpdateRequest(
            posting_schedule={"type": "auto", "posts_per_day": 2,
                              "timezone": "America/New_York"})
        self.assertEqual(payload.posting_schedule["type"], "auto")
        from backend.workers.tasks import _normalize_schedule
        agent = Agent(id=9, user_id=1, page_id=1, name="A", posting_frequency=2,
                      posting_schedule={"type": "auto", "posts_per_day": 2})
        cfg = _normalize_schedule(agent, "America/New_York")
        self.assertEqual((cfg.type, cfg.posts_per_day), ("auto", 2))
        # Outside the queue, auto degrades to frequency defaults.
        slots = compute_next_slots(cfg, now_utc=datetime(2026, 12, 17, 12, tzinfo=UTC))
        self.assertTrue(slots)


    def test_ensure_queue_auto_agent_schedules_at_best_hour_and_reports_basis(self):
        from backend.models.topic import Topic
        from backend.workers import tasks
        with self.sessions() as db:
            self._seed_sufficient(db)
            agent = db.get(Agent, 1)
            agent.status = "active"
            agent.content_mix = {"text": 100}
            agent.posting_schedule = {"type": "auto", "posts_per_day": 1,
                                      "timezone": "America/New_York"}
            topic = Topic(agent_id=1, title="T", status="new")
            db.add(topic)
            db.commit()
            topic_id = topic.id
        bundle = SimpleNamespace(
            selected=[SimpleNamespace(id=topic_id, title="T")],
            bundle_text="T", claimed_selected_ids=[topic_id])
        engine = MagicMock()
        engine.generate.return_value = SimpleNamespace(
            output={"hook": "Hook", "body": "Body", "hashtags": []})
        with patch.object(tasks, "SessionLocal", self.sessions), \
             patch.object(tasks, "ContentGenerationEngine", return_value=engine), \
             patch.object(tasks, "MediaGenerationEngine"), \
             patch("backend.topics.service.claim_and_bundle_latest", return_value=bundle), \
             patch("backend.topics.service.mark_topics_used", return_value=1), \
             patch("backend.topics.service.release_topics", return_value=0):
            result = tasks.ensure_scheduled_queue(agent_id=1, buffer_posts=1,
                                                  horizon_hours=72)
        self.assertEqual(result["created"], 1, result)
        self.assertEqual(len(result["schedule_basis"]), 1)
        basis = result["schedule_basis"][0]
        self.assertEqual((basis["source"], basis["best_hours"]), ("best-time", [9]))
        with self.sessions() as db:
            scheduled = (db.query(Post)
                         .filter(Post.post_status == "scheduled").one())
            when = scheduled.scheduled_time
            if when.tzinfo is None:
                when = when.replace(tzinfo=UTC)
            self.assertEqual(when.astimezone(NY).hour, 9)


if __name__ == "__main__":
    unittest.main()
