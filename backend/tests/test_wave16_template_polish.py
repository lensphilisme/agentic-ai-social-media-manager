"""Wave 16 template polish: vox double-print, product caption
overlap, motion audio policy/mux, caption timing, threejs new
objects/poses/effects, router calibration corpus."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from backend.video_pipeline import motion_design as md  # noqa: E402
from backend.video_pipeline.threejs.router import route_beat  # noqa: E402
from backend.video_pipeline.threejs.spec import (  # noqa: E402
    EFFECTS, OBJECTS, POSES, build_scene_spec)

BEATS = [
    "Your brain rewires itself every time you repeat a small action.",
    "That is neuroplasticity, and it works at any age.",
    "After twenty one days, the new pathway feels automatic.",
    "So start embarrassingly small, and never miss twice.",
]


class VoxSubtitleTests(unittest.TestCase):
    def _build_vox(self, tmp):
        result = md.build_motion_script_html(
            "vox-explainer", BEATS, Path(tmp), title="Rewire")
        return Path(result["index_html"]).read_text()

    def test_subtitle_windows_never_overlap(self):
        with tempfile.TemporaryDirectory() as tmp:
            html = self._build_vox(tmp)
        # Parse subtitle fade tweens: tl.to("#sN", {opacity: X, ...}, T)
        tweens = re.findall(
            r'tl\.to\("#(s\d+)", \{opacity: (\d), duration: ([\d.]+)\}, '
            r'([\d.]+)\);', html)
        self.assertGreaterEqual(len(tweens), 4)
        windows = {}
        for sid, opacity, dur, t in tweens:
            windows.setdefault(sid, {})[int(opacity)] = (float(t), float(dur))
        ordered = [windows[k] for k in sorted(
            windows, key=lambda k: int(k[1:]))]
        for prev, nxt in zip(ordered, ordered[1:]):
            out_end = prev[0][0] + prev[0][1]
            self.assertLessEqual(
                out_end, nxt[1][0] + 0.011,
                "subtitle fade-out must complete before next fade-in "
                "(wave13 double-print)")

    def test_subtitle_ink_on_cream_and_width_wrap(self):
        with tempfile.TemporaryDirectory() as tmp:
            html = self._build_vox(tmp)
        self.assertIn('fill="#221C15"', html)  # ink, not white-on-cream
        self.assertNotIn('fill="#FFFFFF" stroke="#000000"', html)


class ProductCaptionTests(unittest.TestCase):
    def test_caption_scrim_block_no_fixed_y_overlap(self):
        template = (REPO / "motion-design/templates/product-video"
                    / "template.py").read_text()
        self.assertIn('class="scrim"', template)
        self.assertIn('class="caption"', template)
        # hero/closeup/feature no longer place titles at fixed y
        self.assertNotIn("_title(sid, title, 1500)", template)
        self.assertNotIn("1450", template)

    def test_short_label_no_dangling_conjunction(self):
        label = md._short_label(
            "So start embarrassingly small, and never miss twice", 34)
        self.assertFalse(label.endswith("AND"), label)
        self.assertFalse(label.endswith(","), label)


class CaptionTimingTests(unittest.TestCase):
    def test_phrase_duration_honours_cps_ceiling(self):
        phrases = md.plan_script_phrases(
            ["Extraordinarily complicated neuroplasticity mechanisms "
             "simultaneously reorganize everything."])
        for phrase in phrases:
            text = " ".join(phrase["words"])
            self.assertLessEqual(len(text) / phrase["duration"], 17.0)

    def test_readability_gate_passes_fixture_beats(self):
        gate = md.motion_caption_readability(BEATS)
        self.assertTrue(gate.get("passed", True), gate)


class MotionAudioTests(unittest.TestCase):
    def test_policy_music_off_rules(self):
        self.assertFalse(md.motion_audio_policy("paint-mv")["pad"])
        self.assertFalse(md.motion_audio_policy("paint-mv")["vo"])
        vox = md.motion_audio_policy("vox-explainer")
        self.assertTrue(vox["vo"])
        self.assertFalse(vox["pad"])  # user rule: vox music off
        self.assertTrue(md.motion_audio_policy("she-explained")["vo"])
        self.assertTrue(md.motion_audio_policy("product-video")["pad"])
        self.assertFalse(md.motion_audio_policy("product-video")["vo"])
        raw = md.motion_audio_policy("raw_footage_topic_video")
        self.assertFalse(raw["vo"] or raw["pad"] or raw["sfx"])

    def _silent_mp4(self, tmp, seconds=3):
        out = Path(tmp) / "silent.mp4"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
             "-i", f"color=c=teal:s=270x480:d={seconds}:r=10",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out)],
            check=True)
        return out

    def _has_audio(self, path):
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries",
             "stream=codec_type", "-of", "json", str(path)], text=True)
        return any(s["codec_type"] == "audio"
                   for s in json.loads(out)["streams"])

    def test_mux_pad_and_fake_vo(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = self._silent_mp4(tmp)

            def fake_vo(text, path):
                subprocess.run(
                    ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                     "-i", "sine=frequency=220:duration=2",
                     "-ar", "24000", str(path)], check=True)

            status = md.mux_motion_audio(
                video, "she-explained", BEATS[:2], tmp,
                voice_synth=fake_vo)
            self.assertEqual(status["vo"], "free-tts")
            self.assertEqual(status["pad"], "synthesized-pad")
            self.assertTrue(self._has_audio(status["video_path"]))

    def test_mux_vo_failure_keeps_render_labeled(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = self._silent_mp4(tmp)

            def dead_vo(text, path):
                raise RuntimeError("edge-tts unreachable")

            status = md.mux_motion_audio(
                video, "vox-explainer", BEATS[:1], tmp,
                voice_synth=dead_vo)
            self.assertTrue(status["vo"].startswith("unavailable"))
            self.assertEqual(status["pad"], "off")
            self.assertTrue(self._has_audio(status["video_path"]))

    def test_mux_paint_mv_silent_by_design(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = self._silent_mp4(tmp)
            status = md.mux_motion_audio(video, "paint-mv", BEATS, tmp)
            self.assertEqual(status["video_path"], str(video))
            self.assertFalse(self._has_audio(status["video_path"]))


class ThreejsWave16Tests(unittest.TestCase):
    def test_new_objects_poses_effects_in_spec(self):
        for obj in ("flame", "tree", "rocket", "clock", "magnet"):
            self.assertIn(obj, OBJECTS)
        for pose in ("celebrate", "think", "push"):
            self.assertIn(pose, POSES)
        for effect in ("burst", "drop", "duplicate", "float_up"):
            self.assertIn(effect, EFFECTS)

    def test_keyword_mapping_new_objects(self):
        cases = {
            "The rocket launches at dawn": ("rocket", "float_up"),
            "Time stops for one hour": ("clock", "freeze"),  # wave39: hands stop
            "A magnet pulls everything closer": ("magnet", "present"),
            "The tree grows taller every year": ("tree", "grow"),
            "Fire spreads across the dry grass": ("flame", "grow"),
            "What if the moon exploded?": ("moon", "burst"),
            "Your money doubles overnight": ("coin", "duplicate"),
            "The moon falls toward the ocean": ("moon", "drop"),
        }
        for beat, (obj, effect) in cases.items():
            spec = build_scene_spec(topic="what if", beat=beat,
                                    template_key="zack-d-style",
                                    scene_index=1)
            self.assertEqual((spec["key_object"], spec["effect"]),
                             (obj, effect), beat)

    def test_scene_js_builders_exist(self):
        scene = (REPO / "backend/video_pipeline/threejs/scene.js"
                 ).read_text()
        for fn in ("buildFlame", "buildTree", "buildRocket",
                   "buildClock", "buildMagnet", "buildSparkles"):
            self.assertIn(f"function {fn}", scene)
        for pose in ("celebrate", "think", "push"):
            self.assertIn(pose, scene)


# Router calibration corpus: (beat, expected route). Labels encode
# the user rule: simple/geometric/studio -> threejs (cheap, holds
# the fixed core); organic/photoreal/many-entity -> gateway.
ROUTER_CORPUS = [
    ("What if the moon vanished tonight?", "threejs"),
    ("Earth wobbles on its axis without a stabilizer", "threejs"),
    ("A giant coin grows beside a tiny man in the studio", "threejs"),
    ("The rocket launches past the moon", "threejs"),
    ("Time stops and the clock freezes", "threejs"),
    ("A magnet pulls the coin across the studio floor", "threejs"),
    ("One tree grows taller every season", "threejs"),
    ("No crowd, just the moon over a quiet studio", "threejs"),
    ("Without traffic or city noise, the earth spins alone", "threejs"),
    ("The sun shrinks to half its size", "threejs"),
    ("Ice melts into a puddle in place", "threejs"),
    ("Your money doubles overnight", "threejs"),
    ("A photoreal whale breaches beside a realistic boat", "gateway"),
    ("Microscopic cells divide inside the body", "gateway"),
    ("A crowd of thousands of people floods the city market", "gateway"),
    ("A dog runs through a jungle waterfall", "gateway"),
    ("An ancient battle with fire and smoke over the city", "gateway"),
    ("Underwater fish swim through intricate organic coral texture", "gateway"),
    ("A crying face in a hospital kitchen, photoreal detail", "gateway"),
    ("Rain and lightning over a forest traffic jam", "gateway"),
]


class RouterCalibrationTests(unittest.TestCase):
    def test_corpus_accuracy(self):
        misses = []
        for beat, expected in ROUTER_CORPUS:
            decision = route_beat(topic="what if", beat=beat)
            if decision["route"] != expected:
                misses.append((beat, expected, decision["route"],
                               decision["complexity"]))
        accuracy = 1 - len(misses) / len(ROUTER_CORPUS)
        self.assertGreaterEqual(
            accuracy, 0.9, f"router misses: {misses}")


if __name__ == "__main__":
    unittest.main()
