"""P3 gap-fix tests (unittest, in-memory SQLite where DB is needed).

Covers the three P3 §5 honest gaps fixed here:
(a) caption-template stamping — a real ``generate_ai_video`` render
    (classic AND moneyprinter paths) creates a Post stamped with its
    ``template_key`` and ``ab_test_id``; a local-artefact-only render
    creates no Post and returns the same file paths;
(b) ``run_cycle_v2(niche=...)`` — the judge uses that niche's payoff
    threshold (a ~60s sentence gap fails at the 5.0s default, passes
    with niche="documentary" at 180s — P3 pacing-test style); absent
    niche behaves exactly as before (agent niche, then default);
(c) trend sub-score plumbing — ``trend_score_for_keywords`` turns a
    stubbed pytrends ``interest_over_time`` series into a 0-100 score,
    returns None on failure / no data (never invented), and the
    judge_node wires it into the run's sub-scores.
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401  (register all models)
from backend.content_engine.models import ContentResponse
from backend.models.ab_test import ABTest, ABTestResult
from backend.models.agent import Agent
from backend.models.analytics import Analytics
from backend.models.auth_session import AuthSession  # noqa: F401
from backend.models.base import Base
from backend.models.niche_pacing import NichePacing  # noqa: F401
from backend.models.page import Page
from backend.models.post import Post
from backend.models.sub_score import SubScore
from backend.models.user import User
from backend.orchestrator.pacing import seed_pacing_table
from backend.orchestrator.subscores import compute_subscores
from config.settings import settings

GOOD_DRAFT = (
    "Did you know the Moon is drifting away from Earth?\n\n"
    "It moves about 3.8 cm further away every year, and that slow drift "
    "is changing our tides and our future in space. Here is what it means "
    "for the next generation of explorers.\n\n"
    "What do you think we should explore next? #space #moon"
)


def _slow_words():
    """11 words, 6s apart, no punctuation until the last word: a ~60s
    sentence with ~5.7s gaps between words (P3 pacing-test style)."""
    words = ["The", "slow", "drift", "of", "the", "Moon", "shapes",
             "our", "tides", "and", "future"]
    out = []
    for i, w in enumerate(words):
        start = float(i * 6)
        text = w + ("." if i == len(words) - 1 else "")
        out.append((start, start + 0.3, text))
    return out


def _video_script_output():
    """Reel-script output: question hook, quotable beats, question CTA.

    Passes both the classic judge and the moneyprinter §6.5 gate
    (hook = question, middle sentences 8-20 words, >= 2 specifics
    after the topic noun is removed: 3.8, 2026, Houston, Moon).
    """
    return {
        "hook": "Did you know the Moon is drifting away from Earth?",
        "beats": [
            "It moves about 3.8 cm further away every year, and Houston tracked it in 2026.",
            "That slow drift is changing our tides and the future of space travel.",
        ],
        "call_to_action": "What do you think we should explore next?",
        "caption": "The Moon is drifting away, 3.8 cm every year.",
    }


class FakeEngine:
    """Stand-in for ContentGenerationEngine returning a canned script.

    Only the script is stubbed (no LLM key exists in this env); the
    voice is a real generated tone and the render is a real FFmpeg
    burn — nothing about the video itself is faked.
    """

    def __init__(self, output):
        self._output = output

    def generate(self, *, agent, req):
        return ContentResponse(
            agent_id=req.agent_id,
            platform="facebook",
            content_type=req.content_type,
            topic=req.spec.topic,
            provider="fake",
            output=self._output,
        )


def _fake_kokoro_speak(text, out_path):
    """Real tone wav in place of the Kokoro service, duration scaled to
    text length (~15 chars/sec like real narration) so caption cues are
    readable; the video pipeline still burns real captions."""
    out_path = Path(out_path)
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i",
         f"sine=frequency=440:duration={max(2.0, len(text)/15.0):.2f}",
         "-ar", "22050", "-ac", "1", str(out_path)],
        check=True, capture_output=True, timeout=120,
    )
    return out_path


def _in_memory_db():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return engine, sessionmaker(engine, autoflush=False)


# ---------------------------------------------------------------------------
# (a) Caption-template stamping
# ---------------------------------------------------------------------------

class VideoStampingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.engine, self.sessions = _in_memory_db()
        with self.sessions() as db:
            db.add(User(id=1, email="one@test.local", password="x", plan="admin"))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="one",
                        access_token="tok", page_name="Anna FB"))
            db.flush()
            db.add(Agent(id=1, user_id=1, page_id=1, name="Anna",
                         description="Test influencer about space", niche="space"))
            db.add(ABTest(id=1, niche="general", kind="caption_template",
                          template_a="hormozi_classic", template_b="bold_pop",
                          status="awaiting_metrics"))
            db.commit()
        self.patches = [
            patch("backend.db.session.SessionLocal", self.sessions),
            patch("backend.manual.video_service.ContentGenerationEngine",
                  lambda: FakeEngine(_video_script_output())),
            patch("backend.manual.video_service._kokoro_speak", _fake_kokoro_speak),
        ]
        for p in self.patches:
            p.start()
        self.media_patch = patch.object(settings, "media_local_dir", self.tmp.name)
        self.media_patch.start()

    def tearDown(self):
        self.media_patch.stop()
        for p in reversed(self.patches):
            p.stop()
        self.engine.dispose()
        self.tmp.cleanup()

    def _render(self, **kwargs):
        from backend.manual.video_service import generate_ai_video

        # generate_ai_video requires an explicit video template (no silent
        # default) — these tests make the choice explicitly here.
        kwargs.setdefault("video_template", "zack-d-style")
        with self.sessions() as db:
            agent = db.get(Agent, 1)
            return generate_ai_video(
                agent=agent, prompt="space exploration", db=db, **kwargs)

    def test_classic_render_creates_stamped_post(self):
        result = self._render(template_key="bold_pop", page_id=1, ab_test_id=1)
        # Stamped renders are ingested into durable storage: video_path
        # is the /media-files/ path, not the ephemeral disk path.
        self.assertTrue(
            result["video_path"].startswith("/media-files/agent_1/motion_video/"),
            result)
        self.assertEqual(result["media_url"], result["video_path"])
        stored = Path(settings.media_local_dir) / result["video_path"][len("/media-files/"):]
        self.assertTrue(stored.is_file(), result)
        self.assertTrue(Path(result["audio_path"]).is_file())
        self.assertIn("job_id", result)
        # ...with the stamped fields alongside it.
        self.assertIsNotNone(result["post_id"])
        self.assertEqual(result["template_key"], "bold_pop")
        self.assertEqual(result["ab_test_id"], 1)
        with self.sessions() as db:
            post = db.get(Post, result["post_id"])
            self.assertIsNotNone(post)
            self.assertEqual(post.agent_id, 1)
            self.assertEqual(post.page_id, 1)
            self.assertEqual(post.template_key, "bold_pop")
            self.assertEqual(post.ab_test_id, 1)
            self.assertEqual(post.media_url, result["video_path"])
            self.assertEqual(post.media_urls, [result["video_path"]])
            self.assertEqual(post.content_type, "video")
            # Rendering never publishes: the Post is a draft.
            self.assertEqual(post.post_status, "draft")
            self.assertFalse(post.approved)

    def test_moneyprinter_render_creates_stamped_post(self):
        result = self._render(
            template_key="karaoke_fill", render_style="moneyprinter",
            page_id=1, ab_test_id=1)
        self.assertTrue(
            result["video_path"].startswith("/media-files/agent_1/motion_video/"),
            result)
        stored = Path(settings.media_local_dir) / result["video_path"][len("/media-files/"):]
        self.assertTrue(stored.is_file(), result)
        self.assertEqual(result["render_style"], "moneyprinter")
        self.assertIsNotNone(result["post_id"])
        self.assertEqual(result["template_key"], "karaoke_fill")
        self.assertEqual(result["ab_test_id"], 1)
        with self.sessions() as db:
            post = db.get(Post, result["post_id"])
            self.assertEqual(post.template_key, "karaoke_fill")
            self.assertEqual(post.ab_test_id, 1)
            self.assertEqual(post.media_url, result["video_path"])
            self.assertEqual(post.post_status, "draft")

    def test_local_artefact_only_render_creates_no_post(self):
        result = self._render(template_key="bold_pop")
        self.assertTrue(Path(result["video_path"]).is_file(), result)
        self.assertTrue(Path(result["audio_path"]).is_file())
        self.assertIsNone(result["post_id"])
        self.assertEqual(result["template_key"], "bold_pop")
        self.assertIsNone(result["ab_test_id"])
        with self.sessions() as db:
            self.assertEqual(db.query(Post).count(), 0)

    def test_stamped_post_feeds_ab_sync_once_metrics_exist(self):
        from backend.orchestrator.ab_select import sync_ab_results_from_analytics

        result = self._render(template_key="bold_pop", page_id=1, ab_test_id=1)
        post_id = result["post_id"]
        with self.sessions() as db:
            # No Analytics row yet: sync creates nothing (never invented).
            self.assertEqual(
                sync_ab_results_from_analytics(db)["results_created"], 0)
            db.add(Analytics(post_id=post_id, impressions=100,
                             engagement_rate=0.05, engagement_points=5))
            db.commit()
            sync = sync_ab_results_from_analytics(db)
        self.assertEqual(sync["results_created"], 1)
        with self.sessions() as db:
            row = db.query(ABTestResult).filter_by(post_id=post_id).one()
            self.assertEqual(row.ab_test_id, 1)
            self.assertEqual(row.template_key, "bold_pop")
            self.assertEqual(row.impressions, 100)
            self.assertAlmostEqual(row.engagement_rate, 0.05)

    def test_bad_post_target_fails_before_render(self):
        # ab_test_id without a page, an unknown page, an unknown test:
        # all fail fast with ValueError and create nothing.
        with self.assertRaises(ValueError):
            self._render(template_key="bold_pop", ab_test_id=1)
        with self.assertRaises(ValueError):
            self._render(template_key="bold_pop", page_id=999, ab_test_id=1)
        with self.assertRaises(ValueError):
            self._render(template_key="bold_pop", page_id=1, ab_test_id=999)
        with self.sessions() as db:
            self.assertEqual(db.query(Post).count(), 0)


# ---------------------------------------------------------------------------
# (b) run_cycle_v2 niche threading
# ---------------------------------------------------------------------------

class NicheThreadingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.settings_file = Path(self.tmp.name) / "orchestrator_settings.json"
        self.engine, self.sessions = _in_memory_db()
        with self.sessions() as db:
            db.add(User(id=1, email="one@test.local", password="x", plan="admin"))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="one",
                        access_token="tok"))
            db.flush()
            # Agent niche is EMPTY here: the run niche (or the default)
            # is what decides the threshold, not a stored niche.
            db.add(Agent(id=1, user_id=1, page_id=1, name="Anna",
                         description="Test influencer about space", niche=""))
            db.commit()
            seed_pacing_table(db)
        self.patches = [
            patch("backend.db.session.SessionLocal", self.sessions),
            patch("backend.orchestrator.approval._settings_file",
                  lambda: self.settings_file),
            # Trends is a live network call: keep runs deterministic.
            patch("backend.integrations.trends.trend_score_for_keywords",
                  return_value=None),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.engine.dispose()
        self.tmp.cleanup()

    def test_default_threshold_fails_60s_gap(self):
        from backend.orchestrator.graph_v2 import run_cycle_v2

        result = run_cycle_v2(
            1, 1, draft_text=GOOD_DRAFT, word_timings=_slow_words(),
            require_approval=False)
        self.assertEqual(result["state"]["payoff_threshold_s"], 5.0)
        self.assertFalse(result["state"]["judge_passed"])
        self.assertEqual(result["status"], "held", result["state"])

    def test_niche_documentary_passes_60s_gap(self):
        from backend.orchestrator.graph_v2 import run_cycle_v2

        result = run_cycle_v2(
            1, 1, draft_text=GOOD_DRAFT, word_timings=_slow_words(),
            require_approval=False, niche="documentary")
        self.assertEqual(result["state"]["payoff_threshold_s"], 180.0)
        self.assertEqual(result["state"]["niche"], "documentary")
        self.assertTrue(result["state"]["judge_passed"], result["state"])
        self.assertEqual(result["status"], "published", result["state"])
        with self.sessions() as db:
            row = db.query(SubScore).order_by(SubScore.id.desc()).first()
            self.assertIsNotNone(row)
            self.assertEqual(row.niche, "documentary")

    def test_absent_niche_falls_back_to_agent_niche(self):
        from backend.orchestrator.graph_v2 import run_cycle_v2

        with self.sessions() as db:
            db.get(Agent, 1).niche = "documentary"
            db.commit()
        result = run_cycle_v2(
            1, 1, draft_text=GOOD_DRAFT, word_timings=_slow_words(),
            require_approval=False)
        self.assertEqual(result["state"]["payoff_threshold_s"], 180.0)
        self.assertTrue(result["state"]["judge_passed"])

    def test_absent_niche_and_agent_niche_uses_default(self):
        from backend.orchestrator.graph_v2 import run_cycle_v2

        result = run_cycle_v2(
            1, 1, draft_text=GOOD_DRAFT, word_timings=_slow_words(),
            require_approval=False)
        self.assertEqual(result["state"]["payoff_threshold_s"], 5.0)
        # And the judge default itself is unchanged (5.0s).
        from backend.orchestrator.judge import PAYOFF_MAX_GAP_S

        self.assertEqual(PAYOFF_MAX_GAP_S, 5.0)


# ---------------------------------------------------------------------------
# (c) Trend sub-score plumbing
# ---------------------------------------------------------------------------

class TrendPlumbingTests(unittest.TestCase):
    def setUp(self):
        from backend.integrations.trends import clear_trend_cache

        clear_trend_cache()
        self.engine, self.sessions = _in_memory_db()
        with self.sessions() as db:
            db.add(User(id=1, email="one@test.local", password="x", plan="admin"))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="one",
                        access_token="tok"))
            db.flush()
            db.add(Agent(id=1, user_id=1, page_id=1, name="Anna",
                         description="Test influencer", niche="budgets"))
            db.commit()
        self.patch = patch("backend.db.session.SessionLocal", self.sessions)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.engine.dispose()

    def test_helper_turns_series_into_mean_of_latest_values(self):
        from backend.integrations.trends import trend_score_for_keywords

        stub = {"ok": True, "source": "pytrends", "series": {
            "space exploration": [12, 45, 80],
            "budgets": [10, 20, 60],
        }}
        with patch("backend.integrations.trends.interest_over_time",
                   return_value=stub):
            self.assertEqual(
                trend_score_for_keywords(["space exploration", "budgets"]), 70.0)

    def test_helper_clamps_to_0_100(self):
        from backend.integrations.trends import trend_score_for_keywords

        with patch("backend.integrations.trends.interest_over_time",
                   return_value={"series": {"x": [150]}}):
            self.assertEqual(trend_score_for_keywords(["x"]), 100.0)

    def test_helper_returns_none_when_call_fails_or_no_data(self):
        from backend.integrations.trends import (
            clear_trend_cache, trend_score_for_keywords)

        self.assertIsNone(trend_score_for_keywords([]))
        with patch("backend.integrations.trends.interest_over_time",
                   side_effect=RuntimeError("Google Trends unavailable")):
            self.assertIsNone(trend_score_for_keywords(["space"]))
        clear_trend_cache()
        with patch("backend.integrations.trends.interest_over_time",
                   return_value={"series": {"space": []}}):
            self.assertIsNone(trend_score_for_keywords(["space"]))
        clear_trend_cache()
        with patch("backend.integrations.trends.interest_over_time",
                   return_value={"series": {}}):
            self.assertIsNone(trend_score_for_keywords(["space"]))

    def test_helper_caches_for_five_minutes(self):
        from backend.integrations.trends import (
            clear_trend_cache, trend_score_for_keywords)

        with patch("backend.integrations.trends.interest_over_time",
                   return_value={"series": {"x": [40]}}):
            self.assertEqual(trend_score_for_keywords(["x"]), 40.0)
        # A changed upstream value is NOT refetched inside the TTL.
        with patch("backend.integrations.trends.interest_over_time",
                   return_value={"series": {"x": [90]}}):
            self.assertEqual(trend_score_for_keywords(["x"]), 40.0)
        clear_trend_cache()
        with patch("backend.integrations.trends.interest_over_time",
                   return_value={"series": {"x": [90]}}):
            self.assertEqual(trend_score_for_keywords(["x"]), 90.0)

    def test_compute_subscores_carries_supplied_trend(self):
        from backend.orchestrator.judge import score_draft

        text = "Save $50,000 in 2026 with one change."
        judge = score_draft(text, topic="saving money")
        sub = compute_subscores(text, judge, topic="saving money", trend_score=70)
        self.assertEqual(sub["trend"], 70.0)
        self.assertIsNotNone(sub["composite"])
        sub_none = compute_subscores(text, judge, topic="saving money")
        self.assertIsNone(sub_none["trend"])

    def test_judge_node_wires_trend_into_subscores(self):
        from backend.orchestrator.graph_v2 import judge_node

        state = {
            "agent_id": 1, "user_id": 1, "draft_text": GOOD_DRAFT,
            "topic": "space exploration", "steps": [], "errors": [],
        }
        with patch("backend.integrations.trends.trend_score_for_keywords",
                   return_value=77.0):
            state = judge_node(state)
        self.assertEqual(state["trend_score"], 77.0)
        self.assertEqual(state["subscores"]["trend"], 77.0)
        self.assertTrue(state["judge_passed"])
        with self.sessions() as db:
            row = db.query(SubScore).order_by(SubScore.id.desc()).first()
            self.assertEqual(row.trend, 77.0)

    def test_judge_node_trend_failure_never_fails_run(self):
        from backend.orchestrator.graph_v2 import judge_node

        state = {
            "agent_id": 1, "user_id": 1, "draft_text": GOOD_DRAFT,
            "topic": "space exploration", "steps": [], "errors": [],
        }
        with patch("backend.integrations.trends.trend_score_for_keywords",
                   side_effect=RuntimeError("Google Trends unavailable")):
            state = judge_node(state)
        self.assertIsNone(state["trend_score"])
        self.assertIsNone(state["subscores"]["trend"])
        self.assertTrue(state["judge_passed"])


if __name__ == "__main__":
    unittest.main()
