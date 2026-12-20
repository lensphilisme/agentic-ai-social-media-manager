"""Wave 9 child D: onboarding copy/links + first-run trace with fake data.

Pins three things the copy audit fixed:
- checklist step copy is plain language (no provider names, no jargon);
- every step link lands on the screen that completes it (the AI step
  deep-links to the AI tab instead of the account page's default tab);
- a brand-new user sees every step undone, in order, and a Page whose
  connection broke does not count as "connected".
"""
from __future__ import annotations

import os
import re
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend import workspace_features as features
from backend.models.agent import Agent
from backend.models.base import Base
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User

REPO = Path(__file__).resolve().parents[2]
JARGON = re.compile(
    r"orchestrator|quota|guardrail|reconcile|ingest|idempoten|endpoint|"
    r"payload|webhook|cron|gateway|judge|tick\b|Muse|Gemini|Groq|OpenAI|"
    r"Anthropic|_[a-z]+",
    re.IGNORECASE,
)


class OnboardingCopyTests(unittest.TestCase):
    def test_step_copy_is_plain_language(self):
        for step in features.ONBOARDING_STEPS:
            for field in ("label", "description", "action"):
                self.assertIsNone(
                    JARGON.search(step[field]),
                    f"{step['key']}.{field} has jargon: {step[field]!r}",
                )

    def test_step_links_land_on_the_right_screen(self):
        hrefs = {s["key"]: s["href"] for s in features.ONBOARDING_STEPS}
        self.assertEqual(hrefs["connect_page"], "/pages/connect")
        self.assertEqual(hrefs["create_agent"], "/agents/new")
        # AI settings live behind a tab on /account; the bare path lands
        # on Profile & usage and reads as a dead end for a new user.
        self.assertEqual(hrefs["configure_ai"], "/account?tab=ai")
        self.assertEqual(hrefs["first_post"], "/studio?tab=manual")
        account = (
            REPO / "frontend/web/src/app/(panel)/account/page.tsx"
        ).read_text()
        self.assertIn('urlTabParam="tab"', account)
        self.assertIn('id: "ai"', account)


class FirstRunTraceTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(self.engine, expire_on_commit=False)()
        self.user = User(id=2, email="new@test", password="x")
        self.db.add(self.user)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def _steps(self):
        with patch("backend.user_ai.provider_configured", return_value=False):
            out = features.compute_onboarding(self.db, self.user)
        return out, {s["key"]: s["done"] for s in out["steps"]}

    def test_brand_new_user_nothing_done_in_order(self):
        out, done = self._steps()
        self.assertEqual(
            [s["key"] for s in out["steps"]],
            ["connect_page", "create_agent", "pick_templates",
             "configure_ai", "first_post", "enable_schedule"])
        self.assertFalse(any(done.values()))
        self.assertEqual(out["completed_count"], 0)
        self.assertFalse(out["all_done"])

    def test_broken_page_connection_does_not_count(self):
        self.db.add(Page(
            id=10, user_id=2, platform="facebook", page_id="111",
            access_token="t",
            credential_issue_at=datetime.now(timezone.utc)))
        self.db.commit()
        _, done = self._steps()
        self.assertFalse(done["connect_page"])

    def test_full_journey_completes(self):
        self.db.add(Page(id=10, user_id=2, platform="facebook",
                         page_id="111", access_token="t"))
        self.db.add(Agent(id=20, user_id=2, page_id=10, name="Mine",
                          status="active",
                          preferred_templates=["quote_1"]))
        self.db.add(Post(agent_id=20, page_id=10, content="first",
                         post_status="draft"))
        self.db.commit()
        with patch("backend.user_ai.provider_configured", return_value=True):
            out = features.compute_onboarding(self.db, self.user)
        self.assertTrue(out["all_done"])
        self.assertEqual(out["completed_count"], out["total_steps"])


if __name__ == "__main__":
    unittest.main()
