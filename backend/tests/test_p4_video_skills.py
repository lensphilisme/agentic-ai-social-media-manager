"""P4 worker C — Claude skills linked to the video system.

Tests the real wiring only: the shared VIDEO_SCRIPT_DELIVERY rules from the
linked skills (see ``docs/VIDEO-SKILLS.md``) are composed into the prompt
by ``compose_system_prompt`` exactly when a video template is set, and the
templates' own prompt blocks are untouched by that addition. The doc
records which skills are linked and which were rejected; this file does not
assert anything about skill files outside this repo (the skill catalog
lives outside the checkout), so it stays green wherever the repo runs.
"""
import unittest

from backend.prompts.loader import VIDEO_SCRIPT_DELIVERY, compose_system_prompt
from backend.video_pipeline.video_templates import VIDEO_TEMPLATES


class VideoSkillsWiringTest(unittest.TestCase):
    def test_delivery_rules_composed_for_every_template(self):
        """Each template's prompt carries its own block AND the shared rules."""
        for key, tpl in VIDEO_TEMPLATES.items():
            with self.subTest(template=key):
                prompt = compose_system_prompt(video_template=key)
                self.assertIn(tpl.prompt_block, prompt)
                self.assertIn(VIDEO_SCRIPT_DELIVERY, prompt)
                # The delivery block comes after the template's own block.
                self.assertLess(
                    prompt.index(tpl.prompt_block),
                    prompt.index(VIDEO_SCRIPT_DELIVERY),
                )

    def test_delivery_rules_absent_without_video_template(self):
        """No video template, no video delivery rules — other prompts unchanged."""
        for kwargs in ({}, {"platform": "facebook", "tone": "warm"},
                       {"carousel": True}):
            with self.subTest(kwargs=kwargs):
                prompt = compose_system_prompt(**kwargs)
                self.assertNotIn(VIDEO_SCRIPT_DELIVERY, prompt)
                self.assertNotIn("VIDEO SCRIPT DELIVERY", prompt)

    def test_delivery_rules_content(self):
        """The wired lines say what the linked skills say, in adapted form."""
        # Plain spoken text (spoken-audio + generate_podcast script writing).
        self.assertIn("plain spoken text only", VIDEO_SCRIPT_DELIVERY)
        self.assertIn("no Markdown", VIDEO_SCRIPT_DELIVERY)
        self.assertIn("read aloud exactly", VIDEO_SCRIPT_DELIVERY)
        # Checkable facts (social-publishing).
        self.assertIn("specific and checkable", VIDEO_SCRIPT_DELIVERY)
        self.assertIn("never invent a statistic", VIDEO_SCRIPT_DELIVERY)
        # The numbers-as-words half was deliberately NOT imported: the same
        # script is the caption track, where digits read better.
        self.assertNotIn("numbers as words", VIDEO_SCRIPT_DELIVERY)
        self.assertNotIn("in words", VIDEO_SCRIPT_DELIVERY)

    def test_unknown_template_still_raises(self):
        """Wiring never turns an unknown template into a silent fallback."""
        with self.assertRaises(ValueError):
            compose_system_prompt(video_template="nope-style")


if __name__ == "__main__":
    unittest.main()
