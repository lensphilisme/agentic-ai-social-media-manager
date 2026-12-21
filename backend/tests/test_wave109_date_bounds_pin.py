"""Wave 109: date-bound overflow + comment pin/draft residuals.

Bugs pinned here:
- analytics _parse_bound('9999-12-31', end_of_day=True) raised an
  uncaught OverflowError (day + 1) -> 500 instead of a clean 400.
  Same class at the other edge (0001-01-01 in a UTC+ zone, aware
  datetimes whose UTC conversion leaves the representable range).
- The same overflow escaped the other date-bound parsers: calendar
  range, operations _time, posts/comments parse_time, weekly-report
  week_start (week_window + next-week queue bound), bulk
  schedule/shift stagger arithmetic, and validation.as_utc (so a
  scheduled_time at the edge 500ed instead of 422ing via pydantic).
- Comment pin claimed single-pin behaviour but nothing enforced it:
  two concurrent pins could both land. A partial unique index (one
  pinned comment per post) + post-row lock + clean 409 is the fix;
  backup import must not resurrect two pins for one post either.
- edit_reply stored a whitespace-only draft verbatim: truthy in the
  UI/API yet draft_ready/approve treat it as no draft. Clearing a
  draft (empty save from the editor) stays allowed; whitespace-only
  normalises to the same cleared state.
- topics recent-headline pruning compared a naive stored used_at
  against an aware cutoff -> TypeError on legacy rows.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave109_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend import wave4
from backend.api.routes import comments as comments_route
from backend.api.routes import posts_bulk
from backend.api.routes.analytics import _parse_bound
from backend.api.routes.calendar import _parse_range
from backend.api.routes.operations import _time as operations_time
from backend.api.routes.posts_list import parse_time
from backend.models.agent import Agent
from backend.models.base import Base
from backend.models.comment import Comment
from backend.models.page import Page
from backend.models.post import Post
from backend.models.topic import Topic
from backend.models.user import User
from backend.validation import as_utc, validate_scheduled_time

MAX_AWARE = datetime(9999, 12, 31, 23, 59, tzinfo=timezone.utc)


class AnalyticsBoundOverflowTests(unittest.TestCase):
    def assert400(self, value, *, tz="UTC", end=False):
        with self.assertRaises(HTTPException) as ctx:
            _parse_bound(value, timezone_name=tz, end_of_day=end)
        self.assertEqual(ctx.exception.status_code, 400)

    def test_end_of_day_at_max_date(self):
        self.assert400("9999-12-31", end=True)

    def test_start_at_min_date_in_positive_zone(self):
        # 0001-01-01 00:00 in Auckland is before year 1 in UTC.
        self.assert400("0001-01-01", tz="Pacific/Auckland")

    def test_aware_datetime_whose_utc_conversion_overflows(self):
        self.assert400("9999-12-31T23:59:59-05:00")
        self.assert400("0001-01-01T00:00:00+14:00")

    def test_naive_datetime_at_max_in_negative_zone(self):
        self.assert400("9999-12-31T23:59:59", tz="America/New_York")

    def test_invalid_still_400_and_valid_still_parse(self):
        self.assert400("2026-13-01", end=True)
        self.assert400("not-a-date")
        self.assertEqual(
            _parse_bound("2026-12-01", timezone_name="UTC", end_of_day=True),
            datetime(2026, 12, 2, tzinfo=timezone.utc))
        # The max date itself is fine as a start bound.
        self.assertEqual(
            _parse_bound("9999-12-31", timezone_name="UTC", end_of_day=False),
            datetime(9999, 12, 31, tzinfo=timezone.utc))


class OtherBoundParserTests(unittest.TestCase):
    def assert422(self, fn, *args):
        with self.assertRaises(HTTPException) as ctx:
            fn(*args)
        self.assertEqual(ctx.exception.status_code, 422)

    def test_calendar_range_overflow(self):
        self.assert422(_parse_range, "9999-12-31T00:00:00-05:00",
                       "9999-12-31T23:59:59-05:00")
        self.assert422(_parse_range, "0001-01-01T00:00:00+14:00",
                       "0001-01-02T00:00:00+14:00")
        self.assert422(_parse_range, "junk", "2026-01-01T00:00:00Z")

    def test_operations_time_overflow(self):
        self.assert422(operations_time, "9999-12-31T23:59:59-05:00")
        self.assert422(operations_time, "0001-01-01T00:00:00+14:00")

    def test_parse_time_overflow_and_utc_normalisation(self):
        self.assert422(parse_time, "9999-12-31T23:59:59-05:00")
        self.assert422(parse_time, "0001-01-01T00:00:00+14:00")
        self.assert422(parse_time, "junk")
        parsed = parse_time("2026-12-01T12:00:00-05:00")
        self.assertEqual(parsed, datetime(2026, 12, 1, 17, 0,
                                          tzinfo=timezone.utc))
        self.assertEqual(parsed.tzinfo, timezone.utc)

    def test_as_utc_overflow_is_value_error(self):
        with self.assertRaises(ValueError):
            as_utc(datetime.fromisoformat("9999-12-31T23:59:59-05:00"))
        with self.assertRaises(ValueError):
            validate_scheduled_time(
                datetime.fromisoformat("9999-12-31T23:59:59-05:00"))

    def test_scheduled_time_schema_rejects_overflow_as_422(self):
        from backend.api.schemas.post import PostCreateRequest

        with self.assertRaises(ValidationError):
            PostCreateRequest(
                agent_id=1, page_id=1, content="x",
                scheduled_time="9999-12-31T23:59:59-05:00")


class WeekWindowOverflowTests(unittest.TestCase):
    def test_week_start_at_max(self):
        with self.assertRaises(ValueError):
            wave4.week_window(timezone_name="UTC", week_start="9999-12-31")

    def test_week_start_at_min_in_positive_zone(self):
        with self.assertRaises(ValueError):
            wave4.week_window(timezone_name="Pacific/Auckland",
                              week_start="0001-01-01")

    def test_normal_week_unchanged(self):
        start, end, _zone = wave4.week_window(
            timezone_name="UTC", week_start="2026-12-16")
        self.assertEqual(start, datetime(2026, 12, 14, tzinfo=timezone.utc))
        self.assertEqual(end, datetime(2026, 12, 21, tzinfo=timezone.utc))


class _DbBase(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.factory()
        user = User(email="w109@local", password="x" * 12)
        self.db.add(user)
        self.db.flush()
        self.user = user
        page = Page(user_id=user.id, platform="facebook", page_id="p1",
                    access_token="tok")
        self.db.add(page)
        self.db.flush()
        self.page = page
        self.agent = Agent(user_id=user.id, page_id=page.id, name="Wave109")
        self.db.add(self.agent)
        self.db.flush()
        self.post = Post(agent_id=self.agent.id, page_id=page.id,
                         content="hello")
        self.db.add(self.post)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def comment(self, cid="c1", **kw):
        c = Comment(post_id=self.post.id, comment_id=cid, content="hi", **kw)
        self.db.add(c)
        self.db.commit()
        return c


class WeeklyReportEdgeTests(_DbBase):
    def test_week_near_max_does_not_overflow_next_week_bound(self):
        # Week of 9999-12-20 (Mon) ends 9999-12-27; the next-week
        # queue bound end+7d is unrepresentable and must clamp.
        report = wave4.weekly_report(
            self.db, user_id=self.user.id, timezone_name="UTC",
            week_start="9999-12-20")
        self.assertEqual(report["week_start"], "9999-12-20")
        self.assertEqual(report["next_week_scheduled"], 0)

    def test_week_at_max_is_value_error_not_overflow(self):
        with self.assertRaises(ValueError):
            wave4.weekly_report(
                self.db, user_id=self.user.id, timezone_name="UTC",
                week_start="9999-12-31")


class BulkStaggerOverflowTests(_DbBase):
    def _second_post(self):
        post = Post(agent_id=self.agent.id, page_id=self.page.id,
                    content="two", post_status="draft")
        self.db.add(post)
        self.db.commit()
        return post

    def test_preview_stagger_past_max_is_per_item_error(self):
        self.post.post_status = "draft"
        self.db.commit()
        other = self._second_post()
        payload = posts_bulk.BulkRequest(
            action="schedule", ids=[self.post.id, other.id],
            scheduled_time=MAX_AWARE, stagger_minutes=1440, dry_run=True)
        result = posts_bulk._preview(
            self.db, self.user.id, payload, [self.post.id, other.id])
        by_id = {r["id"]: r for r in result["results"]}
        self.assertTrue(by_id[self.post.id]["ok"])
        self.assertFalse(by_id[other.id]["ok"])

    def test_conflicts_window_clamps_at_max(self):
        # hi = max + 30min must clamp, not OverflowError.
        found = posts_bulk._conflicts(
            self.db, self.user.id,
            [(self.post.id, self.page.id, MAX_AWARE)], set())
        self.assertEqual(found, {self.post.id: []})


class CommentPinTests(_DbBase):
    def test_pin_moves_single_pin(self):
        a = self.comment("a", pinned=True)
        b = self.comment("b")
        self.assertTrue(comments_route.pin_comment(b.id, db=self.db)["ok"])
        self.db.expire_all()
        self.assertFalse(self.db.get(Comment, a.id).pinned)
        self.assertTrue(self.db.get(Comment, b.id).pinned)

    def test_db_enforces_one_pinned_per_post(self):
        self.comment("a", pinned=True)
        with self.assertRaises(IntegrityError):
            self.comment("b", pinned=True)
        self.db.rollback()

    def test_unpinned_comments_unlimited(self):
        self.comment("a")
        self.comment("b")
        self.comment("c", pinned=True)

    def test_engine_pin_top_keeps_single_pin(self):
        from backend.engagement.engine import _pin_top_comment

        self.comment("a", pinned=True, like_count=1)
        top = self.comment("b", like_count=9)
        self.assertEqual(_pin_top_comment(db=self.db, post=self.post), 1)
        self.db.expire_all()
        pinned = [c.id for c in self.db.query(Comment)
                  .filter(Comment.pinned.is_(True)).all()]
        self.assertEqual(pinned, [top.id])


class EditReplyDraftTests(_DbBase):
    def test_whitespace_only_draft_clears(self):
        c = self.comment("a", suggested_reply="old draft")
        comments_route.edit_reply(
            c.id, comments_route.ReplyDraftRequest(suggested_reply="  \n\t "),
            db=self.db)
        self.db.expire_all()
        self.assertEqual(self.db.get(Comment, c.id).suggested_reply, "")

    def test_empty_draft_still_clears_and_real_draft_kept_verbatim(self):
        c = self.comment("a", suggested_reply="old draft")
        comments_route.edit_reply(
            c.id, comments_route.ReplyDraftRequest(suggested_reply=""),
            db=self.db)
        self.db.expire_all()
        self.assertEqual(self.db.get(Comment, c.id).suggested_reply, "")
        comments_route.edit_reply(
            c.id, comments_route.ReplyDraftRequest(
                suggested_reply="  thanks!  "), db=self.db)
        self.db.expire_all()
        self.assertEqual(self.db.get(Comment, c.id).suggested_reply,
                         "  thanks!  ")


class TopicHeadlineNaiveUsedAtTests(_DbBase):
    def test_naive_used_at_does_not_crash_pruning(self):
        from backend.topics.service import mark_topics_used

        topic = Topic(agent_id=self.agent.id, title="Fresh", status="new")
        self.db.add(topic)
        self.db.flush()
        # Legacy cache row: naive ISO used_at (no Z/offset).
        self.agent.recent_headlines = [{
            "topic_id": 999999, "title": "Old",
            "used_at": (datetime.now(timezone.utc)
                        - timedelta(days=365)).replace(
                            tzinfo=None).isoformat(),
        }]
        self.db.commit()
        self.assertEqual(mark_topics_used(db=self.db, topic_ids=[topic.id]), 1)
        self.db.expire_all()
        headlines = self.db.get(Agent, self.agent.id).recent_headlines
        self.assertEqual([h["topic_id"] for h in headlines], [topic.id])


if __name__ == "__main__":
    unittest.main()
