import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models
from backend.api.routes.orchestrator import router as orchestrator_router
from backend.models.agent import Agent
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.orchestrator_run import OrchestratorRun
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.orchestrator.graph_v2 import resume_run_v2, run_cycle_v2
from backend.orchestrator.judge import score_draft
from backend.security.auth import require_user, token_digest

GOOD_DRAFT = (
    "Did you know the Moon is drifting away from Earth?\n\n"
    "It moves about 3.8 cm further away every year, and that slow drift "
    "is changing our tides and our future in space. Here is what it means "
    "for the next generation of explorers.\n\n"
    "What do you think we should explore next? #space #moon"
)
SPAM_DRAFT = (
    "Check this out! #a #b #c #d #e #f #g #h #i #j #k\n\n"
    "Amazing space stuff you will love, trust me, this is the best thing ever."
)


class OrchestratorTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        # Approval-setting file lives in a temp dir so tests never touch the
        # real media/orchestrator_settings.json (and never flip the live flag).
        self.settings_file = Path(self.tmp.name) / "orchestrator_settings.json"
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        with self.sessions() as db:
            db.add_all([
                User(id=1, email="one@test.local", password="x", plan="admin"),
                User(id=2, email="two@test.local", password="x"),
            ])
            db.flush()
            db.add_all([
                Page(id=1, user_id=1, platform="facebook", page_id="one", access_token="x"),
                Page(id=2, user_id=2, platform="facebook", page_id="two", access_token="x"),
            ])
            db.flush()
            db.add_all([
                Agent(id=1, user_id=1, page_id=1, name="one", description="Test agent about space"),
                Agent(id=2, user_id=2, page_id=2, name="two", description="Other agent"),
            ])
            db.add(AuthSession(token_hash=token_digest("one-token"), user_id=1, expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
            db.commit()
        self.patches = [
            patch("backend.db.session.SessionLocal", self.sessions),
            patch("backend.api.routes.orchestrator.SessionLocal", self.sessions),
            patch("backend.orchestrator.approval._settings_file", lambda: self.settings_file),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.engine.dispose()
        self.tmp.cleanup()

    def post_count(self, agent_id=1):
        with self.sessions() as db:
            return db.query(Post).filter(Post.agent_id == agent_id).count()

    def post_forms(self, agent_id=1):
        """Sorted content_type list of the agent's posts.

        Phase 2 adapt: one approved draft becomes one Post per accepted
        form — for a single Facebook page that is text (the publish node)
        + quote_image + story (the adapt node).
        """
        with self.sessions() as db:
            rows = db.query(Post).filter(Post.agent_id == agent_id).all()
            return sorted(str(p.content_type or "") for p in rows)


class JudgeTests(unittest.TestCase):
    def test_good_draft_passes(self):
        result = score_draft(GOOD_DRAFT, guardrails={}, topic="space exploration")
        self.assertTrue(result["passed"], result)
        self.assertGreaterEqual(result["score"], 60)
        self.assertTrue(result["checks"]["hook"])

    def test_empty_draft_fails(self):
        result = score_draft("", guardrails={}, topic="space")
        self.assertFalse(result["passed"])
        self.assertEqual(result["score"], 0)

    def test_hashtag_spam_fails(self):
        result = score_draft(SPAM_DRAFT, guardrails={}, topic="space")
        self.assertFalse(result["passed"], result)
        self.assertFalse(result["checks"]["hashtag_count_ok"])
        self.assertIn("Hashtag spam", " ".join(result["reasons"]))

    def test_forbidden_word_fails(self):
        result = score_draft(
            "This is a great scam offer, buy now!",
            guardrails={"forbidden_words": ["scam"]},
            topic="space",
        )
        self.assertFalse(result["passed"], result)
        self.assertFalse(result["checks"]["guardrails"])

    def test_placeholder_fails(self):
        result = score_draft(
            "Did you know space is big?\n\n[Generating] more text here about space.",
            guardrails={},
            topic="space",
        )
        self.assertFalse(result["passed"], result)
        self.assertFalse(result["checks"]["no_placeholders"])

    def test_repeated_paragraph_loses_points(self):
        text = "Did you know space is vast?\n\nSpace is vast and full of wonders.\n\nSpace is vast and full of wonders."
        result = score_draft(text, guardrails={}, topic="space")
        self.assertFalse(result["checks"]["no_repetition"])


class GraphV2Tests(OrchestratorTestBase):
    def test_autonomous_mode_publishes_without_interrupt(self):
        """Default mode: passing judge + draft -> scheduled Post, no human pause."""
        result = run_cycle_v2(1, 1, draft_text=GOOD_DRAFT, require_approval=False)
        self.assertEqual(result["status"], "published", result["state"])
        self.assertIsNotNone(result["state"].get("post_id"))
        self.assertTrue(result["state"]["judge_passed"])
        self.assertIn("human_gate: skipped (autonomous mode)", result["state"]["steps"])
        # Phase 2 adapt: text (publish) + quote_image + story for the one
        # Facebook page — one Post per accepted form.
        self.assertEqual(self.post_count(), 1)  # one primary post per Page; story rides story_share
        self.assertEqual(self.post_forms(), ["text"])  # one primary form per Page
        with self.sessions() as db:
            post = db.query(Post).first()
            self.assertIn(post.post_status, ("queued", "scheduled"))
            self.assertTrue(post.approved)
            self.assertIn("Moon", post.content)

    def test_approval_on_pauses_then_approve_publishes(self):
        result = run_cycle_v2(1, 1, draft_text=GOOD_DRAFT, require_approval=True)
        self.assertEqual(result["status"], "awaiting_approval", result["state"])
        self.assertEqual(self.post_count(), 0)
        resumed = resume_run_v2(result["thread_id"], "approved")
        self.assertEqual(resumed["status"], "published", resumed["state"])
        # Phase 2 adapt: text + quote_image + story for the Facebook page.
        self.assertEqual(self.post_count(), 1)  # one primary post per Page; story rides story_share
        self.assertEqual(self.post_forms(), ["text"])  # one primary form per Page

    def test_approval_on_reject_holds_and_never_publishes(self):
        result = run_cycle_v2(1, 1, draft_text=GOOD_DRAFT, require_approval=True)
        self.assertEqual(result["status"], "awaiting_approval")
        resumed = resume_run_v2(result["thread_id"], "rejected")
        self.assertEqual(resumed["status"], "rejected", resumed["state"])
        self.assertEqual(self.post_count(), 0)

    def test_resume_when_not_awaiting_approval_raises(self):
        result = run_cycle_v2(1, 1, draft_text=GOOD_DRAFT, require_approval=False)
        self.assertEqual(result["status"], "published")
        with self.assertRaises(ValueError) as ctx:
            resume_run_v2(result["thread_id"], "approved")
        self.assertIn("not awaiting approval", str(ctx.exception))

    def test_judge_failing_is_held_in_both_modes(self):
        for require_approval in (False, True):
            result = run_cycle_v2(1, 1, draft_text=SPAM_DRAFT, require_approval=require_approval)
            self.assertEqual(result["status"], "held", result["state"])
            self.assertFalse(result["state"]["judge_passed"])
            self.assertIsNone(result["state"].get("post_id"))
        self.assertEqual(self.post_count(), 0)

    def test_no_draft_and_no_provider_records_error_and_stops(self):
        # No draft_text override and no LLM keys in the test env: the draft
        # node must record the failure and the run must never publish.
        result = run_cycle_v2(1, 1, require_approval=False)
        self.assertEqual(result["status"], "failed", result["state"])
        self.assertTrue(result["state"]["errors"])
        self.assertEqual(self.post_count(), 0)

    def test_run_is_persisted_to_orchestrator_runs(self):
        result = run_cycle_v2(1, 1, draft_text=GOOD_DRAFT, require_approval=False)
        with self.sessions() as db:
            run = db.query(OrchestratorRun).filter(OrchestratorRun.thread_id == result["thread_id"]).one()
            self.assertEqual(run.status, "published")
            self.assertIsNotNone(run.judge_score)
            self.assertEqual(run.user_id, 1)


class OrchestratorApiTests(OrchestratorTestBase):
    def setUp(self):
        super().setUp()
        app = FastAPI()
        app.include_router(orchestrator_router, prefix="/orchestrator", dependencies=[Depends(require_user)])
        self.client = TestClient(app)
        self.client.headers["Authorization"] = "Bearer one-token"

    def tearDown(self):
        self.client.close()
        super().tearDown()

    def test_run_v2_autonomous_publishes(self):
        resp = self.client.post("/orchestrator/run-v2", json={"agent_id": 1, "draft_text": GOOD_DRAFT})
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["status"], "published")
        # Phase 2 adapt: text + quote_image + story for the Facebook page.
        self.assertEqual(self.post_count(), 1)  # one primary post per Page; story rides story_share
        self.assertEqual(self.post_forms(), ["text"])  # one primary form per Page

    def test_approve_on_autonomous_run_is_409(self):
        resp = self.client.post("/orchestrator/run-v2", json={"agent_id": 1, "draft_text": GOOD_DRAFT})
        thread_id = resp.json()["thread_id"]
        denied = self.client.post(f"/orchestrator/runs/{thread_id}/approve", json={"decision": "approved"})
        self.assertEqual(denied.status_code, 409, denied.text)
        self.assertIn("not awaiting approval", denied.text)

    def test_approval_flow_via_api(self):
        resp = self.client.post(
            "/orchestrator/run-v2",
            json={"agent_id": 1, "draft_text": GOOD_DRAFT, "require_approval": True},
        )
        self.assertEqual(resp.json()["status"], "awaiting_approval")
        thread_id = resp.json()["thread_id"]
        approved = self.client.post(f"/orchestrator/runs/{thread_id}/approve", json={"decision": "approved"})
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(approved.json()["status"], "published")

    def test_settings_toggle_is_admin_only_and_persists(self):
        got = self.client.get("/orchestrator/settings")
        self.assertEqual(got.status_code, 200, got.text)
        self.assertFalse(got.json()["require_human_approval"])
        updated = self.client.post("/orchestrator/settings", json={"require_human_approval": True})
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertTrue(updated.json()["require_human_approval"])
        # WAVE 2D: flag persists in app_settings DB, not the local file.
        from backend.models.app_setting import AppSetting
        with self.sessions() as db:
            self.assertEqual(db.get(AppSetting, "require_human_approval").value, "true")
        # Flip it back so no test leaves the flag on.
        self.client.post("/orchestrator/settings", json={"require_human_approval": False})

    def test_cross_tenant_run_is_hidden(self):
        with self.sessions() as db:
            run = OrchestratorRun(agent_id=2, user_id=2, thread_id="v2-2-abcdef", status="done", state_json={})
            db.add(run)
            db.commit()
        self.assertEqual(self.client.get("/orchestrator/runs/v2-2-abcdef").status_code, 404)
        self.assertEqual(self.client.get("/orchestrator/runs").json()["items"], [])


if __name__ == "__main__":
    unittest.main()
