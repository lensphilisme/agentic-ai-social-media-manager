"""P3 per-niche pacing tests (unittest, in-memory SQLite).

Covers: get_pacing fallback to GLOBAL_DEFAULTS for an unknown niche;
seeded Kurzgesagt-style (documentary/history) rows and the Zack D.
(what-if) seed; damped measured updates (<=10% per call, logged,
no wild swing on a repeat); the judge payoff check with a niche
threshold of 180.0 vs the 5.0 default; CaptionStyle.for_niche;
moments window sizing by chapter rhythm; the manual PUT route
writing a PacingLog row.
"""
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

import backend.models  # noqa: F401  (register all models)
import backend.api.routes.pacing as pacing_routes
from backend.api.routes.pacing import PacingUpdateRequest
from backend.captions.models import CaptionStyle, Segment, Transcript, Word
from backend.models.base import Base
from backend.models.niche_pacing import NichePacing
from backend.models.pacing_log import PacingLog
from backend.orchestrator.judge import score_draft
from backend.orchestrator.pacing import (
    GLOBAL_DEFAULTS,
    apply_measured_update,
    get_pacing,
    seed_pacing_table,
)
from backend.video_pipeline.moments import score_moments

GOOD_DRAFT = (
    "Did you know the Moon is drifting away from Earth?\n\n"
    "It moves about 3.8 cm further away every year, and that slow drift "
    "is changing our tides and our future in space. Here is what it means "
    "for the next generation of explorers.\n\n"
    "What do you think we should explore next? #space #moon"
)


def _slow_words():
    """11 words, 6s apart, no punctuation until the last word: a ~60s
    sentence with ~5.7s gaps between words."""
    words = ["The", "slow", "drift", "of", "the", "Moon", "shapes",
             "our", "tides", "and", "future"]
    out = []
    for i, w in enumerate(words):
        start = float(i * 6)
        text = w + ("." if i == len(words) - 1 else "")
        out.append((start, start + 0.3, text))
    return out


def _long_transcript():
    """12 x 10s segments (120s total) with word timings, for moments."""
    segments = []
    words = []
    for i in range(12):
        seg_words = []
        for j in range(4):
            w = Word(text=f"word{j}." if j == 3 else f"word{j}",
                     start=i * 10.0 + j, end=i * 10.0 + j + 0.5)
            seg_words.append(w)
            words.append(w)
        segments.append(Segment(
            id=i, start=i * 10.0, end=i * 10.0 + 9.0,
            text="word0 word1 word2 word3.", words=seg_words,
        ))
    return Transcript(duration=120.0, segments=segments, words=words,
                      text=" ".join(s.text for s in segments))


class PacingTableTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(self.engine, autoflush=False)()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(self.engine)

    def test_unknown_niche_falls_back_to_global_defaults(self):
        pacing = get_pacing(self.db, "astrology")
        self.assertEqual(pacing["payoff_interval_s"], GLOBAL_DEFAULTS["payoff_interval_s"])
        self.assertEqual(pacing["chapter_rhythm_s"], GLOBAL_DEFAULTS["chapter_rhythm_s"])
        self.assertEqual(pacing["caption_template_key"], GLOBAL_DEFAULTS["caption_template_key"])
        self.assertEqual(pacing["hook_style"], GLOBAL_DEFAULTS["hook_style"])
        self.assertEqual(pacing["source"], "default")
        self.assertIsNone(self.db.query(NichePacing).filter_by(niche="astrology").one_or_none())

    def test_seed_kurzgesagt_style_row(self):
        seeded = seed_pacing_table(self.db)
        self.assertIn("documentary", seeded)
        self.assertIn("history", seeded)
        doc = get_pacing(self.db, "documentary")
        self.assertGreater(doc["payoff_interval_s"], 60)
        self.assertGreater(doc["chapter_rhythm_s"], 120)
        self.assertEqual(doc["source"], "seed")
        # Re-seeding is idempotent: no duplicates, no overwrite.
        self.assertEqual(seed_pacing_table(self.db), [])
        self.assertEqual(self.db.query(NichePacing).filter_by(niche="documentary").count(), 1)

    def test_seed_zack_d_style_chapter_rhythm(self):
        seed_pacing_table(self.db)
        what_if = get_pacing(self.db, "what-if")
        self.assertAlmostEqual(what_if["chapter_rhythm_s"], 30.0, delta=5)

    def test_damped_update_moves_at_most_10_percent_and_logs(self):
        seed_pacing_table(self.db)
        old = get_pacing(self.db, "finance")["payoff_interval_s"]  # 4.0
        result = apply_measured_update(
            self.db, "finance", "payoff_interval_s", 14.0,
            reason="measured test signal",
        )
        self.assertIsNotNone(result)
        expected = old + 0.10 * (14.0 - old)
        self.assertAlmostEqual(result["new_value"], expected, places=3)
        self.assertLessEqual(abs(result["new_value"] - old), 0.10 * abs(14.0 - old) + 1e-9)
        self.assertEqual(get_pacing(self.db, "finance")["payoff_interval_s"], result["new_value"])
        logs = self.db.query(PacingLog).filter_by(niche="finance").all()
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0].field, "payoff_interval_s")
        self.assertEqual(logs[0].old_value, str(old))
        self.assertEqual(logs[0].new_value, str(result["new_value"]))
        self.assertIn("measured test signal", logs[0].reason)

    def test_second_identical_update_moves_again_by_at_most_10_percent_of_remaining_gap(self):
        seed_pacing_table(self.db)
        first = apply_measured_update(
            self.db, "finance", "payoff_interval_s", 14.0, reason="measured test signal")
        second = apply_measured_update(
            self.db, "finance", "payoff_interval_s", 14.0, reason="measured test signal")
        self.assertIsNotNone(second)
        remaining_gap = 14.0 - first["new_value"]
        self.assertLessEqual(
            abs(second["new_value"] - first["new_value"]),
            0.10 * abs(remaining_gap) + 1e-9,
        )
        # Still far from the measured value after two damped steps: no wild swing.
        self.assertLess(second["new_value"], 6.0)
        self.assertEqual(self.db.query(PacingLog).filter_by(niche="finance").count(), 2)

    def test_no_update_when_measured_equals_stored_or_field_is_categorical(self):
        seed_pacing_table(self.db)
        self.assertIsNone(apply_measured_update(
            self.db, "finance", "payoff_interval_s", 4.0, reason="no change"))
        self.assertIsNone(apply_measured_update(
            self.db, "finance", "hook_style", "question", reason="categorical"))
        self.assertEqual(self.db.query(PacingLog).filter_by(niche="finance").count(), 0)

    def test_damped_update_clamps_to_bounds(self):
        seed_pacing_table(self.db)
        result = apply_measured_update(
            self.db, "comedy", "payoff_interval_s", 1000.0, reason="extreme measurement")
        self.assertIsNotNone(result)
        self.assertLessEqual(result["new_value"], 180.0)

    def test_judge_payoff_threshold_niche_180_passes_60s_gap_that_fails_at_5(self):
        timings = _slow_words()
        at_default = score_draft(GOOD_DRAFT, topic="space exploration", word_timings=timings)
        self.assertFalse(at_default["checks"]["payoff_gaps"], at_default)
        self.assertEqual(at_default["checks"]["payoff_threshold_s"], 5.0)
        at_niche = score_draft(
            GOOD_DRAFT, topic="space exploration", word_timings=timings,
            payoff_threshold_s=180.0,
        )
        self.assertTrue(at_niche["checks"]["payoff_gaps"], at_niche)
        self.assertEqual(at_niche["checks"]["payoff_threshold_s"], 180.0)
        self.assertTrue(all("Payoff gap" not in r for r in at_niche["reasons"]))

    def test_caption_style_for_niche(self):
        seed_pacing_table(self.db)
        self.assertEqual(
            CaptionStyle.for_niche(self.db, "documentary").template_key, "karaoke_fill")
        # P2: the motivation/finance seeds and the unknown-niche fallback
        # now use the watched default hormozi_observed (was hormozi_classic).
        self.assertEqual(
            CaptionStyle.for_niche(self.db, "finance").template_key, "hormozi_observed")
        self.assertEqual(
            CaptionStyle.for_niche(self.db, "astrology").template_key, "hormozi_observed")
        self.assertEqual(
            CaptionStyle.for_niche(None, "documentary").template_key, "hormozi_observed")

    def test_global_caption_default_is_hormozi_observed(self):
        # P2: every global default entry point agrees on the watched
        # template — CaptionStyle(), GLOBAL_DEFAULTS, and the
        # NichePacing column default.
        self.assertEqual(CaptionStyle().template_key, "hormozi_observed")
        self.assertEqual(
            CaptionStyle().resolve_template().key, "hormozi_observed")
        self.assertEqual(
            GLOBAL_DEFAULTS["caption_template_key"], "hormozi_observed")
        self.assertEqual(
            NichePacing.__table__.c.caption_template_key.default.arg,
            "hormozi_observed")

    def test_moments_chapter_rhythm_caps_windows(self):
        result = score_moments(_long_transcript(), chapter_rhythm_s=30.0)
        self.assertEqual(result["chapter_rhythm_s"], 30.0)
        self.assertTrue(result["moments"])
        for m in result["moments"]:
            self.assertLessEqual(m["end"] - m["start"], 31.0, m)
        # Default behaviour unchanged: no chapter key when not passed.
        default = score_moments(_long_transcript())
        self.assertNotIn("chapter_rhythm_s", default)

    def test_manual_put_writes_log_row(self):
        seed_pacing_table(self.db)
        pacing_routes.require_admin = lambda request: SimpleNamespace(id=1, plan='admin')
        pacing_routes.require_user = lambda request: SimpleNamespace(id=1, plan='admin')
        try:
            updated = pacing_routes.update_pacing(
                "finance",
                PacingUpdateRequest(payoff_interval_s=6.0, hook_style="question"),
                request=None, db=self.db,
            )
            # GET log endpoint surfaces the rows.
            listed = pacing_routes.pacing_log("finance", request=None, limit=50, db=self.db)
        finally:
            import backend.security.auth as _auth

            pacing_routes.require_admin = _auth.require_admin
            pacing_routes.require_user = _auth.require_user
        self.assertEqual(updated["payoff_interval_s"], 6.0)
        self.assertEqual(updated["hook_style"], "question")
        self.assertEqual(updated["source"], "manual")
        self.assertIn("payoff_interval_s", updated["changed"])
        logs = (
            self.db.query(PacingLog)
            .filter_by(niche="finance", field="payoff_interval_s").all()
        )
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0].old_value, "4.0")
        self.assertEqual(logs[0].new_value, "6.0")
        self.assertEqual(len(listed["log"]), 2)  # payoff + hook_style

    def test_manual_put_rejects_unknown_template(self):
        pacing_routes.require_admin = lambda request: SimpleNamespace(id=1, plan='admin')
        try:
            with self.assertRaises(HTTPException):
                pacing_routes.update_pacing(
                    "finance",
                    PacingUpdateRequest(caption_template_key="not_a_template"),
                    request=None, db=self.db,
                )
        finally:
            import backend.security.auth as _auth

            pacing_routes.require_admin = _auth.require_admin


if __name__ == "__main__":
    unittest.main()
