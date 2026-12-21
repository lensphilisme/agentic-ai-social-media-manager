"""Wave 93: comments/DM engagement soak with fake Graph payloads.

Duplicate/out-of-order/edited/hidden/own/IG-shaped comments, keyword
case/accent/emoji matching, hourly caps exact, judge holds, DM claim
races, token expiry vs unconfirmed delivery. Graph + provider mocked;
nothing sends. Asserts: no double-reply/DM, caps exact, holds honest,
no reply to deleted/own/spam, audit complete.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.models.agent import Agent
from backend.models.agent_action_log import AgentActionLog
from backend.models.base import Base
from backend.models.comment import Comment
from backend.models.feature_stack import DmSendAttempt
from backend.models.keyword_action import KeywordAction
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User


class Resp:
    def __init__(self, code, body):
        self.status_code, self._body = code, body

    def json(self):
        return self._body


class Wave93Base(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(self.engine, autoflush=False,
                               expire_on_commit=False)()
        self.db.add(User(id=2, email="u@test", password="x" * 12,
                         plan="free"))
        self.db.flush()
        self.page = Page(id=10, user_id=2, platform="facebook",
                         page_id="111", page_name="Mine",
                         access_token="tok", instagram_id="999")
        self.db.add(self.page)
        self.db.flush()
        self.agent = Agent(
            id=20, user_id=2, page_id=10, name="Mine", status="active",
            auto_reply_enabled=True, dm_automation_enabled=True,
            max_replies_per_hour=15, guardrails={},
            auto_reply_rules={"enabled": True,
                              "categories": ["positive", "question"]})
        self.db.add(self.agent)
        self.db.flush()
        self.post = Post(id=30, agent_id=20, page_id=10, content="Hello",
                         platform_post_id="fb-post",
                         post_status="published")
        self.db.add(self.post)
        self.db.commit()
        self.db.info["tenant_id"] = 2

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def fetch(self, payload, **kw):
        from backend.engagement.comment_intelligence import pipeline

        client = MagicMock()
        client.get_post_comments = AsyncMock(return_value=payload)
        with patch.object(pipeline, "build_facebook_mcp_client",
                          return_value=client):
            return pipeline.fetch_and_store_comments(
                db=self.db, post=self.post, page=self.page, **kw)

    def comment(self, cid, content="GUIDE please", status="pending", **kw):
        row = Comment(id=cid, post_id=30, comment_id=f"c{cid}",
                      content=content, reply_status=status, **kw)
        self.db.add(row)
        self.db.commit()
        return row

    def keyword(self):
        self.db.add(KeywordAction(
            id=1, agent_id=20, keyword="GUIDE", action="dm_guide",
            reply_text="", dm_text="Here is your guide, friend",
            active=True))
        self.db.commit()

    def dm(self, comment, transport):
        from backend.engagement.dm_automation import attempt_dm_for_comment

        with patch("backend.engagement.dm_automation.decrypt_token",
                   return_value="t"):
            out = attempt_dm_for_comment(
                self.db, agent=self.agent, page=self.page, comment=comment,
                post_id=30, transport=transport,
                capability={"capable": True,
                            "permission": "pages_messaging"})
        self.db.commit()
        return out

    def audits(self):
        return [(a.action_type, a.detail or {})
                for a in self.db.query(AgentActionLog)
                .order_by(AgentActionLog.id).all()]


class FetchPayloadTests(Wave93Base):
    def test_edited_comment_reclassifies_instead_of_stale_reply(self):
        self.fetch({"data": [{"id": "c1", "message": "How much is it?",
                              "from": {"id": "5", "name": "Ana"}}]})
        row = self.db.query(Comment).one()
        row.category = row.sentiment = "question"
        row.classification_confidence = 0.9
        row.suggested_reply = "draft for old text"
        self.db.commit()
        # Edited into spam after classification: stored text, category
        # and draft must not survive to drive an auto-reply/DM.
        self.fetch({"data": [{"id": "c1",
                              "message": "FREE MONEY https://spam.example",
                              "from": {"id": "5", "name": "Ana"}}]})
        row = self.db.query(Comment).one()
        self.assertIn("FREE MONEY", row.content)
        self.assertIsNone(row.category)
        self.assertIsNone(row.suggested_reply)
        self.assertEqual(row.reply_status, "pending")

    def test_hidden_emptied_and_own_comments_never_actionable(self):
        self.comment(1, content="How?", category="question")
        self.db.query(Comment).one().comment_id = "c1"
        self.db.commit()
        self.fetch({"data": [{"id": "c1", "message": "How?",
                              "is_hidden": True, "from": {"id": "5"}}]})
        self.assertEqual(self.db.query(Comment).one().reply_status,
                         "skipped")
        # Own comment via linked IG id, and own row parked in review.
        self.fetch({"data": [
            {"id": "own1", "message": "our own", "from": {"id": "999"}},
            {"id": "own2", "message": "ours too", "from": {"id": "111"}},
        ]})
        self.assertEqual(self.db.query(Comment).count(), 1)
        review = self.comment(2, content="own old", status="review")
        review.comment_id = "own2"
        self.db.commit()
        self.fetch({"data": [{"id": "own2", "message": "own old",
                              "from": {"id": "111"}}]})
        self.assertEqual(
            self.db.query(Comment).filter_by(comment_id="own2")
            .one().reply_status, "skipped")
        # Emptied (deleted-text) existing comment parks skipped.
        live = self.comment(3, content="still here?")
        live.comment_id = "c3"
        self.db.commit()
        self.fetch({"data": [{"id": "c3", "message": "",
                              "from": {"id": "5"}}]})
        self.assertEqual(
            self.db.query(Comment).filter_by(comment_id="c3")
            .one().reply_status, "skipped")

    def test_ig_shape_duplicates_out_of_order_and_nesting(self):
        created = self.fetch({"data": [
            {"id": "ig1", "text": "GUIDE please", "username": "ana",
             "timestamp": "2026-12-21T00:00:00+0000"},
            {"id": "child", "message": "reply first",
             "parent": {"id": "par"}, "from": {"id": "5"}},
            {"id": "par", "message": "parent later", "from": {"id": "6"},
             "comments": {"data": [
                 {"id": "child", "message": "reply first",
                  "from": {"id": "5"}},
                 {"id": "gc", "message": "grandchild",
                  "from": {"id": "7"},
                  "comments": {"data": [
                      {"id": "ggc", "message": "great",
                       "from": {"id": "7"}}]}}]}},
            {"id": "ig1", "text": "GUIDE please", "username": "ana"},
        ]})
        self.assertEqual(created, 5)
        rows = {r.comment_id: r for r in self.db.query(Comment).all()}
        self.assertEqual(rows["ig1"].author, "ana")
        self.assertEqual(rows["child"].parent_comment_id, "par")
        self.assertEqual(rows["gc"].parent_comment_id, "par")
        self.assertEqual(rows["ggc"].parent_comment_id, "gc")
        # Whole payload redelivered (duplicate webhook/poll): no dupes.
        self.assertEqual(self.fetch({"data": [
            {"id": "ig1", "text": "GUIDE please", "username": "ana"}]}), 0)
        self.assertEqual(self.db.query(Comment).count(), 5)

    def test_known_comments_do_not_starve_new_one(self):
        known = [{"id": f"k{i}", "message": "old", "from": {"id": "5"}}
                 for i in range(50)]
        self.assertEqual(self.fetch({"data": known}), 50)
        created = self.fetch({"data": known + [
            {"id": "new1", "message": "brand new question?",
             "from": {"id": "5"}}]})
        self.assertEqual(created, 1)
        self.assertIsNotNone(
            self.db.query(Comment).filter_by(comment_id="new1").first())


class KeywordMatchTests(Wave93Base):
    def test_dm_keyword_case_accent_emoji_boundaries(self):
        from backend.engagement.dm_automation import match_keyword_action

        self.keyword()
        for text in ("GUIDE", "guide", "GuIdE please", "GUIDE🔥",
                     "🔥GUIDE", "GUIDE!", "GUÍDE", "guíde", "GUIDE-me",
                     "ＧＵＩＤＥ"):
            self.assertIsNotNone(
                match_keyword_action(self.db, agent_id=20,
                                     comment_text=text, post_id=30), text)
        for text in ("myGUIDE", "GUIDES", "éGUIDE", "GUIDEé", "guid"):
            self.assertIsNone(
                match_keyword_action(self.db, agent_id=20,
                                     comment_text=text, post_id=30), text)

    def test_auto_reply_keywords_whole_word_and_folded(self):
        from backend.engagement.comment_intelligence.auto_reply import (
            evaluate_auto_reply)

        self.agent.auto_reply_rules = {
            "enabled": True, "categories": ["question"],
            "keywords": ["price"], "exclude_keywords": ["free"]}
        cases = {"what price?": True, "what prìce?": True,
                 "priceless?": False, "free price?": False,
                 "freedom price?": True}
        for text, allowed in cases.items():
            comment = SimpleNamespace(
                content=text, category="question", sentiment="question",
                classification_confidence=0.95)
            decision = evaluate_auto_reply(
                self.agent, comment, "Thanks for asking, happy to help!")
            self.assertEqual(decision.allowed, allowed,
                             f"{text}: {decision.reason}")


class DmDeliveryTests(Wave93Base):
    def test_unconfirmed_delivery_is_uncertain_and_never_retried(self):
        self.keyword()
        transports = {
            "no-id": lambda m, u, **k: Resp(200, {}),
            "500": lambda m, u, **k: Resp(
                500, {"error": {"code": 1}}),
            "timeout": lambda m, u, **k: (_ for _ in ()).throw(
                TimeoutError("read timeout")),
        }
        for label, transport in transports.items():
            with self.subTest(label=label):
                comment = self.comment(abs(hash(label)) % 1000 + 10)
                calls = []

                def counting(m, u, **k):
                    calls.append(1)
                    return transport(m, u, **k)

                out = self.dm(comment, counting)
                self.assertEqual(out["status"], "uncertain")
                retry = self.dm(comment, counting)
                self.assertEqual(retry["status"], "skipped")
                self.assertEqual(len(calls), 1)  # no double DM
                row = (self.db.query(DmSendAttempt)
                       .filter_by(platform_comment_id=comment.comment_id)
                       .one())
                self.assertEqual(row.status, "uncertain")

    def test_token_expiry_is_failed_and_retryable_after_reconnect(self):
        self.keyword()
        comment = self.comment(1)
        out = self.dm(comment, lambda m, u, **k: Resp(
            400, {"error": {"code": 190, "message": "expired"}}))
        self.assertEqual(out["status"], "failed")
        out = self.dm(comment, lambda m, u, **k: Resp(
            200, {"message_id": "m1"}))
        self.assertEqual(out["status"], "sent")
        # Sent dedupes forever.
        calls = []
        out = self.dm(comment, lambda m, u, **k: calls.append(1) or Resp(
            200, {"message_id": "m2"}))
        self.assertEqual(out["status"], "skipped")
        self.assertEqual(calls, [])

    def test_claimed_send_and_spam_never_send(self):
        self.keyword()
        claimed = self.comment(1)
        self.db.add(DmSendAttempt(agent_id=20,
                                  platform_comment_id="c1",
                                  keyword="GUIDE", status="sending"))
        self.db.commit()
        calls = []
        out = self.dm(claimed, lambda m, u, **k: calls.append(1))
        self.assertEqual(out["status"], "skipped")
        spam = self.comment(2, content="GUIDE FREE MONEY",
                            status="skipped", category="spam")
        out = self.dm(spam, lambda m, u, **k: calls.append(1))
        self.assertEqual(out["status"], "blocked")
        self.assertEqual(calls, [])
        self.assertIn("dm_blocked", [a for a, _ in self.audits()])

    def test_hourly_cap_exact_and_uncertain_counts(self):
        self.keyword()
        self.agent.max_replies_per_hour = 2
        self.db.commit()
        ok = lambda m, u, **k: Resp(200, {"message_id": "m"})  # noqa: E731
        self.assertEqual(self.dm(self.comment(1), ok)["status"], "sent")
        self.assertEqual(
            self.dm(self.comment(2),
                    lambda m, u, **k: Resp(200, {}))["status"],
            "uncertain")
        calls = []
        out = self.dm(self.comment(3),
                      lambda m, u, **k: calls.append(1) or ok(m, u, **k))
        self.assertEqual(out["status"], "blocked")
        self.assertIn("cap", out["reason"].lower())
        self.assertEqual(calls, [])


class PublishReplyTests(Wave93Base):
    def publish(self, comment, client, text="Thanks for asking!"):
        from backend.engagement.comment_intelligence import publishing

        with patch.object(publishing, "build_facebook_mcp_client",
                          return_value=client):
            return publishing.publish_comment_reply(
                db=self.db, agent=self.agent, page=self.page,
                post=self.post, comment=comment, text=text)

    def client(self, calls, result=None, error=None):
        client = MagicMock()

        async def reply(pid, cid, text):
            calls.append(cid)
            if error:
                raise error
            return result or {"id": f"r{len(calls)}"}

        client.reply_to_comment = reply
        return client

    def test_duplicate_rows_send_once(self):
        # Wave 94: uq_comments_post_comment_id prevents new
        # duplicates; the sibling guard still covers legacy DBs
        # where the index was skipped over pre-existing dupes.
        # Simulate that legacy DB by dropping the index.
        self.db.execute(text(
            "DROP INDEX IF EXISTS uq_comments_post_comment_id"))
        self.db.commit()
        first = self.comment(1, content="How?", category="question")
        dupe = self.comment(2, content="How?", category="question")
        dupe.comment_id = first.comment_id
        self.db.commit()
        calls = []
        self.assertTrue(self.publish(first, self.client(calls)))
        self.assertFalse(self.publish(dupe, self.client(calls)))
        self.assertEqual(calls, ["c1"])

    def test_hourly_cap_exact(self):
        self.agent.max_replies_per_hour = 1
        self.db.commit()
        calls = []
        self.assertTrue(self.publish(
            self.comment(1, category="question"), self.client(calls)))
        second = self.comment(2, category="question")
        self.assertFalse(self.publish(second, self.client(calls)))
        self.assertEqual(second.reply_status, "pending")
        self.assertEqual(len(calls), 1)

    def test_token_expiry_failed_retryable_unknown_uncertain(self):
        from backend.integrations.facebook.results import (
            FacebookCredentialError)

        comment = self.comment(1, category="question")
        calls = []
        with self.assertRaises(FacebookCredentialError):
            self.publish(comment, self.client(
                calls, error=FacebookCredentialError("expired")))
        self.assertEqual(comment.reply_status, "failed")
        comment.reply_status = "pending"  # operator retry after reconnect
        self.db.commit()
        self.assertTrue(self.publish(comment, self.client(calls)))

        other = self.comment(2, category="question")
        with self.assertRaises(TimeoutError):
            self.publish(other, self.client(
                calls, error=TimeoutError("unknown outcome")))
        self.assertEqual(other.reply_status, "uncertain")
        before = len(calls)
        self.assertFalse(self.publish(other, self.client(calls)))
        self.assertEqual(len(calls), before)  # never auto-resent


class JudgeHoldAuditTests(Wave93Base):
    def run_pipeline(self):
        from backend.engagement.comment_intelligence.pipeline import (
            reply_to_pending_comments)

        with patch("backend.engagement.comment_intelligence.pipeline"
                   ".ContentGenerationEngine",
                   side_effect=RuntimeError("no provider")):
            return reply_to_pending_comments(
                db=self.db, agent=self.agent, page=self.page,
                post=self.post)

    def test_blocked_before_judge_audits_judge_not_run(self):
        self.agent.auto_reply_rules = {"enabled": False}
        self.db.commit()
        self.comment(1, content="How does it work?", category="question",
                     sentiment="question", classification_confidence=0.9)
        self.assertEqual(self.run_pipeline(), 0)
        [(action, detail)] = self.audits()
        self.assertEqual(action, "auto_reply_blocked")
        self.assertIsNone(detail["judge_passed"])  # judge never ran
        self.assertEqual(self.db.query(Comment).one().reply_status,
                         "review")

    def test_judge_hold_audits_false_with_reasons(self):
        from backend.engagement.comment_intelligence.auto_reply import (
            evaluate_auto_reply)

        comment = SimpleNamespace(
            content="How much?", category="question",
            sentiment="question", classification_confidence=0.95)
        decision = evaluate_auto_reply(
            self.agent, comment, "See https://spam.example now")
        self.assertFalse(decision.allowed)
        self.assertFalse(decision.judge["passed"])
        self.assertTrue(decision.judge["reasons"])


if __name__ == "__main__":
    unittest.main()
