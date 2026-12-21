"""Wave 106 — What-If skill-faithful local render fixes.

Frame inspection of the Sofia Moon render (720x1280, all 8 beats
Three.js) found: segment holds (+0.5 s each) drifted every hard cut
later than its narration sentence until the closing question beat
was trimmed off the video entirely; the hook pose did not point;
the closing question landed on the coast instead of rhyming with
the teal-studio hook; the eclipse close-up cropped the sun/moon;
edge-tts ignored the operator CA bundle (SSL_CERT_FILE) behind a
TLS-intercepting proxy; Three.js frames on a small tmpfs /tmp
filled it mid-batch and the whole 3D batch fell back to local art.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from pathlib import Path
from unittest.mock import patch

MOON_BEATS = [
    "What would happen if the Moon vanished tonight?",
    "The tides would shrink within hours as the oceans calmed.",
    "Nights would turn pitch dark without moonlight.",
    "Solar eclipses would be gone forever.",
    "The seasons would swing wild as the tilt drifted.",
    "Earth would wobble on its axis like a dying top.",
    "The Moon is our stabilizer, holding the tilt steady.",
    "So what would you miss first?",
]
# Sentence starts measured on the Wave 106 render (estimated timings).
STARTS = [0.0, 2.88, 6.36, 9.23, 11.51, 14.51, 17.64, 20.82]
NARRATION = 22.43


class SegmentSyncTests(unittest.TestCase):
    def test_cuts_land_on_sentence_boundaries(self):
        from backend.video_pipeline.moneyprinter import segment_durations

        shots = segment_durations(STARTS, NARRATION, max_clip=4)
        durations = [d for _i, d in shots]
        self.assertEqual([i for i, _d in shots], list(range(8)))
        # Every cut coincides with the next sentence start; only the
        # final segment carries the +0.5 s tail.
        cut = 0.0
        for i, duration in enumerate(durations[:-1]):
            cut += duration
            self.assertAlmostEqual(cut, STARTS[i + 1], places=2)
        self.assertAlmostEqual(sum(durations), NARRATION + 0.5, places=2)
        # The closing beat is present, not trimmed away.
        self.assertGreater(durations[-1], 1.5)

    def test_max_clip_caps_a_long_sentence(self):
        from backend.video_pipeline.moneyprinter import segment_durations

        # A 9 s sentence at cap 4 splits into equal shots of the same
        # visual; no shot breaks the cap and sync is preserved.
        shots = segment_durations([0.0, 9.0], 11.0, max_clip=4)
        self.assertTrue(all(d <= 4.0 for _i, d in shots))
        self.assertEqual([i for i, _d in shots], [0, 0, 0, 1])
        self.assertAlmostEqual(sum(d for _i, d in shots), 11.5, places=2)

    def test_leading_silence_plays_over_first_shot(self):
        from backend.video_pipeline.moneyprinter import segment_durations

        shots = segment_durations([0.4, 3.4], 6.0)
        self.assertAlmostEqual(shots[0][1], 3.4, places=2)
        self.assertAlmostEqual(sum(d for _i, d in shots), 6.5, places=2)

    def test_empty_and_degenerate(self):
        from backend.video_pipeline.moneyprinter import segment_durations

        self.assertEqual(segment_durations([], 10.0), [])
        self.assertTrue(all(d > 0 for _i, d in
                            segment_durations([5.0, 5.0], 5.0)))


class MoonSpecWave106Tests(unittest.TestCase):
    def _specs(self):
        from backend.video_pipeline.threejs import build_scene_spec

        return [build_scene_spec(topic="what if the Moon disappeared",
                                 beat=beat, template_key="zack-d-style",
                                 scene_index=i, duration_s=4.0)
                for i, beat in enumerate(MOON_BEATS)]

    def test_hook_points_at_vanishing_moon(self):
        self.assertEqual(self._specs()[0]["character"]["pose"], "point_up")

    def test_closing_question_rhymes_in_teal_studio(self):
        last = self._specs()[-1]
        self.assertEqual(last["effect"], "question")
        self.assertEqual(last["setting"], "teal_studio")

    def test_eclipse_keeps_medium_framing(self):
        eclipse = self._specs()[3]
        self.assertEqual(eclipse["effect"], "eclipse_gone")
        self.assertEqual(eclipse["camera"], "medium")


class SceneJsWave106Tests(unittest.TestCase):
    def test_scale_trick_and_flat_studio_pins(self):
        scene = (Path(__file__).resolve().parents[1]
                 / "video_pipeline" / "threejs" / "scene.js").read_text()
        # Giant object cap lifted for the tiny-human scale trick.
        self.assertIn("tiny ? scaleCap * 1.6 : scaleCap", scene)
        # No arch set dressing; sparkles only on burst.
        self.assertNotIn("const arch", scene)
        self.assertIn("flat studio: no ambient sparkles", scene)


class EdgeTlsWave106Tests(unittest.TestCase):
    def test_operator_ca_noop_without_env(self):
        from backend.video_pipeline import tts

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SSL_CERT_FILE", None)
            tts._trust_operator_ca()  # must not raise

    def test_operator_ca_missing_file_noop(self):
        from backend.video_pipeline import tts

        with patch.dict(os.environ,
                        {"SSL_CERT_FILE": "/nonexistent/ca.pem"}):
            tts._trust_operator_ca()  # must not raise


if __name__ == "__main__":
    unittest.main()
