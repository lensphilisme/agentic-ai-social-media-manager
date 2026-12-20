"""Wave 8 child 1/6 — deferred wiring.

1. Caption A/B auto-apply wired into the autonomous pipeline
   (scheduler ``ensure_scheduled_queue`` + orchestrator graph
   ``judge_node``), opt-in per agent, default OFF: OFF is a strict
   no-op (byte-identical caption, no audit), ON applies the
   judge+hook winner once (audited, idempotent), any failure falls
   back to the original caption.
2. Write rate bucket per-workspace: team members share the
   workspace owner's write budget, with a per-actor sub-limit so
   workspace-hopping cannot multiply one actor's rate; a
   non-member naming a workspace cannot burn its bucket.
3. Audit actor completeness: page_credentials_updated (admin !=
   owner), page language, caption opt-in/auto-apply, account /
   ai-settings / auth events all name their actor.

Local only: no push, no posting, no live calls.
"""
import os
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave8_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.api.main import create_app
from backend.models.agent import Agent
from backend.models.agent_action_log import AgentActionLog
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.feature_stack import TeamMember
from backend.models.operations import SecurityEvent
from backend.models.page import Page
from backend.models.post import Post
from backend.models.topic import Topic
from backend.models.user import User
from backend.security.auth import hash_password, token_digest
from backend.security.crypto import encrypt_token
from config.settings import settings

OWNER, OTHER, VIEWER, EDITOR, ADMIN, OUTSIDER = 1, 2, 3, 4, 5, 6
_PASSWORD_HASH = hash_password("wave8-password-1")
CAPTION = (
    "The Moon keeps our oceans in rhythm. Without it, tides would "
    "collapse within hours. Coastal cities would feel it first. "
    "This is why the Moon matters. #Moon #Space #Science #Facts"
)


class Wave8Base(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        for target, value in (
            ("token_encryption_key", Fernet.generate_key().decode()),
            ("proxy_shared_secret", ""),
        ):
            patcher = patch.object(settings, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        patcher = patch("backend.db.session.SessionLocal", self.sessions)
        patcher.start()
        self.addCleanup(patcher.stop)
        # auth.py imported SessionLocal directly (login/logout).
        patcher = patch("backend.api.routes.auth.SessionLocal",
                        self.sessions)
        patcher.start()
        self.addCleanup(patcher.stop)
        with self.sessions() as db:
            for uid in range(1, 7):
                db.add(User(id=uid, email=f"w8-{uid}@example.test",
                            password=_PASSWORD_HASH))
            db.flush()
            for uid in (OWNER, OTHER):
                db.add(Page(id=uid, user_id=uid, platform="facebook",
                            page_id=f"pg-{uid}", page_name=f"Page {uid}",
                            access_token=encrypt_token(f"tok-{uid}")))
                db.flush()
                agent = Agent(id=uid, user_id=uid, page_id=uid,
                              name=f"Agent {uid}", status="active",
                              content_mix={"text": 100}, guardrails={},
                              hashtags_per_post=0,
                              posting_schedule={
                                  "type": "frequency",
                                  "posts_per_day": 3, "timezone": "UTC"})
                agent.pages = [db.get(Page, uid)]
                db.add(agent)
            for uid, role in ((VIEWER, "viewer"), (EDITOR, "editor"),
                              (ADMIN, "admin")):
                db.add(TeamMember(owner_id=OWNER, member_id=uid, role=role))
            for uid in range(1, 7):
                db.add(AuthSession(
                    user_id=uid, token_hash=token_digest(f"w8-tok-{uid}"),
                    expires_at=self.now + timedelta(hours=2)))
            db.commit()
        self.client = TestClient(create_app(), raise_server_exceptions=False)
        self.addCleanup(self.client.close)

    def headers(self, uid, workspace=None):
        headers = {"Authorization": f"Bearer w8-tok-{uid}"}
        if workspace is not None:
            headers["X-Workspace-Owner-Id"] = str(workspace)
        return headers

    def events(self, event_type=None):
        with self.sessions() as db:
            q = db.query(SecurityEvent)
            if event_type:
                q = q.filter(SecurityEvent.event_type == event_type)
            return [(e.user_id, e.event_type, e.detail)
                    for e in q.order_by(SecurityEvent.id).all()]

    def audit_rows(self, action="caption_ab_auto_apply"):
        with self.sessions() as db:
            rows = (db.query(AgentActionLog)
                    .filter(AgentActionLog.action_type == action)
                    .order_by(AgentActionLog.id).all())
            return [(r.agent_id, r.target_id, dict(r.detail or {}))
                    for r in rows]

    def set_guardrails(self, agent_id, guardrails):
        with self.sessions() as db:
            db.get(Agent, agent_id).guardrails = guardrails
            db.commit()


class CaptionAutonomousHelperTests(Wave8Base):
    def test_off_is_strict_noop_and_never_touches_db(self):
        from backend.caption_ab import maybe_auto_apply_autonomous_caption

        class ExplodingDb:
            def __getattr__(self, name):
                raise AssertionError(f"OFF path touched db.{name}")

        for guardrails in ({}, {"caption_ab_auto_apply": False},
                           {"caption_ab_auto_apply": "yes"}):
            agent = SimpleNamespace(id=1, guardrails=guardrails)
            result = maybe_auto_apply_autonomous_caption(
                ExplodingDb(), agent=agent, caption=CAPTION,
                source="autonomous_scheduler")
            self.assertFalse(result["opt_in"])
            self.assertFalse(result["applied"])
            self.assertIs(result["caption"], CAPTION)  # byte-identical

        # Post form OFF: content + content_json untouched, no audit.
        with self.sessions() as db:
            post = Post(agent_id=1, page_id=1, content=CAPTION,
                        content_type="text", post_status="scheduled",
                        approved=True, content_json={"kind": "x"})
            db.add(post)
            db.commit()
            post_id = post.id
            result = maybe_auto_apply_autonomous_caption(
                db, agent=db.get(Agent, 1), post=post,
                source="autonomous_scheduler")
            self.assertEqual(result["caption"], CAPTION)
        with self.sessions() as db:
            post = db.get(Post, post_id)
            self.assertEqual(post.content, CAPTION)
            self.assertEqual(post.content_json, {"kind": "x"})
        self.assertEqual(self.audit_rows(), [])

    def test_on_post_applies_once_audits_actor_and_source(self):
        from backend.caption_ab import maybe_auto_apply_autonomous_caption

        self.set_guardrails(1, {"caption_ab_auto_apply": True})
        with self.sessions() as db:
            post = Post(agent_id=1, page_id=1, content=CAPTION,
                        content_type="text", post_status="scheduled",
                        approved=True)
            db.add(post)
            db.commit()
            post_id = post.id
            first = maybe_auto_apply_autonomous_caption(
                db, agent=db.get(Agent, 1), post=post,
                source="autonomous_scheduler")
            self.assertTrue(first["applied"], first)
            self.assertNotEqual(first["caption"], CAPTION)
            winner = first["caption"]
            second = maybe_auto_apply_autonomous_caption(
                db, agent=db.get(Agent, 1), post=db.get(Post, post_id),
                source="autonomous_scheduler")
            self.assertTrue(second["already_applied"], second)
            self.assertEqual(second["caption"], winner)
        with self.sessions() as db:
            post = db.get(Post, post_id)
            self.assertEqual(post.content, winner)
            record = post.content_json["caption_ab_auto_apply"]
            self.assertEqual(record["actor"], "agent:1")
            self.assertEqual(record["source"], "autonomous_scheduler")
        rows = self.audit_rows()
        self.assertEqual(len(rows), 1)  # applied once, audited once
        self.assertEqual(rows[0][1], str(post_id))
        self.assertEqual(rows[0][2]["actor"], "agent:1")
        self.assertEqual(rows[0][2]["source"], "autonomous_scheduler")

    def test_on_caption_applies_once_idempotent(self):
        from backend.caption_ab import maybe_auto_apply_autonomous_caption

        self.set_guardrails(1, {"caption_ab_auto_apply": True})
        with self.sessions() as db:
            agent = db.get(Agent, 1)
            first = maybe_auto_apply_autonomous_caption(
                db, agent=agent, caption=CAPTION, topic="the Moon",
                source="autonomous_orchestrator")
            second = maybe_auto_apply_autonomous_caption(
                db, agent=agent, caption=CAPTION, topic="the Moon",
                source="autonomous_orchestrator")
        self.assertTrue(first["applied"], first)
        self.assertTrue(second["already_applied"], second)
        self.assertEqual(second["caption"], first["caption"])
        rows = self.audit_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][2]["source"], "autonomous_orchestrator")

    def test_failure_falls_back_to_original_caption(self):
        from backend.caption_ab import maybe_auto_apply_autonomous_caption

        self.set_guardrails(1, {"caption_ab_auto_apply": True})
        with self.sessions() as db:
            post = Post(agent_id=1, page_id=1, content=CAPTION,
                        content_type="text", post_status="scheduled",
                        approved=True)
            db.add(post)
            db.commit()
            post_id = post.id
            with patch("backend.caption_ab.compare_caption_variants",
                       side_effect=RuntimeError("judge exploded")):
                result = maybe_auto_apply_autonomous_caption(
                    db, agent=db.get(Agent, 1), post=post,
                    source="autonomous_scheduler")
            self.assertTrue(result["failed"], result)
            self.assertFalse(result["applied"])
            self.assertEqual(result["caption"], CAPTION)
            # Too-short caption: same honest fallback, never raises.
            short = maybe_auto_apply_autonomous_caption(
                db, agent=db.get(Agent, 1), caption="hi",
                source="autonomous_scheduler")
            self.assertTrue(short["failed"], short)
            self.assertEqual(short["caption"], "hi")
        with self.sessions() as db:
            self.assertEqual(db.get(Post, post_id).content, CAPTION)
        self.assertEqual(self.audit_rows(), [])

    def test_validate_veto_keeps_original_and_audits_nothing(self):
        from backend.caption_ab import maybe_auto_apply_autonomous_caption

        self.set_guardrails(1, {"caption_ab_auto_apply": True})
        with self.sessions() as db:
            post = Post(agent_id=1, page_id=1, content=CAPTION,
                        content_type="text", post_status="scheduled",
                        approved=True)
            db.add(post)
            db.commit()
            post_id = post.id
            result = maybe_auto_apply_autonomous_caption(
                db, agent=db.get(Agent, 1), post=post,
                source="autonomous_scheduler",
                validate=lambda text: ["guardrail veto"])
            self.assertFalse(result["applied"], result)
            self.assertFalse(result["failed"], result)
            self.assertEqual(result["caption"], CAPTION)
        with self.sessions() as db:
            self.assertEqual(db.get(Post, post_id).content, CAPTION)
        self.assertEqual(self.audit_rows(), [])


class CaptionSchedulerWiringTests(Wave8Base):
    """ensure_scheduled_queue end-to-end with faked generation."""

    def run_queue(self):
        from backend.orchestrator import motion_video
        from backend.workers import tasks

        gen = MagicMock()
        gen.generate.return_value = SimpleNamespace(
            output={"body": CAPTION, "hashtags": []})
        slots = [self.now + timedelta(hours=h) for h in (1, 2, 3)]

        def bundle(db, agent_id, batch_limit=20, max_selected=4):
            topic = SimpleNamespace(id=9001, title="the Moon")
            return SimpleNamespace(selected=[topic],
                                   bundle_text=topic.title,
                                   claimed_selected_ids=[topic.id])

        with patch.object(tasks, "SessionLocal", self.sessions), \
             patch.object(tasks, "ContentGenerationEngine",
                          return_value=gen), \
             patch.object(tasks, "MediaGenerationEngine"), \
             patch.object(tasks, "compute_next_slots",
                          return_value=slots), \
             patch("backend.topics.service.claim_and_bundle_latest",
                   side_effect=bundle), \
             patch("backend.topics.service.mark_topics_used",
                   return_value=1), \
             patch("backend.topics.service.release_topics",
                   return_value=0), \
             patch.object(motion_video, "approval_required",
                          return_value=False):
            return tasks.ensure_scheduled_queue(
                agent_id=1, buffer_posts=1)

    def scheduled_post(self):
        with self.sessions() as db:
            posts = (db.query(Post)
                     .filter(Post.post_status == "scheduled").all())
            self.assertEqual(len(posts), 1, posts)
            return posts[0].content, dict(posts[0].content_json or {})

    def test_scheduler_off_caption_byte_identical_no_audit(self):
        result = self.run_queue()
        self.assertEqual(result["created"], 1, result)
        content, content_json = self.scheduled_post()
        self.assertEqual(content, CAPTION)
        self.assertNotIn("caption_ab_auto_apply", content_json)
        self.assertEqual(self.audit_rows(), [])
        schedule_rows = self.audit_rows("schedule_post")
        self.assertEqual(len(schedule_rows), 1)
        self.assertEqual(schedule_rows[0][2]["actor"], "agent:1")

    def test_scheduler_on_applies_winner_and_audits(self):
        self.set_guardrails(1, {"caption_ab_auto_apply": True})
        result = self.run_queue()
        self.assertEqual(result["created"], 1, result)
        content, content_json = self.scheduled_post()
        self.assertNotEqual(content, CAPTION)
        self.assertIn("caption_ab_auto_apply", content_json)
        rows = self.audit_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][2]["actor"], "agent:1")
        self.assertEqual(rows[0][2]["source"], "autonomous_scheduler")

    def test_scheduler_failure_keeps_original_and_still_creates(self):
        self.set_guardrails(1, {"caption_ab_auto_apply": True})
        with patch("backend.caption_ab.compare_caption_variants",
                   side_effect=RuntimeError("judge exploded")):
            result = self.run_queue()
        self.assertEqual(result["created"], 1, result)
        content, _ = self.scheduled_post()
        self.assertEqual(content, CAPTION)
        self.assertEqual(self.audit_rows(), [])


class CaptionOrchestratorWiringTests(Wave8Base):
    def judge(self, draft=CAPTION):
        from backend.orchestrator.graph_v2 import judge_node

        state = {"agent_id": 1, "user_id": 1, "topic": "the Moon",
                 "draft_text": draft, "steps": [], "errors": []}
        with patch("backend.integrations.trends."
                   "trend_score_for_keywords", return_value=None):
            return judge_node(state)

    def test_judge_node_off_leaves_state_untouched(self):
        state = self.judge()
        self.assertEqual(state["draft_text"], CAPTION)
        self.assertNotIn("caption_ab", state)
        self.assertFalse(any("caption_ab" in s for s in state["steps"]))
        self.assertEqual(self.audit_rows(), [])

    def test_judge_node_on_applies_once_and_judges_winner(self):
        self.set_guardrails(1, {"caption_ab_auto_apply": True})
        state = self.judge()
        self.assertNotEqual(state["draft_text"], CAPTION)
        self.assertTrue(state["caption_ab"]["applied"], state["caption_ab"])
        self.assertTrue(state["judge_passed"], state["judge_reasons"])
        winner = state["draft_text"]
        again = self.judge()  # same original draft: idempotent
        self.assertTrue(again["caption_ab"]["already_applied"])
        self.assertEqual(again["draft_text"], winner)
        rows = self.audit_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][2]["actor"], "agent:1")
        self.assertEqual(rows[0][2]["source"], "autonomous_orchestrator")

    def test_judge_node_failure_keeps_original_draft(self):
        self.set_guardrails(1, {"caption_ab_auto_apply": True})
        with patch("backend.caption_ab.compare_caption_variants",
                   side_effect=RuntimeError("judge exploded")):
            state = self.judge()
        self.assertEqual(state["draft_text"], CAPTION)
        self.assertTrue(state["caption_ab"]["failed"])
        self.assertEqual(self.audit_rows(), [])


class WriteBucketUnitTests(unittest.TestCase):
    def test_write_bucket_keys(self):
        from backend.security.rate_limit import write_bucket_keys

        self.assertEqual(
            write_bucket_keys(actor_id=None, workspace_owner_id=None,
                              client_key="1.2.3.4"),
            ["global:1.2.3.4"])
        # Solo: workspace bucket + actor sub-limit, same limit.
        self.assertEqual(
            write_bucket_keys(actor_id=7, workspace_owner_id=7,
                              client_key="account:7"),
            ["global:workspace:7", "global:account:7"])
        # Team member: owner's workspace bucket, own sub-limit.
        self.assertEqual(
            write_bucket_keys(actor_id=9, workspace_owner_id=7,
                              client_key="account:9"),
            ["global:workspace:7", "global:account:9"])
        # Unresolved workspace falls back to the actor's own.
        self.assertEqual(
            write_bucket_keys(actor_id=9, workspace_owner_id=None,
                              client_key="account:9"),
            ["global:workspace:9", "global:account:9"])

    def test_allow_all_is_atomic_across_buckets(self):
        from backend.security.rate_limit import FixedWindowRateLimiter

        limiter = FixedWindowRateLimiter(max_per_minute=2,
                                         namespace="write")
        ws, actor_a, actor_b = ("global:workspace:1",
                                "global:account:4", "global:account:5")
        self.assertTrue(limiter.allow_all([ws, actor_a]))
        self.assertTrue(limiter.allow_all([ws, actor_a]))
        # Workspace budget spent: actor B is denied...
        self.assertFalse(limiter.allow_all([ws, actor_b]))
        # ...and the denied request did not burn actor B's budget.
        self.assertTrue(limiter.allow_all(["global:workspace:2", actor_b]))
        self.assertTrue(limiter.allow_all(["global:workspace:2", actor_b]))
        self.assertFalse(limiter.allow_all(["global:workspace:2", actor_b]))

    def test_allow_all_redis_atomic_and_namespaced(self):
        from backend.security.rate_limit import FixedWindowRateLimiter

        class FakeRedis:
            def __init__(self):
                self.counts = {}
                self.calls = []

            def eval(self, script, numkeys, *args):
                keys, limit = args[:numkeys], int(args[numkeys])
                self.calls.append((script, keys, limit))
                if any(self.counts.get(k, 0) >= limit for k in keys):
                    return 0
                for k in keys:
                    self.counts[k] = self.counts.get(k, 0) + 1
                return 1

        limiter = FixedWindowRateLimiter(max_per_minute=1,
                                         namespace="write")
        limiter._redis = FakeRedis()
        self.assertTrue(limiter.allow_all(
            ["global:workspace:1", "global:account:4"]))
        self.assertFalse(limiter.allow_all(
            ["global:workspace:1", "global:account:5"]))
        # Denied call incremented nothing: actor 5 still has budget
        # in another workspace.
        self.assertTrue(limiter.allow_all(
            ["global:workspace:2", "global:account:5"]))
        for _script, keys, _limit in limiter._redis.calls:
            self.assertEqual(len(keys), 2)
            for key in keys:
                self.assertIn(":write:", key)


class WriteBucketHttpTests(Wave8Base):
    def client_with_limit(self, limit):
        patcher = patch.object(settings, "rate_limit_per_minute", limit)
        patcher.start()
        self.addCleanup(patcher.stop)
        client = TestClient(create_app(), raise_server_exceptions=False)
        self.addCleanup(client.close)
        return client

    def write(self, client, uid, workspace=None):
        return client.post("/workspace/caption-ab",
                           headers=self.headers(uid, workspace),
                           json={"caption": CAPTION})

    def test_team_members_share_workspace_write_budget(self):
        client = self.client_with_limit(3)
        # Editor + admin spend the owner's workspace budget (3 total).
        for uid in (EDITOR, ADMIN, EDITOR):
            r = self.write(client, uid, workspace=OWNER)
            self.assertEqual(r.status_code, 200, r.text)
        # The owner now finds the shared workspace bucket exhausted.
        self.assertEqual(self.write(client, OWNER).status_code, 429)
        # Another workspace is unaffected.
        self.assertEqual(self.write(client, OTHER).status_code, 200)
        # Reads still draw the large per-actor read bucket.
        r = client.get("/pages/health?user_id=1",
                       headers=self.headers(OWNER))
        self.assertEqual(r.status_code, 200, r.text)

    def test_per_actor_sub_limit_across_workspaces(self):
        client = self.client_with_limit(3)
        self.assertEqual(
            self.write(client, EDITOR, workspace=OWNER).status_code, 200)
        self.assertEqual(
            self.write(client, EDITOR, workspace=OWNER).status_code, 200)
        self.assertEqual(self.write(client, EDITOR).status_code, 200)
        # Actor budget (3) spent across workspaces, even though the
        # editor's own workspace bucket has room.
        self.assertEqual(self.write(client, EDITOR).status_code, 429)
        # The owner still has workspace + actor budget left.
        self.assertEqual(self.write(client, OWNER).status_code, 200)

    def test_non_member_cannot_burn_victim_workspace_bucket(self):
        client = self.client_with_limit(3)
        for _ in range(2):
            r = self.write(client, OUTSIDER, workspace=OWNER)
            self.assertEqual(r.status_code, 403, r.text)
        # Owner's full budget is intact.
        for _ in range(3):
            self.assertEqual(self.write(client, OWNER).status_code, 200)
        self.assertEqual(self.write(client, OWNER).status_code, 429)


class AuditActorTests(Wave8Base):
    def test_admin_page_credentials_updated_names_actor(self):
        r = self.client.post(
            "/pages/connect", headers=self.headers(ADMIN, workspace=OWNER),
            json={"user_id": OWNER, "platform": "facebook",
                  "page_id": "424242", "access_token": "secret-token",
                  "page_name": "Admin Connected"})
        self.assertEqual(r.status_code, 200, r.text)
        events = self.events("page_credentials_updated")
        self.assertEqual(len(events), 1, events)
        uid, _kind, detail = events[0]
        self.assertEqual(uid, OWNER)
        self.assertIn(f"actor={ADMIN}", detail)
        self.assertIn(f"page={r.json()['id']}", detail)
        self.assertNotIn("secret-token", detail)

    def test_admin_page_language_audited_once_per_change(self):
        h = self.headers(ADMIN, workspace=OWNER)
        r = self.client.patch("/pages/1/language", headers=h,
                              json={"caption_language": "es"})
        self.assertEqual(r.status_code, 200, r.text)
        # No-op repeat writes no second row.
        r = self.client.patch("/pages/1/language", headers=h,
                              json={"caption_language": "es"})
        self.assertEqual(r.status_code, 200, r.text)
        events = self.events("page_language_updated")
        self.assertEqual(len(events), 1, events)
        self.assertEqual(events[0][0], OWNER)
        self.assertIn(f"actor={ADMIN}", events[0][2])
        self.assertIn("language=es", events[0][2])

    def test_caption_opt_in_and_auto_apply_name_clicking_actor(self):
        h = self.headers(EDITOR, workspace=OWNER)
        r = self.client.patch("/workspace/caption-ab/auto-apply/opt-in",
                              headers=h,
                              json={"agent_id": 1, "enabled": True})
        self.assertEqual(r.status_code, 200, r.text)
        opt_rows = self.audit_rows("caption_ab_opt_in")
        self.assertEqual(len(opt_rows), 1)
        self.assertEqual(opt_rows[0][2]["actor"], EDITOR)
        r = self.client.post("/workspace/caption-ab/auto-apply", headers=h,
                             json={"agent_id": 1, "caption": CAPTION})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["applied"], r.text)
        rows = self.audit_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][2]["actor"], EDITOR)

    def test_account_and_ai_settings_events_name_actor(self):
        from backend.api.routes.account import event as account_event
        from backend.api.routes.ai_settings import _event as ai_event

        with self.sessions() as db:
            account_event(db, db.get(User, OWNER),
                          "account_settings_updated")
            ai_event(db, OWNER, "ai_settings_updated")
        details = {kind: detail for _uid, kind, detail in self.events()}
        self.assertEqual(details["account_settings_updated"],
                         f"actor={OWNER}")
        self.assertEqual(details["ai_settings_updated"], f"actor={OWNER}")

    def test_login_events_name_actor_honestly(self):
        r = self.client.post(
            "/auth/login",
            json={"email": "w8-1@example.test", "password": "wrong-pass"})
        self.assertEqual(r.status_code, 401, r.text)
        r = self.client.post(
            "/auth/login",
            json={"email": "w8-1@example.test",
                  "password": "wave8-password-1"})
        self.assertEqual(r.status_code, 200, r.text)
        details = {kind: detail for _uid, kind, detail in self.events()}
        # A failed attempt is never attributed to the account owner.
        self.assertEqual(details["login_failed"], "actor=unauthenticated")
        self.assertEqual(details["login_succeeded"], f"actor={OWNER}")


if __name__ == "__main__":
    unittest.main()
