"""Wave 30: comments/engagement/DM triage speed + safety.

Bulk suggest per-item outcomes, triage summaries, rules warnings,
keyword validation/precedence, import dedupe. Provider + Graph mocked;
nothing sends.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.models.agent import Agent
from backend.models.base import Base
from backend.models.comment import Comment
from backend.models.engagement_task import EngagementTask
from backend.models.keyword_action import KeywordAction
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User


class Wave30Base(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False,
                                     expire_on_commit=False)
        self.db = self.sessions()
        self.db.add_all([
            User(id=2, email="u@test", password="x" * 12, plan="free"),
            User(id=3, email="o@test", password="x" * 12, plan="free"),
        ])
        self.db.flush()
        self.db.add_all([
            Page(id=10, user_id=2, platform="facebook", page_id="111",
                 page_name="Mine", access_token="tok"),
            Page(id=11, user_id=3, platform="facebook", page_id="222",
                 page_name="Theirs", access_token="tok"),
        ])
        self.db.flush()
        self.agent = Agent(id=20, user_id=2, page_id=10, name="Mine",
                           status="active", auto_reply_enabled=True,
                           max_replies_per_hour=15, guardrails={})
        self.db.add_all([self.agent,
                         Agent(id=21, user_id=3, page_id=11, name="Theirs",
                               status="active")])
        self.db.flush()
        self.db.add_all([
            Post(id=30, agent_id=20, page_id=10, content="Hello",
                 platform_post_id="fb-post", post_status="published"),
            Post(id=31, agent_id=21, page_id=11, content="Theirs",
                 platform_post_id="fb-other", post_status="published"),
        ])
        self.db.commit()
        self.db.info["tenant_id"] = 2

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def _insert(self, row):
        tenant = self.db.info.pop("tenant_id", None)
        try:
            self.db.add(row)
            self.db.commit()
        finally:
            if tenant is not None:
                self.db.info["tenant_id"] = tenant
        return row

    def comment(self, cid, status="pending", post_id=30, **kw):
        return self._insert(Comment(
            id=cid, post_id=post_id, comment_id=f"c{cid}",
            content=kw.pop("content", "How does this work?"),
            reply_status=status, **kw))

    def task(self, tid, status="proposed", user_id=2, agent_id=20, **kw):
        return self._insert(EngagementTask(
            id=tid, user_id=user_id, agent_id=agent_id,
            action_type=kw.pop("action_type", "comment"),
            target_url=kw.pop("target_url",
                              f"https://www.facebook.com/p{tid}"),
            status=status, priority=1, **kw))


def fake_engine(reply="Thanks for asking!"):
    engine = MagicMock()
    engine.generate.return_value = MagicMock(
        output={"reply": reply, "comment": reply}, provider="test")
    return engine


class BulkSuggestCommentsTests(Wave30Base):
    def test_one_failure_does_not_abort_batch_or_duplicate(self):
        from backend.api.routes.comments import suggest_batch
        from backend.api.schemas.comment import SuggestRepliesBatchRequest

        self.comment(1)
        self.comment(2, status="replied")          # no longer editable
        self.comment(3, suggested_reply="Saved")   # kept, no provider call
        self.comment(4, post_id=31)                # other tenant
        with patch("backend.api.routes.comments.ContentGenerationEngine",
                   return_value=fake_engine()) as factory:
            out = suggest_batch(SuggestRepliesBatchRequest(
                comment_ids=[1, 1, 2, 3, 4, 999]), db=self.db)
        self.assertEqual([r.comment_id for r in out.results], [1, 3])
        self.assertEqual(out.results[1].suggested_reply, "Saved")
        self.assertEqual([f.comment_id for f in out.failures], [2, 4, 999])
        # Duplicate id generated once.
        self.assertEqual(factory.return_value.generate.call_count, 1)


class TriageSummaryTests(Wave30Base):
    def test_comment_counts_owner_scoped(self):
        from backend.api.routes.comments import triage_summary

        self.comment(1, status="failed", category="question")
        self.comment(2, status="uncertain", category="positive")
        self.comment(3, status="review", category="criticism")
        self.comment(4, status="review", sentiment="spam")  # legacy row
        self.comment(5, status="pending", category="question",
                     suggested_reply="Draft")
        self.comment(6, status="replied", category="positive")
        self.comment(7, status="failed", post_id=31)  # other tenant
        out = triage_summary(db=self.db)
        self.assertEqual(out["by_status"]["failed"], 1)
        self.assertEqual(out["by_category"]["spam"], 1)
        self.assertEqual(out["needs_attention"], 4)  # failed+uncertain+2 review-hard
        self.assertEqual(out["draft_ready"], 1)
        self.assertEqual(out["open"], 5)
        self.assertIsNotNone(out["oldest_open_at"])

    def test_engagement_counts_due_and_needs_draft(self):
        from backend.api.routes.engagement import tasks_summary

        past = datetime.now(timezone.utc) - timedelta(hours=1)
        self.task(1, status="approved", scheduled_at=past)
        self.task(2, status="failed", next_retry_at=past,
                  suggested_text="draft")
        self.task(3, status="proposed")
        self.task(4, status="done")
        self.task(5, status="approved", user_id=3, agent_id=21)
        out = tasks_summary(user_id=2, db=self.db)
        self.assertEqual(out["by_status"],
                         {"approved": 1, "failed": 1, "proposed": 1, "done": 1})
        self.assertEqual(out["due_now"], 2)
        self.assertEqual(out["needs_draft"], 2)
        self.assertEqual(out["open"], 3)


class RulesWarningTests(Wave30Base):
    def test_dead_rules_are_named(self):
        from backend.engagement.comment_intelligence.auto_reply import (
            normalize_rules, rules_warnings)

        self.agent.auto_reply_enabled = False
        rules = normalize_rules({
            "enabled": True, "categories": ["spam", "question"],
            "keywords": ["price"], "exclude_keywords": ["price"],
            "min_confidence": 0.99,
            "quiet_hours": {"start": "22:00", "end": "22:00",
                            "timezone": "UTC"},
            "max_per_hour": 100,
        })
        text = " ".join(rules_warnings(self.agent, rules))
        for needle in ("auto-reply switch is off", "never auto-replied",
                       "exclude list wins", "never quiet",
                       "agent limit", "99%"):
            self.assertIn(needle, text)

    def test_healthy_rules_have_no_warnings(self):
        from backend.engagement.comment_intelligence.auto_reply import (
            normalize_rules, rules_warnings)

        rules = normalize_rules({"enabled": True,
                                 "categories": ["positive", "question"]})
        self.assertEqual(rules_warnings(self.agent, rules), [])


class KeywordSafetyTests(Wave30Base):
    def test_judge_guaranteed_failures_rejected_at_save(self):
        from backend.engagement.keyword_actions import create_keyword_action

        for kwargs in ({"dm_text": "x" * 1001},
                       {"dm_text": "a https://x.example b https://y.example"},
                       {"dm_text": "ok", "action": "delete_everything"}):
            with self.assertRaises(ValueError):
                create_keyword_action(self.db, agent_id=20,
                                      keyword="GUIDE", **kwargs)

    def test_resave_with_blanks_keeps_saved_text(self):
        from backend.engagement.keyword_actions import create_keyword_action

        row = create_keyword_action(
            self.db, agent_id=20, keyword="GUIDE",
            reply_text="Sent!", dm_text="Here: https://x.example")
        again = create_keyword_action(self.db, agent_id=20, keyword="guide")
        self.assertEqual(again.id, row.id)
        self.assertEqual(again.dm_text, "Here: https://x.example")
        self.assertEqual(again.reply_text, "Sent!")

    def test_pause_legacy_empty_ok_activate_empty_blocked(self):
        from backend.engagement.keyword_actions import (
            create_keyword_action, update_keyword_action)

        row = create_keyword_action(self.db, agent_id=20, keyword="GUIDE")
        update_keyword_action(self.db, row=row, active=False)  # pause works
        with self.assertRaises(ValueError):
            update_keyword_action(self.db, row=row, active=True)
        update_keyword_action(self.db, row=row, active=True,
                              dm_text="Here: https://x.example")
        self.assertTrue(row.active)

    def test_post_specific_keyword_beats_global(self):
        from backend.engagement.dm_automation import match_keyword_action

        self._insert(KeywordAction(
            id=1, agent_id=20, keyword="GUIDE", action="dm_guide",
            reply_text="", dm_text="global", post_id=None, active=True))
        self._insert(KeywordAction(
            id=2, agent_id=20, keyword="GUIDE", action="dm_guide",
            reply_text="", dm_text="for this post", post_id=30, active=True))
        hit = match_keyword_action(self.db, agent_id=20,
                                   comment_text="GUIDE please", post_id=30)
        self.assertEqual(hit.dm_text, "for this post")
        hit = match_keyword_action(self.db, agent_id=20,
                                   comment_text="GUIDE please", post_id=99)
        self.assertEqual(hit.dm_text, "global")


class EngagementImportTests(Wave30Base):
    def test_bulk_schedule_dedupes_within_and_against_open_queue(self):
        from backend.api.routes.engagement import bulk_schedule
        from backend.api.schemas.engagement_task import (
            EngagementBulkScheduleRequest)

        self.task(1, status="approved", action_type="follow",
                  target_url="https://www.facebook.com/alpha")
        out = bulk_schedule(EngagementBulkScheduleRequest(
            user_id=2, agent_id=20, action_type="follow",
            target_urls=[
                "https://www.facebook.com/alpha/",      # already open
                "https://www.facebook.com/beta",
                "HTTPS://WWW.FACEBOOK.COM/beta/",       # dup in paste
                "https://www.facebook.com/gamma",
            ],
            target_labels=[None, "Beta Page", None, "Gamma"],
            interval_minutes=60), db=self.db)
        self.assertEqual(out["created"], 2)
        self.assertEqual(out["skipped_duplicates"], 2)
        rows = (self.db.query(EngagementTask)
                .filter(EngagementTask.id > 1)
                .order_by(EngagementTask.id).all())
        self.assertEqual([r.target_label for r in rows],
                         ["Beta Page", "Gamma"])
        # Spacing counts created tasks only: beta at start, gamma +60m.
        delta = rows[1].scheduled_at - rows[0].scheduled_at
        self.assertEqual(delta, timedelta(minutes=60))

    def test_done_target_can_be_reimported(self):
        from backend.api.routes.engagement import bulk_schedule
        from backend.api.schemas.engagement_task import (
            EngagementBulkScheduleRequest)

        self.task(1, status="done", action_type="follow",
                  target_url="https://www.facebook.com/alpha")
        out = bulk_schedule(EngagementBulkScheduleRequest(
            user_id=2, agent_id=20, action_type="follow",
            target_urls=["https://www.facebook.com/alpha"]), db=self.db)
        self.assertEqual(out["created"], 1)


class BulkSuggestEngagementTests(Wave30Base):
    def test_per_item_outcomes_and_existing_draft_kept(self):
        from backend.api.routes.engagement import bulk_suggest
        from backend.api.schemas.engagement_task import (
            EngagementBulkSuggestRequest)

        self.task(1)
        self.task(2, status="done")
        self.task(3, suggested_text="Already drafted")
        self.task(4, user_id=3, agent_id=21)
        with patch("backend.api.routes.engagement.ContentGenerationEngine",
                   return_value=fake_engine("Nice post — what inspired it?")):
            out = bulk_suggest(EngagementBulkSuggestRequest(
                task_ids=[1, 1, 2, 3, 4, 999]), db=self.db)
        self.assertEqual(out.generated, 1)
        self.assertEqual(out.failed, 3)
        by_id = {r.task_id: r for r in out.results}
        self.assertTrue(by_id[1].ok)
        self.assertEqual(by_id[3].detail, "draft already exists")
        self.assertIn("done", by_id[2].detail)
        self.assertFalse(by_id[999].ok)


if __name__ == "__main__":
    unittest.main()
