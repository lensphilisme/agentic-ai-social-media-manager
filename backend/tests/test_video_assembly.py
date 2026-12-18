"""Finished-video assembly tests (user brief 2026-11-30: AI visual + OUR
narration + OUR captions, assembled with FFmpeg + Whisper timings).

Two tiers, same as the suite's Kokoro-dependent tests
(``test_p4_prompts.py``):

- Unit tier: injected stand-ins for Kokoro (``speak``) and Whisper
  (``transcriber``) prove the assembly LOGIC — template mapping, the
  visual-length duration rule (pad / trim), generator-audio stripping,
  and the judge never gating. The narration stand-in is the REAL
  Kokoro WAV fixture from a previous render
  (``media/video_templates/zack-d-style/ed6fbbcb483b/narration.wav``),
  not a fabricated file; the transcript stand-in is labelled as such
  and is used only to drive the burn-in, never presented as a real
  transcription.
- Live tier (``LiveAssemblyTests``): real Kokoro + real faster-whisper,
  end to end. It SKIPS cleanly when Kokoro is unreachable — a skipped
  live test is honest, a faked voice or transcript is not.
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import json
import shutil
import subprocess
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

from backend.captions.models import Segment, Transcript, Word
from backend.video_pipeline.assemble import MUX_RULE, assemble_finished_video
from backend.video_pipeline.video_templates import resolve_video_template
from config.settings import settings

REPO = Path(__file__).resolve().parents[2]
FIXTURE_WAV = REPO / "media" / "video_templates" / "zack-d-style" / "ed6fbbcb483b" / "narration.wav"
KOKORO_BASE_URL = os.environ.get("KOKORO_BASE_URL", "http://127.0.0.1:8880")
SCRIPT = "What if you dug straight through the Earth? Down through rock and fire."


def _kokoro_available() -> bool:
    try:
        with urllib.request.urlopen(KOKORO_BASE_URL + "/docs", timeout=5) as resp:
            return resp.status == 200
    except Exception:
        return False


def _make_visual(path: Path, *, seconds: float = 10.0, with_audio: bool = False) -> Path:
    """A silent (or, when asked, sine-audio) 720x1280 visual stand-in.

    A moving multi-colour gradient — a REAL visual layer. (The old
    solid-colour stand-in is exactly the caption-only defect the
    assembly QA gate now refuses before TTS; see
    ``test_caption_only_source_visual_refused_before_tts``.)
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-f", "lavfi", "-i",
        f"gradients=s=720x1280:r=15:d={seconds:.2f}"
        ":c0=0x1B2A4A:c1=0x00D09E:c2=0xE8A020:c3=0x3A1430:speed=0.02",
    ]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:d={seconds:.2f}",
                "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast",
            "-pix_fmt", "yuv420p", str(path)]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    assert result.returncode == 0, result.stderr[-500:]
    return path


def _make_solid_visual(path: Path, *, seconds: float = 10.0) -> Path:
    """Flat solid-colour clip — the caption-only defect fixture."""
    path.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i",
         f"color=c=0x1B2A4A:s=720x1280:r=15:d={seconds:.2f}",
         "-c:v", "libx264", "-preset", "veryfast",
         "-pix_fmt", "yuv420p", str(path)],
        capture_output=True, text=True, timeout=300)
    assert result.returncode == 0, result.stderr[-500:]
    return path


def _make_tone_wav(path: Path, *, seconds: float = 2.0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i",
           f"sine=frequency=660:d={seconds:.2f}", "-c:a", "pcm_s16le", str(path)]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr[-500:]
    return path


def _fixture_speak(text: str, out_path: Path) -> Path:
    """Test stand-in for Kokoro: the REAL fixture WAV (previous render)."""
    shutil.copyfile(FIXTURE_WAV, out_path)
    return out_path


def _even_transcriber(script_text: str, *, duration: float = 12.33):
    """Test stand-in for faster-whisper: words spread evenly over the audio.

    Used ONLY for the unit tier (driving the burn-in); the live tier uses
    real Whisper. Never presented as a real transcription.
    """
    def _transcribe(path, model=None, language=None):
        tokens = [t for t in script_text.split() if t]
        step = duration / max(1, len(tokens))
        words = [
            Word(text=t, start=round(i * step, 3), end=round((i + 1) * step, 3), probability=1.0)
            for i, t in enumerate(tokens)
        ]
        return Transcript(
            language="en", duration=duration,
            segments=[Segment(id=0, start=0.0, end=duration, text=script_text, words=words)],
            words=words, text=script_text,
        )
    return _transcribe


def _probe_streams(path: Path) -> list[dict]:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name",
         "-of", "json", str(path)],
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr[-300:]
    return json.loads(result.stdout)["streams"]


def _probe_duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, timeout=60,
    )
    return float(result.stdout.strip())


class AssemblyLogicTests(unittest.TestCase):
    """Unit tier: injected stand-ins, real FFmpeg / burn-in / mux."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="assemble-test-"))
        self.visual = _make_visual(self.tmp / "visual.mp4", seconds=10.0)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_unknown_template_raises_before_any_tts(self):
        calls = []
        def _speak(text, out_path):
            calls.append(text)
            return _fixture_speak(text, out_path)
        with self.assertRaises(ValueError):
            assemble_finished_video(
                visual_path=self.visual, script=SCRIPT,
                template_key="no-such-template", out_dir=self.tmp / "out",
                speak=_speak, transcriber=_even_transcriber(SCRIPT),
            )
        self.assertEqual(calls, [])

    def test_empty_script_raises(self):
        with self.assertRaises(ValueError):
            assemble_finished_video(
                visual_path=self.visual, script="  ",
                template_key="zack-d-style", out_dir=self.tmp / "out",
                speak=_fixture_speak, transcriber=_even_transcriber(SCRIPT),
            )

    def test_missing_visual_raises(self):
        with self.assertRaises(FileNotFoundError):
            assemble_finished_video(
                visual_path=self.tmp / "nope.mp4", script=SCRIPT,
                template_key="zack-d-style", out_dir=self.tmp / "out",
                speak=_fixture_speak, transcriber=_even_transcriber(SCRIPT),
            )

    def test_long_narration_trimmed_to_visual_length(self):
        # Fixture narration is 12.33 s; the visual is 10 s -> trim.
        result = assemble_finished_video(
            visual_path=self.visual, script=SCRIPT,
            template_key="zack-d-style", out_dir=self.tmp / "out",
            speak=_fixture_speak, transcriber=_even_transcriber(SCRIPT),
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["mux_rule"], MUX_RULE)
        self.assertEqual(result["mux_rule"], "visual_length")
        self.assertIn("trimmed", result["mux_detail"])
        self.assertAlmostEqual(result["duration_seconds"], 10.0, delta=0.3)
        self.assertEqual(result["caption_template"], "bold_pop")
        self.assertIsNone(result["secondary_caption_template"])
        streams = _probe_streams(Path(result["video_path"]))
        kinds = sorted(s["codec_type"] for s in streams)
        self.assertEqual(kinds, ["audio", "video"])
        self.assertIsNotNone(result["ass_path"])
        self.assertTrue(Path(result["ass_path"]).exists())
        # Judge is record-only: the result exists regardless of its score.
        self.assertIn("judge", result)
        self.assertIn("publishable", result)
        # Visual QA on the finished file: real visual, not caption-only.
        self.assertTrue(result["visual_qa"]["passed"], result["visual_qa"])
        self.assertFalse(result["visual_qa"]["caption_only"])
        self.assertTrue(result["visual_layer"])

    def test_short_narration_padded_with_silence_to_visual_length(self):
        short_wav = _make_tone_wav(self.tmp / "short.wav", seconds=2.0)
        def _short_speak(text, out_path):
            shutil.copyfile(short_wav, out_path)
            return out_path
        result = assemble_finished_video(
            visual_path=self.visual, script="Short line here now.",
            template_key="zack-d-style", out_dir=self.tmp / "out",
            speak=_short_speak, transcriber=_even_transcriber("Short line here now.", duration=2.0),
        )
        self.assertIn("padded", result["mux_detail"])
        self.assertAlmostEqual(result["duration_seconds"], 10.0, delta=0.3)
        self.assertAlmostEqual(result["narration_duration_seconds"], 2.0, delta=0.3)

    def test_generator_audio_is_stripped(self):
        noisy = _make_visual(self.tmp / "noisy.mp4", seconds=10.0, with_audio=True)
        self.assertEqual(
            [s["codec_type"] for s in _probe_streams(noisy)], ["video", "audio"])
        result = assemble_finished_video(
            visual_path=noisy, script=SCRIPT,
            template_key="zack-d-style", out_dir=self.tmp / "out",
            speak=_fixture_speak, transcriber=_even_transcriber(SCRIPT),
        )
        streams = _probe_streams(Path(result["video_path"]))
        self.assertEqual(sorted(s["codec_type"] for s in streams), ["audio", "video"])
        self.assertEqual(
            sum(1 for s in streams if s["codec_type"] == "audio"), 1,
            "exactly one audio stream — ours, never the generator's",
        )

    def test_template_caption_mapping(self):
        cases = {
            "zack-d-style": ("bold_pop", None),
            "story-style": ("karaoke_fill", None),
            "finance-authority-style": ("clean_lower", "finance_headline"),
        }
        for key, (caption, secondary) in cases.items():
            tpl = resolve_video_template(key)
            self.assertEqual(tpl.pipeline.caption_template, caption)
            self.assertEqual(tpl.pipeline.secondary_caption_template, secondary)
            result = assemble_finished_video(
                visual_path=self.visual, script=SCRIPT,
                template_key=key, out_dir=self.tmp / f"out-{key}",
                speak=_fixture_speak, transcriber=_even_transcriber(SCRIPT),
            )
            self.assertEqual(result["caption_template"], caption)
            self.assertEqual(result["secondary_caption_template"], secondary)
            self.assertTrue(Path(result["video_path"]).exists())

    def test_empty_transcript_uses_labelled_estimated_timings(self):
        # Whisper returning no words must not kill the render: estimated
        # proportional timings are used and labelled, never passed off
        # as measured (timing_source="estimated").
        def _empty_transcriber(path, model=None, language=None):
            return Transcript(language="en", duration=0.0, segments=[], words=[], text="")
        result = assemble_finished_video(
            visual_path=self.visual, script=SCRIPT,
            template_key="zack-d-style", out_dir=self.tmp / "out",
            speak=_fixture_speak, transcriber=_empty_transcriber,
        )
        self.assertEqual(result["timing_source"], "estimated")
        self.assertGreater(result["word_count"], 0)
        self.assertTrue(Path(result["video_path"]).exists())

    def test_caption_only_source_visual_refused_before_tts(self):
        from backend.video_pipeline.visuals import CaptionOnlyVideoError

        solid = _make_solid_visual(self.tmp / "solid.mp4", seconds=10.0)
        calls = []
        def _speak(text, out_path):
            calls.append(text)
            return _fixture_speak(text, out_path)
        with self.assertRaises(CaptionOnlyVideoError):
            assemble_finished_video(
                visual_path=solid, script=SCRIPT,
                template_key="zack-d-style", out_dir=self.tmp / "out",
                speak=_speak, transcriber=_even_transcriber(SCRIPT),
            )
        self.assertEqual(calls, [], "refused before any TTS spend")

    def test_no_tts_provider_raises_clearly(self):
        # Kokoro unset + TTS_PROVIDER=none = clear error, never silence.
        # (With the default auto provider, free edge-tts would narrate.)
        with patch.object(settings, "kokoro_base_url", ""), \
                patch.object(settings, "tts_provider", "none"):
            with self.assertRaises(RuntimeError) as ctx:
                assemble_finished_video(
                    visual_path=self.visual, script=SCRIPT,
                    template_key="zack-d-style", out_dir=self.tmp / "out",
                )
        self.assertIn("TTS_PROVIDER", str(ctx.exception))


class LiveAssemblyTests(unittest.TestCase):
    """Live tier: real Kokoro + real faster-whisper. Skips without Kokoro."""

    def test_live_kokoro_whisper_assemble(self):
        if not _kokoro_available():
            self.skipTest(
                f"Kokoro TTS not reachable at {KOKORO_BASE_URL} — "
                "start services/kokoro-tts/ on :8880 to run live render tests"
            )
        tmp = Path(tempfile.mkdtemp(prefix="assemble-live-"))
        try:
            visual = _make_visual(tmp / "visual.mp4", seconds=10.0)
            # The probe above uses KOKORO_BASE_URL (env or the :8880
            # default); the assembly reads settings.kokoro_base_url, which
            # the test env leaves unset — point it at the probed service
            # for this render, exactly as a configured deployment would.
            with patch.object(settings, "kokoro_base_url", KOKORO_BASE_URL):
                result = assemble_finished_video(
                    visual_path=visual, script=SCRIPT,
                    template_key="zack-d-style", out_dir=tmp / "out",
                )
            self.assertTrue(Path(result["video_path"]).exists())
            self.assertGreater(result["word_count"], 0)
            self.assertGreater(result["narration_duration_seconds"], 0)
            # The narration must be actually audible, not silence.
            probe = subprocess.run(
                ["ffmpeg", "-i", str(result["video_path"]), "-vn",
                 "-af", "volumedetect", "-f", "null", "-"],
                capture_output=True, text=True, timeout=120,
            )
            mean = None
            for line in probe.stderr.splitlines():
                if "mean_volume" in line:
                    mean = float(line.split("mean_volume:")[1].split("dB")[0].strip())
            self.assertIsNotNone(mean, "volumedetect produced no mean_volume")
            self.assertGreater(mean, -60.0, f"narration is (near-)silence: {mean} dB")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
