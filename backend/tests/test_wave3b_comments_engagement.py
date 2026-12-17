"""Wave 3B: comments inbox (drafts/filters/bulk/auto-reply rules/audit)
+ engagement queue polish (priority/bulk/error-retry). Graph + provider
are mocked; nothing posts live."""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.models.agent import Agent
from backend.models.agent_action_log import AgentActionLog
from backend.models.base import Base
from backend.models.comment import Comment
from backend.models.engagement_task import EngagementTask
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User


class Wave3BBase(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                                    poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False, expire_on_commit=False)
        self.db = self.sessions()
        self.db.add_all([
            User(id=2, email="u@test", password="x" * 12, plan="free"),
            User(id=3, email="o@test", password="x" * 12, plan="free"),
        ])
        self.db.flush()
        self.page = Page(id=10, user_id=2, platform="facebook", page_id="111",
                         page_name="Mine", access_token="tok")
        self.other_page = Page(id=11, user_id=3, platform="facebook", page_id="222",
                               page_name="Theirs", access_token="tok")
        self.db.add_all([self.page, self.other_page])
        self.db.flush()
        self.agent = Agent(id=20, user_id=2, page_id=10, name="Mine", status="active",
                           auto_reply_enabled=True, max_replies_per_hour=15, guardrails={})
        self.other_agent = Agent(id=21, user_id=3, page_id=11, name="Theirs", status="active")
        self.db.add_all([self.agent, self.other_agent])
        self.db.flush()
        self.post = Post(id=30, agent_id=20, page_id=10, content="Hello post",
                         platform_post_id="fb-post", post_status="published")
        self.other_post = Post(id=31, agent_id=21, page_id=11, content="Their post",
                               platform_post_id="fb-other", post_status="published")
        self.db.add_all([self.post, self.other_post])
        self.db.commit()
        self.db.info["tenant_id"] = 2
        # Mock Graph client: reply_to_comment returns a platform id.
        self.graph = MagicMock()
        self.graph.reply_to_comment = AsyncMock(return_value={"id": "reply-1"})

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def _insert(self, row):
        # Fixtures include other-tenant rows; insert unscoped, then the
        # session under test is tenant-scoped again.
        tenant = self.db.info.pop("tenant_id", None)
        try:
            self.db.add(row)
            self.db.commit()
        finally:
            if tenant is not None:
                self.db.info["tenant_id"] = tenant
        return row

    def comment(self, cid, content, status="pending", post_id=30, **kw):
        return self._insert(Comment(id=cid, post_id=post_id, comment_id=f"c{cid}",
                                    content=content, reply_status=status, **kw))

    def task(self, tid, status="proposed", priority=1, user_id=2, agent_id=20, **kw):
        return self._insert(EngagementTask(
            id=tid, user_id=user_id, agent_id=agent_id, action_type="comment",
            target_url=f"https://www.facebook.com/p{tid}",
            status=status, priority=priority, **kw))


class ClassificationTests(Wave3BBase):
    def test_category_sentiment_confidence(self):
        from backend.engagement.comment_intelligence.sentiment import classify_comment_full
        love = classify_comment_full("I love this, great work, thank you!")
        self.assertEqual((love.category, love.sentiment), ("positive", "positive"))
        self.assertGreaterEqual(love.confidence, 0.85)
        q = classify_comment_full("How does this work?")
        self.assertEqual((q.category, q.sentiment), ("question", "neutral"))
        # "free" alone is a question, not spam (legacy false positive fixed)
        self.assertEqual(classify_comment_full("Is it free?").category, "question")
        self.assertEqual(classify_comment_full("buy now, click here https://x.example").category, "spam")
        crit = classify_comment_full("Why is this information so misleading?")
        self.assertEqual((crit.category, crit.sentiment), ("criticism", "negative"))
        self.assertEqual(classify_comment_full("hello there").category, "general")

    def test_pipeline_classify_stores_fields_and_review(self):
        from backend.engagement.comment_intelligence.pipeline import classify_pending_comments
        self.comment(1, "This is fake and terrible")
        self.comment(2, "buy now https://spam.example")
        self.comment(3, "How does this work?")
        classified, spam = classify_pending_comments(db=self.db, post_id=30)
        self.assertEqual((classified, spam), (3, 1))
        crit = self.db.get(Comment, 1)
        self.assertEqual(crit.category, "criticism")
        self.assertEqual(crit.sentiment_label, "negative")
        self.assertEqual(crit.reply_status, "review")
        self.assertEqual(self.db.get(Comment, 2).reply_status, "skipped")
        q = self.db.get(Comment, 3)
        self.assertEqual((q.category, q.sentiment_label), ("question", "neutral"))
        self.assertGreater(q.classification_confidence, 0.7)


class InboxRouteTests(Wave3BBase):
    def test_sentiment_category_filters_including_legacy(self):
        from backend.api.routes.comments import list_comments
        self.comment(1, "love it", category="positive", sentiment="positive",
                     sentiment_label="positive", classification_confidence=0.9)
        self.comment(2, "how?", category="question", sentiment="question",
                     sentiment_label="neutral", classification_confidence=0.8)
        self.comment(3, "legacy criticism", sentiment="criticism")  # no new columns
        self.comment(4, "theirs", post_id=31, category="positive", sentiment_label="positive")
        pos = list_comments(sentiment="positive", db=self.db)
        self.assertEqual([c.id for c in pos], [1])  # other tenant excluded
        neg = list_comments(sentiment="negative", db=self.db)
        self.assertEqual([c.id for c in neg], [3])
        crit = list_comments(category="criticism", db=self.db)
        self.assertEqual([c.id for c in crit], [3])
        self.assertEqual(crit[0].sentiment, "negative")
        with self.assertRaises(HTTPException):
            list_comments(category="bogus", db=self.db)

    def test_suggest_reply_uses_per_user_provider_and_audits(self):
        from backend.api.routes.comments import suggest_reply
        self.comment(1, "How does this work?")
        engine = MagicMock()
        engine.generate.return_value = SimpleNamespace(
            output={"reply": "You tap the button and it saves. #tag"}, provider="user-provider")
        with patch("backend.api.routes.comments.ContentGenerationEngine",
                   return_value=engine) as ctor:
            result = suggest_reply(1, db=self.db)
        ctor.assert_called_once_with(user_id=2)  # agent owner, not env default
        self.assertEqual(result.suggested_reply, "You tap the button and it saves.")
        self.assertEqual(self.db.get(Comment, 1).suggested_reply, result.suggested_reply)
        log = self.db.query(AgentActionLog).filter_by(action_type="reply_draft_generated").one()
        self.assertEqual(log.comment_id, 1)
        self.assertEqual(log.detail["provider"], "user-provider")

    def test_bulk_approve_sends_drafts_and_reports_per_item(self):
        from backend.api.routes.comments import bulk_action
        from backend.api.schemas.comment import BulkCommentActionRequest
        self.comment(1, "love it", status="review", suggested_reply="Thank you!")
        self.comment(2, "how?", status="review", suggested_reply="")  # no draft
        self.comment(3, "done", status="replied", suggested_reply="old")
        self.comment(4, "theirs", post_id=31, status="review", suggested_reply="hi")
        with patch("backend.engagement.comment_intelligence.publishing.build_facebook_mcp_client",
                   return_value=self.graph):
            out = bulk_action(BulkCommentActionRequest(
                comment_ids=[1, 2, 3, 4], action="approve"), db=self.db)
        self.assertEqual((out.sent, out.failed), (1, 2))
        by_id = {r.comment_id: r for r in out.results}
        self.assertTrue(by_id[1].ok)
        self.assertFalse(by_id[2].ok)
        self.assertEqual(by_id[3].detail, "already replied")
        self.assertFalse(by_id[4].ok)  # other tenant: not found, not sent
        self.graph.reply_to_comment.assert_awaited_once()
        self.assertEqual(self.db.get(Comment, 1).reply_status, "replied")

    def test_bulk_ignore(self):
        from backend.api.routes.comments import bulk_action
        from backend.api.schemas.comment import BulkCommentActionRequest
        self.comment(1, "a", status="review")
        self.comment(2, "b", status="replied")
        out = bulk_action(BulkCommentActionRequest(comment_ids=[1, 2], action="ignore"), db=self.db)
        self.assertEqual((out.ignored, out.failed), (1, 1))
        self.assertEqual(self.db.get(Comment, 1).reply_status, "skipped")


class AutoReplyRuleTests(Wave3BBase):
    def _rules(self, **over):
        from backend.engagement.comment_intelligence.auto_reply import normalize_rules
        base = {"enabled": True, "categories": ["positive", "question"],
                "min_confidence": 0.7}
        base.update(over)
        return normalize_rules(base)

    def test_default_off_blocks_and_drafts_for_review(self):
        from backend.engagement.comment_intelligence.pipeline import reply_to_pending_comments
        self.assertEqual(self.agent.auto_reply_rules, {})
        self.comment(1, "I love this, great work!", category="positive",
                     sentiment="positive", sentiment_label="positive",
                     classification_confidence=0.9)
        engine = MagicMock()
        engine.generate.return_value = SimpleNamespace(
            output={"reply": "Thank you, glad it helped you!"}, provider="x")
        with patch("backend.engagement.comment_intelligence.pipeline.ContentGenerationEngine",
                   return_value=engine), \
             patch("backend.engagement.comment_intelligence.publishing.build_facebook_mcp_client",
                   return_value=self.graph):
            replied = reply_to_pending_comments(db=self.db, agent=self.agent,
                                                page=self.page, post=self.post)
        self.assertEqual(replied, 0)
        self.graph.reply_to_comment.assert_not_awaited()
        row = self.db.get(Comment, 1)
        self.assertEqual(row.reply_status, "review")
        self.assertEqual(row.suggested_reply, "Thank you, glad it helped you!")
        log = self.db.query(AgentActionLog).filter_by(action_type="auto_reply_blocked").one()
        self.assertIn("off", log.detail["reason"])

    def test_rules_on_sends_and_audits(self):
        from backend.engagement.comment_intelligence.pipeline import reply_to_pending_comments
        self.agent.auto_reply_rules = self._rules()
        self.db.commit()
        self.comment(1, "I love this, great work!", category="positive",
                     sentiment="positive", sentiment_label="positive",
                     classification_confidence=0.9)
        engine = MagicMock()
        engine.generate.return_value = SimpleNamespace(
            output={"reply": "Thank you, glad it helped you!"}, provider="x")
        with patch("backend.engagement.comment_intelligence.pipeline.ContentGenerationEngine",
                   return_value=engine), \
             patch("backend.engagement.comment_intelligence.publishing.build_facebook_mcp_client",
                   return_value=self.graph):
            replied = reply_to_pending_comments(db=self.db, agent=self.agent,
                                                page=self.page, post=self.post)
        self.assertEqual(replied, 1)
        self.graph.reply_to_comment.assert_awaited_once()
        self.assertEqual(self.db.get(Comment, 1).reply_status, "replied")
        log = self.db.query(AgentActionLog).filter_by(action_type="auto_reply_sent").one()
        self.assertEqual(log.detail["category"], "positive")

    def test_evaluate_gates(self):
        from backend.engagement.comment_intelligence.auto_reply import evaluate_auto_reply
        self.agent.auto_reply_rules = self._rules(keywords=["price"],
                                                  exclude_keywords=["refund"])
        row = self.comment(1, "What is the price?", category="question",
                           sentiment_label="neutral", classification_confidence=0.9)
        self.assertTrue(evaluate_auto_reply(self.agent, row, "It is listed on the page.").allowed)
        low = self.comment(2, "price?", category="question", classification_confidence=0.4)
        self.assertFalse(evaluate_auto_reply(self.agent, low, "See the page.").allowed)
        excluded = self.comment(3, "price refund?", category="question",
                                classification_confidence=0.9)
        self.assertIn("excluded", evaluate_auto_reply(self.agent, excluded, "See it.").reason)
        crit = self.comment(4, "price is fake", category="criticism",
                            classification_confidence=0.95)
        self.assertFalse(evaluate_auto_reply(self.agent, crit, "Sorry.").allowed)
        # Self-judge: link / AI-tell spam reply blocked even when rules pass
        judged = evaluate_auto_reply(self.agent, row, "Delve into this seamless tapestry https://x.example")
        self.assertFalse(judged.allowed)
        self.assertIn("self-judge", judged.reason)

    def test_quiet_hours_wrap_midnight(self):
        from backend.engagement.comment_intelligence.auto_reply import evaluate_auto_reply
        self.agent.auto_reply_rules = self._rules(quiet_hours={
            "start": "22:00", "end": "07:00", "timezone": "America/New_York"})
        row = self.comment(1, "I love this!", category="positive",
                           classification_confidence=0.9)
        # 04:00 UTC = 23:00 EST previous day -> quiet
        night = datetime(2026, 12, 15, 4, 0, tzinfo=timezone.utc)
        self.assertIn("quiet", evaluate_auto_reply(
            self.agent, row, "Thank you so much!", now=night).reason)
        noon = datetime(2026, 12, 15, 17, 0, tzinfo=timezone.utc)
        self.assertTrue(evaluate_auto_reply(
            self.agent, row, "Thank you so much!", now=noon).allowed)

    def test_rules_endpoint_ownership_and_validation(self):
        from backend.api.routes.comments import get_auto_reply_rules, put_auto_reply_rules
        from backend.api.schemas.comment import AutoReplyRules
        got = get_auto_reply_rules(20, db=self.db)
        self.assertFalse(got.rules.enabled)  # default OFF
        saved = put_auto_reply_rules(20, AutoReplyRules(enabled=True, min_confidence=0.8),
                                     db=self.db)
        self.assertTrue(saved.rules.enabled)
        self.assertTrue(self.db.get(Agent, 20).auto_reply_rules["enabled"])
        with self.assertRaises(HTTPException) as ctx:
            put_auto_reply_rules(21, AutoReplyRules(enabled=True), db=self.db)
        self.assertEqual(ctx.exception.status_code, 404)  # other tenant's agent
        with self.assertRaises(HTTPException):
            put_auto_reply_rules(20, AutoReplyRules(
                quiet_hours={"start": "22:00", "end": "07:00", "timezone": "Not/AZone"}),
                db=self.db)


class EngagementQueueTests(Wave3BBase):
    def test_priority_sorting_open_first(self):
        from backend.api.routes.engagement import list_tasks
        self.task(1, status="proposed", priority=3)
        self.task(2, status="approved", priority=0)
        self.task(3, status="failed", priority=1)
        self.task(4, status="done", priority=3)
        self.task(5, status="approved", priority=2)
        rows = list_tasks(user_id=999, db=self.db)  # client user_id ignored for tenant
        self.assertEqual([r.id for r in rows], [3, 5, 2, 1, 4])
        newest = list_tasks(user_id=2, sort="newest", db=self.db)
        self.assertEqual([r.id for r in newest], [5, 4, 3, 2, 1])
        failed_only = list_tasks(user_id=2, status="failed", db=self.db)
        self.assertEqual([r.id for r in failed_only], [3])

    def test_bulk_actions_and_ownership(self):
        from backend.api.routes.engagement import bulk_action
        from backend.api.schemas.engagement_task import EngagementBulkActionRequest
        self.task(1, status="proposed")
        self.task(2, status="proposed")
        self.task(3, status="done")
        self.task(4, status="proposed", user_id=3, agent_id=21)
        out = bulk_action(EngagementBulkActionRequest(
            task_ids=[1, 2, 3, 4], action="approve"), db=self.db)
        self.assertEqual((out.changed, out.failed), (2, 2))
        self.assertEqual(self.db.get(EngagementTask, 1).status, "approved")
        out = bulk_action(EngagementBulkActionRequest(
            task_ids=[1, 2], action="priority", priority=3), db=self.db)
        self.assertEqual(out.changed, 2)
        self.assertEqual(self.db.get(EngagementTask, 2).priority, 3)

    def test_fail_retry_cycle_with_backoff(self):
        from backend.api.routes.engagement import fail_task, next_due_task, retry_task
        from backend.api.schemas.engagement_task import EngagementTaskFailRequest
        self.task(1, status="approved", priority=2,
                  scheduled_at=datetime.now(timezone.utc) - timedelta(hours=1))
        failed = fail_task(1, EngagementTaskFailRequest(error="Facebook rate limited"),
                           db=self.db)
        self.assertEqual(failed.status, "failed")
        self.assertEqual(failed.attempt_count, 1)
        self.assertEqual(failed.last_error, "Facebook rate limited")
        self.assertIsNotNone(failed.next_retry_at)
        # Not due yet -> next-due skips it
        self.assertIsNone(next_due_task(user_id=2, db=self.db))
        retried = retry_task(1, db=self.db)
        self.assertEqual(retried.status, "approved")
        self.assertIsNone(retried.next_retry_at)
        due = next_due_task(user_id=2, db=self.db)
        self.assertEqual(due.id, 1)
        with self.assertRaises(HTTPException):
            retry_task(1, db=self.db)  # only failed tasks retry

    def test_create_ignores_forged_user_id(self):
        from backend.api.routes.engagement import create_task
        from backend.api.schemas.engagement_task import EngagementTaskCreateRequest
        created = create_task(EngagementTaskCreateRequest(
            user_id=3, agent_id=20, action_type="comment",
            target_url="https://www.facebook.com/x", priority=3), db=self.db)
        self.assertEqual(created.user_id, 2)
        self.assertEqual(created.priority, 3)
        with self.assertRaises(HTTPException):
            create_task(EngagementTaskCreateRequest(
                user_id=2, agent_id=21, action_type="comment",
                target_url="https://www.facebook.com/y"), db=self.db)


if __name__ == "__main__":
    unittest.main()
