"""Content-quality QA (2026-12-17): title-only carousel slides + template fit.

User report: "Lisays carousel slides have only titles, NO body content."
Root causes pinned here so they cannot regress:
- AI-write prompt asked for empty cover/end bodies; parser accepted
  empty bodies everywhere and only read the "body" key.
- Formula builder accepted heading-only ideas and emitted empty
  cover/body/end bodies.
- Cover/end renderers dropped body copy even when present.
- Judge passed a title-only carousel 96/100 (only a MAX body check).
- Quote/story renderers truncated long copy at fixed line caps,
  rendered emoji as tofu, twitter cards used a 10px bitmap font on
  Linux and raised on long text, "text_only" rendered a twitter card,
  news_headline never drew its body, quote_1 prepended hardcoded text.
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import io
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

LONG = ("Your wig install should never cost you $40,000 in replacements "
        "\U0001F525 Melt the lace, tint it to your skin tone, and sleep in "
        "a satin bonnet so the style lasts three full weeks without "
        "lifting at the edges. #WigInstall #LaceFront #BeautyTips")
HEAD = "Stop ruining your $40,000 wig install \U0001F525"
BODY = ("Melt the lace, tint it to your skin tone, and sleep in a satin "
        "bonnet so the style lasts three full weeks without lifting. "
        "#WigInstall #BeautyTips")


def _variance(png_bytes):
    im = Image.open(io.BytesIO(png_bytes)).convert("RGB").resize((54, 54))
    px = list(im.getdata())
    means = [sum(p[i] for p in px) / len(px) for i in range(3)]
    return sum(sum((p[i] - means[i]) ** 2 for p in px) / len(px) for i in range(3))


def _agent():
    return SimpleNamespace(niche="beauty", tone="warm", guardrails={})


TITLE_ONLY = {"slides": [
    {"role": "cover", "heading": "5 wig mistakes costing you money", "body": ""},
    {"role": "body", "heading": "Skipping the lace tint", "body": ""},
    {"role": "body", "heading": "Wrong glue for your skin", "body": ""},
    {"role": "end", "heading": "Save this before your next install", "body": ""},
]}
GOOD = {"slides": [
    {"role": "cover", "heading": "5 wig mistakes costing you money",
     "body": "Here is what each mistake costs and how to fix it fast."},
    {"role": "body", "heading": "Skipping the lace tint",
     "body": "Untinted lace reads grey on camera; tint it to your skin tone first."},
    {"role": "body", "heading": "Wrong glue for your skin",
     "text": "Oily skin needs a stronger hold, or the melt lifts within two days."},
    {"role": "end", "heading": "Save this before your next install",
     "content": "Keep this checklist open while you work and check each step off."},
]}


class CarouselBodyEnforcementTests(unittest.TestCase):
    def test_formula_builder_never_title_only(self):
        from backend.orchestrator.carousel import build_carousel, slide_body_problems

        carousel = build_carousel(
            topic="wig install mistakes",
            ideas=["Skipping the lace tint", {"heading": "Wrong glue"}, {"heading": "No bonnet", "body": "short"}],
            style="educational",
        )
        self.assertEqual(slide_body_problems(carousel.slides), [])
        for slide in carousel.slides:
            self.assertGreaterEqual(len(slide.body), 40, slide)
            self.assertGreaterEqual(len(slide.body.split()), 8, slide)

    def test_judge_hard_fails_title_only(self):
        from backend.orchestrator.judge import score_carousel

        slides = [dict(s) for s in TITLE_ONLY["slides"]]
        result = score_carousel(slides, topic="wig install mistakes")
        self.assertFalse(result["passed"], result)
        self.assertFalse(result["checks"]["body_min_ok"])
        self.assertEqual(len(result["checks"]["title_only_slides"]), 4)

    def test_judge_passes_substantive_carousel(self):
        from backend.orchestrator.carousel import build_carousel
        from backend.orchestrator.judge import score_carousel

        carousel = build_carousel(topic="budget meals", style="educational", ideas=[
            {"heading": "Rice and beans", "body": "Rice, beans, and one good sauce cost $2 per plate."},
            {"heading": "Pasta night", "body": "Pasta, garlic, and oil feed 4 people for $3 total."},
            {"heading": "Egg fried rice", "body": "Eggs, rice, and soy sauce make dinner in 10 minutes."},
        ])
        result = score_carousel([s.to_dict() for s in carousel.slides],
                                topic="budget meals")
        self.assertTrue(result["checks"]["body_min_ok"], result)
        self.assertTrue(result["passed"], result)

    def test_ai_write_repairs_title_only_once(self):
        import backend.manual.service as svc

        calls = []

        def fake(agent, system, user):
            calls.append(user)
            return TITLE_ONLY if len(calls) == 1 else GOOD

        with patch.object(svc, "_ai_json", side_effect=fake):
            slides = svc.ai_write_carousel_slides(
                agent=_agent(), topic="wig mistakes", count=4)
        self.assertEqual(len(calls), 2)
        self.assertIn("no real body", calls[1])
        from backend.orchestrator.carousel import slide_body_problems
        self.assertEqual(slide_body_problems(slides), [])

    def test_ai_write_fails_honestly_when_still_title_only(self):
        import backend.manual.service as svc
        from fastapi import HTTPException

        with patch.object(svc, "_ai_json", return_value=TITLE_ONLY):
            with self.assertRaises(HTTPException) as ctx:
                svc.ai_write_carousel_slides(
                    agent=_agent(), topic="wig mistakes", count=4)
        self.assertEqual(ctx.exception.status_code, 502)
        self.assertIn("title-only", str(ctx.exception.detail))

    def test_ai_rewrite_enforces_body(self):
        import backend.manual.service as svc
        from fastapi import HTTPException

        answers = iter([
            {"heading": "New heading", "body": ""},
            {"heading": "New heading",
             "body": "A full sentence with enough detail to actually help."},
        ])
        with patch.object(svc, "_ai_json", side_effect=lambda *a: next(answers)):
            out = svc.ai_rewrite_carousel_text(
                agent=_agent(), topic="wigs", kind="slide",
                heading="Old", body="Old body text here for the slide.")
        self.assertGreaterEqual(len(out["body"].split()), 8)

        with patch.object(svc, "_ai_json",
                          return_value={"heading": "H", "body": ""}):
            with self.assertRaises(HTTPException):
                svc.ai_rewrite_carousel_text(
                    agent=_agent(), topic="wigs", kind="slide",
                    heading="Old", body="Old body text here for the slide.")

    def test_publish_draft_preserves_body_verbatim(self):
        from backend.orchestrator.carousel import carousel_from_slides

        slides = [
            {"role": "cover", "heading": "My cover", "body": "Exact intro words I typed myself here."},
            {"role": "body", "heading": "Step one", "body": "Exact body,  with  spacing kept."},
            {"role": "end", "heading": "Save this", "body": "Exact closing line that I wrote."},
        ]
        carousel = carousel_from_slides(topic="wigs", slides=slides)
        self.assertEqual([s.body for s in carousel.slides],
                         [s["body"].strip() for s in slides])


class CarouselRenderBodyTests(unittest.TestCase):
    def test_every_slide_renders_nonblank_and_body_is_drawn(self):
        from backend.media_engine.providers.phase2_templates import render_template
        from backend.orchestrator.carousel import build_carousel, render_carousel

        carousel = build_carousel(topic="wig install mistakes",
                                  ideas=["Skipping the lace tint"])
        with tempfile.TemporaryDirectory() as tmp:
            render_carousel(carousel, out_dir=tmp)
            for slide in carousel.slides:
                with open(slide.png_path, "rb") as fh:
                    data = fh.read()
                self.assertEqual(Image.open(io.BytesIO(data)).size, (1080, 1350))
                self.assertGreater(_variance(data), 50, slide.role)

        # Cover/end previously dropped body: changing only the body must
        # change the pixels.
        for tid, kw in (("carousel_cover", {"total_slides": 7}),
                        ("carousel_end", {}),
                        ("carousel_body", {"slide_number": 2, "total_slides": 7})):
            a = render_template(tid, text="Save this for your next install",
                                body=BODY, **kw).png_bytes
            b = render_template(tid, text="Save this for your next install",
                                body="Completely different body copy that "
                                     "explains another point in detail.",
                                **kw).png_bytes
            self.assertNotEqual(a, b, tid)
            self.assertGreater(_variance(a), 50, tid)


class QuoteStoryRenderQaTests(unittest.TestCase):
    def _quote_ids(self):
        from backend.media_engine.providers.phase2_templates import TEMPLATES
        from backend.media_engine.quote_templates import QUOTE_TEMPLATES
        from backend.template_catalog import CAROUSEL_IDS

        phase2 = [t for t, s in TEMPLATES.items()
                  if s["form"] == "quote_image" and t not in CAROUSEL_IDS]
        return phase2 + list(QUOTE_TEMPLATES)

    def _render_quote(self, tid):
        from backend.media_engine.providers.phase2_templates import render_template
        from backend.media_engine.providers.renderer import PillowRenderer

        r = PillowRenderer()
        if tid.startswith("quote_"):
            return r.render_quote_image(text=LONG, attribution="@lisaysbeauty",
                                        size=(1080, 1080), template=tid)
        if tid in ("twitter_light", "twitter_dark"):
            return r.render_twitter_style(
                text=LONG, title=None, display_name="Lisays Beauty",
                handle="@lisaysbeauty", verified=True, template=tid,
                size=(1080, 1080))
        if tid == "stat_card":
            return render_template(tid, text="$40,000",
                                   label="spent on replacement wigs",
                                   support=BODY, source="Source: survey, 2026")
        if tid == "question_card":
            return render_template(
                tid, text="Which install mistake costs you the most money "
                          "every single month?",
                options=["Skipping lace tint", "Wrong glue for my skin",
                          "No satin bonnet at night", "Washing too often"])
        if tid == "question_binary":
            return render_template(tid, text="Glue or glueless for a $40,000 look?",
                                   options=["Glue melt", "Glueless"])
        if tid in ("gradient_bar", "gradient_top_bar", "news_headline"):
            return render_template(tid, text=HEAD, subtext=BODY, body=BODY,
                                   kicker="Beauty money")
        if tid in ("x_post", "x_post_light", "x_post_square"):
            return render_template(tid, text=LONG,
                                   display_name="Lisays Beauty",
                                   handle="@lisaysbeauty")
        if tid in ("quote", "serif_quote", "portrait_quote"):
            return render_template(tid, text=LONG, attribution="Lisays Beauty")
        return render_template(tid, text=LONG)

    def test_all_28_quote_templates_render_long_text(self):
        ids = self._quote_ids()
        self.assertEqual(len(ids), 28, ids)
        for tid in ids:
            res = self._render_quote(tid)
            self.assertGreater(_variance(res.png_bytes), 50, tid)

    def test_all_5_story_templates_render_long_text(self):
        from backend.media_engine.providers.phase2_templates import render_template
        from backend.media_engine.providers.renderer import PillowRenderer

        r = PillowRenderer()
        renders = {
            "story_9_16": lambda: render_template(
                "story_9_16", text=LONG, handle="@lisaysbeauty"),
            "story_headline": lambda: render_template(
                "story_headline", text=HEAD, subtext=BODY,
                handle="@lisaysbeauty"),
        }
        for tid in ("twitter_dark", "twitter_light", "text_only"):
            renders[tid] = (lambda t=tid: r.render_twitter_style(
                text=LONG, title=None, display_name="Lisays Beauty",
                handle="@lisaysbeauty", verified=True, template=t,
                size=(1080, 1920)))
        self.assertEqual(len(renders), 5)
        for tid, fn in renders.items():
            res = fn()
            im = Image.open(io.BytesIO(res.png_bytes))
            self.assertEqual(im.size, (1080, 1920), tid)
            self.assertGreater(_variance(res.png_bytes), 50, tid)

    def test_text_only_is_not_a_twitter_card(self):
        from backend.media_engine.providers.renderer import PillowRenderer

        res = PillowRenderer().render_twitter_style(
            text=LONG, title=None, display_name="Lisays Beauty",
            handle="@lisaysbeauty", verified=True, template="text_only",
            size=(1080, 1920))
        im = Image.open(io.BytesIO(res.png_bytes)).convert("RGB")
        # Dark plain canvas corner (twitter card slate would be ~104,121,135).
        self.assertLess(sum(im.getpixel((5, 5))), 120)

    def test_news_headline_draws_body(self):
        from backend.media_engine.providers.phase2_templates import render_template

        a = render_template("news_headline", text=HEAD, subtext=BODY,
                            kicker="Beauty money").png_bytes
        b = render_template("news_headline", text=HEAD,
                            kicker="Beauty money").png_bytes
        self.assertNotEqual(a, b)

    def test_twitter_long_text_shrinks_instead_of_raising(self):
        from backend.media_engine.providers.renderer import PillowRenderer

        res = PillowRenderer().render_twitter_style(
            text=LONG * 2, title=None, display_name="Lisays Beauty",
            handle="@lisaysbeauty", verified=True, template="twitter_dark",
            size=(1080, 1080))
        self.assertGreater(_variance(res.png_bytes), 50)

    def test_default_font_honours_size_and_emoji_stripped(self):
        from backend.media_engine.providers.render_common import (
            _default_font, strip_unsupported_glyphs)

        self.assertEqual(_default_font(40).size, 40)
        self.assertEqual(strip_unsupported_glyphs("Save $40,000 \U0001F525 now"),
                         "Save $40,000 now")


if __name__ == "__main__":
    unittest.main()
