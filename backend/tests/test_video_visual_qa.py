"""Visual-layer QA: caption-only videos must never pass, queue or publish.

Regression for the 2026-12-17 What-If report ("NO video visual, only
captions"): the local render pool was solid-colour segments and every
judge looked at text only. These tests pin:

- frame/video QA detection (synthetic blank vs caption-only vs visual);
- the free visual supply chain (gateway image first, local motion art
  fallback, honest fail — never flat colour);
- render_template_clip producing a moving visual + captions for the
  What-If template, with the QA gate in the result;
- the self-judge hard-failing a caption-only finished video;
- the autonomous wire repairing / holding caption-only renders;
- the publish path refusing a resolvable caption-only video;
- the free local-motion AI-video engine producing a real visual.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[2]
FIXTURE_WAV = (REPO / "media" / "video_templates" / "zack-d-style"
               / "ed6fbbcb483b" / "narration.wav")
HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def _solid_video(path: Path, colour: str = "0x14332A", seconds: float = 3.0,
                 caption: bool = True) -> Path:
    """The old defect: flat colour, optionally with caption-like text."""
    vf = "null"
    if caption:
        vf = ("drawtext=text='WITHIN HOURS':fontcolor=white:fontsize=72:"
              "borderw=6:bordercolor=black:x=(w-text_w)/2:y=h*0.68")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         f"color=c={colour}:s=540x960:r=30:d={seconds}",
         "-vf", vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)],
        check=True, capture_output=True, timeout=120)
    return path


class FrameQATests(unittest.TestCase):
    def _frame(self, tmp: Path, name: str, draw) -> Path:
        from PIL import Image, ImageDraw

        img = Image.new("RGB", (540, 960), (20, 51, 42))
        draw(ImageDraw.Draw(img))
        path = tmp / name
        img.save(path)
        return path

    def test_solid_colour_frame_is_caption_only(self):
        from backend.video_pipeline.visuals import analyze_frame

        with tempfile.TemporaryDirectory() as tmp:
            frame = self._frame(Path(tmp), "solid.png", lambda d: None)
            qa = analyze_frame(frame)
            self.assertTrue(qa["caption_only"] or qa["blank"])
            self.assertFalse(qa["has_visual"])

    def test_caption_text_on_flat_colour_is_caption_only(self):
        from backend.video_pipeline.visuals import analyze_frame

        def draw(d):
            d.rectangle([60, 640, 480, 700], fill=(255, 255, 255))
            d.rectangle([300, 640, 480, 700], fill=(255, 229, 0))

        with tempfile.TemporaryDirectory() as tmp:
            frame = self._frame(Path(tmp), "caption.png", draw)
            qa = analyze_frame(frame)
            self.assertTrue(qa["caption_only"], qa)
            self.assertFalse(qa["has_visual"])

    def test_black_frame_is_blank(self):
        from backend.video_pipeline.visuals import analyze_frame
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "black.png"
            Image.new("RGB", (540, 960), (0, 0, 0)).save(path)
            qa = analyze_frame(path)
            self.assertTrue(qa["blank"], qa)
            self.assertFalse(qa["has_visual"])

    def test_scene_art_has_visual_for_every_template(self):
        from backend.video_pipeline.video_templates import (
            CANNED_SCRIPTS, VIDEO_TEMPLATES)
        from backend.video_pipeline.visuals import (
            analyze_frame, render_scene_art)

        with tempfile.TemporaryDirectory() as tmp:
            for key in VIDEO_TEMPLATES:
                canned = CANNED_SCRIPTS[key]
                art = render_scene_art(
                    topic=canned["topic"],
                    sentence=canned["script"].splitlines()[0],
                    template_key=key, scene_index=0,
                    out_path=Path(tmp) / f"{key}.png")
                qa = analyze_frame(art)
                self.assertTrue(qa["has_visual"], f"{key}: {qa}")
                self.assertLess(qa["dominant_coverage"], 0.5, key)


@unittest.skipUnless(HAS_FFMPEG, "ffmpeg required")
class VideoQATests(unittest.TestCase):
    def test_caption_only_video_fails_qa(self):
        from backend.video_pipeline.visuals import (
            CaptionOnlyVideoError, analyze_video_visuals, assert_visual_layer)

        with tempfile.TemporaryDirectory() as tmp:
            video = _solid_video(Path(tmp) / "caption-only.mp4")
            qa = analyze_video_visuals(video)
            self.assertFalse(qa["passed"], qa)
            self.assertTrue(qa["caption_only"], qa)
            self.assertFalse(qa["visual_layer"])
            with self.assertRaises(CaptionOnlyVideoError):
                assert_visual_layer(video)

    def test_black_video_fails_qa(self):
        from backend.video_pipeline.visuals import analyze_video_visuals

        with tempfile.TemporaryDirectory() as tmp:
            video = _solid_video(Path(tmp) / "black.mp4", colour="black",
                                 caption=False)
            qa = analyze_video_visuals(video)
            self.assertFalse(qa["passed"], qa)
            self.assertTrue(qa["blank"], qa)

    def test_motion_art_video_passes_and_moves(self):
        from backend.video_pipeline.visuals import (
            analyze_video_visuals, build_visual_segments)

        with tempfile.TemporaryDirectory() as tmp:
            clips = build_visual_segments(
                "What would happen if the Moon vanished tonight?",
                Path(tmp), topic="what if the Moon disappeared",
                template_key="zack-d-style", segment_seconds=4)
            self.assertEqual(len(clips), 1)
            self.assertTrue(clips[0]["visual_layer"])
            self.assertFalse(clips[0]["generated_base"])
            qa = analyze_video_visuals(clips[0]["path"])
            self.assertTrue(qa["passed"], qa)
            self.assertTrue(qa["motion"]["moving"], qa["motion"])


@unittest.skipUnless(HAS_FFMPEG, "ffmpeg required")
class SupplyChainTests(unittest.TestCase):
    SCRIPT = ("What would happen if the Moon vanished tonight?\n"
              "The tides would collapse within hours.")

    def test_gateway_image_is_preferred(self):
        from backend.video_pipeline.visuals import (
            SOURCE_GATEWAY, build_visual_segments, render_scene_art)

        def fake_gateway(prompt, out_path):
            self.assertIn("no text", prompt.lower())
            return render_scene_art(topic="moon", sentence="moon scene",
                                    template_key="zack-d-style",
                                    scene_index=0, out_path=out_path)

        with tempfile.TemporaryDirectory() as tmp:
            clips = build_visual_segments(
                self.SCRIPT, Path(tmp), topic="moon",
                template_key="zack-d-style", image_provider=fake_gateway,
                segment_seconds=3)
            self.assertEqual([c["visual_source"] for c in clips],
                             [SOURCE_GATEWAY, SOURCE_GATEWAY])

    def test_gateway_failure_falls_back_to_local_art_never_blank(self):
        # Chain is gateway -> Three.js code render (zack-d) -> local
        # art: with Chromium present the fallback is the 3D render,
        # without it local art — never blank either way.
        from backend.video_pipeline.visuals import (
            SOURCE_LOCAL, SOURCE_THREEJS, analyze_video_visuals,
            build_visual_segments)

        def broken_gateway(prompt, out_path):
            raise RuntimeError("gateway down")

        with tempfile.TemporaryDirectory() as tmp:
            clips = build_visual_segments(
                self.SCRIPT, Path(tmp), topic="moon",
                template_key="zack-d-style", image_provider=broken_gateway,
                segment_seconds=3)
            self.assertEqual(len(clips), 2)
            for clip in clips:
                self.assertIn(clip["visual_source"],
                              (SOURCE_THREEJS, SOURCE_LOCAL))
                self.assertTrue(
                    analyze_video_visuals(clip["path"])["passed"], clip)

    def test_no_gateway_no_db_still_supplies_visual(self):
        from backend.video_pipeline.visuals import build_visual_segments

        with tempfile.TemporaryDirectory() as tmp:
            clips = build_visual_segments(
                self.SCRIPT, Path(tmp), topic="moon",
                template_key="zack-d-style", segment_seconds=3)
            self.assertEqual(len(clips), 2)
            self.assertTrue(all(c["visual_layer"] for c in clips))


class JudgeVisualGateTests(unittest.TestCase):
    GOOD = ("What would happen if the Moon vanished tonight? "
            "The tides would collapse within hours, and coastal cities "
            "would flood in 2026. Without the Moon, Earth would wobble "
            "and our seasons would break.")

    def test_caption_only_visual_qa_hard_fails_judge(self):
        from backend.orchestrator.judge import score_draft

        qa = {"passed": False, "visual_layer": False, "caption_only": True,
              "blank": False, "motion": {"moving": False},
              "reasons": ["caption-only video"]}
        result = score_draft(self.GOOD, topic="what if the Moon disappeared",
                             visual_qa=qa)
        self.assertFalse(result["passed"], result)
        self.assertFalse(result["checks"]["visual_layer"])
        self.assertTrue(any("visual" in r.lower()
                            for r in result["reasons"]))

    def test_passing_visual_qa_does_not_block(self):
        from backend.orchestrator.judge import score_draft

        qa = {"passed": True, "visual_layer": True, "caption_only": False,
              "blank": False, "motion": {"moving": True}, "reasons": []}
        result = score_draft(self.GOOD, topic="what if the Moon disappeared",
                             visual_qa=qa)
        self.assertTrue(result["checks"]["visual_layer"])

    def test_no_visual_qa_is_recorded_as_skipped_not_faked(self):
        from backend.orchestrator.judge import score_draft

        result = score_draft(self.GOOD, topic="what if the Moon disappeared")
        self.assertIsNone(result["checks"]["visual_layer"])


@unittest.skipUnless(HAS_FFMPEG, "ffmpeg required")
class PublishGateTests(unittest.TestCase):
    def test_publish_refuses_caption_only_video(self):
        from backend.publishing import caption_only_video_reason

        with tempfile.TemporaryDirectory() as tmp:
            video = _solid_video(Path(tmp) / "caption-only.mp4")
            reason = caption_only_video_reason(str(video))
            self.assertIsNotNone(reason)
            self.assertIn("no visual layer", reason)

    def test_publish_allows_visual_video_and_external_urls(self):
        from backend.publishing import caption_only_video_reason
        from backend.video_pipeline.visuals import build_visual_segments

        with tempfile.TemporaryDirectory() as tmp:
            clips = build_visual_segments(
                "What would happen if the Moon vanished tonight?",
                Path(tmp), topic="moon", template_key="zack-d-style",
                segment_seconds=3)
            self.assertIsNone(caption_only_video_reason(clips[0]["path"]))
        # External media cannot be measured here — never invent a verdict.
        self.assertIsNone(caption_only_video_reason(
            "https://example.com/video.mp4"))


@unittest.skipUnless(HAS_FFMPEG, "ffmpeg required")
class AutonomousGateTests(unittest.TestCase):
    def test_caption_only_render_without_repair_inputs_is_held(self):
        from backend.orchestrator.motion_video import _visual_qa_or_repair
        from backend.video_pipeline.visuals import CaptionOnlyVideoError

        with tempfile.TemporaryDirectory() as tmp:
            video = _solid_video(Path(tmp) / "caption-only.mp4")
            with self.assertRaises(CaptionOnlyVideoError):
                _visual_qa_or_repair(
                    {"video_path": str(video), "narration": "",
                     "audio_path": ""},
                    template_key="zack-d-style", topic="moon")

    def test_visual_render_passes_through_unchanged(self):
        from backend.orchestrator.motion_video import _visual_qa_or_repair
        from backend.video_pipeline.visuals import build_visual_segments

        with tempfile.TemporaryDirectory() as tmp:
            clips = build_visual_segments(
                "What would happen if the Moon vanished tonight?",
                Path(tmp), topic="moon", template_key="zack-d-style",
                segment_seconds=3)
            path, qa = _visual_qa_or_repair(
                {"video_path": clips[0]["path"]},
                template_key="zack-d-style", topic="moon")
            self.assertEqual(path, clips[0]["path"])
            self.assertTrue(qa["passed"])


@unittest.skipUnless(HAS_FFMPEG, "ffmpeg required")
class LocalMotionEngineTests(unittest.TestCase):
    def test_local_motion_provider_is_registered_and_visual(self):
        from backend.video_pipeline.ai_video import get_provider
        from backend.video_pipeline.visuals import analyze_video_visuals

        provider = get_provider("local-motion")
        with tempfile.TemporaryDirectory() as tmp:
            record = provider.generate_clip(
                prompt="THIS CLIP: What if the Moon vanished tonight?",
                out_path=Path(tmp) / "clip.mp4", duration_s=5)
            self.assertEqual(record["estimated_cost_usd"], 0.0)
            self.assertTrue(record["visual_layer"])
            qa = analyze_video_visuals(record["path"])
            self.assertTrue(qa["passed"], qa)
            self.assertTrue(qa["motion"]["moving"], qa["motion"])

    def test_fake_provider_no_longer_renders_solid_colour(self):
        from backend.video_pipeline.ai_video import FakeProvider
        from backend.video_pipeline.visuals import analyze_video_visuals

        with tempfile.TemporaryDirectory() as tmp:
            record = FakeProvider().generate_clip(
                prompt="THIS CLIP: How did he buy an empire for $1?",
                out_path=Path(tmp) / "fake.mp4", duration_s=5)
            self.assertTrue(analyze_video_visuals(record["path"])["passed"])


@unittest.skipUnless(HAS_FFMPEG and FIXTURE_WAV.is_file(),
                     "ffmpeg + Kokoro narration fixture required")
class WhatIfFinishedRenderTests(unittest.TestCase):
    def test_what_if_render_has_moving_visual_and_captions(self):
        from backend.video_pipeline import moneyprinter
        from backend.video_pipeline.video_templates import render_template_clip

        with tempfile.TemporaryDirectory() as tmp:
            # render_template_clip's caption burn only accepts media
            # roots; render inside the repo media tree like production.
            out_dir = REPO / "media" / "qa-video" / "test-what-if"
            with patch.object(moneyprinter, "transcribe_file",
                              side_effect=RuntimeError("offline test")):
                result = render_template_clip(
                    key="zack-d-style", out_dir=out_dir,
                    narration_audio=FIXTURE_WAV)
            self.assertTrue(result["visual_layer"], result)
            self.assertTrue(result["visual_qa"]["passed"], result["visual_qa"])
            self.assertFalse(result["visual_qa"]["caption_only"])
            self.assertTrue(result["visual_qa"]["motion"]["moving"],
                            result["visual_qa"]["motion"])
            self.assertTrue(Path(result["ass_path"]).is_file())
            self.assertTrue(Path(result["thumbnail_path"]).is_file())


if __name__ == "__main__":
    unittest.main()
