"""P3 sub-scores tests (unittest, in-memory SQLite where DB is needed).

Covers: the hook mapping (judge hook 21/25 -> sub-score in the 80-88
band); flow is None with no timing data (never 100 by assumption) and
90 with a 4s dead stretch; trend is None unless a trend_score is
supplied; a real flop-vs-viral pair from docs/research/flop-vs-viral.md
(Pair 17, Lemon Lads) scores flop composite below viral composite; a
draft passing the judge publishes regardless of sub-scores (judge +
publish nodes end to end, low composite and all); sub-score rows persist
and round-trip via the learning API (including 401 unauthenticated).
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401  (register all models)
from backend.api.routes.learning import router as learning_router
from backend.models.agent import Agent
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.page import Page
from backend.models.sub_score import SubScore
from backend.models.user import User
from backend.orchestrator.subscores import SUBSCORE_LABEL, compute_subscores
from backend.security.auth import require_user, token_digest

LABEL = "ranking signal, not a prediction"


def _judge(text, **kwargs):
    from backend.orchestrator.judge import score_draft

    return score_draft(text, **kwargs)


# ---------------------------------------------------------------------------
# 1. Hook mapping
# ---------------------------------------------------------------------------

class HookMappingTests(unittest.TestCase):
    def test_hook_21_of_25_lands_in_80_to_88_band(self):
        # First line scores 21/25: number (+8) + second-person (+8) +
        # short first line (+5); "Save" is not a strong opener, so no +5.
        text = (
            "Save $50,000 in 2026 — your future self will thank you. "
            "The agency cut costs across 3 programs in March, "
            "and the team in Houston approved it."
        )
        result = _judge(text, topic="saving money")
        self.assertEqual(result["checks"]["hook_score"], 21)
        sub = compute_subscores(text, result, topic="saving money")
        self.assertGreaterEqual(sub["hook"], 80)
        self.assertLessEqual(sub["hook"], 88)
        self.assertEqual(sub["hook"], 84.0)
        self.assertEqual(sub["label"], LABEL)

    def test_no_hook_score_means_hook_none(self):
        sub = compute_subscores("x", {"score": 50, "passed": False, "checks": {}})
        self.assertIsNone(sub["hook"])
        self.assertIsNone(sub["composite"])
        self.assertEqual(sub["label"], SUBSCORE_LABEL)


# ---------------------------------------------------------------------------
# 2. Flow: never invented
# ---------------------------------------------------------------------------

class FlowTests(unittest.TestCase):
    def test_no_timing_data_means_flow_none_not_100(self):
        text = "Save money every week. Small steps add up fast."
        result = _judge(text, topic="saving money")
        self.assertIsNone(result["checks"]["max_payoff_gap_s"])
        sub = compute_subscores(text, result, topic="saving money")
        self.assertIsNone(sub["flow"])
        # Composite is the mean of what IS available — flow is excluded,
        # not counted as 100.
        self.assertEqual(sub["composite"], (sub["hook"] + sub["value"]) / 2)

    def test_4s_dead_stretch_scores_90(self):
        text = "Save money every week. Small steps add up fast."
        result = _judge(
            text,
            word_timings=[
                (0.0, 0.4, "Save"), (0.5, 0.9, "money."), (4.9, 5.3, "Again"),
            ],
        )
        self.assertEqual(result["checks"]["max_payoff_gap_s"], 4.0)
        sub = compute_subscores(text, result)
        self.assertEqual(sub["flow"], 90.0)

    def test_value_none_when_swap_check_skipped(self):
        text = "Save money every week. Small steps add up fast."
        result = _judge(text)  # no topic -> swap-the-noun skipped
        self.assertIsNone(result["checks"]["swap_noun_specifics"])
        sub = compute_subscores(text, result)
        self.assertIsNone(sub["value"])


# ---------------------------------------------------------------------------
# 3. Trend: supplied only, never invented
# ---------------------------------------------------------------------------

class TrendTests(unittest.TestCase):
    def test_trend_none_without_supplied_score(self):
        text = "Save $50,000 in 2026 with one change."
        sub = compute_subscores(text, _judge(text, topic="saving money"))
        self.assertIsNone(sub["trend"])

    def test_trend_uses_supplied_score_only(self):
        text = "Save $50,000 in 2026 with one change."
        sub = compute_subscores(
            text, _judge(text, topic="saving money"), trend_score=70
        )
        self.assertEqual(sub["trend"], 70.0)


# ---------------------------------------------------------------------------
# 4. Flop vs viral — real pair (docs/research/flop-vs-viral.md, Pair 17)
# ---------------------------------------------------------------------------

class FlopVsViralTests(unittest.TestCase):
    # Lemon Lads (comedy, Shorts), same channel, same month:
    # viral "Don't worry, we'll fix it in post 😅 #BehindTheScenes
    # #doofenshmirtz singing #golden" — 44,369,818 views (Jul 7, 2026);
    # flop "No mo T-POSE, thanks to Autodesk Flow's…motion capture
    # @autodeskflowstudio #AutodeskPartner" — 10,932 views (Oct 30, 2026).
    # Ratio 4,059x. Differentiating factor (a reading, not a proven
    # cause): relatable behind-the-scenes joke in the channel's own voice
    # vs a labelled sponsored product demo.
    VIRAL_TITLE = "Don't worry, we'll fix it in post 😅 #BehindTheScenes #doofenshmirtz singing #golden"
    FLOP_TITLE = "No mo T-POSE, thanks to Autodesk Flow's…motion capture @autodeskflowstudio #AutodeskPartner"

    VIRAL_TEXT = (
        "What if Doofenshmirtz sang for 24 seconds straight?\n\n"
        "Don't worry, we'll fix it in post. This behind-the-scenes clip "
        "from July 7 took our team 3 days to animate in Blender, and it "
        "hit 44,369,818 views. Which part should we break down next?"
    )
    FLOP_TEXT = (
        "No mo T-POSE, thanks to Autodesk Flow's motion capture.\n"
        "Check out this sponsored demo from our friends at Autodesk. "
        "#AutodeskPartner"
    )

    def test_flop_composite_below_viral_composite(self):
        viral = compute_subscores(
            self.VIRAL_TEXT,
            _judge(self.VIRAL_TEXT, topic="Doofenshmirtz singing behind the scenes"),
            topic="Doofenshmirtz singing behind the scenes",
        )
        flop = compute_subscores(
            self.FLOP_TEXT,
            _judge(self.FLOP_TEXT, topic="Autodesk Flow motion capture"),
            topic="Autodesk Flow motion capture",
        )
        # The viral twin wins on hook (question + number + name) and on
        # value (8 concrete specifics vs 1 after the topic noun is removed).
        self.assertGreater(viral["hook"], flop["hook"])
        self.assertGreater(viral["value"], flop["value"])
        self.assertLess(flop["composite"], viral["composite"])
        self.assertEqual(flop["composite"], 25.0)
        self.assertEqual(viral["composite"], 90.0)


# ---------------------------------------------------------------------------
# 5. Sub-scores never block publishing
# ---------------------------------------------------------------------------

class PublishGateTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        with self.sessions() as db:
            db.add(User(id=1, email="one@test.local", password="x", plan="admin"))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="one",
                        access_token="x", page_name="Anna FB"))
            db.flush()
            db.add(Agent(id=1, user_id=1, page_id=1, name="Anna",
                         description="Test influencer about budgets", niche="budgets"))
            db.commit()
        self.patch = patch("backend.db.session.SessionLocal", self.sessions)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.engine.dispose()

    def test_passing_draft_publishes_despite_low_composite(self):
        from backend.orchestrator.graph_v2 import judge_node, publish_node

        # Passes the judge (score 88, no hard fail) with a low composite
        # (51.0: hook 52 + value 50, no flow/trend) — well under any
        # "good" threshold, yet the publish gate must not care.
        text = (
            "NASA saved money in 2026 with one change. The agency cut "
            "$50,000 from its Mars program in March, and the team in "
            "Houston approved it."
        )
        state = {
            "agent_id": 1, "user_id": 1, "draft_text": text,
            "topic": "NASA budget", "steps": [], "errors": [],
        }
        state = judge_node(state)
        self.assertTrue(state["judge_passed"])
        self.assertEqual(state["subscores"]["composite"], 51.0)
        self.assertLess(state["subscores"]["composite"], 60)
        self.assertEqual(state["subscores"]["label"], LABEL)
        # The publish decision consults judge_passed + the human decision
        # only — sub-scores never appear in that path.
        state["human_decision"] = "approved"
        state = publish_node(state)
        self.assertIsNotNone(state.get("post_id"))
        # And the sub-score row was persisted (subject_id 0: the graph
        # has no draft id in state, and one is never invented).
        with self.sessions() as db:
            rows = db.query(SubScore).all()
            self.assertEqual(len(rows), 1)
            row = rows[0]
            self.assertEqual(row.subject_type, "draft")
            self.assertEqual(row.subject_id, 0)
            self.assertEqual(row.agent_id, 1)
            self.assertEqual(row.composite, 51.0)
            self.assertEqual(row.label, LABEL)
            self.assertEqual(row.source, "judge")


# ---------------------------------------------------------------------------
# 6. API round-trip (learning router)
# ---------------------------------------------------------------------------

class LearningApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        with self.sessions() as db:
            db.add_all([
                User(id=1, email="one@test.local", password="x", plan="admin"),
                User(id=2, email="two@test.local", password="x"),
            ])
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="one",
                        access_token="x", page_name="Anna FB"))
            db.flush()
            db.add(Agent(id=1, user_id=1, page_id=1, name="Anna",
                         description="Test influencer", niche="budgets"))
            db.add(AuthSession(token_hash=token_digest("one-token"), user_id=1,
                               expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
            db.add(SubScore(
                subject_type="draft", subject_id=0, agent_id=1, niche="budgets",
                hook=52.0, flow=None, value=50.0, trend=None, composite=51.0,
                source="judge",
            ))
            db.add(SubScore(
                subject_type="draft", subject_id=7, agent_id=1, niche="budgets",
                hook=100.0, flow=90.0, value=80.0, trend=None, composite=90.0,
                source="judge",
            ))
            db.commit()
        self.patches = [
            patch("backend.db.session.SessionLocal", self.sessions),
        ]
        for p in self.patches:
            p.start()
        app = FastAPI()
        app.include_router(learning_router, prefix="/learning",
                           dependencies=[Depends(require_user)])
        self.client = TestClient(app)
        self.client.headers["Authorization"] = "Bearer " + "one" + "-token"
        self.anon = TestClient(app)

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.engine.dispose()

    def test_unauthenticated_is_401(self):
        self.assertEqual(
            self.anon.get("/learning/subscores", params={"subject_id": 0}).status_code, 401)
        self.assertEqual(
            self.anon.get("/learning/subscores/latest", params={"agent_id": 1}).status_code, 401)

    def test_subscores_by_subject_round_trip(self):
        resp = self.client.get(
            "/learning/subscores",
            params={"subject_type": "draft", "subject_id": 7})
        self.assertEqual(resp.status_code, 200, resp.text)
        body = resp.json()
        self.assertEqual(body["label"], LABEL)
        self.assertEqual(len(body["subscores"]), 1)
        row = body["subscores"][0]
        self.assertEqual(row["composite"], 90.0)
        self.assertEqual(row["hook"], 100.0)
        self.assertEqual(row["flow"], 90.0)
        self.assertEqual(row["label"], LABEL)
        self.assertEqual(row["source"], "judge")

    def test_latest_by_agent(self):
        resp = self.client.get(
            "/learning/subscores/latest", params={"agent_id": 1})
        self.assertEqual(resp.status_code, 200, resp.text)
        body = resp.json()
        self.assertEqual(body["label"], LABEL)
        self.assertEqual(len(body["subscores"]), 2)
        # Most recent first.
        self.assertEqual(body["subscores"][0]["subject_id"], 7)

    def test_other_users_agent_is_404(self):
        resp = self.client.get(
            "/learning/subscores/latest", params={"agent_id": 999})
        self.assertEqual(resp.status_code, 404)


if __name__ == "__main__":
    unittest.main()
