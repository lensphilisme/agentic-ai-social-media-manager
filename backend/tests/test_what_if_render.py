"""Acceptance: What-If (zack-d-style) local render path.

Uses the real Kokoro narration fixture from a previous render (Kokoro
service itself is not assumed up) and the per-sentence visual segments
(gateway image / local motion art) the manual Studio flow builds. Whisper is forced to
its labelled even-split fallback so the test is deterministic and
offline; the proof render in acceptance-proof-2026-12-15 used real
Whisper timings.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[2]
FIXTURE_WAV = REPO / "media" / "video_templates" / "zack-d-style" / "ed6fbbcb483b" / "narration.wav"


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg required")
@unittest.skipUnless(FIXTURE_WAV.is_file(), "Kokoro narration fixture missing")
class WhatIfLocalRenderTests(unittest.TestCase):
    def test_render_covers_full_narration_at_1080x1920(self):
        from backend.captions.burn import probe_duration
        from backend.video_pipeline.visuals import build_visual_segments
        from backend.video_pipeline import moneyprinter
        from backend.video_pipeline.video_templates import (
            CANNED_SCRIPTS, resolve_video_template)

        tpl = resolve_video_template("zack-d-style")
        self.assertEqual(tpl.name, "What-If")
        script = CANNED_SCRIPTS["zack-d-style"]["script"]
        narration_duration = probe_duration(FIXTURE_WAV)

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "what-if"
            out_dir.mkdir(parents=True)
            media_clips = build_visual_segments(
                script, out_dir,
                topic=CANNED_SCRIPTS["zack-d-style"]["topic"],
                template_key=tpl.key)
            with patch.object(moneyprinter, "transcribe_file",
                              side_effect=RuntimeError("offline test")):
                result = moneyprinter.render_mpt_style_video(
                    script=script,
                    topic=CANNED_SCRIPTS["zack-d-style"]["topic"],
                    category=tpl.pipeline.bpm_category,
                    media_clips=media_clips,
                    narration_audio=FIXTURE_WAV,
                    template_key=tpl.pipeline.caption_template,
                    captions_mode=tpl.pipeline.captions_mode,
                    out_dir=out_dir,
                    mpt_overrides=dict(tpl.pipeline.mpt_overrides),
                    hold_kind=tpl.pipeline.hold_kind,
                    video_template=tpl.key,
                )
            video = Path(result["video_path"])
            self.assertTrue(video.is_file())
            self.assertGreater(video.stat().st_size, 10_000)
            # Regression: segment clamps used to sum below the narration
            # and cut its tail off (10.47s video for 12.32s narration).
            self.assertGreaterEqual(probe_duration(video), narration_duration - 0.25)
            probe = subprocess.run(
                ["ffprobe", "-v", "error", "-select_streams", "v:0",
                 "-show_entries", "stream=width,height,codec_name",
                 "-of", "json", str(video)],
                capture_output=True, text=True, timeout=60)
            stream = json.loads(probe.stdout)["streams"][0]
            self.assertEqual((stream["width"], stream["height"]), (1080, 1920))
            self.assertEqual(result["report"]["timing_source"], "estimated")
            # Visual layer: finished frames are NOT caption-only, and
            # the report carries the QA + per-segment provenance.
            self.assertTrue(result["visual_qa"]["passed"], result["visual_qa"])
            self.assertFalse(result["visual_qa"]["caption_only"])
            self.assertTrue(result["report"]["visual_layer"])
            for seg in result["report"]["segments"]:
                self.assertTrue(seg["visual_layer"])
                self.assertFalse(seg["generated_base"])
                # Gateway absent -> Three.js code render (Chromium
                # present) or local motion art fallback — never blank.
                self.assertIn(seg["visual_source"],
                              ("threejs_code_render", "local_motion_art"))
            self.assertTrue(Path(result["ass_path"]).is_file())


if __name__ == "__main__":
    unittest.main()
