"""Wave 6 child A: caption-readability render gate + caption A/B.

Task 1: the wave-5 readability check is wired into the render paths
(burn-in covering assemble/moneyprinter/manual/clip, motion builds,
and the judge calls that follow them) — egregious cues hard-fail,
brisk cues warn and are recorded, never silently ignored.
Task 6 (partial, caption A/B chosen): deterministic structural
variants + judge comparison endpoint; Studio UI panel.
Local only, no live calls, no publishing.
"""
from __future__ import annotations

import json
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import backend.models  # noqa: F401
from backend.models.agent import Agent
from backend.models.base import Base
from backend.models.page import Page
from backend.models.user import User

CAPTION = (
    "The Moon keeps our oceans in rhythm. Without it, tides would "
    "collapse within hours. Coastal cities would feel it first. "
    "This is why the Moon matters. #Moon #Space #Science #Facts"
)


class ReadabilityGateTests(unittest.TestCase):
    def gate(self, cues, **kw):
        from backend.content_qa import caption_readability_gate
        return caption_readability_gate(cues, **kw)

    def test_readable_cues_pass(self):
        out = self.gate([{"text": "What if the Moon vanished?",
                          "start": 0.0, "end": 2.0}])
        self.assertEqual(out["verdict"], "pass", out)
        self.assertTrue(out["passed"])
        self.assertEqual(out["warnings"], [])

    def test_brisk_cue_warns_not_hard_fails(self):
        # 30 chars/sec: over the 21 ceiling, under egregious 32.
        out = self.gate([{"text": "x" * 30, "start": 0.0, "end": 1.0}])
        self.assertEqual(out["verdict"], "warn", out)
        self.assertTrue(out["passed"])
        self.assertTrue(out["warnings"])

    def test_egregious_cps_line_contrast_and_empty_hard_fail(self):
        self.assertEqual(
            self.gate([{"text": "x" * 90, "start": 0, "end": 1}])["verdict"],
            "hard_fail")
        self.assertEqual(
            self.gate([{"text": "x" * 70, "start": 0, "end": 10}])["verdict"],
            "hard_fail")  # line alone, slow enough
        self.assertEqual(
            self.gate([{"text": "hello there friend", "start": 0, "end": 2}],
                      fg="#111111", bg="#222222")["verdict"],
            "hard_fail")  # contrast under 2:1
        self.assertEqual(self.gate([])["verdict"], "hard_fail")

    def test_low_but_visible_contrast_warns(self):
        out = self.gate([{"text": "hello there friend", "start": 0, "end": 2}],
                        fg="#999999", bg="#FFFFFF")
        self.assertEqual(out["verdict"], "warn", out)

    def test_majority_fast_track_hard_fails(self):
        cues = [{"text": "a b c d e f g h i j k",
                 "start": i, "end": i + 0.8} for i in range(4)]
        out = self.gate(cues)
        self.assertEqual(out["verdict"], "hard_fail", out)
        self.assertIn("whole caption", " ".join(out["egregious_reasons"]))

    def test_enforce_raises_only_on_egregious(self):
        from backend.content_qa import (
            CaptionReadabilityError, enforce_caption_readability)
        warn = enforce_caption_readability(
            [{"text": "x" * 30, "start": 0, "end": 1}])
        self.assertEqual(warn["verdict"], "warn")
        with self.assertRaises(CaptionReadabilityError):
            enforce_caption_readability(
                [{"text": "x" * 90, "start": 0, "end": 1}])

    def test_unmeasured_contrast_is_recorded_not_faked(self):
        out = self.gate([{"text": "hello there friend", "start": 0, "end": 2}],
                        fg=None, bg=None, measure_contrast=False)
        self.assertEqual(out["verdict"], "pass", out)
        self.assertFalse(out["contrast_measured"])
        self.assertIn("not measured", out["contrast_note"])


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
class BurnInGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.src = self.dir / "in.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i",
             "testsrc=duration=3:size=320x240:rate=10",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
             "-shortest", str(self.src)],
            check=True, capture_output=True)

    def tearDown(self):
        self.tmp.cleanup()

    def _transcript(self, words):
        from backend.captions.models import Segment, Transcript
        return Transcript(
            language="en", duration=3.0, words=words,
            segments=[Segment(id=0, start=words[0].start,
                              end=words[-1].end,
                              text=" ".join(w.text for w in words),
                              words=words)],
            text=" ".join(w.text for w in words))

    def test_egregious_cues_refuse_burn_before_output(self):
        from backend.captions.burn import burn_in
        from backend.captions.models import CaptionStyle, Word
        from backend.content_qa import CaptionReadabilityError
        words = [Word(text="supercalifragilisticexpialidocious",
                      start=0.0, end=0.2),
                 Word(text="antidisestablishmentarianism",
                      start=0.2, end=0.4)]
        out = self.dir / "out.mp4"
        with self.assertRaises(CaptionReadabilityError):
            burn_in(self.src, self._transcript(words), out,
                    style=CaptionStyle())
        self.assertFalse(out.exists())

    def test_brisk_cues_burn_and_warn_in_sidecar(self):
        from backend.captions.burn import burn_in
        from backend.captions.models import CaptionStyle, Word
        # ~26 chars/sec group: warn, not refuse.
        words = [Word(text=w, start=i * 0.4, end=i * 0.4 + 0.35)
                 for i, w in enumerate(
                     "What if the Moon vanished tonight and tides "
                     "collapsed".split())]
        out = self.dir / "brisk.mp4"
        result = burn_in(self.src, self._transcript(words), out,
                         style=CaptionStyle())
        self.assertTrue(result.exists() and result.stat().st_size > 0)
        sidecar = json.loads(
            out.with_suffix(".caption_style.json").read_text())
        gate = sidecar["caption_readability"]
        self.assertEqual(gate["verdict"], "warn", gate)
        self.assertTrue(gate["warnings"])

    def test_none_mode_records_skipped_check(self):
        from backend.captions.burn import burn_in
        from backend.captions.models import CaptionStyle, Word
        words = [Word(text="Hello", start=0.0, end=0.5),
                 Word(text="world", start=0.6, end=1.0)]
        out = self.dir / "none.mp4"
        burn_in(self.src, self._transcript(words), out,
                style=CaptionStyle(captions_mode="none"))
        sidecar = json.loads(
            out.with_suffix(".caption_style.json").read_text())
        self.assertEqual(
            sidecar["caption_readability"]["verdict"], "skipped")


class MotionGateTests(unittest.TestCase):
    BEATS = ["What if the Moon vanished tonight?",
             "The tides would collapse within hours.",
             "Save this and think about it."]

    def test_motion_cues_and_gate_pass(self):
        from backend.video_pipeline.motion_design import (
            motion_caption_cues, motion_caption_readability)
        cues = motion_caption_cues(self.BEATS)
        self.assertEqual(len(cues), 3)
        gate = motion_caption_readability(self.BEATS)
        self.assertEqual(gate["verdict"], "pass", gate)
        self.assertFalse(gate["contrast_measured"])

    def test_egregious_beat_refuses_build_before_staging(self):
        from backend.video_pipeline.motion_design import (
            MotionDesignError, build_motion_script_html)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(MotionDesignError):
                build_motion_script_html(
                    "mindsetvibrations", ["x" * 200], tmp)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_plan_spec_records_gate(self):
        from backend.video_pipeline.motion_design import (
            plan_autonomous_script)
        spec = plan_autonomous_script("mindsetvibrations", self.BEATS)
        self.assertEqual(spec["caption_readability"]["verdict"], "pass")


class JudgeWiringTests(unittest.TestCase):
    def test_moneyprinter_post_score_runs_readability(self):
        from backend.video_pipeline.moneyprinter import score_finished_video
        post = score_finished_video(
            "What if the Moon vanished tonight? The tides collapse.",
            topic="the Moon",
            caption_cues=[{"text": "x" * 30, "start": 0, "end": 1}])
        self.assertIsNotNone(post["caption_readability"])
        self.assertFalse(post["caption_readability"]["passed"])
        self.assertIn(
            "caption_readability",
            post["judge"]["checks"])


class CaptionABTests(unittest.TestCase):
    def test_variants_generated_and_ranked(self):
        from backend.caption_ab import compare_caption_variants
        out = compare_caption_variants(CAPTION, topic="the Moon")
        ids = {v["id"] for v in out["variants"]}
        self.assertEqual(ids, {"a", "b", "c", "d"})
        ranks = [v["rank"] for v in out["variants"]]
        self.assertEqual(ranks, sorted(ranks))
        for v in out["variants"]:
            self.assertIn("judge_score", v)
            self.assertIn("hook_score", v)
            self.assertTrue(v["change"])
        if out["recommended_id"] is not None:
            top = out["variants"][0]
            self.assertEqual(out["recommended_id"], top["id"])
            self.assertTrue(top["judge_passed"])

    def test_no_fake_variants_when_already_question_and_cta(self):
        from backend.caption_ab import generate_caption_variants
        variants = generate_caption_variants(
            "What would you do if the Moon vanished? "
            "Save this and comment below with your answer today.")
        strategies = {v["strategy"] for v in variants}
        self.assertNotIn("question_hook", strategies)
        self.assertNotIn("engagement_close", strategies)
        texts = [v["text"].lower() for v in variants]
        self.assertEqual(len(texts), len(set(texts)))

    def test_short_caption_rejected_honestly(self):
        from backend.caption_ab import compare_caption_variants
        with self.assertRaises(ValueError):
            compare_caption_variants("too short")

    def test_all_fail_recommends_nothing(self):
        from backend.caption_ab import compare_caption_variants
        out = compare_caption_variants(
            CAPTION, topic="the Moon",
            guardrails={"forbidden_words": ["Moon"]})
        self.assertIsNone(out["recommended_id"])
        self.assertIn("nothing is recommended", out["note"])


class CaptionABEndpointTests(unittest.TestCase):
    def setUp(self):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.pool import StaticPool
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine)()
        self.user = User(id=2, email="u@test", password="x", plan="free")
        self.other = User(id=3, email="o@test", password="x", plan="free")
        self.db.add_all([self.user, self.other])
        self.db.flush()
        self.db.add_all([
            Page(id=10, user_id=2, platform="facebook", page_id="111",
                 access_token="t"),
            Page(id=11, user_id=3, platform="facebook", page_id="222",
                 access_token="t"),
        ])
        self.db.flush()
        self.db.add_all([
            Agent(id=20, user_id=2, page_id=10, name="Mine"),
            Agent(id=21, user_id=3, page_id=11, name="Theirs"),
        ])
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def _req(self):
        return SimpleNamespace(
            state=SimpleNamespace(user=self.user), headers={},
            method="POST")

    def test_endpoint_returns_ranked_variants(self):
        from backend.api.routes.workspace import CaptionABRequest, caption_ab
        out = caption_ab(
            CaptionABRequest(caption=CAPTION, topic="the Moon",
                             agent_id=20),
            self._req(), db=self.db)
        self.assertGreaterEqual(len(out["variants"]), 3)
        self.assertIn("note", out)

    def test_endpoint_other_users_agent_404(self):
        from fastapi import HTTPException
        from backend.api.routes.workspace import CaptionABRequest, caption_ab
        with self.assertRaises(HTTPException) as ctx:
            caption_ab(
                CaptionABRequest(caption=CAPTION, agent_id=21),
                self._req(), db=self.db)
        self.assertEqual(ctx.exception.status_code, 404)

    def test_endpoint_short_caption_400(self):
        from fastapi import HTTPException
        from backend.api.routes.workspace import CaptionABRequest, caption_ab
        with self.assertRaises(HTTPException) as ctx:
            caption_ab(CaptionABRequest(caption="short"),
                       self._req(), db=self.db)
        self.assertEqual(ctx.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
