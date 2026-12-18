"""Free TTS fallback chain tests (Kokoro -> edge-tts -> honest error).

Prod has no Kokoro microservice (``KOKORO_BASE_URL`` unset), so video
templates narrate via free in-process edge-tts. These tests mock both
providers — no network, no real synthesis — and pin the selection
logic, voice mapping, error honesty, and estimated caption timings.
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_tts_fallback.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import shutil
import subprocess
import sys
import tempfile
import types
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from backend.video_pipeline import tts
from config.settings import settings


def _write_audio(text, out_path, **kwargs):
    Path(out_path).write_bytes(b"fake-audio-bytes")
    return Path(out_path)


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="tts-test-"))
        self.out = self.tmp / "narration.wav"
        patcher = patch.object(tts, "_RETRY_BACKOFF_S", 0)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)


class VoiceMappingTests(unittest.TestCase):
    def test_known_kokoro_voices_map(self):
        self.assertEqual(tts.edge_voice_for("af_heart"), "en-US-AriaNeural")
        self.assertEqual(tts.edge_voice_for("am_michael"), "en-US-EricNeural")
        self.assertEqual(tts.edge_voice_for("bf_emma"), "en-GB-SoniaNeural")
        self.assertEqual(tts.edge_voice_for("bm_george"), "en-GB-RyanNeural")

    def test_prefix_fallback_and_passthrough(self):
        self.assertEqual(tts.edge_voice_for("af_unknown"), "en-US-AriaNeural")
        self.assertEqual(tts.edge_voice_for("bm_unknown"), "en-GB-RyanNeural")
        self.assertEqual(tts.edge_voice_for("en-US-GuyNeural"), "en-US-GuyNeural")
        self.assertEqual(tts.edge_voice_for(""), tts.DEFAULT_EDGE_VOICE)
        self.assertEqual(tts.edge_voice_for(None), tts.DEFAULT_EDGE_VOICE)
        self.assertEqual(tts.edge_voice_for("zz_top"), tts.DEFAULT_EDGE_VOICE)


class ProviderSelectionTests(_Base):
    def test_auto_without_kokoro_uses_edge(self):
        with patch.object(settings, "kokoro_base_url", ""), \
                patch.object(settings, "tts_provider", "auto"), \
                patch.object(tts, "_kokoro_once") as kokoro, \
                patch.object(tts, "_edge_once", side_effect=_write_audio) as edge:
            result = tts.speak("Hello world.", self.out)
        self.assertEqual(result, self.out)
        kokoro.assert_not_called()
        edge.assert_called_once()

    def test_auto_with_kokoro_prefers_kokoro(self):
        with patch.object(settings, "kokoro_base_url", "http://127.0.0.1:8880"), \
                patch.object(settings, "tts_provider", "auto"), \
                patch.object(tts, "_kokoro_once", side_effect=_write_audio) as kokoro, \
                patch.object(tts, "_edge_once") as edge:
            tts.speak("Hello world.", self.out)
        kokoro.assert_called_once()
        edge.assert_not_called()

    def test_auto_kokoro_unreachable_falls_back_to_edge(self):
        with patch.object(settings, "kokoro_base_url", "http://127.0.0.1:9"), \
                patch.object(settings, "tts_provider", "auto"), \
                patch.object(tts, "_kokoro_once",
                             side_effect=tts.TTSError("Could not reach Kokoro")), \
                patch.object(tts, "_edge_once", side_effect=_write_audio) as edge:
            result = tts.speak("Hello world.", self.out)
        self.assertTrue(result.exists())
        edge.assert_called_once()

    def test_explicit_base_url_wins_over_settings(self):
        seen = {}

        def fake_kokoro(text, out_path, *, voice, base, timeout_s):
            seen["base"] = base
            return _write_audio(text, out_path)

        with patch.object(settings, "kokoro_base_url", ""), \
                patch.object(settings, "tts_provider", "auto"), \
                patch.object(tts, "_kokoro_once", side_effect=fake_kokoro):
            tts.speak("Hi.", self.out, kokoro_base_url="http://example:8880/")
        self.assertEqual(seen["base"], "http://example:8880")

    def test_edge_provider_never_calls_kokoro(self):
        with patch.object(settings, "kokoro_base_url", "http://127.0.0.1:8880"), \
                patch.object(settings, "tts_provider", "edge"), \
                patch.object(tts, "_kokoro_once") as kokoro, \
                patch.object(tts, "_edge_once", side_effect=_write_audio):
            tts.speak("Hello.", self.out)
        kokoro.assert_not_called()

    def test_both_fail_error_names_both_providers(self):
        with patch.object(settings, "kokoro_base_url", "http://127.0.0.1:9"), \
                patch.object(settings, "tts_provider", "auto"), \
                patch.object(tts, "_kokoro_once",
                             side_effect=tts.TTSError("kokoro down")), \
                patch.object(tts, "_edge_once",
                             side_effect=tts.TTSError("edge down")):
            with self.assertRaises(tts.TTSError) as ctx:
                tts.speak("Hello.", self.out)
        msg = str(ctx.exception)
        self.assertIn("kokoro: TTSError: kokoro down", msg)
        self.assertIn("edge: TTSError: edge down", msg)
        self.assertIn("No narration was generated", msg)
        # TTSError stays a RuntimeError for old callers' except clauses.
        self.assertIsInstance(ctx.exception, RuntimeError)

    def test_retries_are_bounded(self):
        with patch.object(settings, "kokoro_base_url", ""), \
                patch.object(settings, "tts_provider", "edge"), \
                patch.object(tts, "_edge_once",
                             side_effect=tts.TTSError("nope")) as edge:
            with self.assertRaises(tts.TTSError):
                tts.speak("Hello.", self.out)
        self.assertEqual(edge.call_count, tts.MAX_ATTEMPTS)


class ErrorHonestyTests(_Base):
    def test_provider_none_disables_with_clear_error(self):
        with patch.object(settings, "tts_provider", "none"):
            with self.assertRaises(tts.TTSError) as ctx:
                tts.speak("Hello.", self.out)
        self.assertIn("TTS_PROVIDER=none", str(ctx.exception))

    def test_provider_kokoro_without_url_errors(self):
        with patch.object(settings, "kokoro_base_url", ""), \
                patch.object(settings, "tts_provider", "kokoro"):
            with self.assertRaises(tts.TTSError) as ctx:
                tts.speak("Hello.", self.out)
        self.assertIn("KOKORO_BASE_URL", str(ctx.exception))

    def test_unknown_provider_errors(self):
        with patch.object(settings, "tts_provider", "paid-thing"):
            with self.assertRaises(tts.TTSError) as ctx:
                tts.speak("Hello.", self.out)
        self.assertIn("paid-thing", str(ctx.exception))

    def test_empty_text_rejected(self):
        with self.assertRaises(ValueError):
            tts.speak("   ", self.out)

    def test_edge_missing_package_errors_honestly(self):
        with patch.object(tts, "edge_available", return_value=False):
            with self.assertRaises(tts.TTSError) as ctx:
                tts._edge_once("Hello.", self.out, voice="af_heart",
                               timeout_s=5)
        self.assertIn("edge-tts is not installed", str(ctx.exception))

    def test_kokoro_unreachable_error_names_service(self):
        with patch("urllib.request.urlopen",
                   side_effect=urllib.error.URLError("refused")):
            with self.assertRaises(tts.TTSError) as ctx:
                tts._kokoro_once("Hello.", self.out, voice="af_heart",
                                 base="http://127.0.0.1:9", timeout_s=5)
        self.assertIn("Kokoro", str(ctx.exception))


class AvailabilityGateTests(unittest.TestCase):
    """moneyprinter's gate relies on tts_available allowing edge."""

    def test_auto_available_via_edge_without_kokoro(self):
        with patch.object(settings, "kokoro_base_url", ""), \
                patch.object(settings, "tts_provider", "auto"), \
                patch.object(tts, "edge_available", return_value=True):
            self.assertTrue(tts.tts_available())

    def test_auto_unavailable_without_either(self):
        with patch.object(settings, "kokoro_base_url", ""), \
                patch.object(settings, "tts_provider", "auto"), \
                patch.object(tts, "edge_available", return_value=False):
            self.assertFalse(tts.tts_available())

    def test_none_and_kokoro_only(self):
        with patch.object(settings, "tts_provider", "none"):
            self.assertFalse(tts.tts_available("http://127.0.0.1:8880"))
        with patch.object(settings, "kokoro_base_url", ""), \
                patch.object(settings, "tts_provider", "kokoro"), \
                patch.object(tts, "edge_available", return_value=True):
            self.assertFalse(tts.tts_available())


class EdgeConversionTests(_Base):
    def test_edge_mp3_converted_to_wav(self):
        if shutil.which("ffmpeg") is None:
            self.skipTest("ffmpeg not installed")
        # Fake edge_tts module whose Communicate.save writes a real MP3
        # (ffmpeg sine), so the MP3->WAV normalisation runs for real.
        class FakeCommunicate:
            def __init__(self, text, voice, **kwargs):
                self.voice = voice

            async def save(self, path):
                subprocess.run(
                    ["ffmpeg", "-y", "-f", "lavfi", "-i",
                     "sine=frequency=440:duration=0.5", str(path)],
                    capture_output=True, timeout=60, check=True)

        fake = types.ModuleType("edge_tts")
        fake.Communicate = FakeCommunicate
        with patch.dict(sys.modules, {"edge_tts": fake}), \
                patch.object(tts, "edge_available", return_value=True):
            result = tts._edge_once("Hello.", self.out, voice="af_heart",
                                    timeout_s=30)
        self.assertEqual(result, self.out)
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=format_name",
             "-of", "csv=p=0", str(self.out)],
            capture_output=True, text=True, timeout=60)
        self.assertIn("wav", probe.stdout)


class WrapperBackCompatTests(_Base):
    """The three _kokoro_speak wrappers keep names/signatures (patched
    by existing tests) and delegate to the unified chain."""

    def test_wrappers_delegate(self):
        from backend.manual.video_service import _kokoro_speak as manual_speak
        from backend.video_pipeline.assemble import _kokoro_speak as assemble_speak
        from backend.video_pipeline.moneyprinter import _kokoro_speak as mpt_speak

        with patch("backend.video_pipeline.tts.speak",
                   side_effect=lambda text, out, **kw: Path(out)) as speak:
            manual_speak("Hi.", self.out)
            self.assertEqual(speak.call_args.kwargs["voice"], "af_heart")
            assemble_speak("Hi.", self.out, voice="am_michael")
            self.assertEqual(speak.call_args.kwargs["voice"], "am_michael")
            mpt_speak("Hi.", self.out, voice="af_heart",
                      base_url="http://127.0.0.1:8880")
            self.assertEqual(speak.call_args.kwargs["kokoro_base_url"],
                             "http://127.0.0.1:8880")


class EstimatedTimingsTests(unittest.TestCase):
    def test_proportional_to_word_length(self):
        transcript = tts.estimated_word_timings(
            "a extraordinarily longword", 10.0)
        words = transcript.words
        self.assertEqual([w.text for w in words],
                         ["a", "extraordinarily", "longword"])
        spans = [w.end - w.start for w in words]
        self.assertLess(spans[0], spans[2])
        self.assertLess(spans[2], spans[1])
        # Contiguous, monotonic, covering the full duration.
        self.assertEqual(words[0].start, 0.0)
        self.assertAlmostEqual(words[-1].end, 10.0)
        for prev, nxt in zip(words, words[1:]):
            self.assertAlmostEqual(prev.end, nxt.start, places=2)
        # Estimates are never dressed up as measured.
        self.assertTrue(all(w.probability == 0.0 for w in words))
        self.assertEqual(transcript.segments[0].words, words)

    def test_empty_inputs(self):
        self.assertEqual(tts.estimated_word_timings("", 5.0).words, [])
        self.assertEqual(tts.estimated_word_timings("hello", 0).words, [])


if __name__ == "__main__":
    unittest.main()
