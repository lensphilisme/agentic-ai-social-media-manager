"""Feature stack: DM automation (capability-gated), multi-language
captions, competitor tracking, team roles. Graph is mocked; nothing
posts/sends live."""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.models.agent import Agent
from backend.models.agent_action_log import AgentActionLog
from backend.models.base import Base
from backend.models.comment import Comment
from backend.models.feature_stack import (
    CompetitorPage, CompetitorSnapshot, DmSendAttempt, TeamMember,
)
from backend.models.keyword_action import KeywordAction
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.security.crypto import encrypt_token


class Resp:
    def __init__(self, status=200, data=None):
        self.status_code = status
        self._data = data or {}

    def json(self):
        return self._data


class BaseCase(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch

        from cryptography.fernet import Fernet

        from config.settings import settings

        self._key_patch = patch.object(
            settings, "token_encryption_key", Fernet.generate_key().decode())
        self._key_patch.start()
        self.addCleanup(self._key_patch.stop)
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                                    poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False, expire_on_commit=False)
        self.db = self.sessions()
        self.db.add_all([
            User(id=2, email="owner@test", password="x" * 12, plan="free"),
            User(id=3, email="member@test", password="x" * 12, plan="free"),
        ])
        self.db.flush()
        self.page = Page(id=10, user_id=2, platform="facebook", page_id="111",
                         page_name="Mine", access_token=encrypt_token("page-token"),
                         instagram_id="999", instagram_username="mine")
        self.db.add(self.page)
        self.db.flush()
        self.agent = Agent(id=20, user_id=2, page_id=10, name="Mine", status="active",
                           guardrails={}, caption_language="en",
                           dm_automation_enabled=False, max_replies_per_hour=15)
        self.db.add(self.agent)
        self.db.flush()
        self.post = Post(id=30, agent_id=20, page_id=10, content="Hello",
                         platform_post_id="fb-post", post_status="published")
        self.db.add(self.post)
        self.db.flush()
        self.comment = Comment(id=40, post_id=30, comment_id="c-1", author="Fan",
                               content="GUIDE please!")
        self.db.add(self.comment)
        self.db.add(KeywordAction(agent_id=20, keyword="GUIDE",
                                  reply_text="Sent! Check your DMs.",
                                  dm_text="Here is your guide: https://example.com/guide",
                                  active=True))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()


class DmAutomationTests(BaseCase):
    def _transport(self, granted, calls):
        def transport(method, url, **kw):
            calls.append((method, url, kw))
            if url.endswith("/me/permissions"):
                return Resp(200, {"data": [{"permission": p, "status": "granted"}
                                           for p in granted]})
            return Resp(200, {"message_id": "mid-1"})
        return transport

    def test_default_off_blocks_and_audits(self):
        from backend.engagement.dm_automation import attempt_dm_for_comment

        calls = []
        result = attempt_dm_for_comment(
            self.db, agent=self.agent, page=self.page, comment=self.comment,
            transport=self._transport(["instagram_manage_messages"], calls))
        self.db.commit()
        self.assertEqual(result["status"], "blocked")
        self.assertIn("OFF", result["reason"])
        self.assertEqual(calls, [])  # never even asked Meta
        self.assertEqual(self.db.query(DmSendAttempt).count(), 1)
        self.assertEqual(self.db.query(AgentActionLog)
                         .filter_by(action_type="dm_blocked").count(), 1)

    def test_missing_messaging_permission_blocks_honestly(self):
        from backend.engagement.dm_automation import attempt_dm_for_comment

        self.agent.dm_automation_enabled = True
        calls = []
        result = attempt_dm_for_comment(
            self.db, agent=self.agent, page=self.page, comment=self.comment,
            transport=self._transport(
                ["pages_show_list", "pages_manage_posts", "instagram_basic"], calls))
        self.db.commit()
        self.assertEqual(result["status"], "blocked")
        self.assertIn("instagram_manage_messages", result["reason"])
        self.assertIn("App Review", result["reason"])
        # Only the permission check ran; no send attempted.
        self.assertEqual([c[0] for c in calls], ["GET"])

    def test_send_when_permission_granted_and_dedupe(self):
        from backend.engagement.dm_automation import attempt_dm_for_comment

        self.agent.dm_automation_enabled = True
        calls = []
        transport = self._transport(["instagram_manage_messages"], calls)
        result = attempt_dm_for_comment(
            self.db, agent=self.agent, page=self.page, comment=self.comment,
            transport=transport)
        self.db.commit()
        self.assertEqual(result["status"], "sent")
        post_calls = [c for c in calls if c[0] == "POST"]
        self.assertEqual(len(post_calls), 1)
        self.assertTrue(post_calls[0][1].endswith("/999/messages"))  # IG id
        self.assertIn("c-1", post_calls[0][2]["data"]["recipient"])
        again = attempt_dm_for_comment(
            self.db, agent=self.agent, page=self.page, comment=self.comment,
            transport=transport)
        self.assertEqual(again["status"], "skipped")
        self.assertEqual(len([c for c in calls if c[0] == "POST"]), 1)

    def test_judge_blocks_spammy_dm(self):
        from backend.engagement.dm_automation import judge_dm

        self.assertTrue(judge_dm("Here you go: https://example.com/x")["passed"])
        self.assertFalse(judge_dm("WINNER claim now https://a.example https://b.example")["passed"])
        self.assertFalse(judge_dm("Hi {name}, your guide")["passed"])
        self.assertFalse(judge_dm("")["passed"])

    def test_no_keyword_no_op(self):
        from backend.engagement.dm_automation import attempt_dm_for_comment

        other = Comment(id=41, post_id=30, comment_id="c-2", content="nice post")
        self.db.add(other)
        self.db.commit()
        self.assertIsNone(attempt_dm_for_comment(
            self.db, agent=self.agent, page=self.page, comment=other))


class LanguageTests(BaseCase):
    def test_resolution_page_over_agent_over_default(self):
        from backend.content_engine.language import resolve_language, validate_language

        self.assertEqual(resolve_language(self.agent, self.page), "en")
        self.agent.caption_language = "es"
        self.assertEqual(resolve_language(self.agent, self.page), "es")
        self.page.caption_language = "ht"
        self.assertEqual(resolve_language(self.agent, self.page), "ht")
        self.assertEqual(validate_language("ES-es"), "es")
        with self.assertRaises(ValueError):
            validate_language("xx")

    def test_prompt_directive_in_caption_prompt(self):
        from backend.content_engine.models import ViralPostSpec
        from backend.content_engine.prompts import AgentStyle, build_prompt

        style = AgentStyle(name="A", description="", personality="", tone="",
                           writing_style="", instructions="", hashtags_strategy="",
                           permanent_hashtags=[], hashtag_bank=[], hashtags_per_post=0,
                           engagement_style="", guardrails={}, caption_language="ht")
        prompt = build_prompt("caption", ViralPostSpec(topic="fitness"), style,
                              max_chars=300)
        self.assertIn("Haitian Creole", prompt)
        self.assertIn("Kreyòl", prompt)

    def test_agent_schema_validates_language(self):
        from backend.api.schemas.agent import AgentUpdateRequest

        self.assertEqual(AgentUpdateRequest(caption_language="ht").caption_language, "ht")
        with self.assertRaises(Exception):
            AgentUpdateRequest(caption_language="xx")


class CompetitorTests(BaseCase):
    def test_blocked_snapshot_is_honest(self):
        from backend.analytics.competitors import snapshot_competitor

        row = CompetitorPage(user_id=2, platform_page_id="555", label="Rival")
        self.db.add(row)
        self.db.commit()
        snap = snapshot_competitor(
            self.db, row,
            transport=lambda m, u, **kw: Resp(400, {"error": {"code": 100}}))
        self.assertEqual(snap.status, "blocked")
        self.assertIn("Page Public Content Access", snap.detail)
        self.assertIsNone(snap.fan_count)
        self.assertEqual(row.last_status, "blocked")

    def test_ok_snapshot_with_engagement(self):
        from backend.analytics.competitors import snapshot_competitor

        row = CompetitorPage(user_id=2, platform_page_id="555")
        self.db.add(row)
        self.db.commit()

        def transport(method, url, **kw):
            if url.endswith("/posts"):
                return Resp(200, {"data": [
                    {"created_time": "2026-12-18T00:00:00+0000",
                     "shares": {"count": 4},
                     "reactions": {"summary": {"total_count": 100}},
                     "comments": {"summary": {"total_count": 10}}},
                    {"created_time": "2026-12-17T00:00:00+0000",
                     "shares": {"count": 2},
                     "reactions": {"summary": {"total_count": 50}},
                     "comments": {"summary": {"total_count": 6}}},
                ]})
            return Resp(200, {"name": "Rival", "fan_count": 1000,
                              "followers_count": 1200, "talking_about_count": 30})

        snap = snapshot_competitor(self.db, row, transport=transport)
        self.assertEqual(snap.status, "ok")
        self.assertEqual(snap.followers_count, 1200)
        self.assertEqual(snap.engagement["avg_reactions"], 75.0)
        self.assertEqual(row.label, "Rival")

    def test_insufficient_data_state(self):
        from backend.analytics.competitors import snapshot_competitor

        row = CompetitorPage(user_id=2, platform_page_id="555")
        self.db.add(row)
        self.db.commit()

        def transport(method, url, **kw):
            if url.endswith("/posts"):
                return Resp(400, {"error": {"code": 100}})
            return Resp(200, {"name": "Quiet Page"})

        snap = snapshot_competitor(self.db, row, transport=transport)
        self.assertEqual(snap.status, "insufficient_data")
        self.assertIsNone(snap.followers_count)

    def test_refresh_due_only_stale(self):
        from backend.analytics.competitors import refresh_due_competitors

        row = CompetitorPage(user_id=2, platform_page_id="555")
        self.db.add(row)
        self.db.commit()
        transport = lambda m, u, **kw: Resp(400, {"error": {"code": 100}})  # noqa: E731
        self.assertEqual(refresh_due_competitors(self.db, transport=transport), 1)
        self.assertEqual(refresh_due_competitors(self.db, transport=transport), 0)
        self.assertEqual(self.db.query(CompetitorSnapshot).count(), 1)


class TeamRoleTests(BaseCase):
    def _request(self, method="POST", path="/api/agents", owner_header="2"):
        headers = {"x-workspace-owner-id": owner_header} if owner_header else {}
        return SimpleNamespace(method=method, headers=headers,
                               url=SimpleNamespace(path=path), state=SimpleNamespace())

    def test_permission_matrix(self):
        from backend.security.roles import can

        self.assertTrue(can("owner", "manage_account"))
        self.assertTrue(can("admin", "manage_team"))
        self.assertFalse(can("admin", "manage_account"))
        self.assertTrue(can("editor", "edit_content"))
        self.assertFalse(can("editor", "manage_pages"))
        self.assertTrue(can("viewer", "view"))
        self.assertFalse(can("viewer", "edit_content"))

    def test_role_for_and_guard(self):
        from unittest.mock import patch

        from backend.security import roles

        self.db.add(TeamMember(owner_id=2, member_id=3, role="viewer"))
        self.db.commit()
        self.assertEqual(roles.role_for(self.db, actor_id=2, owner_id=2), "owner")
        self.assertEqual(roles.role_for(self.db, actor_id=3, owner_id=2), "viewer")
        self.assertIsNone(roles.role_for(self.db, actor_id=3, owner_id=99))

        member = SimpleNamespace(id=3, email="member@test")
        with patch("backend.security.auth.require_user", return_value=member), \
             patch("backend.db.session.SessionLocal", return_value=self.db):
            # viewer read ok, mutation 403
            roles.enforce_workspace_role(self._request(method="GET"))
            with self.assertRaises(HTTPException) as ctx:
                roles.enforce_workspace_role(self._request(method="POST"))
            self.assertEqual(ctx.exception.status_code, 403)
            # account is owner-only even for reads
            with self.assertRaises(HTTPException):
                roles.enforce_workspace_role(
                    self._request(method="GET", path="/api/account"))
            # non-member workspace header is 403, never silent fallback
            with self.assertRaises(HTTPException):
                roles.enforce_workspace_role(self._request(owner_header="99"))

    def test_editor_cannot_manage_pages_or_team(self):
        from unittest.mock import patch

        from backend.security import roles

        self.db.add(TeamMember(owner_id=2, member_id=3, role="editor"))
        self.db.commit()
        member = SimpleNamespace(id=3, email="member@test")
        with patch("backend.security.auth.require_user", return_value=member), \
             patch("backend.db.session.SessionLocal", return_value=self.db):
            roles.enforce_workspace_role(self._request(path="/api/posts"))  # ok
            with self.assertRaises(HTTPException):
                roles.enforce_workspace_role(self._request(path="/api/pages/connect"))
            with self.assertRaises(HTTPException):
                roles.enforce_workspace_role(self._request(path="/api/team/invites"))

    def test_invite_accept_flow_single_use(self):
        from unittest.mock import patch

        from backend.api.routes.feature_stack import (
            AcceptRequest, InviteRequest, accept_invite, create_invite,
        )

        owner_req = self._request()
        owner_req.state.workspace = (2, "owner")
        with patch("backend.api.routes.feature_stack.require_user",
                   return_value=SimpleNamespace(id=2, email="owner@test")):
            created = create_invite(InviteRequest(role="editor"), owner_req, db=self.db)
        token = created["invite_path"].split("invite=")[1]
        # raw token is not stored
        from backend.models.feature_stack import TeamInvite
        invite = self.db.query(TeamInvite).one()
        self.assertNotIn(token, invite.token_digest)

        member_req = self._request(owner_header=None)
        with patch("backend.api.routes.feature_stack.require_user",
                   return_value=SimpleNamespace(id=3, email="member@test")):
            accepted = accept_invite(AcceptRequest(token=token), member_req, db=self.db)
            self.assertEqual(accepted["role"], "editor")
            with self.assertRaises(HTTPException) as ctx:
                accept_invite(AcceptRequest(token=token), member_req, db=self.db)
            self.assertEqual(ctx.exception.status_code, 409)
        member = self.db.query(TeamMember).one()
        self.assertEqual((member.owner_id, member.member_id, member.role), (2, 3, "editor"))


if __name__ == "__main__":
    unittest.main()
