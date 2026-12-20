"""Proposal 2 follow-up — the global caption default is hormozi_observed
everywhere a default exists, and the manual AI-video path defers to the
template instead of defaulting to the classic template.

Background: worker #2 (proposal 2) moved the CaptionStyle + pacing-table
defaults but left three more default entry points on hormozi_classic —
the long→shorts and MoneyPrinter render defaults, and the manual
AI-video path, whose "hormozi_classic" default was actually a sentinel
meaning "no choice, use the template's caption". This file pins the
finished state:

- long_to_shorts / render_mpt_style_video / mpt_video_params default
  to "hormozi_observed".
- AiVideoRequest / AiVideoJobRequest / generate_ai_video default
  template_key to None (no choice); None resolves to the template's
  pipeline caption, an explicit value still wins.
- The niche bank's seed-mirror rows (motivation / finance / general)
  follow the new default; the researched rows (listicle / tech /
  fitness) deliberately keep hormozi_classic.
"""

import csv
import inspect
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from backend.api.routes.manual import AiVideoJobRequest, AiVideoRequest
from backend.captions.models import CaptionStyle
from backend.manual.video_service import generate_ai_video
from backend.orchestrator.pacing import GLOBAL_DEFAULTS
from backend.tests.test_p5_ai_video import (
    GOOD_OUTPUT,
    _copy_fixture_wav,
    _FakeEngine,
)
from backend.video_pipeline.moneyprinter import render_mpt_style_video
from backend.video_pipeline.moneyprinter_config import mpt_video_params
from backend.video_pipeline.service import long_to_shorts
from config.settings import settings

REPO = Path(__file__).resolve().parents[2]


class TestProposal2LeftoverDefaults(unittest.TestCase):
    def test_render_defaults_are_hormozi_observed(self):
        self.assertEqual(
            inspect.signature(long_to_shorts).parameters["template_key"].default,
            "hormozi_observed",
        )
        self.assertEqual(
            inspect.signature(render_mpt_style_video).parameters["template_key"].default,
            "hormozi_observed",
        )
        self.assertEqual(
            inspect.signature(mpt_video_params).parameters["template_key"].default,
            "hormozi_observed",
        )
        # The global defaults worker #2 moved, re-asserted here so the
        # whole default chain is pinned in one place.
        self.assertEqual(CaptionStyle().template_key, "hormozi_observed")
        self.assertEqual(
            GLOBAL_DEFAULTS["caption_template_key"], "hormozi_observed"
        )

    def test_manual_request_defaults_are_none_sentinel(self):
        self.assertIsNone(AiVideoRequest(agent_id=1).template_key)
        self.assertIsNone(AiVideoJobRequest(agent_id=1).template_key)
        self.assertIsNone(
            inspect.signature(generate_ai_video).parameters["template_key"].default
        )

    def test_bank_mirrors_follow_new_default(self):
        bank = json.loads((REPO / "data/niches/bank.json").read_text())
        by_id = {n["id"]: n for n in bank["niches"]}
        for niche in ("motivation", "finance", "general"):
            self.assertEqual(
                by_id[niche]["caption_template_key"],
                "hormozi_observed",
                f"{niche} mirrors the pacing seed / global default",
            )
        # Researched per-niche choices stay on classic.
        for niche in ("listicle", "tech", "fitness"):
            self.assertEqual(by_id[niche]["caption_template_key"], "hormozi_classic")
        self.assertIn("Hormozi-observed", by_id["general"]["visual_style"])

        with open(REPO / "data/niches/bank.csv", newline="") as f:
            csv_by_id = {row["id"]: row for row in csv.DictReader(f)}
        for niche in ("motivation", "finance", "general"):
            self.assertEqual(
                csv_by_id[niche]["caption_template_key"], "hormozi_observed"
            )
        for niche in ("listicle", "tech", "fitness"):
            self.assertEqual(
                csv_by_id[niche]["caption_template_key"], "hormozi_classic"
            )


class TestNoneSentinelResolvesToTemplateCaption(unittest.TestCase):
    """generate_ai_video with no template_key uses the template's own
    pipeline caption (crayo-style -> crayo_karaoke); an explicit value
    still wins."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.media_patch = patch.object(settings, "media_local_dir", self.tmp.name)
        self.media_patch.start()
        self.agent = SimpleNamespace(id=1, guardrails={}, name="Anna")

    def tearDown(self):
        self.media_patch.stop()
        self.tmp.cleanup()

    def _call(self, **kwargs):
        seen = {}

        def fake_render(**kw):
            seen.update(kw)
            out_dir = Path(kw["out_dir"])
            # Real visual file: the Studio path now frame-samples the
            # result and refuses caption-only/missing video (QA gate).
            import subprocess

            video_path = out_dir / "fake.mp4"
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                 "gradients=s=360x640:c0=0x123456:c1=0xAA3322:"
                 "c2=0x22AA88:c3=0xEEEEEE:d=3:r=10",
                 "-c:v", "libx264", "-pix_fmt", "yuv420p",
                 str(video_path)],
                check=True, capture_output=True, timeout=60,
            )
            return {
                "video_path": str(video_path),
                "duration_seconds": 9.0,
                "ass_path": None,
                "report_path": str(out_dir / "report.json"),
                "report": {"captions_mode": kw.get("captions_mode", "captions")},
                "publishable": True,
                "disposition": "ok",
            }

        with patch(
            "backend.manual.video_service.ContentGenerationEngine",
            lambda: _FakeEngine(GOOD_OUTPUT),
        ), patch(
            "backend.manual.video_service._kokoro_speak",
            side_effect=_copy_fixture_wav,
        ), patch(
            "backend.video_pipeline.moneyprinter.render_mpt_style_video",
            side_effect=fake_render,
        ):
            return generate_ai_video(
                agent=self.agent,
                prompt="Why the Moon is drifting away",
                video_template="crayo-style",
                **kwargs,
            ), seen

    def test_no_template_key_uses_template_caption(self):
        result, seen = self._call()
        self.assertEqual(result["template_key"], "crayo_karaoke")
        self.assertEqual(seen["template_key"], "crayo_karaoke")

    def test_explicit_template_key_still_wins(self):
        result, seen = self._call(template_key="hormozi_classic")
        self.assertEqual(result["template_key"], "hormozi_classic")
        self.assertEqual(seen["template_key"], "hormozi_classic")


if __name__ == "__main__":
    unittest.main()
