"""Frame-QA regressions (2026-12-17): keyword labels, orphan phrases,
neuron cascade wrapping, colored-pencil gateway-art prototype.

Found by rendering the autonomous templates and reading frames at
10/50/90%: "NEUROPLASTICIT" truncated label, "EMBARRASSINGLY." twist,
a one-word "childhood." phrase alone on screen, neuron lines truncated
with "…" at unreadable size.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.video_pipeline import motion_design as md

BEATS = [
    "Your brain rewires itself every time you repeat a small action.",
    "That is neuroplasticity, and it works at any age, not just childhood.",
    "After 21 days of practice, the new pathway feels automatic.",
    "So start embarrassingly small, and never miss twice.",
]


class KeywordTests(unittest.TestCase):
    def test_keyword_never_truncates_a_word(self):
        self.assertNotEqual(
            md._keyword_of("That is neuroplasticity, and it works"),
            "NEUROPLASTICIT")
        self.assertLessEqual(
            len(md._keyword_of("neuroplasticity everywhere")), 14)

    def test_keyword_prefers_non_adverb(self):
        keyword = md._keyword_of(
            "So start embarrassingly small, and never miss twice")
        self.assertNotEqual(keyword, "EMBARRASSINGLY")
        self.assertTrue(keyword)


class PhrasePlanTests(unittest.TestCase):
    def test_no_orphan_phrase(self):
        phrases = md.plan_script_phrases(BEATS)
        for phrase in phrases:
            self.assertGreaterEqual(
                len(phrase["words"]), 3,
                f"orphan phrase: {phrase['words']}")

    def test_neuron_lines_wrap_without_truncation(self):
        plan = md.plan_autonomous_script(
            "neuronvisuals", BEATS, title="Rewire")["plan"]
        joined = " ".join(plan["lines"])
        self.assertNotIn("…", joined)
        for line in plan["lines"]:
            self.assertLessEqual(len(line), 36)
        # Every beat word survives wrapping (nothing silently dropped
        # for the phrases that fit the 10-line stack).
        self.assertIn("neuroplasticity", joined)
        self.assertIn("childhood", joined)


class ColoredPencilGatewayPrototypeTests(unittest.TestCase):
    def _fake_supplier(self, prompt, dest):
        from PIL import Image, ImageDraw

        img = Image.new("RGB", (768, 1024), (246, 238, 220))
        ImageDraw.Draw(img).ellipse(
            [200, 300, 560, 660], outline=(90, 60, 40), width=8)
        img.save(dest)
        return dest

    def test_builds_with_supplied_art_no_placeholders(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = md.build_colored_pencil_gateway_html(
                BEATS[:2], tmp, title="Rewire Your Brain",
                image_supplier=self._fake_supplier)
            html = Path(result["index_html"]).read_text(encoding="utf-8")
            self.assertIn("beat1.png", html)
            self.assertNotIn("placeholder", html.lower())
            self.assertNotIn("Morning Paradox", html)
            self.assertEqual(result["scenes"], 2)
            self.assertEqual(len(result["prompts"]), 2)
            self.assertIn("no text", result["prompts"][0])

    def test_supplier_failure_is_honest_no_fallback(self):
        def boom(prompt, dest):
            raise RuntimeError("gateway down")

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(md.MotionDesignError) as ctx:
                md.build_colored_pencil_gateway_html(
                    BEATS[:1], tmp, image_supplier=boom)
            self.assertIn("refusing to substitute", str(ctx.exception))

    def test_promoted_to_gateway_art_autonomous_set(self):
        # Wave 4: user_id wired through the autonomous path, fixture
        # proof render frame-checked — colored-pencil auto-renders
        # via gateway art (not the script set, not excluded).
        self.assertNotIn("colored-pencil", md.SCRIPT_EXCLUDED_TEMPLATES)
        self.assertIn("colored-pencil", md.GATEWAY_ART_TEMPLATES)
        self.assertIn("colored-pencil", md.AUTONOMOUS_TEMPLATES)
        status = md.autonomous_status("colored-pencil")
        self.assertTrue(status["autonomous"])
        self.assertEqual(status["mode"], "gateway-art")


if __name__ == "__main__":
    unittest.main()
