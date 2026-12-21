"""Wave 39 template re-test round 2 + Three.js quality (local).

Defects pinned here were found by rendering every family spot+stress
and inspecting frames (evidence ~/workspace/agentic-template-qa/wave39/):

- Autonomous stat/question/binary rendered the whole draft as one
  block: the adapt path passes only text, never options/label kwargs.
- Attribution double dash ("— — Name"); legacy quote attribution ran
  off both edges; twitter name/handle ran past the card.
- CJK copy was stripped to nothing.
- Three.js: ES/HT beats all fell back to earth/present; metaphor
  false positives (oxygen floods -> ocean, way home -> house,
  ten times -> clock, burn energy -> flame); AI spec pairing
  tide_drop+coin crashed scene.js.
"""
from __future__ import annotations

import unittest
from pathlib import Path

from backend.media_engine.providers.phase2_templates import (
    _clean_attribution, parse_binary_text, parse_question_text,
    parse_stat_text, render_template,
)
from backend.media_engine.providers.quote_renderer import render_quote_image_v2
from backend.media_engine.providers.render_common import (
    _find_system_font, bidi_runs, strip_unsupported_glyphs,
)
from backend.media_engine.providers.twitter_renderer import (
    render_twitter_style_v4,
)
from backend.video_pipeline.threejs.spec import build_scene_spec

SCENE_JS = (Path(__file__).resolve().parents[1]
            / "video_pipeline" / "threejs" / "scene.js")


class StatParseTests(unittest.TestCase):
    def test_percent_sentence(self):
        hero, label, support = parse_stat_text(
            "87% of people quit in week one. "
            "The other 13% just made it smaller.")
        self.assertEqual(hero, "87%")
        self.assertIn("eople quit", label)
        self.assertIn("smaller", support)

    def test_multiplier_and_compact_huge(self):
        self.assertEqual(
            parse_stat_text("3.5 million people watched.")[0],
            "3.5 million")
        # Never breaks mid-digit on the card.
        self.assertEqual(
            parse_stat_text("1,250,000,000 views and counting.")[0],
            "1.25B")

    def test_no_number_and_bare_year(self):
        self.assertEqual(parse_stat_text("Almost everyone quits."),
                         ("", "", ""))
        hero, _, _ = parse_stat_text("In 2024, 40% of shops closed.")
        self.assertEqual(hero, "40%")

    def test_render_smoke(self):
        r = render_template(
            "stat_card",
            text="87% of people quit in week one. Make it smaller.")
        self.assertTrue(r.png_bytes.startswith(b"\x89PNG"))


class QuestionParseTests(unittest.TestCase):
    def test_newline_options(self):
        q, options = parse_question_text(
            "Which morning wins?\nSunrise run\nSlow coffee\n"
            "Extra sleep\nGym first")
        self.assertEqual(q, "Which morning wins?")
        self.assertEqual(len(options), 4)

    def test_inline_markers(self):
        q, options = parse_question_text(
            "Which wins? A) Sunrise B) Coffee C) Sleep")
        self.assertEqual(options, ["Sunrise", "Coffee", "Sleep"])

    def test_no_options_keeps_text(self):
        q, options = parse_question_text("What would you do?")
        self.assertEqual(options, [])
        self.assertEqual(q, "What would you do?")


class BinaryParseTests(unittest.TestCase):
    def test_en_es_ht(self):
        self.assertEqual(parse_binary_text("Studio or live?")[1],
                         ["Studio", "Live"])
        self.assertEqual(parse_binary_text("¿Prefieres café o té?")[1],
                         ["Café", "Té"])
        self.assertEqual(
            parse_binary_text("Would you rather work from a quiet "
                              "studio or perform live on stage?")[1],
            ["Work from a quiet studio", "Perform live on stage"])

    def test_sentence_with_incidental_or_is_not_binary(self):
        _, options = parse_binary_text(
            "Coffee first thing in the morning or whenever the "
            "house finally wakes up and the day begins slowly")
        self.assertEqual(options, [])


class AttributionTests(unittest.TestCase):
    def test_single_dash(self):
        self.assertEqual(_clean_attribution("— Marcus"), "— Marcus")
        self.assertEqual(_clean_attribution("Marcus"), "— Marcus")
        self.assertEqual(_clean_attribution(""), "")

    def test_legacy_long_attribution_renders(self):
        r = render_quote_image_v2(
            text="Discipline is choosing what you want most.",
            attribution="— " + "Longname " * 12, size=(1080, 1080),
            template="quote_7_handdrawn", background=None)
        self.assertTrue(r.png_bytes.startswith(b"\x89PNG"))


class TwitterCardTests(unittest.TestCase):
    def test_long_name_handle_and_story(self):
        for size in ((1080, 1080), (1080, 1920)):
            r = render_twitter_style_v4(
                text="Discipline is choosing what you want most.",
                title=None, display_name="X" * 60, handle="@" + "y" * 50,
                template="twitter_dark", size=size)
            self.assertTrue(r.png_bytes.startswith(b"\x89PNG"))


class CjkTests(unittest.TestCase):
    def test_cjk_kept_when_font_present(self):
        if _find_system_font("cjk") is None:
            self.skipTest("no CJK system font on this host")
        self.assertEqual(strip_unsupported_glyphs("坚持每天进步"),
                         "坚持每天进步")
        runs = bidi_runs("hello 汉字 world")
        self.assertTrue(any(script == "cjk" and direction == "ltr"
                            for _, direction, script in runs))

    def test_cjk_render_smoke(self):
        if _find_system_font("cjk") is None:
            self.skipTest("no CJK system font on this host")
        r = render_template("quote", text="坚持每天进步一点点，一年后感谢自己。")
        self.assertTrue(r.png_bytes.startswith(b"\x89PNG"))


def _spec(topic, beat, i=1, **kw):
    return build_scene_spec(topic=topic, beat=beat,
                            template_key="zack-d-style",
                            scene_index=i, **kw)


class ThreeJsSpecTests(unittest.TestCase):
    def test_es_ht_beats(self):
        s = _spec("¿Qué pasaría si la luna desapareciera?",
                  "La luna desaparece esta noche.", 0)
        self.assertEqual((s["key_object"], s["effect"]),
                         ("moon", "vanish"))
        s = _spec("Kisa k ap pase si solèy la disparèt?",
                  "Lanmè a jele nèt.", 3)
        self.assertEqual((s["key_object"], s["effect"]),
                         ("ice", "freeze"))

    def test_metaphors_do_not_hijack(self):
        cases = [
            ("What if trees grew ten times faster?",
             "Roots lift the sidewalks.", "tree", "float_up"),
            ("What if trees grew ten times faster?",
             "Oxygen floods the air.", "tree", "present"),
            ("What if magnets stopped working?",
             "Birds lose their way home.", "magnet", "present"),
            ("What if houses could walk?",
             "Cities rearrange every night.", "house", "present"),
            ("What if your heart beat twice as fast?",
             "You burn energy twice as fast.", "heart", None),
            ("What if the sun disappeared?",
             "Oceans freeze from the top down.", "ice", "freeze"),
            ("What if gravity flipped?",
             "Oceans rise into the sky.", "ocean", "float_up"),
        ]
        for topic, beat, obj, effect in cases:
            s = _spec(topic, beat)
            self.assertEqual(s["key_object"], obj, beat)
            if effect:
                self.assertEqual(s["effect"], effect, beat)

    def test_money_worth_nothing_shrinks(self):
        s = _spec("What if money grew on trees?",
                  "A coin is worth nothing.")
        self.assertEqual((s["key_object"], s["effect"]),
                         ("coin", "shrink"))

    def test_clock_freeze(self):
        s = _spec("What if time stopped?", "Every clock freezes.")
        self.assertEqual((s["key_object"], s["effect"]),
                         ("clock", "freeze"))

    def test_ai_spec_coherence(self):
        s = _spec("What if the moon vanished?", "The moon hangs there.",
                  ai_spec={"effect": "tide_drop", "key_object": "coin"})
        self.assertEqual(s["key_object"], "ocean")
        s = _spec("What if the moon vanished?", "The moon hangs there.",
                  ai_spec={"effect": "freeze", "key_object": "coin"})
        self.assertEqual(s["key_object"], "ice")


class SceneJsGuardTests(unittest.TestCase):
    def test_wave39_scene_guards(self):
        js = SCENE_JS.read_text()
        self.assertIn("if (!water)", js)          # tide crash guard
        self.assertIn("c.frost", js)              # visible freeze
        self.assertIn("wallMat", js)              # darken dims wall
        self.assertIn("point_up: [0.16, -0.18, 2.62", js)  # pose sign
        self.assertIn("wave39", js)


if __name__ == "__main__":
    unittest.main()


class MotionStressTests(unittest.TestCase):
    """Stress-build failures: vox float assert, colored-pencil title
    assert, mindset karaoke long-word assert."""

    def test_vox_beat_duration_floor(self):
        from backend.video_pipeline.motion_design import (
            plan_autonomous_script)
        plan = plan_autonomous_script(
            "vox-explainer",
            ["Your brain rewires itself every time you repeat a "
             "small action.",
             "After 21 days of practice, the new pathway feels "
             "automatic.",
             "So start embarrassingly small, and never miss twice."],
            title="Rewire Your Brain")
        beats = plan["plan"]["beats"] if "plan" in plan else plan["beats"]
        for beat in beats:
            self.assertGreaterEqual(beat["duration"], 8.1)

    def test_template_shrink_guards(self):
        root = Path(__file__).resolve().parents[2] / "motion-design"
        vox = (root / "templates/vox-explainer/template.py").read_text()
        self.assertIn("7.95 <=", vox)
        colored = (root / "templates/colored-pencil/template.py").read_text()
        self.assertIn("self.title_fs", colored)
        mindset = (root / "templates/mindsetvibrations/template.py").read_text()
        self.assertIn("font-size:{shrunk}px", mindset)
