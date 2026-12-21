"""God-level wave 3 chunk A: fresh-script builders for motion templates.

Every autonomous key builds HTML from fresh beats (build-only, no
HyperFrames) containing the beat text and NOT the shipped example
content; excluded keys raise a clear, reasoned error; planners handle
edge cases honestly (no invented stats, music off for paint-mv /
vox-explainer, duration ceilings).
"""
from __future__ import annotations

import tempfile
import unittest

from backend.video_pipeline import motion_design as md

BEATS = [
    "Discipline beats motivation every single day.",
    "Small habits compound into huge results over time.",
    "Start today, not tomorrow.",
]

# Distinctive shipped-example strings that must never appear in a
# fresh-script build (example content / diagram sequence reuse).
EXAMPLE_MARKERS = {
    "big-number": ["FOLLOWERS", "100,000"],
    "explode-view": ["BRAKE CALIPER", "CALIPER BODY", "PISTON"],
    "mindsetvibrations": ["THE HAND THAT DRAWS"],
    "neuronvisuals": ["LIFTER", "WAITER", "SHOW UP"],
    "paint-mv": ["Paper Boats", "paper boats at dawn"],
    "she-explained": ["olfactory", "amygdala", "ESTROGEN"],
    "stick-toon": ["monday. 6am.", "see you never"],
    "vox-explainer": ["EXACTLY 28", "twenty-eight tiles"],
}


class AutonomousBuildTests(unittest.TestCase):
    def test_every_autonomous_key_builds_fresh_html(self):
        for key in sorted(md.SCRIPT_RENDER_TEMPLATES):
            with self.subTest(key=key), \
                    tempfile.TemporaryDirectory() as tmp:
                result = md.build_motion_script_html(
                    key, BEATS, tmp, title="Discipline")
                with open(result["index_html"], encoding="utf-8") as fh:
                    html = fh.read()
                lowered = html.lower()
                # Beat text is on screen (case varies by template).
                self.assertIn("discipline", lowered)
                self.assertIn("motivation", lowered)
                self.assertIn("tomorrow", lowered)
                for marker in EXAMPLE_MARKERS[key]:
                    self.assertNotIn(marker.lower(), lowered,
                                     f"{key} reused example: {marker}")
                self.assertGreater(result["duration_seconds"], 0)
                self.assertGreaterEqual(result["phrases"], 3)

    def test_single_beat_builds_everywhere(self):
        for key in sorted(md.SCRIPT_RENDER_TEMPLATES):
            with self.subTest(key=key), \
                    tempfile.TemporaryDirectory() as tmp:
                result = md.build_motion_script_html(
                    key, ["Start today."], tmp, title="Start")
                with open(result["index_html"], encoding="utf-8") as fh:
                    self.assertIn("today", fh.read().lower())

    def test_long_script_builds_everywhere(self):
        beats = [
            f"Beat number {i} explains one clear idea about steady "
            "daily progress and patience."
            for i in range(8)
        ]
        for key in sorted(md.SCRIPT_RENDER_TEMPLATES):
            with self.subTest(key=key), \
                    tempfile.TemporaryDirectory() as tmp:
                result = md.build_motion_script_html(
                    key, beats, tmp, title="Steady Progress")
                self.assertGreater(result["duration_seconds"], 0)


class ExcludedTemplateTests(unittest.TestCase):
    def test_pool_keys_raise_upload_reason_without_pool(self):
        # Wave 4: only the two pool templates stay excluded, and
        # only until the user's pool is filled. Gateway-art
        # templates (colored-pencil, storyboard-film) promoted.
        self.assertEqual(
            set(md.SCRIPT_EXCLUDED_TEMPLATES),
            {"product-video", "raw_footage_topic_video"})
        self.assertEqual(set(md.POOL_TEMPLATES),
                         set(md.SCRIPT_EXCLUDED_TEMPLATES))
        # Script + gateway-art + pool partition the 12 templates.
        self.assertEqual(len(md.AUTONOMOUS_TEMPLATES), 12)
        self.assertFalse(
            md.SCRIPT_RENDER_TEMPLATES & set(md.SCRIPT_EXCLUDED_TEMPLATES))
        for key in md.SCRIPT_EXCLUDED_TEMPLATES:
            with self.subTest(key=key), \
                    tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(md.MotionDesignError) as ctx:
                    md.build_motion_script_html(key, BEATS, tmp)
                message = str(ctx.exception)
                self.assertIn("media pool", message)
                self.assertIn("never substituted", message)

    def test_empty_beats_raise(self):
        for key in sorted(md.SCRIPT_RENDER_TEMPLATES):
            with self.subTest(key=key):
                with self.assertRaises(md.MotionDesignError):
                    md.plan_autonomous_script(key, ["", "  "])

    def test_unknown_key_raises(self):
        with self.assertRaises(md.MotionTemplateNotFoundError):
            md.plan_autonomous_script("no-such-template", BEATS)


class PlannerTests(unittest.TestCase):
    def test_big_number_uses_stated_stat_honestly(self):
        spec = md.plan_autonomous_script(
            "big-number",
            ["Only 43% of people finish what they start.",
             "The other 57% quit in week one."],
            title="Finish")
        plan = spec["plan"]
        self.assertEqual(plan["source"], "beat-stat")
        self.assertEqual(plan["target"], 43)  # first stated stat
        self.assertEqual(plan["label"], "PEOPLE %")
        self.assertEqual(plan["graph"], "line")  # 0->target count-up (frame QA)

    def test_big_number_without_stat_counts_ideas(self):
        spec = md.plan_autonomous_script(
            "big-number", BEATS, title="Discipline")
        plan = spec["plan"]
        self.assertEqual(plan["source"], "beat-count")
        self.assertEqual(plan["target"], len(spec["phrases"]))
        self.assertEqual(plan["graph"], "line")

    def test_big_number_year_is_not_a_stat(self):
        spec = md.plan_autonomous_script(
            "big-number",
            ["In 2024 everything changed for our small team."],
            title="Change")
        self.assertEqual(spec["plan"]["source"], "beat-count")

    def test_big_number_multiplier_units(self):
        spec = md.plan_autonomous_script(
            "big-number",
            ["We grew to 100k followers by showing up daily."],
            title="Growth")
        self.assertEqual(spec["plan"]["target"], 100_000)
        self.assertEqual(spec["plan"]["label"], "FOLLOWERS")

    def test_music_off_for_paint_mv_and_vox(self):
        for key in ("paint-mv", "vox-explainer"):
            with self.subTest(key=key):
                spec = md.plan_autonomous_script(key, BEATS, title="T")
                self.assertIs(spec["music"], False)
                self.assertIs(spec["plan"]["music"], False)

    def test_neuronvisuals_under_duration_ceiling(self):
        beats = [f"Long beat {i} with plenty of words to say here today."
                 for i in range(10)]
        spec = md.plan_autonomous_script(
            "neuronvisuals", beats, title="T")
        self.assertLessEqual(spec["duration"], 18.0)
        # Wave 57 beat cascade: every beat shown (slot shortened,
        # beats never dropped), pages stay <=10 lines for the bubble.
        self.assertEqual(spec["plan"]["beats_shown"], 10)
        self.assertEqual(len(spec["plan"]["keywords"]), 10)
        for page in spec["plan"]["pages"]:
            self.assertLessEqual(len(page["lines"]), 10)

    def test_vox_beats_inside_spoken_window(self):
        spec = md.plan_autonomous_script(
            "vox-explainer", BEATS, title="Discipline")
        for beat in spec["plan"]["beats"]:
            self.assertGreaterEqual(beat["duration"], 8.0)
            self.assertLessEqual(beat["duration"], 16.0)
            self.assertTrue(beat["subtitles"])

    def test_she_explained_badge_only_from_stated_number(self):
        plain = md.plan_autonomous_script(
            "she-explained", BEATS, title="Discipline")
        self.assertTrue(
            all(not s["badge"] for s in plain["plan"]["scenes"]))
        stated = md.plan_autonomous_script(
            "she-explained",
            ["Her nose packs 43% more cells than his."],
            title="Smell")
        self.assertEqual(stated["plan"]["scenes"][0]["badge"], "43%")

    def test_explode_layers_carry_phrase_keywords(self):
        spec = md.plan_autonomous_script(
            "explode-view", BEATS, title="Discipline")
        layers = spec["plan"]["layers"]
        self.assertEqual(len(layers), len(spec["phrases"]))
        self.assertTrue(all(layer["name"] for layer in layers))
        self.assertIn("LAYERS", spec["plan"]["subtitle"])


class PickerDataTests(unittest.TestCase):
    def test_catalog_mirrors_backend_autonomous_set(self):
        from backend.template_catalog import picker_families

        families = {f["id"]: f["templates"] for f in picker_families()}
        motion = {t["id"]: t for t in families["motion"]}
        self.assertEqual(len(motion), 12)
        autonomous = {k for k, t in motion.items() if t["autonomous"]}
        # No pool counts: script + gateway-art auto-render, pool
        # templates badge Needs-upload with the reason.
        self.assertEqual(
            autonomous,
            set(md.SCRIPT_RENDER_TEMPLATES)
            | set(md.GATEWAY_ART_TEMPLATES))
        for key, reason in md.SCRIPT_EXCLUDED_TEMPLATES.items():
            self.assertFalse(motion[key]["autonomous"])
            self.assertEqual(motion[key]["autonomous_note"], reason)
            self.assertEqual(motion[key]["autonomous_mode"], "pool")

    def test_template_dict_exposes_autonomous_status(self):
        for tpl in md.list_motion_templates():
            self.assertEqual(
                tpl["autonomous_render"],
                tpl["key"] in md.SCRIPT_RENDER_TEMPLATES
                or tpl["key"] in md.GATEWAY_ART_TEMPLATES)
            if tpl["key"] in md.SCRIPT_EXCLUDED_TEMPLATES:
                self.assertTrue(tpl["autonomous_exclusion"])
                self.assertEqual(tpl["autonomous_mode"], "pool")
            else:
                self.assertIsNone(tpl["autonomous_exclusion"])


if __name__ == "__main__":
    unittest.main()
