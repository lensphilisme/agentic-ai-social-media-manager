"""WAVE 7 perf: notifications cached sync, calendar pagination,
best-time SQL aggregation.

Behaviour contracts pinned here:
- notification reads sync at most once per TTL window and say so
  (``sync.cached`` / ``max_staleness_seconds``); ``?refresh=true`` and
  read-all force a sync; candidate semantics (lookback, IG-failure and
  uncertain exceptions) are unchanged by the SQL pushdown.
- calendar defaults reproduce the pre-wave-7 response; limit/offset page
  through the same stable order with has_more/next_offset.
- best-time aggregates in one SQL query and matches a brute-force
  Python reference across DST and a +05:30 zone, latest snapshot only,
  engagement_rate averaged only over impressions>0 posts.
"""
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from zoneinfo import ZoneInfo

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.analytics.queries import best_time_to_post
from backend.api.main import create_app
from backend.models.agent import Agent
from backend.models.analytics import Analytics
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.notification import Notification
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.notifications import (
    SYNC_TTL_SECONDS,
    reset_sync_cache,
    sync_notifications,
    sync_notifications_cached,
)
from backend.security.auth import token_digest

UTC = timezone.utc


class Wave7PerfTests(unittest.TestCase):
    def setUp(self):
        reset_sync_cache()
        self.addCleanup(reset_sync_cache)
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        self.now = datetime.now(UTC)
        self.sql_count = 0

        @event.listens_for(self.engine, "before_cursor_execute")
        def _count(conn, cursor, statement, params, context, executemany):
            self.sql_count += 1

        for target in ("backend.db.session.SessionLocal",
                       "backend.api.routes.auth.SessionLocal"):
            patcher = patch(target, self.sessions)
            patcher.start()
            self.addCleanup(patcher.stop)
        with self.sessions() as db:
            db.add(User(id=1, email="w7-1@example.test", password="x",
                        timezone="America/New_York",
                        daily_text_limit=10, daily_image_limit=4))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="pg-1",
                        page_name="Page 1", access_token="t"))
            db.flush()
            db.add(Agent(id=1, user_id=1, page_id=1, name="Agent 1",
                         status="active",
                         posting_schedule={"type": "custom",
                                           "times": ["09:00"],
                                           "timezone": "America/New_York"}))
            db.add(AuthSession(user_id=1, token_hash=token_digest("w7-1"),
                               expires_at=self.now + timedelta(hours=1)))
            db.commit()
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)
        self.headers = {"Authorization": "Bearer w7-1"}

    def _post(self, db, **kw):
        kw.setdefault("agent_id", 1)
        kw.setdefault("page_id", 1)
        kw.setdefault("content", "hello")
        post = Post(**kw)
        db.add(post)
        db.flush()
        return post

    # -- notifications: cached sync -------------------------------------

    def test_cached_sync_bounds_work_and_discloses_staleness(self):
        with self.sessions() as db:
            user = db.get(User, 1)
            self._post(db, post_status="failed",
                       publish_started_at=self.now, error_message="boom")
            db.commit()

            first = sync_notifications_cached(db, user)
            self.assertFalse(first["cached"])
            self.assertEqual(first["created"], 1)
            self.assertEqual(first["max_staleness_seconds"], SYNC_TTL_SECONDS)
            self.assertTrue(first["synced_at"])

            # A new event inside the TTL window does not materialise yet,
            # and the cached poll runs zero SQL.
            self._post(db, post_status="failed",
                       publish_started_at=self.now, error_message="boom 2")
            db.commit()
            db.refresh(user)  # commit expires attrs; don't count lazy load
            self.sql_count = 0
            second = sync_notifications_cached(db, user)
            self.assertTrue(second["cached"])
            self.assertEqual(second["created"], 0)
            self.assertEqual(second["synced_at"], first["synced_at"])
            self.assertEqual(self.sql_count, 0)
            self.assertEqual(db.query(Notification).count(), 1)

            # Force syncs immediately.
            forced = sync_notifications_cached(db, user, force=True)
            self.assertFalse(forced["cached"])
            self.assertEqual(forced["created"], 1)
            self.assertEqual(db.query(Notification).count(), 2)

            # Steady-state full sync is bounded: posts + comments + pages
            # + quota (one query for both kinds) + existing-keys = 5.
            db.refresh(user)
            self.sql_count = 0
            self.assertEqual(sync_notifications(db, user), 0)
            self.assertLessEqual(self.sql_count, 5)

    def test_notifications_api_sync_block_refresh_and_read_all_force(self):
        with self.sessions() as db:
            self._post(db, post_status="published", approved=True,
                       published_time=self.now - timedelta(hours=1))
            db.commit()
        r = self.client.get("/notifications", headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertFalse(r.json()["sync"]["cached"])
        self.assertEqual(r.json()["unread_count"], 1)

        again = self.client.get("/notifications", headers=self.headers).json()
        self.assertTrue(again["sync"]["cached"])
        self.assertEqual(again["unread_count"], 1)

        refreshed = self.client.get(
            "/notifications", params={"refresh": True},
            headers=self.headers).json()
        self.assertFalse(refreshed["sync"]["cached"])

        # An event arriving inside the cache window is still included by
        # read-all (forced sync), so it cannot pop up unread afterwards.
        with self.sessions() as db:
            self._post(db, post_status="failed",
                       publish_started_at=self.now, error_message="late")
            db.commit()
        done = self.client.post("/notifications/read-all",
                                headers=self.headers).json()
        self.assertFalse(done["sync"]["cached"])
        self.assertEqual(done["unread_count"], 0)
        self.assertEqual(done["marked_read"], 2)
        count = self.client.get("/notifications/unread-count",
                                headers=self.headers).json()
        self.assertEqual(count["unread_count"], 0)
        self.assertIn("sync", count)

    def test_sync_candidate_semantics_unchanged_by_pushdown(self):
        old = self.now - timedelta(days=45)
        with self.sessions() as db:
            user = db.get(User, 1)
            # Old published: no success notification (lookback)…
            self._post(db, post_status="published", approved=True,
                       published_time=old)
            # …but an old IG cross-post failure still notifies.
            self._post(db, post_status="published", approved=True,
                       published_time=old, instagram_status="failed",
                       error_message="IG down")
            # Old failure: outside lookback, silent.
            self._post(db, post_status="failed", publish_started_at=old,
                       error_message="old boom")
            # Failure with no event time at all: still notifies.
            self._post(db, post_status="failed", error_message="no time")
            # Uncertain at any age: notifies (needs human resolution).
            self._post(db, post_status="uncertain", publish_started_at=old)
            db.commit()
            sync_notifications(db, user, now=self.now)
            kinds = sorted(n.kind for n in db.query(Notification).all())
        self.assertEqual(kinds, ["instagram_crosspost_failed",
                                 "publish_failed", "publish_failed"])

    # -- calendar: pagination / windowing --------------------------------

    def _seed_calendar(self, count=12):
        base = (self.now + timedelta(days=2)).replace(
            hour=14, minute=0, second=0, microsecond=0)
        with self.sessions() as db:
            for i in range(count):
                self._post(db, content=f"post {i}", post_status="scheduled",
                           approved=True,
                           scheduled_time=base + timedelta(hours=i),
                           content_json={"slides": ["x" * 500]})
            db.commit()
        return {"from_iso": (base - timedelta(days=1)).isoformat(),
                "to_iso": (base + timedelta(days=3)).isoformat()}

    def test_calendar_default_compatible_and_pagination_stable(self):
        params = self._seed_calendar()
        r = self.client.get("/calendar", params=params, headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(len(body["items"]), 12)
        self.assertFalse(body["truncated"])
        self.assertFalse(body["has_more"])
        self.assertIsNone(body["next_offset"])
        self.assertEqual((body["limit"], body["offset"]), (500, 0))
        self.assertEqual(
            set(body["items"][0]),
            {"id", "revision", "agent_id", "agent_name", "page_id",
             "page_name", "content", "content_type", "post_status",
             "approved", "instagram_status", "scheduled_time",
             "published_time", "local_date", "local_time", "movable",
             "conflicts_with", "hints", "content_truncated"})

        seen, offset = [], 0
        while True:
            page = self.client.get(
                "/calendar", params={**params, "limit": 5, "offset": offset},
                headers=self.headers).json()
            seen.extend(i["id"] for i in page["items"])
            if not page["has_more"]:
                self.assertIsNone(page["next_offset"])
                break
            self.assertTrue(page["truncated"])
            offset = page["next_offset"]
        # Pages tile the default response exactly, in order, no dupes.
        self.assertEqual(seen, [i["id"] for i in body["items"]])

    def test_calendar_rejects_bad_pagination(self):
        params = self._seed_calendar(1)
        for bad in ({"limit": 0}, {"limit": 501}, {"offset": -1}):
            r = self.client.get("/calendar", params={**params, **bad},
                                headers=self.headers)
            self.assertEqual(r.status_code, 422, (bad, r.text))

    # -- best time: SQL aggregation equivalence --------------------------

    def _measured(self, db, *, when, points, rate=0.05, impressions=1000,
                  stale_points=None):
        post = self._post(db, post_status="published", approved=True,
                          published_time=when, engagement_points=points)
        if stale_points is not None:
            db.add(Analytics(post_id=post.id, impressions=impressions,
                             engagement_rate=rate,
                             engagement_points=stale_points,
                             timestamp=self.now - timedelta(days=2)))
        db.add(Analytics(post_id=post.id, impressions=impressions,
                         engagement_rate=rate, engagement_points=points,
                         timestamp=self.now - timedelta(days=1)))
        db.flush()
        return (when, points, rate, impressions)

    def _reference(self, rows, zone_name):
        zone = ZoneInfo(zone_name)
        slots = {}
        for when, points, rate, impressions in rows:
            local = when.astimezone(zone)
            slot = slots.setdefault((local.weekday(), local.hour),
                                    [0, 0, 0.0, 0])
            slot[0] += 1
            slot[1] += points
            if impressions > 0:
                slot[2] += rate
                slot[3] += 1
        return slots

    def test_best_time_sql_aggregation_matches_reference(self):
        rows = []
        with self.sessions() as db:
            # NY DST spring-forward weekend + fall-back, repeated slots,
            # an unrated (impressions=0) post, a stale snapshot that must
            # lose to the latest, and an unmeasured post (excluded).
            seeds = [
                (datetime(2026, 3, 7, 14, tzinfo=UTC), 100),   # Sat 09 EST
                (datetime(2026, 3, 14, 13, tzinfo=UTC), 80),   # Sat 09 EDT
                (datetime(2026, 3, 21, 13, tzinfo=UTC), 60),   # Sat 09 EDT
                (datetime(2026, 11, 1, 5, 30, tzinfo=UTC), 10),  # fall-back
                (datetime(2026, 11, 1, 6, 30, tzinfo=UTC), 20),  # repeated hr
                (datetime(2026, 11, 2, 20, tzinfo=UTC), 5),
                (datetime(2026, 11, 3, 20, tzinfo=UTC), 5),
                (datetime(2026, 11, 4, 20, tzinfo=UTC), 5),
                (datetime(2026, 11, 5, 20, tzinfo=UTC), 5),
            ]
            for i, (when, points) in enumerate(seeds):
                rows.append(self._measured(
                    db, when=when, points=points,
                    rate=0.0 if i == 0 else 0.05,
                    impressions=0 if i == 0 else 1000,
                    stale_points=9999 if i == 1 else None))
            self._post(db, post_status="published", approved=True,
                       published_time=datetime(2026, 11, 6, 20, tzinfo=UTC))
            db.commit()

            for zone_name in ("America/New_York", "Asia/Kolkata", "UTC"):
                self.sql_count = 0
                result = best_time_to_post(db=db, user_id=1,
                                           timezone_name=zone_name)
                self.assertEqual(self.sql_count, 1, zone_name)
                slots = self._reference(rows, zone_name)
                self.assertEqual(result["posts_analyzed"], len(rows))
                self.assertTrue(result["sufficient"], result)
                overall = sum(r[1] for r in rows) / len(rows)
                self.assertAlmostEqual(
                    result["overall_avg_engagement_points"], overall)
                by_hour = {h["hour"]: h for h in result["by_hour"]}
                for (weekday, hour), (n, pts, rate_sum, rated) in slots.items():
                    self.assertGreaterEqual(by_hour[hour]["posts"], n)
                top = result["suggestions"][0]
                best_slot = max(
                    ((pts / n, n, weekday, hour)
                     for (weekday, hour), (n, pts, _r, _rated)
                     in slots.items() if n >= 2))
                self.assertEqual((top["weekday"], top["hour"]),
                                 (best_slot[2], best_slot[3]), zone_name)
                self.assertAlmostEqual(top["avg_engagement_points"],
                                       best_slot[0])
                # Rated-rate honesty: the impressions=0 post never
                # drags an average rate toward zero.
                sat9 = [s for s in result["suggestions"]
                        if s["hour"] == 9] if zone_name == "America/New_York" else []
                if sat9:
                    self.assertAlmostEqual(sat9[0]["avg_engagement_rate"], 0.05)

    def test_best_time_insufficient_still_honest_and_one_query(self):
        with self.sessions() as db:
            self._measured(db, when=datetime(2026, 11, 3, 14, tzinfo=UTC),
                           points=50)
            db.commit()
            self.sql_count = 0
            result = best_time_to_post(db=db, user_id=1,
                                       timezone_name="America/New_York")
        self.assertEqual(self.sql_count, 1)
        self.assertFalse(result["sufficient"])
        self.assertEqual(result["suggestions"], [])
        self.assertEqual(result["posts_analyzed"], 1)
        self.assertIn("at least 8", result["reason"])


if __name__ == "__main__":
    unittest.main()
