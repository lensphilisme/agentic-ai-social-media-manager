"""Wave 74 — adversarial content-quality corpus.

Every bad case must HARD-fail its gate with a specific reason; every
good control must pass (false-positive check). Corpus covers:
title-only / echo-body / near-duplicate-body carousels, caption-only
video (incl. corner-logo and smooth-gradient escapes), blank/flat/
static frames, unreadable captions (fast, long, low-contrast,
broken-timing, overlapping, letterless), duplicate/near-duplicate
posts (incl. zero-width and accent-drop dodges), hook-bait mismatch,
ES/HT judge cases, overlong/empty/emoji-only text, and wrong-language
copy. Plus skill-injection fail-closed spot checks per picker
template with a prompt-capturing fake provider.
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/w74_test.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest

from PIL import Image, ImageDraw

from backend.content_qa import (
    caption_readability_gate,
    check_caption_only_video,
    check_caption_readability,
    check_duplicate_content,
    check_frames,
    check_language_match,
    check_slide_bodies,
    run_content_qa,
    text_substance,
)
from backend.orchestrator.judge import score_carousel, score_draft

GOOD_EN = (
    "Why does the Moon drift 3.8 cm from Earth every year?\n"
    "Laser reflectors left in 1969 measure it from Houston. "
    "Tides steal spin and push the Moon outward, 3.8 cm yearly.")
GOOD_ES = (
    "¿Por qué tu dinero desaparece cada mes sin avisar?\n"
    "Los gastos pequeños de 5 dólares suman 150 al mes. "
    "Anota cada compra durante 7 días y revisa el total el domingo.")
GOOD_HT = (
    "Poukisa lajan ou disparèt chak mwa san avèti ou?\n"
    "Ti depans 5 dola yo fè 150 dola chak mwa. "
    "Ekri chak acha pandan 7 jou epi tcheke total la dimanch.")


def _carousel(bodies, cover_body=None, end_body=None, end_heading="Save this guide"):
    slides = [{
        "role": "cover",
        "heading": "Why your savings keep shrinking fast",
        "body": cover_body or (
            "Banks paid 0.01 percent in 2024 while prices "
            "rose 3 percent that year."),
    }]
    for heading, body in bodies:
        slides.append({"role": "body", "heading": heading, "body": body})
    slides.append({
        "role": "end", "heading": end_heading,
        "body": end_body or "Save this guide for your next payday money review."})
    return slides


GOOD_BODIES = [
    ("Track every dollar weekly",
     "Write down each purchase for 7 days and total the small leaks."),
    ("Automate the transfer",
     "Move 50 dollars to savings on payday before you spend anything."),
]


def _frame(draw=None, bg=(10, 10, 20)):
    img = Image.new("RGB", (270, 480), bg)
    if draw:
        draw(ImageDraw.Draw(img))
    return img


def _caption_rect(d):
    d.rectangle([20, 380, 250, 430], fill=(255, 255, 255))


def _moving_frames():
    frames = []
    for cx in (70, 135, 200):
        def draw(d, cx=cx):
            d.ellipse([cx - 55, 60, cx + 55, 170], fill=(240, 220, 120))
            d.rectangle([30, 230, 240, 260], fill=(80, 160, 220))
            _caption_rect(d)
        frames.append(_frame(draw))
    return frames


def _gradient_frame():
    img = Image.new("RGB", (270, 480))
    px = img.load()
    for y in range(480):
        for x in range(270):
            px[x, y] = (x * 255 // 270, y * 255 // 480, 128)
    return img


class JudgeTextCorpusTests(unittest.TestCase):
    def assert_hard_fail(self, result, needle):
        self.assertFalse(result["passed"], result)
        self.assertTrue(
            any(needle.lower() in r.lower() for r in result["reasons"]),
            f"{needle!r} not in {result['reasons']}")

    def test_bad_text_hard_fails(self):
        cases = [
            ("empty", "", "empty"),
            ("whitespace", "   \n\n  ", "empty"),
            ("emoji-only", "🔥🔥🔥 ✨✨✨ 🚀🚀🚀 💯💯💯 🎉🎉🎉", "substantive"),
            ("hashtag-only", "#space #moon #nasa #science #facts #wow",
             "substantive"),
            ("punct-only", "!!! ??? ... --- *** ### @@@ $$$ %%%",
             "substantive"),
            ("url-only", "https://example.com/some/very/long/path/here",
             "substantive"),
            ("numbers-only", "12345 67890 12345 67890 12345 67890",
             "substantive"),
            ("repeat-word", "buy " * 12, "substantive"),
            ("overlong", GOOD_EN + " " + (
                "The tide gauge at Galveston recorded 42 cm in 2024. " * 90),
             "far too long"),
            ("placeholder",
             "Why does [your topic] matter for you in 2026? "
             "Houston measured 3.8 cm of drift with lasers in 1969.",
             "placeholder"),
            ("hashtag-spam", GOOD_EN + " " + " ".join(
                f"#tag{i}" for i in range(12)), "hashtag spam"),
        ]
        for name, text, needle in cases:
            with self.subTest(case=name):
                self.assert_hard_fail(score_draft(text, topic="Moon"), needle)

    def test_hook_bait_hard_fails(self):
        entity = score_draft(
            "What did NASA hide about the Moon in 1969?\n"
            "Our soap removes grease in 30 seconds. Order 2 bars today "
            "and save 40 percent at checkout this week.", topic="Moon")
        self.assert_hard_fail(entity, "hook-bait")
        promise = score_draft(
            "7 ways to save money on groceries this week\n"
            "Buy rice in bulk at the market. That is the whole list, "
            "plus one coupon trick from 2024.", topic="groceries")
        self.assert_hard_fail(promise, "hook-bait")

    def test_good_controls_pass(self):
        for name, text, topic in [
                ("en", GOOD_EN, "Moon drift"),
                ("es", GOOD_ES, "dinero"),
                ("ht", GOOD_HT, "lajan")]:
            with self.subTest(case=name):
                result = score_draft(text, topic=topic)
                self.assertTrue(result["passed"], result)
        delivered = score_draft(
            "3 ways to save money on groceries\n"
            "1. Buy rice in bulk and save money weekly.\n"
            "2. Plan groceries around one market list.\n"
            "3. Freeze leftovers so groceries last longer.",
            topic="groceries")
        self.assertTrue(delivered["passed"], delivered)
        # Short-but-real copy is substantive.
        self.assertTrue(text_substance("Save this guide.")["passed"])

    def test_es_ht_greeting_hooks_capped(self):
        for text in ("Hola a todos, ¿sabían que la Luna se aleja 3,8 cm?",
                     "Bonjou tout moun, èske nou konnen Lalin nan deplase?"):
            result = score_draft(text + "\n" + GOOD_EN.split("\n", 1)[1])
            self.assertEqual(result["checks"]["hook_score"], 5, result)

    def test_wrong_language_hard_fails(self):
        es_in_en = score_draft(
            "¿Por qué la Luna se aleja de la Tierra cada año? Los "
            "reflectores que dejaron en 1969 lo miden desde Houston "
            "con láseres cada noche.", language="en")
        self.assert_hard_fail(es_in_en, "wrong language")
        en_in_es = score_draft(GOOD_EN, language="es")
        self.assert_hard_fail(en_in_es, "wrong language")
        ht_in_en = score_draft(GOOD_HT, language="en")
        self.assert_hard_fail(ht_in_en, "wrong language")
        # Correct language and inconclusive short copy pass the gate.
        self.assertTrue(score_draft(GOOD_ES, language="es")["passed"])
        self.assertTrue(score_draft(GOOD_HT, language="ht")["passed"])
        self.assertTrue(
            check_language_match("Moon drift yearly.", "es")["passed"])
        fr_in_ht = check_language_match(
            "Pourquoi la Lune s'éloigne de la Terre chaque année ? "
            "Les réflecteurs laissés en 1969 le mesurent depuis "
            "Houston avec des lasers.", "ht")
        self.assertFalse(fr_in_ht["passed"], fr_in_ht)


class CarouselCorpusTests(unittest.TestCase):
    def assert_carousel_fail(self, slides, needle):
        result = score_carousel(slides, topic="savings")
        self.assertFalse(result["passed"], result)
        self.assertTrue(
            any(needle.lower() in r.lower() for r in result["reasons"]),
            f"{needle!r} not in {result['reasons']}")

    def test_bad_carousels_hard_fail(self):
        self.assert_carousel_fail(_carousel(
            [("Track every dollar weekly", ""),
             ("Automate the transfer now", "")]), "title-only")
        self.assert_carousel_fail(_carousel(
            [("Track every dollar weekly", "Track every dollar weekly"),
             ("Automate the transfer now", "Automate the transfer now")]),
            "repeats the heading")
        self.assert_carousel_fail(_carousel(
            [("Track every dollar weekly",
              "Track every dollar weekly, yes really do it"),
             ("Automate the transfer now",
              "Automate the transfer now, it matters a lot")]), "echo body")
        self.assert_carousel_fail(_carousel(
            [("Track every dollar weekly",
              "Write down each purchase for 7 days and total the leaks today."),
             ("Automate the transfer",
              "Write down each purchase for 7 days and total the leaks now.")]),
            "near-duplicates")
        self.assert_carousel_fail(_carousel(
            [("Track every dollar weekly", "Do it now please."),
             ("Automate the transfer", "Move 50 dollars on payday first.")]),
            "no real body")
        self.assert_carousel_fail(_carousel(GOOD_BODIES)[:-1], "no end slide")
        self.assert_carousel_fail(_carousel(
            GOOD_BODIES,
            end_body="Save this guide and share it with a friend today please."),
            "asks")
        self.assert_carousel_fail(_carousel(
            GOOD_BODIES, end_heading="That is the whole guide",
            end_body="That is everything for your payday money review today."),
            "no clear call to action")

    def test_good_carousels_pass(self):
        result = score_carousel(_carousel(GOOD_BODIES), topic="savings")
        self.assertTrue(result["passed"], result)
        es = [
            {"role": "cover", "heading": "Por qué tu dinero desaparece siempre",
             "body": "Los bancos pagaron 0,01 por ciento en 2024 y los "
                     "precios subieron 3 por ciento."},
            {"role": "body", "heading": "Anota cada gasto semanal",
             "body": "Escribe cada compra durante 7 días y suma las fugas "
                     "pequeñas del mes."},
            {"role": "body", "heading": "Automatiza la transferencia",
             "body": "Mueve 50 dólares a ahorros el día de pago antes de "
                     "gastar nada."},
            {"role": "end", "heading": "Guarda esta guía",
             "body": "Guarda esta guía para tu próxima revisión de dinero "
                     "del mes."},
        ]
        result = score_carousel(es, topic="dinero", language="es")
        self.assertTrue(result["passed"], result)
        # Summary repeating steps is by design, not a duplicate body.
        slides = _carousel(GOOD_BODIES)
        slides.insert(-1, {"role": "summary", "heading": "The short version",
                           "body": GOOD_BODIES[0][1]})
        self.assertTrue(check_slide_bodies(slides)["passed"])


class FrameCorpusTests(unittest.TestCase):
    def test_bad_frames_hard_fail(self):
        blank = _frame()
        self.assertFalse(check_frames([blank] * 3)["passed"])
        gradient = _gradient_frame()
        flat = check_frames([gradient] * 3)
        self.assertFalse(flat["passed"], flat)
        self.assertTrue(flat["flat_indices"])
        caption_only = _frame(_caption_rect)
        self.assertFalse(
            check_caption_only_video([caption_only] * 3)["passed"])
        logo = _frame(lambda d: (
            _caption_rect(d), d.rectangle([0, 0, 30, 30], fill=(255, 0, 0))))
        self.assertFalse(check_caption_only_video([logo] * 3)["passed"])
        self.assertFalse(check_caption_only_video(
            _moving_frames(), has_visual_track=False)["passed"])
        self.assertFalse(check_caption_only_video([])["passed"])
        static = _moving_frames()[0]
        qa = run_content_qa(frames=[static, static.copy(), static.copy()])
        self.assertFalse(qa["passed"], qa)
        self.assertTrue(any("static" in f.lower() for f in qa["hard_fails"]))

    def test_good_frames_pass(self):
        frames = _moving_frames()
        self.assertTrue(check_frames(frames)["passed"])
        self.assertTrue(check_caption_only_video(frames)["passed"])
        qa = run_content_qa(frames=frames, has_visual_track=True)
        self.assertTrue(qa["passed"], qa)


class CaptionCorpusTests(unittest.TestCase):
    GOOD_CUES = [
        {"text": "The Moon drifts away", "start": 0.0, "end": 2.0},
        {"text": "3.8 cm every year", "start": 2.0, "end": 4.0},
        {"text": "measured from Houston", "start": 4.0, "end": 6.0},
    ]

    def test_bad_captions_hard_fail(self):
        cases = [
            ("fast", [{"text": "This caption flashes past far too quickly",
                       "start": 0, "end": 1}], "chars/sec"),
            ("long-line", [{"text": "x" * 50, "start": 0, "end": 5}],
             "line of"),
            ("zero-duration", [{"text": "No time to read this",
                                "start": 1, "end": 1}], "duration"),
            ("negative-duration", [{"text": "Backwards in time here",
                                    "start": 5, "end": 2}], "duration"),
            ("missing-duration", [{"text": "Unknown timing entirely"}],
             "duration"),
            ("emoji-cue", [{"text": "🔥🔥🔥🔥🔥🔥", "start": 0, "end": 2}],
             "no letters"),
            ("overlap", [
                {"text": "First caption line", "start": 0, "end": 3},
                {"text": "Second caption same time", "start": 0, "end": 3}],
             "overlap"),
            ("empty", [], "no caption cues"),
        ]
        for name, cues, needle in cases:
            with self.subTest(case=name):
                result = check_caption_readability(cues)
                self.assertFalse(result["passed"], result)
                self.assertTrue(any(
                    needle in r.lower() for r in result["reasons"]),
                    result["reasons"])
        low_contrast = check_caption_readability(
            self.GOOD_CUES, fg="#777777", bg="#888888")
        self.assertFalse(low_contrast["passed"])
        # Render gate: egregious classes hard-fail, not warn.
        for cues in (cases[2][1], cases[5][1], cases[6][1]):
            self.assertTrue(caption_readability_gate(cues)["hard_fail"])
        self.assertTrue(caption_readability_gate(
            self.GOOD_CUES, fg="#777777", bg="#888888")["hard_fail"])
        # Judge: egregious captions hard-fail the draft.
        judged = score_draft(GOOD_EN, topic="Moon",
                             caption_cues=cases[6][1])
        self.assertFalse(judged["passed"], judged)

    def test_good_captions_pass(self):
        self.assertTrue(
            check_caption_readability(self.GOOD_CUES)["passed"])
        gate = caption_readability_gate(self.GOOD_CUES)
        self.assertEqual(gate["verdict"], "pass", gate)
        judged = score_draft(GOOD_EN, topic="Moon",
                             caption_cues=self.GOOD_CUES)
        self.assertTrue(judged["passed"], judged)


class DuplicateCorpusTests(unittest.TestCase):
    ORIGINAL = ("The Moon drifts 3.8 cm from Earth every year because "
                "tides steal spin from the planet slowly.")

    def test_duplicates_held(self):
        variants = [
            self.ORIGINAL,
            self.ORIGINAL + " #space #moon #nasa",
            " ".join(reversed(self.ORIGINAL.split())),
            "".join(c + "\u200b" if c.isalpha() else c
                    for c in self.ORIGINAL),
            self.ORIGINAL + " Please like and subscribe for more "
                            "amazing content every single day friends.",
            "La Luna se aleja 3,8 cm de la Tierra cada año porque las "
            "mareas roban giro al planeta lentamente.",
        ]
        for variant in variants[:-1]:
            result = check_duplicate_content(variant, [self.ORIGINAL])
            self.assertEqual(result["action"], "hold", result)
        accented = ("Los hábitos pequeños de ahorro cambian tu dinero "
                    "cada mes sin esfuerzo extra.")
        dropped = ("Los habitos pequenos de ahorro cambian tu dinero "
                   "cada mes sin esfuerzo extra.")
        self.assertEqual(
            check_duplicate_content(dropped, [accented])["action"], "hold")
        judged = score_draft(
            self.ORIGINAL + "\nLaser reflectors in Houston measured "
            "3.8 cm of drift in 2024.",
            recent_posts=[{"id": 7, "text": self.ORIGINAL +
                           "\nLaser reflectors in Houston measured "
                           "3.8 cm of drift in 2024."}])
        self.assertFalse(judged["passed"], judged)

    def test_distinct_posts_not_held(self):
        other = ("Galveston tide gauges recorded 42 cm of storm surge "
                 "during the hurricane last September.")
        self.assertEqual(
            check_duplicate_content(other, [self.ORIGINAL])["action"], "ok")
        synonym = ("The Moon moves 3.8 cm away from Earth each year "
                   "since tides take spin from the planet gradually.")
        self.assertNotEqual(
            check_duplicate_content(synonym, [self.ORIGINAL])["action"],
            "hold")


class SkillInjectionSpotCheckTests(unittest.TestCase):
    def test_every_picker_template_injects_skill_into_provider_prompt(self):
        from backend.skill_injection import inject_into_prompt
        from backend.template_catalog import picker_families

        class FakeProvider:
            def __init__(self):
                self.prompts = []

            def generate(self, prompt):
                self.prompts.append(prompt)
                return "ok"

        provider = FakeProvider()
        count = 0
        for family in picker_families():
            for template in family["templates"]:
                prompt, block = inject_into_prompt(
                    "Write the thing.", template_id=template["id"],
                    family=family["id"])
                provider.generate(prompt)
                self.assertIn(block.marker, provider.prompts[-1])
                self.assertGreater(len(block.text), 50, template["id"])
                count += 1
        self.assertGreaterEqual(count, 50)

    def test_fail_closed(self):
        from backend.skill_injection import (
            SkillInjectionError, inject_into_prompt, require_skill,
            resolve_skill)

        with self.assertRaises(SkillInjectionError):
            resolve_skill(template_id="no_such_template_xyz")
        with self.assertRaises(SkillInjectionError):
            resolve_skill(purpose="no_such_purpose_xyz")
        block = resolve_skill(template_id="carousel_cover")
        with self.assertRaises(SkillInjectionError):
            require_skill("prompt with the skill stripped out", block)
        # Wrong family for a template is refused, never swapped.
        with self.assertRaises(SkillInjectionError):
            inject_into_prompt("Write.", template_id="carousel_cover",
                               family="motion")


if __name__ == "__main__":
    unittest.main()
