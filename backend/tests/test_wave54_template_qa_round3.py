"""Wave 54 template QA round 3 (local).

Defects pinned here were found by rendering the length ladder
(short/medium/long/xlong) for every quote/carousel/story template
plus full carousel sets and inspecting the sheets (evidence
~/workspace/agentic-template-qa/wave54/):

- twitter_light/dark through the quote renderer: white background +
  white text = invisible post; unknown ids the same.
- Carousel paragraph items: whole item as bold heading + synthesised
  echo body repeating it truncated.
- Binary long options (>9 words a side) rejected -> generic
  This/That under the real question.
- Story headline multi-sentence copy truncated in the headline box
  while the support zone sat empty.
- Stat long first sentence = bold multi-line label vs the hero.
- Structured templates' skills never told the AI the copy shape the
  renderer parses.
"""
from __future__ import annotations

import io
import os
import unittest

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from PIL import Image

from backend.media_engine.providers.phase2_templates import (
    parse_binary_text, parse_stat_text, render_carousel_set,
    render_template, split_heading_body,
)
from backend.media_engine.providers.quote_renderer import (
    render_quote_image_v2,
)


def _corner_and_centre(png: bytes):
    im = Image.open(io.BytesIO(png)).convert("RGB")
    return im, im.getpixel((5, 5))


class QuoteRendererFallbackTests(unittest.TestCase):
    def test_twitter_ids_render_visible_card(self):
        for tpl in ("twitter_dark", "twitter_light"):
            r = render_quote_image_v2(
                text="Start small. Stay consistent.",
                attribution="Marcus Aurelius", size=(1080, 1080),
                template=tpl, background=None)
            im, corner = _corner_and_centre(r.png_bytes)
            # Card on slate backdrop, not a blank white canvas.
            self.assertNotEqual(corner, (250, 250, 250), tpl)
            colours = len(set(im.resize((64, 64)).getdata()))
            self.assertGreater(colours, 20, tpl)

    def test_unknown_template_text_visible(self):
        r = render_quote_image_v2(
            text="Start small. Stay consistent.", attribution=None,
            size=(1080, 1080), template="no_such_template",
            background=None)
        im, corner = _corner_and_centre(r.png_bytes)
        # Normalised to quote_8: dark canvas, light text.
        self.assertLess(sum(corner), 120)
        centre = im.crop((200, 400, 880, 680))
        bright = sum(1 for px in centre.getdata() if sum(px) > 600)
        self.assertGreater(bright, 200)


class CarouselSplitTests(unittest.TestCase):
    def test_paragraph_item_splits_heading_and_body(self):
        heading, body = split_heading_body(
            "Habit 1: Make the bed before the phone. The first "
            "finished thing sets the tone for every decision after it.")
        self.assertEqual(heading, "Habit 1: Make the bed before the phone.")
        self.assertTrue(body.startswith("The first finished thing"))

    def test_short_stub_stays_heading_only(self):
        heading, body = split_heading_body("Shrink until it is boring.")
        self.assertEqual(body, "")
        self.assertIn("Shrink", heading)

    def test_set_renders_paragraph_items(self):
        slides = render_carousel_set(
            title="5 habits that quietly change everything",
            items=["Habit 1: Make the bed before the phone. The first "
                   "finished thing sets the tone for every decision "
                   "after it, all day long."],
            cta="Save this for tomorrow.")
        self.assertEqual(len(slides), 3)
        for slide in slides:
            im = Image.open(io.BytesIO(slide.png_bytes))
            self.assertEqual(im.size, (1080, 1350))

    def test_body_template_paragraph_renders(self):
        r = render_template(
            "carousel_body",
            text="Meal 1: Rice, beans, and one good sauce. It costs "
                 "less than a coffee and feeds four people tonight.")
        self.assertTrue(r.png_bytes)


class BinaryAndStatTests(unittest.TestCase):
    def test_long_binary_options_parse(self):
        _, options = parse_binary_text(
            "Building quietly for six months with no audience at all, "
            "or posting every day in public while you learn?")
        self.assertEqual(len(options), 2)
        self.assertIn("Building quietly", options[0])
        self.assertIn("Posting every day", options[1])
        self.assertNotIn("This", options)

    def test_prose_or_does_not_parse(self):
        _, options = parse_binary_text(
            "I went to the market in the morning and bought rice and "
            "beans and coffee or maybe it was tea and then came home "
            "and cooked for everyone in the house that evening")
        self.assertEqual(options, [])

    def test_stat_label_capped_overflow_in_support(self):
        hero, label, support = parse_stat_text(
            "87% of people who start a new habit in January have quit "
            "before February. The other 13% made it smaller.")
        self.assertEqual(hero, "87%")
        self.assertLessEqual(len(label.split()), 9)
        self.assertIn("quit", support.lower())


class StoryHeadlineTests(unittest.TestCase):
    def test_multi_sentence_copy_renders(self):
        r = render_template(
            "story_headline",
            text="Progress is boring before it is obvious. You will "
                 "do the small thing on days when it feels pointless, "
                 "and that is exactly when the habit is being built.",
            handle="@lensphilisme")
        im = Image.open(io.BytesIO(r.png_bytes)).convert("RGB")
        # Support zone (mid-canvas) carries ink, not empty black.
        zone = im.crop((100, 900, 980, 1500))
        bright = sum(1 for px in zone.getdata() if sum(px) > 300)
        self.assertGreater(bright, 200)


class StructuredSkillTests(unittest.TestCase):
    def test_structured_templates_carry_shape_rules(self):
        from backend.skill_injection import resolve_skill

        expectations = {
            "stat_card": "Stat card shape",
            "question_card": "Question card shape",
            "question_binary": "This-or-that shape",
            "news_headline": "News headline shape",
            "x_post": "X post shape",
        }
        for tid, marker in expectations.items():
            block = resolve_skill(template_id=tid, family="quote")
            self.assertIn(marker, block.text, tid)


class CaptionWidthTests(unittest.TestCase):
    def test_large_type_captions_cap_chars(self):
        # Wave 54 frame check: 4 long words at 8% type ran edge to
        # edge; word caps alone do not bound caption width.
        from backend.captions.ass_templates import TEMPLATES as CAP

        self.assertLessEqual(CAP["what_if_pop"].max_chars, 20)
        self.assertLessEqual(CAP["documentary_title"].max_chars, 20)
        self.assertLessEqual(CAP["story_serif"].max_chars, 26)
        self.assertLessEqual(CAP["crayo_karaoke"].max_chars, 28)


class MotionTitleTests(unittest.TestCase):
    def test_short_label_word_boundary(self):
        from backend.video_pipeline.motion_design import _short_label

        # Limit ending exactly after a word must not drop that word
        # (rendered title was the dangling "REWIRE YOUR").
        self.assertEqual(
            _short_label("Rewire Your Brain, One Tiny Rep", 18),
            "REWIRE YOUR BRAIN")
        self.assertNotIn(
            _short_label("Rewire your brain today", 12).split()[-1],
            {"YOUR", "THE", "AND"})


if __name__ == "__main__":
    unittest.main()
