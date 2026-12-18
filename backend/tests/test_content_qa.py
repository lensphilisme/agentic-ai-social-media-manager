"""Central content-QA gates (backend.content_qa) + judge wiring.

Synthetic frames only: blank field, caption-band-only text, real
visual + caption, title-only slides. No network, no renders.
"""
from __future__ import annotations

import unittest

from PIL import Image, ImageDraw

from backend import content_qa as qa


def _frame(draw=None, bg=(10, 10, 10)):
    img = Image.new("RGB", (540, 960), bg)
    if draw:
        draw(ImageDraw.Draw(img))
    return img


def _caption_only():
    return _frame(lambda d: d.rectangle([60, 800, 480, 850],
                                        fill=(255, 255, 255)))


def _visual_and_caption():
    def draw(d):
        d.ellipse([170, 250, 370, 450], fill=(240, 200, 80))
        d.rectangle([60, 800, 480, 850], fill=(255, 255, 255))
    return _frame(draw)


GOOD_SLIDES = [
    {"role": "cover", "heading": "Five budget meals under ten dollars",
     "body": ""},
    {"role": "body", "heading": "Rice and beans",
     "body": "Rice, beans, and one good sauce cost $2 per plate."},
    {"role": "end", "heading": "Save this for later.", "body": ""},
]


class SlideBodyTests(unittest.TestCase):
    def test_good_slides_pass_cover_and_end_exempt(self):
        result = qa.check_slide_bodies(GOOD_SLIDES)
        self.assertTrue(result["passed"], result)

    def test_title_only_slide_fails(self):
        slides = [dict(s) for s in GOOD_SLIDES]
        slides[1]["body"] = ""
        result = qa.check_slide_bodies(slides)
        self.assertFalse(result["passed"])
        self.assertEqual(result["bad_slides"][0]["index"], 2)
        self.assertIn("title-only", result["bad_slides"][0]["problem"])

    def test_empty_and_stub_and_repeat_body_fail(self):
        slides = [
            {"role": "body", "heading": "", "body": ""},
            {"role": "body", "heading": "Big claim here", "body": "Yes."},
            {"role": "body", "heading": "Same words again",
             "body": "Same words again"},
        ]
        result = qa.check_slide_bodies(slides)
        self.assertFalse(result["passed"])
        self.assertEqual(len(result["bad_slides"]), 3)

    def test_no_slides_fails(self):
        self.assertFalse(qa.check_slide_bodies([])["passed"])
        self.assertFalse(qa.check_slide_bodies(None)["passed"])

    def test_packed_text_field_is_split(self):
        slides = [{"role": "body",
                   "heading": "Heading\n\nA real body with enough words."}]
        self.assertTrue(qa.check_slide_bodies(slides)["passed"])


class FrameTests(unittest.TestCase):
    def test_blank_frame_detected(self):
        result = qa.is_blank_frame(_frame())
        self.assertTrue(result["blank"], result)
        self.assertTrue(result["near_blank"])

    def test_visual_frame_not_blank(self):
        result = qa.is_blank_frame(_visual_and_caption())
        self.assertFalse(result["blank"], result)
        self.assertFalse(result["near_blank"])

    def test_check_frames_all_blank_fails_one_fade_ok(self):
        blank, real = _frame(), _visual_and_caption()
        self.assertFalse(qa.check_frames([blank, blank, blank])["passed"])
        self.assertTrue(qa.check_frames([blank, real, real])["passed"])
        self.assertFalse(qa.check_frames([])["passed"])

    def test_frame_diff_detects_motion_and_stillness(self):
        a = _frame(lambda d: d.ellipse([50, 50, 150, 150],
                                       fill=(255, 255, 255)))
        b = _frame(lambda d: d.ellipse([300, 50, 400, 150],
                                       fill=(255, 255, 255)))
        self.assertTrue(qa.frame_diff(a, b)["moved"])
        self.assertFalse(qa.frame_diff(a, a)["moved"])
        self.assertEqual(qa.frame_diff(a, a)["mean_abs_diff"], 0.0)


class CaptionOnlyTests(unittest.TestCase):
    def test_caption_band_only_fails(self):
        result = qa.check_caption_only_video(
            [_caption_only(), _caption_only()])
        self.assertFalse(result["passed"], result)
        self.assertIn("Caption-only", result["reasons"][0])

    def test_visual_plus_caption_passes(self):
        result = qa.check_caption_only_video(
            [_visual_and_caption(), _visual_and_caption()],
            has_visual_track=True)
        self.assertTrue(result["passed"], result)

    def test_no_visual_track_flag_fails_even_without_frames(self):
        result = qa.check_caption_only_video([], has_visual_track=False)
        self.assertFalse(result["passed"])

    def test_visual_flag_does_not_override_blank_pixels(self):
        result = qa.check_caption_only_video(
            [_frame(), _frame()], has_visual_track=True)
        self.assertFalse(result["passed"])


class TextOverflowTests(unittest.TestCase):
    def test_short_text_fits(self):
        fit = qa.estimate_text_overflow(
            "Start small today", box_width_px=880, font_size_px=48,
            max_lines=2)
        self.assertTrue(fit["passed"], fit)
        self.assertEqual(fit["line_count"], 1)

    def test_long_text_overflows(self):
        fit = qa.estimate_text_overflow(
            " ".join(["word"] * 40), box_width_px=300, font_size_px=48,
            max_lines=2)
        self.assertTrue(fit["overflow"])
        self.assertGreater(fit["line_count"], 2)

    def test_single_wide_word_overflows(self):
        fit = qa.estimate_text_overflow(
            "neuroplasticity", box_width_px=200, font_size_px=48,
            max_lines=3)
        self.assertTrue(fit["overflow"])

    def test_bad_box_params_raise(self):
        with self.assertRaises(ValueError):
            qa.estimate_text_overflow("x", box_width_px=0,
                                      font_size_px=48, max_lines=2)


class AggregateAndJudgeTests(unittest.TestCase):
    def test_run_content_qa_aggregates_hard_fails(self):
        result = qa.run_content_qa(
            slides=[{"role": "body", "heading": "Only a title",
                     "body": ""}],
            frames=[_caption_only()],
            texts=[{"text": " ".join(["word"] * 40),
                    "box_width_px": 300, "font_size_px": 48,
                    "max_lines": 2}])
        self.assertFalse(result["passed"])
        self.assertGreaterEqual(len(result["hard_fails"]), 3)

    def test_run_content_qa_clean_passes(self):
        result = qa.run_content_qa(
            slides=GOOD_SLIDES, frames=[_visual_and_caption()],
            has_visual_track=True)
        self.assertTrue(result["passed"], result)

    def test_judge_hard_fails_title_only_carousel(self):
        from backend.orchestrator.carousel import build_carousel
        from backend.orchestrator.judge import score_carousel

        carousel = build_carousel(
            topic="budget meals",
            ideas=[{"heading": "Rice and beans",
                    "body": "Rice, beans, and sauce cost $2 per plate."},
                   {"heading": "Pasta night",
                    "body": "Pasta, garlic, and oil feed 4 people for $3."},
                   {"heading": "Egg fried rice",
                    "body": "Eggs, rice, and soy sauce: dinner in 10."}],
            keyword="GUIDE", style="educational")
        slides = [s.to_dict() for s in carousel.slides]
        self.assertTrue(
            score_carousel(slides, topic="budget meals")["passed"])
        for slide in slides:
            if slide["role"] == "body":
                slide["body"] = ""
                break
        result = score_carousel(slides, topic="budget meals")
        self.assertFalse(result["passed"], result)
        self.assertFalse(result["checks"]["slide_bodies_ok"])
        self.assertTrue(result["checks"]["bad_slides"])


if __name__ == "__main__":
    unittest.main()
