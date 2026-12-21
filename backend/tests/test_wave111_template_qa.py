"""Wave 111 template QA escapes: majority caption-only frames, filler /
placeholder / repeated slide bodies, blank twitter/text_only renders."""
import unittest

from PIL import Image, ImageDraw

from backend.content_qa import check_caption_only_video, check_slide_bodies


def _frame(kind):
    im = Image.new("RGB", (540, 960), (10, 10, 14))
    d = ImageDraw.Draw(im)
    if kind == "caption":
        d.rectangle([60, 700, 480, 760], fill=(240, 240, 240))
    if kind == "visual":
        for i in range(12):
            d.ellipse([40 + i * 35, 120 + i * 22, 140 + i * 35,
                       220 + i * 22], fill=(200, 80 + i * 10, 60))
        d.rectangle([60, 700, 480, 760], fill=(240, 240, 240))
    return im


class CaptionOnlyMajorityTests(unittest.TestCase):
    def test_one_visual_frame_does_not_carry_caption_only_majority(self):
        frames = [_frame("visual"), _frame("caption"), _frame("caption")]
        self.assertFalse(check_caption_only_video(frames)["passed"])

    def test_majority_visual_passes(self):
        frames = [_frame("visual"), _frame("visual"), _frame("caption")]
        self.assertTrue(check_caption_only_video(frames)["passed"])

    def test_single_visual_frame_passes(self):
        self.assertTrue(
            check_caption_only_video([_frame("visual")])["passed"])


class SlideBodySubstanceTests(unittest.TestCase):
    def _slides(self, heading, body):
        return [{"role": "body", "heading": heading, "body": body}]

    def test_echo_body_padded_with_filler_fails(self):
        slides = self._slides(
            "Save money weekly",
            "Save money weekly and really truly yes do it now please today")
        self.assertFalse(check_slide_bodies(slides)["passed"])

    def test_elaborating_body_passes(self):
        slides = self._slides(
            "Save money weekly",
            "Automate a transfer on payday before spending starts, "
            "then review the balance every Sunday night.")
        self.assertTrue(check_slide_bodies(slides)["passed"])

    def test_repeated_word_body_fails(self):
        slides = self._slides("Focus matters", "word " * 10)
        self.assertFalse(check_slide_bodies(slides)["passed"])

    def test_lorem_ipsum_body_fails(self):
        slides = self._slides(
            "Step one",
            "Lorem ipsum dolor sit amet consectetur adipiscing elit sed do")
        self.assertFalse(check_slide_bodies(slides)["passed"])

    def test_placeholder_heading_fails_even_on_cover(self):
        slides = [{"role": "cover", "heading": "Lorem ipsum dolor",
                   "body": ""}]
        self.assertFalse(check_slide_bodies(slides)["passed"])


class TwitterRendererEmptyTests(unittest.TestCase):
    def test_empty_text_refused_for_all_themes(self):
        from backend.media_engine.providers.twitter_renderer import (
            render_twitter_style_v4)
        for theme in ("twitter_dark", "twitter_light", "text_only"):
            with self.assertRaises(ValueError):
                render_twitter_style_v4(
                    text="  ", title=None, template=theme,
                    size=(1080, 1920))


if __name__ == "__main__":
    unittest.main()


class ProductLockupWrapTests(unittest.TestCase):
    def test_long_tagline_wraps_instead_of_clipping(self):
        import tempfile
        from pathlib import Path
        from backend.video_pipeline.motion_design import (
            build_product_pool_html)
        with tempfile.TemporaryDirectory() as tmp:
            shots = []
            for i in range(3):
                p = Path(tmp) / f"s{i}.png"
                Image.new("RGB", (540, 960), (30 + i * 60, 40, 90)).save(p)
                shots.append(str(p))
            r = build_product_pool_html(
                ["Your brain rewires itself every single day you practice.",
                 "Small reps beat big motivation, every time.",
                 "Miss once and it is an accident. Miss twice, a habit.",
                 "Twenty one days of tiny wins changes who you are."],
                Path(tmp) / "out", title="Rewire Your Brain",
                pool_media=shots)
            html = Path(r["index_html"]).read_text(encoding="utf-8")
            self.assertIn("TWENTY ONE DAYS OF TINY WINS CHANGES WHO YOU ARE",
                          html)
            self.assertIn("padding: 0 70px", html)
            self.assertIn("overflow-wrap: break-word", html)


class CaptionWidthTests(unittest.TestCase):
    def test_big_font_caption_groups_fit_frame_width(self):
        # Wave 111: motivation-style (hormozi_observed, 100px Archivo
        # Black, max_chars default 42) burned cues 1257-1479px wide on
        # a 1080 frame — clipped at both edges.
        from types import SimpleNamespace
        from PIL import ImageFont
        from backend.captions.ass_templates import TEMPLATES, group_words
        script = ("What if waiting is the only thing standing between "
                   "you and the life you want one day in January 2026 "
                   "saved twelve thousand and finished the marathon")
        words = [SimpleNamespace(text=w, start=i * 0.3, end=i * 0.3 + 0.25)
                 for i, w in enumerate(script.split())]
        for key in ("hormozi_classic", "hormozi_current",
                    "hormozi_observed", "crayo_karaoke", "story_serif"):
            tpl = TEMPLATES[key]
            font = ImageFont.truetype(
                str(tpl.font_path), round(1920 * tpl.size_ratio))
            for group in group_words(words, max_words=tpl.max_words,
                                     max_chars=tpl.max_chars):
                text = " ".join(w.text for w in group.words)
                if tpl.all_caps:
                    text = text.upper()
                self.assertLessEqual(
                    font.getlength(text), 1080 - 116,
                    f"{key} cue {text!r} too wide")
