"""Wave 20 content-quality round: judge calibration corpus expansion,
hook/caption quality, carousel/quote/story long-text + HT/ES stress,
motion script-builder quality, Three.js scene variety, gateway
prompt capture review. Templates/video/motion only."""
from __future__ import annotations

import unittest

from backend.content_qa import hook_strength
from backend.orchestrator.carousel import build_carousel, detect_carousel_language
from backend.orchestrator.carousel_hooks import build_cover_hook
from backend.orchestrator.judge import (
    HOOK_PASS_SCORE, _count_specifics, derive_topic_noun,
    score_carousel, score_draft,
)

ES_IDEAS = [
    {"heading": "Empieza pequeño",
     "body": "Elige una acción tan pequeña que parezca demasiado "
             "fácil y repítela a la misma hora cada día."},
    {"heading": "Únelo a tu café",
     "body": "Conecta el hábito nuevo con algo que ya haces cada "
             "mañana sin pensar en ello."},
]
HT_IDEAS = [
    {"heading": "Kòmanse piti",
     "body": "Chwazi yon aksyon ki tèlman piti li sanble twò fasil "
             "epi repete l menm lè chak jou."},
    {"heading": "Kole l ak kafe w",
     "body": "Konekte nouvo abitid la ak yon bagay ou deja fè chak "
             "maten san w pa panse."},
]


class JudgeCalibrationCorpusTests(unittest.TestCase):
    """Known good/bad in EN/ES/HT must not flip."""

    GOOD = [
        ("Why do 3 tiny habits beat your 2-hour routine?\n"
         "In Lisbon, Ana walked 5 minutes for 21 days.", "tiny habits"),
        ("¿Por qué 3 hábitos pequeños vencen tu rutina de 2 horas?\n"
         "En Madrid, Ana caminó 5 minutos durante 21 días.",
         "hábitos pequeños"),
        ("Poukisa 3 ti abitid bat woutin 2 èdtan ou a?\n"
         "Nan Pòtoprens, Ana mache 5 minit pandan 21 jou.",
         "ti abitid"),
    ]
    WEAK = [
        "Hey guys, did you know 7 habits change your energy in 21 days?\n"
        "In Lisbon, Ana walked 5 minutes.",
        "Hola a todos, ¿sabían que 7 hábitos cambian tu energía en 21 días?\n"
        "En Madrid, Ana caminó 5 minutos.",
        "Bonjou tout moun, èske nou konnen 7 abitid chanje enèji ou nan 21 jou?\n"
        "Nan Pòtoprens, Ana mache 5 minit.",
        "👋 Hey guys, welcome back to my channel!\n"
        "Today we talk about habits and routines for everyone.",
    ]

    def test_good_hooks_pass_all_languages(self):
        for text, topic in self.GOOD:
            out = score_draft(text, topic=topic)
            self.assertTrue(out["passed"], (text, out["reasons"]))
            self.assertGreaterEqual(out["checks"]["hook_score"],
                                    HOOK_PASS_SCORE)
            self.assertGreaterEqual(hook_strength(text)["score"], 70)

    def test_greeting_hooks_capped_all_languages(self):
        for text in self.WEAK:
            out = score_draft(text, topic="habits")
            self.assertEqual(out["checks"]["hook_score"], 5, text)
            self.assertEqual(hook_strength(text)["score"], 15, text)

    def test_unfilled_hook_template_hard_fails(self):
        out = score_draft(
            "Stop making this mistake with [your topic] — do [the fix] "
            "instead.\nIn Lisbon, Ana walked 5 minutes for 21 days "
            "and saved 40 dollars.", topic="mistake")
        self.assertFalse(out["passed"])
        self.assertFalse(out["checks"]["no_placeholders"])

    def test_topic_noun_unicode(self):
        self.assertEqual(derive_topic_noun("hábitos pequeños"),
                         "pequeños")
        self.assertIn(derive_topic_noun("pèdi pwa rapidman"),
                      ("rapidman", "pèdi"))

    def test_specifics_curly_quotes_and_accents(self):
        self.assertGreaterEqual(
            _count_specifics("Ana said “small steps win” in São "
                             "Paulo near Émile."), 3)

    def test_carousel_cta_spanish_creole(self):
        for topic, ideas in (("hábitos pequeños", ES_IDEAS),
                             ("ti abitid chak jou", HT_IDEAS)):
            carousel = build_carousel(topic=topic, ideas=ideas,
                                      style="educational")
            out = score_carousel(
                [s.to_dict() for s in carousel.slides], topic=topic)
            self.assertTrue(out["passed"], (topic, out["reasons"]))
            self.assertEqual(out["checks"]["end_cta_count"], 1)

    def test_carousel_two_asks_still_fail(self):
        carousel = build_carousel(topic="hábitos pequeños",
                                  ideas=ES_IDEAS, style="educational")
        slides = [s.to_dict() for s in carousel.slides]
        slides[-1]["heading"] = "Guarda y comparte esto."
        out = score_carousel(slides, topic="hábitos")
        self.assertFalse(out["passed"])
        self.assertEqual(out["checks"]["end_cta_count"], 2)


class HookCaptionQualityTests(unittest.TestCase):
    def test_classify_spanish_creole_hooks(self):
        from backend.hook_library import classify_hook
        cases = {
            "Deja de cometer este error con tu dinero": "mistake_warning",
            "Siete lecciones sobre ahorrar": "number_list",
            "Sispann fè erè sa a ak lajan ou": "mistake_warning",
            "7 leson sou ekonomize": "number_list",
            "Cómo ahorrar sin sufrir": "how_to",
            "Kijan pou w ekonomize": "how_to",
        }
        for hook, pattern in cases.items():
            self.assertEqual(classify_hook(hook), pattern, hook)

    def test_postprocess_unicode(self):
        from backend.content_engine.postprocess import (
            collapse_redundant_segments, strip_hashtags_from_text)
        self.assertEqual(
            strip_hashtags_from_text("Bon travay #Kreyòl #Ayiti2026"),
            "Bon travay")
        hook, _i, _b, _c = collapse_redundant_segments(
            hook="Start small today.", insight="",
            body="START SMALL TODAY. Then repeat it.", cta="")
        self.assertEqual(hook, "")

    def test_caption_prompt_asks_for_judge_rules(self):
        from backend.content_engine.models import ViralPostSpec
        from backend.content_engine.prompts import AgentStyle, build_prompt
        style = AgentStyle(
            name="A", description="", personality="", tone="",
            writing_style="", instructions="", hashtags_strategy="",
            permanent_hashtags=[], hashtag_bank=[], hashtags_per_post=3,
            engagement_style="", guardrails={}, caption_language="ht")
        spec = ViralPostSpec(topic="ti abitid")
        caption = build_prompt("caption", spec, style, max_chars=None)
        self.assertIn("First line is the hook", caption)
        self.assertIn("exactly ONE call to action", caption)
        self.assertIn("At most 8 hashtags", caption)
        carousel = build_prompt("carousel_post", spec, style,
                                max_chars=None)
        self.assertIn("5-10 word hook", carousel)
        self.assertIn("EXACTLY ONE call to action", carousel)


class CarouselQuoteStoryStressTests(unittest.TestCase):
    def test_cover_hook_unicode_and_language(self):
        self.assertIn("hábitos", build_cover_hook(
            "numbered", "hábitos pequeños", n=3, language="es"))
        self.assertNotIn("bitos tips", build_cover_hook(
            "numbered", "hábitos pequeños", n=3, language="es"))
        ht = build_cover_hook("save_promise", "ti abitid", n=3,
                              language="ht")
        self.assertTrue(ht.startswith("Sove sa"))

    def test_language_detection_and_localized_slides(self):
        self.assertEqual(detect_carousel_language(
            "hábitos pequeños que repites cada día con tu café"), "es")
        carousel = build_carousel(topic="hábitos pequeños",
                                  ideas=ES_IDEAS, style="general")
        headings = [s.heading for s in carousel.slides]
        self.assertIn("Por qué importa", headings)
        self.assertIn("Guarda esto para luego.", headings)
        self.assertNotIn("Why this matters", headings)

    def test_long_text_renders_truncate_visibly(self):
        from backend.media_engine.providers.phase2_templates import (
            _fit_block, render_template)
        from PIL import Image, ImageDraw
        long_ht = ("Disiplin se chwazi sa ou vle plis pase sa ou vle "
                   "kounye a, ankò e ankò, nan jou òdinè yo. ") * 12
        for tid in ("quote", "story_9_16", "story_headline",
                    "carousel_cover", "carousel_body", "carousel_end",
                    "question_card", "stat_card", "bold_type"):
            result = render_template(
                tid, text=long_ht, body=long_ht, subtext=long_ht,
                attribution="María José de la Concepción Fernández "
                            "de Córdoba y Martínez de Irujo",
                options=[long_ht[:100]] * 4, label="ETIQUETA LARGA",
                support=long_ht, source="Fuente: " + long_ht[:80],
                language="es")
            self.assertTrue(result.png_bytes.startswith(b"\x89PNG"), tid)
        img = Image.new("RGB", (1080, 1080))
        draw = ImageDraw.Draw(img)
        _font, lines = _fit_block(draw, long_ht, "sans", 44, 900, 300,
                                  min_size=32)
        self.assertTrue(lines[-1].endswith("..."))


class MotionBuilderQualityTests(unittest.TestCase):
    def test_keyword_quality_and_distinct(self):
        from backend.video_pipeline import motion_design as md
        spec = md.plan_autonomous_script("explode-view", [
            "This complicated explanation keeps going whatsoever today.",
            "Kòmanse jodi a, pa demen, epi kòmanse ankò demen."],
            title="T")
        keywords = [p["keyword"] for p in spec["phrases"]]
        self.assertNotIn("WHATSOEVER", keywords)
        ht = md.plan_autonomous_script("explode-view", [
            "Disiplin bat motivasyon chak jou.",
            "Kòmanse jodi a epi pa janm rate de fwa."],
            title="T")
        ht_keywords = [p["keyword"] for p in ht["phrases"]]
        self.assertEqual(len(ht_keywords), len(set(ht_keywords)))

    def test_big_number_decimal_multiplier_stat(self):
        from backend.video_pipeline import motion_design as md
        spec = md.plan_autonomous_script("big-number", [
            "In 2024 we had 3.5 million views and 12,000 followers."],
            title="Growth")
        self.assertEqual(spec["plan"]["target"], 3_500_000)
        self.assertEqual(spec["plan"]["label"], "VIEWS")
        self.assertNotIn("million", spec["plan"]["graph_labels"][-1])

    def test_phrase_cap_preserves_ending_and_flags_drop(self):
        from backend.video_pipeline import motion_design as md
        beats = [f"Beat {i} says something important about steady "
                 "daily progress and patience." for i in range(12)]
        beats.append("Save this and start today.")
        spec = md.plan_autonomous_script("mindsetvibrations", beats,
                                         title="T")
        self.assertGreater(spec["phrases_dropped"], 0)
        self.assertIn("Save", " ".join(spec["phrases"][-1]["words"]))

    def test_vox_short_beats_not_dead_air(self):
        from backend.video_pipeline import motion_design as md
        spec = md.plan_autonomous_script("vox-explainer", [
            "No shortcuts, no hacks, just reps.",
            "You don't need motivation.",
            "You need a system."], title="T")
        self.assertLess(spec["duration"], 20)


class ThreeJsVarietyTests(unittest.TestCase):
    CASES = [
        ("What if the Moon vanished?", "The Moon vanishes overnight.",
         "moon", "vanish"),
        ("What if money doubled?", "Coins rain from the sky.",
         "coin", "drop"),
        ("What if time stopped?", "Traffic stops mid street.",
         "car", "present"),
        ("What if gravity flipped?", "Gravity flips for one minute.",
         "earth", "flip"),
        ("What if ice melted?", "All ice melts in a week.",
         "ice", "melt"),
        ("What if the Sun exploded?", "The Sun bursts without warning.",
         "sun", "burst"),
        ("What if magnets ruled?", "Compasses spin forever.",
         "magnet", "wobble"),
        ("What if trees grew?", "Plants die within weeks.",
         "tree", "shrink"),
    ]

    def test_topic_carry_and_morphology(self):
        from backend.video_pipeline.threejs.spec import build_scene_spec
        for topic, beat, obj, effect in self.CASES:
            spec = build_scene_spec(topic=topic, beat=beat,
                                    template_key="zack-d-style",
                                    scene_index=1)
            self.assertEqual(spec["key_object"], obj, beat)
            self.assertEqual(spec["effect"], effect, beat)

    def test_locations_variety(self):
        from backend.video_pipeline.threejs.spec import build_scene_spec
        settings = set()
        for topic in ("What if the Moon vanished?",
                      "What if money doubled?",
                      "What if trees grew overnight?",
                      "What if the Sun exploded?"):
            for i in range(4):
                settings.add(build_scene_spec(
                    topic=topic, beat="Something changes.",
                    template_key="zack-d-style",
                    scene_index=i)["setting"])
        self.assertTrue({"coast", "city", "garden", "space",
                         "teal_studio"} <= settings)


class GatewayPromptCaptureTests(unittest.TestCase):
    def test_video_template_prompts_are_still_scoped(self):
        from backend.video_pipeline.video_templates import VIDEO_TEMPLATES
        from backend.video_pipeline.visuals import gateway_image_prompt
        for key, template in VIDEO_TEMPLATES.items():
            prompt = gateway_image_prompt(
                topic="What if the Moon vanished?",
                sentence="Tides collapse at night.", template_key=key)
            self.assertIn("ONE STILL FRAME", prompt, key)
            self.assertIn("no text", prompt.lower(), key)
            # Full skill, never truncated.
            self.assertIn(template.prompt_block, prompt, key)
        none_prompt = gateway_image_prompt(
            topic="x", sentence="y", template_key=None)
        self.assertNotIn("Follow this template skill exactly",
                         none_prompt)

    def test_motion_art_prompts_continuity_and_framing(self):
        from backend.video_pipeline.motion_design import (
            colored_pencil_illustration_prompt, storyboard_panel_prompt)
        pencil = colored_pencil_illustration_prompt(
            "Ana plants a seed.", "Tiny", index=1, total=4)
        self.assertIn("illustration 2 of 4", pencil)
        self.assertIn("bottom quarter", pencil)
        board = storyboard_panel_prompt(
            "Ana plants a seed.", "Tiny", index=0, total=4, verb="pan")
        self.assertIn("Panel 1 of 4", board)
        self.assertIn("pans across", board)
        self.assertIn("caption band", board)


if __name__ == "__main__":
    unittest.main()
