"""Wave 118: Wave 111 residuals.

paint-mv/stick-toon caption gaps at shot boundaries, documentary
"3 .8" split-decimal spacing, single very long caption word overflow,
headline/border-only frames passing the pixel visual gate, vox
torn-paper placeholder look, big-number spelled-out numbers.
"""
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw, ImageFont

BEATS = [
    "Your brain rewires itself every single day you practice.",
    "Small reps beat big motivation, every time.",
    "Miss once and it is an accident. Miss twice and it is a habit.",
    "Twenty one days of tiny wins changes who you are.",
]
LONG_WORD = "antidisestablishmentarianism"  # 28 chars


def _words(text, step=0.3):
    return [SimpleNamespace(text=w, start=i * step, end=i * step + 0.25,
                            probability=1.0)
            for i, w in enumerate(text.split())]


def _build_html(key, beats=BEATS, title="Rewire Your Brain"):
    from backend.video_pipeline.motion_design import (
        build_motion_script_html, plan_autonomous_script)
    tmp = tempfile.mkdtemp()
    result = build_motion_script_html(key, beats, tmp, title=title)
    html = Path(result["index_html"]).read_text(encoding="utf-8")
    plan = plan_autonomous_script(key, beats, title=title)["plan"]
    return html, plan


class PaintStickCaptionGapTests(unittest.TestCase):
    def test_paint_lyric_holds_to_boundary_then_crossfades(self):
        html, plan = _build_html("paint-mv")
        slot = plan["slot"]
        # Lyric lives in its own overlay (not the 0.6s scene fade):
        # shot 1 lyric fade-out starts no earlier than the boundary,
        # shot 2 lyric fade-in starts no later than the boundary, so
        # no instant is captionless.
        out = re.search(
            r'tl\.to\("#s1lyr", \{opacity: 0, duration: [\d.]+\}, ([\d.]+)\)',
            html)
        self.assertIsNotNone(out, "paint lyric overlay fade-out missing")
        self.assertGreaterEqual(float(out.group(1)), slot - 0.01)
        inn = re.search(
            r'tl\.to\("#s2lyr", \{opacity: 1, duration: [\d.]+\}, ([\d.]+)\)',
            html)
        self.assertIsNotNone(inn, "paint lyric overlay fade-in missing")
        self.assertLessEqual(float(inn.group(1)), slot + 0.01)
        # Chapter paper must not cover lyrics: chapters are emitted
        # before shots in DOM order.
        self.assertLess(html.index('id="ch2"'), html.index('id="s1lyr"'))

    def test_stick_caption_holds_to_boundary(self):
        html, plan = _build_html("stick-toon")
        slot = plan["slot"]
        out = re.search(
            r'tl\.to\("#c1", \{opacity: 0[^}]*\}, ([\d.]+)\)', html)
        self.assertIsNotNone(out)
        self.assertGreaterEqual(float(out.group(1)), slot - 0.01)
        inn = re.search(
            r'tl\.fromTo\("#c2",.*?\{opacity: 1[^}]*\}, ([\d.]+)\)',
            html, re.S)
        self.assertIsNotNone(inn)
        self.assertLessEqual(float(inn.group(1)), slot + 0.01)


class SplitDecimalCaptionTests(unittest.TestCase):
    def test_split_decimal_merges_in_grouping_and_ass(self):
        from backend.captions.ass_templates import (
            TEMPLATES, build_ass, group_words)
        tpl = TEMPLATES["documentary_lower"]
        words = _words("Earth is 3 .8 billion years old")
        groups = group_words(words, max_words=tpl.max_words,
                             max_chars=tpl.max_chars)
        self.assertIn("3.8", " ".join(g.text for g in groups))
        self.assertNotIn("3 .8", " ".join(g.text for g in groups))
        subs, _ = build_ass(words, tpl, width=1080, height=1920)
        texts = [e.text for e in subs.events]
        self.assertTrue(any("3.8" in t for t in texts), texts)
        self.assertFalse(any("3 .8" in t for t in texts), texts)

    def test_other_split_tokens_merge(self):
        from backend.captions.ass_templates import group_words
        cases = [
            ("It costs $ 5 today", "$5"),
            ("Only 5 % finish", "5%"),
            ("Over 1 ,000 people came", "1,000"),
            ("Wait . . . really", "Wait..."),
        ]
        for text, want in cases:
            with self.subTest(text=text):
                joined = " ".join(
                    g.text for g in group_words(_words(text),
                                                max_words=8, max_chars=42))
                self.assertIn(want, joined)

    def test_sentence_period_before_number_not_merged(self):
        from backend.captions.ass_templates import group_words
        # "Chapter 3. 8 people arrived" — a real sentence break (long
        # pause) must not become "3.8".
        words = _words("Chapter 3. 8 people arrived")
        words[2].start, words[2].end = 1.2, 1.45  # 0.65s pause
        words[3].start, words[3].end = 1.5, 1.75
        words[4].start, words[4].end = 1.8, 2.05
        joined = " ".join(g.text for g in group_words(
            words, max_words=8, max_chars=42))
        self.assertNotIn("3.8", joined)


class LongCaptionWordTests(unittest.TestCase):
    def test_ass_long_word_shrinks_to_fit(self):
        from backend.captions.ass_templates import TEMPLATES, build_ass
        tpl = TEMPLATES["hormozi_classic"]
        subs, _ = build_ass(_words(LONG_WORD), tpl,
                            width=1080, height=1920)
        text = subs.events[0].text
        m = re.search(r"\\fs(\d+)", text)
        self.assertIsNotNone(m, f"no font shrink in {text!r}")
        base = round(1920 * tpl.size_ratio)
        self.assertLess(int(m.group(1)), base)
        font = ImageFont.truetype(str(tpl.font_path), int(m.group(1)))
        self.assertLessEqual(font.getlength(LONG_WORD.upper()), 1080 - 116)

    def test_ass_extreme_word_wraps_at_shrink_floor(self):
        from backend.captions.ass_templates import TEMPLATES, build_ass
        tpl = TEMPLATES["hormozi_classic"]
        subs, _ = build_ass(_words("x" * 70), tpl,
                            width=1080, height=1920)
        text = subs.events[0].text
        self.assertIn("\\N", text)
        for chunk in text.replace("{\\fs", " ").split("\\N"):
            clean = re.sub(r"[^X]", "", chunk.upper())
            if clean:
                m = re.search(r"\\fs(\d+)", text)
                font = ImageFont.truetype(str(tpl.font_path),
                                          int(m.group(1)))
                self.assertLessEqual(font.getlength(clean), 1080 - 116)

    def test_gradient_block_long_word_fits_frame(self):
        from backend.captions.ass_templates import TEMPLATES
        from backend.captions.gradient import render_caption_block
        block = render_caption_block(
            [LONG_WORD.upper()], TEMPLATES["hormozi_classic"], None,
            width=1080, height=1920)
        self.assertLessEqual(block.width, 1080)
        self.assertGreaterEqual(block.x, 0)

    def test_paint_and_stick_long_word_shrinks(self):
        beats = [f"Say {LONG_WORD} out loud today.",
                 "Small reps beat big motivation, every time."]
        html, _ = _build_html("paint-mv", beats)
        sizes = [int(s) for s in re.findall(
            r'id="s\dlyr".*?font-size="(\d+)"', html, re.S)]
        self.assertTrue(sizes and min(sizes) < 54, sizes)
        html, _ = _build_html("stick-toon", beats)
        sizes = [int(s) for s in re.findall(
            r'id="c\d" style="[^"]*font-size:(\d+)px', html)]
        self.assertTrue(sizes and min(sizes) < 76, sizes)

    def test_vox_subtitle_long_word_shrinks(self):
        # 42 chars: at SUB_FS=52 the word alone measures >940px.
        beats = [f"Say {LONG_WORD}{'x' * 14} out loud today now.",
                 "Small reps beat big motivation, every time you show up."]
        html, _ = _build_html("vox-explainer", beats)
        sizes = [int(s) for s in re.findall(r'font-size="(\d+)"', html)]
        self.assertTrue(sizes and min(sizes) < 52, sizes)


def _synth(kind):
    im = Image.new("RGB", (540, 960), (12, 12, 16))
    d = ImageDraw.Draw(im)
    font_path = (Path(__file__).resolve().parents[2] / "motion-design"
                 / "engine" / "_shared" / "Poppins-Bold.ttf")
    font = ImageFont.truetype(str(font_path), 54)
    if kind == "headline":
        d.text((40, 80), "YOUR BRAIN", font=font, fill=(245, 245, 245))
        d.text((40, 150), "REWIRES DAILY", font=font, fill=(245, 200, 60))
    elif kind == "headline3":
        for i, t in enumerate(["YOUR BRAIN", "REWIRES ITSELF", "EVERY DAY"]):
            d.text((40, 60 + i * 70), t, font=font, fill=(245, 245, 245))
    elif kind == "border":
        d.rectangle([8, 8, 532, 952], outline=(240, 200, 60), width=10)
    elif kind == "border-headline":
        d.rectangle([8, 8, 532, 952], outline=(240, 200, 60), width=8)
        d.text((40, 80), "YOUR BRAIN REWIRES", font=font,
               fill=(245, 245, 245))
    elif kind == "pill":
        d.rounded_rectangle([70, 260, 470, 340], 40, fill=(30, 90, 140))
        d.text((110, 280), "3.8 BILLION", font=font, fill=(255, 255, 255))
    elif kind == "visual":
        for i in range(12):
            d.ellipse([40 + i * 35, 120 + i * 22, 140 + i * 35,
                       220 + i * 22], fill=(200, 80 + i * 10, 60))
    d.rectangle([60, 760, 480, 800], fill=(240, 240, 240))  # caption
    return im


class HeadlineBorderGateTests(unittest.TestCase):
    def test_headline_border_pill_only_frames_fail(self):
        from backend.content_qa import check_caption_only_video
        for kind in ("headline", "headline3", "border",
                     "border-headline", "pill"):
            with self.subTest(kind=kind):
                frames = [_synth(kind)] * 3
                self.assertFalse(
                    check_caption_only_video(frames)["passed"], kind)

    def test_real_visual_still_passes(self):
        from backend.content_qa import check_caption_only_video
        frames = [_synth("visual")] * 3
        self.assertTrue(check_caption_only_video(frames)["passed"])

    def test_analyze_frame_headline_border_not_visual(self):
        from backend.video_pipeline.visuals import analyze_frame
        with tempfile.TemporaryDirectory() as tmp:
            for kind in ("headline", "border", "border-headline", "pill"):
                p = Path(tmp) / f"{kind}.png"
                _synth(kind).save(p)
                self.assertFalse(analyze_frame(p)["has_visual"], kind)
            p = Path(tmp) / "visual.png"
            _synth("visual").save(p)
            self.assertTrue(analyze_frame(p)["has_visual"])


class VoxPlaceholderTests(unittest.TestCase):
    def test_vox_card_covers_scraps_and_carries_motif(self):
        html, _ = _build_html("vox-explainer")
        # Card is sized to cover the coded torn-paper scraps behind it
        # (dark scrap bottom ~1320) and carries a coded motif, so no
        # empty dark rectangle peeks out as a placeholder.
        self.assertIn("vox-motif", html)
        m = re.search(r'id="card1".*?top:(\d+)px;width:(\d+)px;'
                      r'[^"]*min-height:(\d+)px', html, re.S)
        self.assertIsNotNone(m, "vox card sizing missing")
        top, _w, min_h = (int(m.group(i)) for i in (1, 2, 3))
        self.assertGreaterEqual(top + min_h, 1340)

    def test_vox_template_scrap_is_patterned_not_empty(self):
        html, _ = _build_html("vox-explainer")
        self.assertIn("vox-scrap-pattern", html)


class BigNumberSpelledTests(unittest.TestCase):
    def _plan(self, beats, title="T"):
        from backend.video_pipeline.motion_design import (
            plan_autonomous_script)
        return plan_autonomous_script("big-number", beats,
                                      title=title)["plan"]

    def test_twenty_one_days(self):
        plan = self._plan(BEATS, title="Rewire Your Brain")
        self.assertEqual(plan["source"], "beat-stat")
        self.assertEqual(plan["target"], 21)
        self.assertEqual(plan["label"], "DAYS")

    def test_spelled_scales_and_percent(self):
        cases = [
            (["Three point eight billion years of history."], 3_800_000_000),
            (["Fifty percent of people quit in week one."], 50),
            (["One hundred twenty thousand followers and counting."],
             120_000),
            (["Seven ways to start again today."], 7),
            (["A hundred days of small reps changes you."], 100),
            (["Twenty-one days of tiny wins."], 21),
        ]
        for beats, target in cases:
            with self.subTest(beats=beats):
                plan = self._plan(beats)
                self.assertEqual(plan["source"], "beat-stat", plan)
                self.assertEqual(plan["target"], target, plan)

    def test_percent_label(self):
        plan = self._plan(["Fifty percent of people quit."])
        self.assertEqual(plan["label"], "PEOPLE %")

    def test_pronoun_one_is_not_a_stat(self):
        plan = self._plan(["One idea per beat, every single day.",
                           "Small habits compound over time."],
                          title="Discipline")
        self.assertEqual(plan["source"], "beat-count")

    def test_first_stated_stat_wins_across_forms(self):
        plan = self._plan(["Seven ways in, then 43% finish the job."])
        self.assertEqual(plan["target"], 7)
        plan = self._plan(["Only 43% finish, seven ways or not."])
        self.assertEqual(plan["target"], 43)

    def test_spanish_and_creole_spelled(self):
        plan = self._plan(["Treinta y cinco días de práctica diaria."])
        self.assertEqual(plan["target"], 35, plan)
        plan = self._plan(["Trant jou pratik chak maten."])
        self.assertEqual(plan["target"], 30, plan)


if __name__ == "__main__":
    unittest.main()
