"""Wave 10-B / QA round 7: long-tail templates, HT/ES diacritics,
emoji + RTL safety.

Before (evidence ~/workspace/agentic-template-qa/wave10-round7/before):
Arabic/Hebrew rendered as tofu boxes on every Pillow template (only
emoji were stripped), and emoji/RTL also tofu'd in attributions,
handles, watermarks, display names, sources, kickers and the x_post
engagement row (hard-coded 💬🔁). Burned ASS captions tofu'd emoji
(hex box) and caption copy could inject ASS override tags.
question_binary put white text on emerald/brass (~2:1 contrast).
basic carousel/infographic titles overflowed the canvas; list-card
items and meme lines were truncated / ran off the bottom.

Honest bidi contract (Wave 10): bundled Pillow faces are Latin-only
with no fallback, so emoji + RTL runs + bidi controls were stripped
there (surrounding copy intact, no tofu, no crash). Wave 11 draws
Arabic/Hebrew per-run with runtime system Noto fonts when present
and strips only when they are absent — see
test_wave11_rtl_gateway_health.py and docs/RTL-TEXT.md. Burned ASS
captions keep RTL (libass shapes bidi + system-font fallback;
Docker image installs fonts-noto-core) and strip only
emoji/controls/tags.
"""
from __future__ import annotations

import io
import unittest

from PIL import Image

HT = "Mèsi anpil! Kè mwen kontan, òganizasyon an ap grandi."
ES = "¡Qué alegría! El niño soñó con un pingüino águila."
MIX = "Great work 🔥👨‍👩‍👧‍👦 مرحبا بالعالم שלום hello → next ★ ✓ save"


class TestStripUnsupportedGlyphs(unittest.TestCase):
    def test_emoji_and_rtl_stripped_latin_kept(self):
        from backend.media_engine.providers.render_common import (
            rtl_font_support, strip_unsupported_glyphs)

        # Wave 11: RTL kept iff the host has system Noto fonts;
        # keep_rtl=False is the Wave 10 strip, always available.
        self.assertEqual(
            strip_unsupported_glyphs(MIX, keep_rtl=False),
            "Great work hello → next save")
        support = rtl_font_support()
        expected = "Great work"
        if support["arabic"]:
            expected += " مرحبا بالعالم"
        if support["hebrew"]:
            expected += " שלום"
        expected += " hello → next save"
        self.assertEqual(strip_unsupported_glyphs(MIX), expected)
        self.assertEqual(strip_unsupported_glyphs(HT), HT)
        self.assertEqual(strip_unsupported_glyphs(ES), ES)

    def test_decomposed_diacritics_compose(self):
        from backend.media_engine.providers.render_common import (
            strip_unsupported_glyphs)

        # e + combining grave must become precomposed è (bundled glyph)
        self.assertEqual(strip_unsupported_glyphs("Me\u0300si ke\u0300"),
                         "Mèsi kè")

    def test_bidi_controls_stripped(self):
        from backend.media_engine.providers.render_common import (
            strip_unsupported_glyphs)

        self.assertEqual(
            strip_unsupported_glyphs("pay \u202Eevil\u202C now"),
            "pay evil now")

    def test_per_font_unsupported_dropped_supported_kept(self):
        from backend.media_engine.providers.render_common import (
            _bundled_font, strip_unsupported_glyphs)

        # → missing in Caveat -> ASCII arrow; present in Montserrat.
        self.assertEqual(
            strip_unsupported_glyphs("hello → next", _bundled_font("hand", 40)),
            "hello -> next")
        self.assertEqual(
            strip_unsupported_glyphs("hello → next", _bundled_font("sans", 40)),
            "hello → next")
        # ✓ is a real glyph in IBM Plex Mono, tofu in Montserrat.
        self.assertEqual(
            strip_unsupported_glyphs("done ✓", _bundled_font("mono", 40)),
            "done ✓")
        self.assertEqual(
            strip_unsupported_glyphs("done ✓ ♥", _bundled_font("sans", 40)),
            "done")

    def test_all_bundled_fonts_carry_ht_es_diacritics(self):
        from backend.media_engine.providers.render_common import (
            _BUNDLED_FONTS, _bundled_font, strip_unsupported_glyphs)

        sample = "èòáñüÈÒÁÑÜ¡¿"
        for key in _BUNDLED_FONTS:
            font = _bundled_font(key, 40)
            self.assertEqual(strip_unsupported_glyphs(sample, font), sample,
                             f"{key} lost a Creole/Spanish diacritic")


class TestTemplateRendersUnicode(unittest.TestCase):
    def _assert_image(self, result, size=None):
        img = Image.open(io.BytesIO(result.png_bytes))
        if size:
            self.assertEqual(img.size, size)
        # Non-blank: more than one colour present.
        self.assertGreater(len(set(list(img.convert("RGB").getdata())[::997])), 1)
        return img

    def test_longtail_templates_render_mixed_copy(self):
        from backend.media_engine.providers.phase2_templates import (
            TEMPLATES, render_template)

        for tid in TEMPLATES:
            kw = {}
            if tid in ("question_card", "question_binary"):
                kw = {"options": ["Studio 🔥 مرحبا", "Live שלום"]}
            if tid == "stat_card":
                kw = {"label": "of people quit 🔥", "support": HT,
                      "source": "Source: survey 🔥 مرحبا"}
            result = render_template(
                tid, text=("87%" if tid == "stat_card" else MIX),
                attribution="Ana 🔥 مرحبا", display_name="Ana 🔥 مرحبا",
                handle="@ana🔥مرحبا",
                engagement={"replies": 1, "reposts": 2, "likes": 3},
                watermark_text="@ana🔥مرحبا", subtext=ES, body=HT,
                kicker="UPDATE 🔥 مرحبا", **kw)
            self._assert_image(result, tuple(TEMPLATES[tid]["size"]))

    def test_ht_es_quote_carousel_story(self):
        from backend.media_engine.providers.phase2_templates import (
            render_template)

        for txt in (HT, ES):
            for tid in ("quote", "carousel_body", "story_9_16",
                        "mono_type", "bold_type", "x_post"):
                self._assert_image(render_template(
                    tid, text=txt, body=txt, attribution="Renée Ñoño"))

    def test_legacy_quote_and_twitter_mixed(self):
        from backend.media_engine.quote_templates import QUOTE_TEMPLATES
        from backend.media_engine.providers.renderer import PillowRenderer

        r = PillowRenderer()
        for tid in QUOTE_TEMPLATES:
            if tid.startswith("twitter"):
                res = r.render_twitter_style(
                    text=MIX, title=None, display_name="Ana 🔥 مرحبا",
                    handle="@ana🔥", template=tid, size=(1200, 675))
            else:
                res = r.render_quote_image(
                    text=MIX, attribution="Ana 🔥 مرحبا",
                    size=(1080, 1080), template=tid)
            self._assert_image(res)

    def test_basic_and_list_long_copy_fits(self):
        from backend.media_engine.providers.renderer import PillowRenderer

        r = PillowRenderer()
        long = (HT + " " + ES + " ") * 2
        self._assert_image(r.render_carousel_slide(
            title="A very long title 🔥 مرحبا " * 3, text=long,
            size=(1080, 1350)), (1080, 1350))
        self._assert_image(r.render_infographic(
            title="Long title 🔥 مرحبا " * 3, text=";".join([long] * 3),
            size=(1080, 1350)), (1080, 1350))
        self._assert_image(r.render_meme(
            top_text=MIX, bottom_text=ES, text=None, size=(1080, 1080)))
        img = self._assert_image(r.render_list_card(
            title="Five lessons 🔥", items=[long] * 5, size=(1080, 1350)),
            (1080, 1350))
        # Last item must end above the bottom pad: bottom rows are bg.
        bottom = [img.getpixel((x, 1340)) for x in range(0, 1080, 60)]
        self.assertTrue(all(px == (11, 15, 14) for px in bottom))

    def test_question_binary_contrast(self):
        from backend.media_engine.providers.phase2_templates import (
            BRASS, EMERALD, INK, WHITE)
        from backend.media_engine.providers.render_common import (
            contrast_ratio)

        # The renderer picks INK on both default fills (was WHITE ~2:1).
        for fill in (EMERALD, BRASS):
            self.assertGreater(contrast_ratio(INK, fill),
                               contrast_ratio(WHITE, fill))
            self.assertGreaterEqual(contrast_ratio(INK, fill), 4.5)


class TestCaptionUnicode(unittest.TestCase):
    def test_ass_keeps_rtl_strips_emoji_and_tags(self):
        from backend.captions.ass_templates import sanitize_caption_text

        self.assertEqual(
            sanitize_caption_text("Great 🔥 مرحبا שלום hello"),
            "Great مرحبا שלום hello")
        self.assertEqual(sanitize_caption_text(HT), HT)
        self.assertEqual(sanitize_caption_text(ES), ES)
        # ASS override injection is neutralised.
        out = sanitize_caption_text(r"{\pos(0,0)}hi")
        self.assertNotIn("{", out)
        self.assertNotIn("\\", out)

    def test_ass_events_carry_ht_es_and_rtl(self):
        from backend.captions.ass_templates import build_ass, get_template
        from backend.captions.models import Word

        for key in ("hormozi_observed", "clean_lower", "bold_pop"):
            for txt in (HT, ES, "Great 🔥 مرحبا hello"):
                words = [Word(text=w, start=i * 0.5, end=i * 0.5 + 0.45)
                         for i, w in enumerate(txt.split())]
                subs, _ = build_ass(words, get_template(key),
                                    width=720, height=1280)
                joined = " ".join(e.text for e in subs.events)
                self.assertNotIn("🔥", joined)
                if "مرحبا" in txt and key == "clean_lower":
                    self.assertIn("مرحبا", joined)  # RTL kept for libass
                if txt is HT and key == "clean_lower":
                    self.assertIn("òganizasyon", joined)

    def test_gradient_block_strips_tofu_words(self):
        from backend.captions.ass_templates import get_template
        from backend.captions.gradient import render_caption_block

        block = render_caption_block(
            ["Mèsi", "🔥", "مرحبا", "kè"], get_template("bold_pop"), None,
            width=720, height=1280)
        self.assertGreater(block.width, 1)
        empty = render_caption_block(
            ["🔥", "مرحبا"], get_template("bold_pop"), None,
            width=720, height=1280)
        self.assertEqual((empty.width, empty.height), (1, 1))

    def test_watermark_filter_sanitized(self):
        from backend.captions.burn import watermark_filter
        from backend.captions.models import CaptionStyle

        style = CaptionStyle(watermark_enabled=True,
                             watermark_text="@ana🔥مرحبا")
        vf = watermark_filter(style, 720)
        self.assertIsNotNone(vf)
        self.assertIn("@ana", vf)
        self.assertNotIn("🔥", vf)
        self.assertNotIn("مرحبا", vf)


if __name__ == "__main__":
    unittest.main()
