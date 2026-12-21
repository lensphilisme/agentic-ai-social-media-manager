"""Wave 82 — language= wired through every judge/QA caller.

Wave 74 built the confident-only wrong-language hard fail but only
``judge_node`` passed ``language=``. These tests prove each remaining
caller now resolves the expected language (explicit request language >
Page override > agent ``caption_language``; no context = gate off) and
that confidently wrong-language copy hard-fails while correct and
inconclusive copy never hard-fails on language. Fake providers capture
the generation request so the agent language reaching generation is
asserted, not assumed.
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/wave82_test.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

EN = ("Why does the Moon drift 3.8 cm from Earth every year?\n"
      "Laser reflectors left in 1969 measure it from Houston. "
      "Tides steal spin and push the Moon outward, 3.8 cm yearly.")
ES = ("¿Por qué tu dinero desaparece cada mes sin avisar?\n"
      "Los gastos pequeños de 5 dólares suman 150 al mes. "
      "Anota cada compra durante 7 días y revisa el total el domingo.")
HT = ("Poukisa lajan ou disparèt chak mwa san avèti ou?\n"
      "Ti depans 5 dola yo fè 150 dola chak mwa. "
      "Ekri chak acha pandan 7 jou epi tcheke total la dimanch.")
SHORT = "Moon drift yearly."  # inconclusive: no stopword evidence


def agent(lang="es", **kw):
    base = dict(id=1, user_id=1, name="Sofia", niche="dinero",
                tone="warm", writing_style="short", guardrails={},
                caption_language=lang, status="active",
                auto_reply_enabled=True, auto_reply_rules=None,
                caption_styles=None)
    base.update(kw)
    return NS(**base)


def wrong_language(reasons):
    return any("wrong language" in str(r).lower() for r in reasons)


class ResolveExpectedLanguageTests(unittest.TestCase):
    def test_precedence_and_no_context(self):
        from backend.content_engine.language import (
            resolve_expected_language)

        page = NS(caption_language="ht")
        self.assertEqual(
            resolve_expected_language("fr", agent("es"), page), "fr")
        self.assertEqual(
            resolve_expected_language(None, agent("es"), page), "ht")
        self.assertEqual(
            resolve_expected_language(None, agent("es")), "es")
        self.assertEqual(
            resolve_expected_language("", agent("es")), "es")
        # No agent/page/explicit: gate off, never assume English.
        self.assertIsNone(resolve_expected_language())
        self.assertIsNone(resolve_expected_language(None, None, None))

    def test_explicit_unknown_language_is_client_error(self):
        from backend.content_engine.language import (
            resolve_expected_language)

        with self.assertRaises(ValueError):
            resolve_expected_language("xx", agent("es"))
        self.assertEqual(resolve_expected_language("ES-es"), "es")


class ManualStudioTests(unittest.TestCase):
    def test_judge_text_agent_language(self):
        from backend.manual.service import judge_text

        bad = judge_text(agent("es"), EN, topic="dinero")
        self.assertFalse(bad["passed"])
        self.assertTrue(wrong_language(bad["reasons"]))
        self.assertFalse(bad["checks"]["language_match"]["passed"])
        good = judge_text(agent("es"), ES, topic="dinero")
        self.assertTrue(good["passed"], good["reasons"])
        # Inconclusive short copy: language check passes (other
        # rubric reasons may still apply, never wrong-language).
        short = judge_text(agent("es"), SHORT, topic="dinero")
        self.assertTrue(short["checks"]["language_match"]["passed"])
        self.assertFalse(wrong_language(short["reasons"]))
        # Page override beats agent; explicit beats both.
        page = NS(caption_language="ht")
        self.assertTrue(judge_text(agent("es"), HT, topic="lajan",
                                   page=page)["checks"]
                        ["language_match"]["passed"])
        self.assertTrue(judge_text(agent("es"), EN, topic="Moon",
                                   language="en")["checks"]
                        ["language_match"]["passed"])

    def test_draft_from_prompt_fake_provider_capture(self):
        from backend.manual.service import draft_from_prompt

        class FakeEngine:
            captured = {}
            output = {}

            def generate(self, agent=None, req=None):
                FakeEngine.captured = {
                    "agent_language": agent.caption_language,
                    "topic": req.spec.topic,
                    "content_type": req.content_type}
                return NS(output=FakeEngine.output, provider="fake")

        with patch("backend.manual.service.ContentGenerationEngine",
                   FakeEngine):
            FakeEngine.output = {
                "hook": "Why does the Moon drift from Earth every year?",
                "insight": "Laser reflectors left in 1969 measure it "
                           "from Houston every year.",
                "body": "Tides steal spin and push the Moon outward "
                        "over time.",
                "call_to_action": "Save this for your next clear "
                                  "night outside.",
                "hashtags": []}
            result = draft_from_prompt(agent=agent("es"), topic="dinero")
            self.assertEqual(FakeEngine.captured["agent_language"], "es")
            self.assertFalse(result["publishable"])
            self.assertTrue(wrong_language(result["judge"]["reasons"]))

            FakeEngine.output = {
                "hook": "¿Por qué tu dinero desaparece cada mes sin "
                        "avisar?",
                "insight": "Los gastos pequeños de 5 dólares suman 150 "
                           "al mes para ti.",
                "body": "Anota cada compra durante 7 días y revisa el "
                        "total el domingo.",
                "call_to_action": "Guarda esto para tu próxima "
                                  "revisión de dinero.",
                "hashtags": []}
            result = draft_from_prompt(agent=agent("es"), topic="dinero")
            self.assertTrue(result["publishable"], result["judge"])

    def test_carousel_draft_language(self):
        from backend.manual.service import carousel_draft

        slides_en = [
            {"role": "cover", "heading": "Why your savings shrink",
             "body": "Banks paid almost nothing in 2024 while prices "
                     "rose for everyone."},
            {"role": "body", "heading": "Track every dollar",
             "body": "Write down each purchase for 7 days and total "
                     "the small leaks."},
            {"role": "body", "heading": "Automate it",
             "body": "Move 50 dollars to savings on payday before "
                     "you spend anything."},
            {"role": "end", "heading": "Save this guide",
             "body": "Save this guide for your next payday money "
                     "review."}]
        result = carousel_draft(agent=agent("es"), topic="dinero",
                                ideas=[], slides=slides_en)
        self.assertFalse(result["publishable"])
        self.assertTrue(wrong_language(result["judge"]["reasons"]))

    def test_repost_caption_language(self):
        from backend.orchestrator.screenshot_repost import (
            judge_repost_caption)

        credit = "\n\nvia @example"
        bad = judge_repost_caption(EN + credit, topic="dinero",
                                   language="es")
        self.assertFalse(bad["passed"])
        self.assertTrue(wrong_language(bad["reasons"]))
        good = judge_repost_caption(ES + credit, topic="dinero",
                                    language="es")
        self.assertTrue(good["checks"]["language_match"]["passed"])


class CaptionAbTests(unittest.TestCase):
    def test_wrong_language_no_variant_recommended(self):
        from backend.caption_ab import compare_caption_variants

        result = compare_caption_variants(EN, topic="Moon",
                                          agent=agent("es"))
        self.assertIsNone(result["recommended_id"])
        for variant in result["variants"]:
            self.assertFalse(variant["judge_passed"], variant)
            self.assertTrue(wrong_language(variant["judge_reasons"]))

    def test_explicit_language_and_no_context(self):
        from backend.caption_ab import compare_caption_variants

        explicit = compare_caption_variants(EN, topic="Moon",
                                            language="es")
        self.assertIsNone(explicit["recommended_id"])
        # No agent/language context: gate off (legacy behaviour).
        legacy = compare_caption_variants(EN, topic="Moon")
        self.assertIsNotNone(legacy["recommended_id"])
        for variant in legacy["variants"]:
            self.assertIsNone(variant["language_match"])

    def test_correct_language_variants_frame_in_spanish(self):
        from backend.caption_ab import (
            compare_caption_variants, generate_caption_variants)

        variants = generate_caption_variants(ES, topic="dinero",
                                             language="es")
        joined = "\n".join(v["text"] for v in variants)
        self.assertNotIn("Save this for later", joined)
        self.assertNotIn("What do you think", joined)
        result = compare_caption_variants(ES, topic="dinero",
                                          agent=agent("es"))
        original = next(v for v in result["variants"]
                        if v["strategy"] == "original")
        self.assertTrue(original["judge_passed"], original)
        self.assertTrue(original["language_match"]["passed"])

    def test_auto_apply_refuses_wrong_language(self):
        from backend.caption_ab import auto_apply_caption_ab

        opted = agent("es",
                      guardrails={"caption_ab_auto_apply": True})
        result = auto_apply_caption_ab(None, agent=opted, caption=EN,
                                       topic="Moon")
        self.assertFalse(result["applied"])
        self.assertEqual(result["caption"], EN)


class MoneyprinterTests(unittest.TestCase):
    def test_gate_script_language(self):
        from backend.video_pipeline.moneyprinter import (
            ScriptRejectedError, gate_script)

        with self.assertRaises(ScriptRejectedError) as ctx:
            gate_script(EN, topic="dinero", language="es")
        self.assertIn("Wrong language", str(ctx.exception))
        with self.assertRaises(ScriptRejectedError):
            gate_script(EN, topic="dinero", agent=agent("es"))
        self.assertTrue(gate_script(ES, topic="dinero",
                                    language="es")["passed"])
        self.assertTrue(gate_script(EN, topic="Moon",
                                    language="en")["passed"])
        # No context: no language gate.
        self.assertTrue(gate_script(EN, topic="Moon")["passed"])

    def test_score_finished_video_language(self):
        from backend.video_pipeline.moneyprinter import (
            score_finished_video)

        bad = score_finished_video(EN, topic="Moon", language="es")
        self.assertFalse(bad["passed"])
        self.assertEqual(bad["disposition"], "review")
        self.assertTrue(wrong_language(bad["judge"]["reasons"]))
        good = score_finished_video(ES, topic="dinero", agent=agent())
        self.assertTrue(good["passed"], good["judge"]["reasons"])

    def test_render_gate_fires_before_render(self):
        from backend.video_pipeline.moneyprinter import (
            ScriptRejectedError, render_mpt_style_video)

        with self.assertRaises(ScriptRejectedError):
            render_mpt_style_video(script=EN, topic="dinero",
                                   media_clips=[], agent=agent("es"))


class MotionAndVideoServiceTests(unittest.TestCase):
    def test_motion_template_judge_language_fake_provider(self):
        from backend.orchestrator.motion_video import (
            _render_motion_template)

        class FakeEngine:
            captured = {}

            def generate(self, agent=None, req=None):
                FakeEngine.captured = {
                    "agent_language": agent.caption_language,
                    "template": req.template_id}
                return NS(output={
                    "hook": "Why does the Moon drift from Earth "
                            "every year?",
                    "beats": ["Laser reflectors left in 1969 measure "
                              "it from Houston.",
                              "Tides steal spin and push the Moon "
                              "outward over time."],
                    "call_to_action": "Save this for your next clear "
                                      "night.",
                    "caption": EN})

        with patch("backend.content_engine.engine."
                   "ContentGenerationEngine", FakeEngine):
            outcome = _render_motion_template(
                agent("es"), "dinero", "vox-explainer", None)
        self.assertEqual(FakeEngine.captured["agent_language"], "es")
        self.assertEqual(outcome.status, "judge_failed")
        self.assertTrue(wrong_language(outcome.judge["reasons"]))

    def test_manual_video_service_judge_language(self):
        import backend.manual.video_service as vs

        class FakeEngine:
            captured = {}

            def generate(self, agent=None, req=None):
                FakeEngine.captured = {
                    "agent_language": agent.caption_language}
                return NS(output={
                    "hook": "Why does the Moon drift from Earth "
                            "every year?",
                    "beats": ["Laser reflectors left in 1969 measure "
                              "it from Houston.",
                              "Tides steal spin and push the Moon "
                              "outward over time."],
                    "call_to_action": "Save this for your next clear "
                                      "night.",
                    "caption": EN}, provider="fake")

        captured = {}

        def fake_moneyprinter(**kwargs):
            captured.update(kwargs)
            return {"ok": True, "judge": kwargs["judge"],
                    "publishable": False}

        with patch.object(vs, "ContentGenerationEngine", FakeEngine), \
                patch.object(vs, "_kokoro_speak",
                             lambda text, path: path), \
                patch.object(vs, "probe_duration", lambda path: 10.0), \
                patch.object(vs, "_generate_moneyprinter_video",
                             fake_moneyprinter):
            result = vs.generate_ai_video(
                agent=agent("es"), prompt="dinero",
                video_template="zack-d-style", captions_mode="none")
        self.assertEqual(FakeEngine.captured["agent_language"], "es")
        self.assertFalse(result["judge"]["passed"])
        self.assertTrue(wrong_language(result["judge"]["reasons"]))
        self.assertFalse(
            result["judge"]["checks"]["language_match"]["passed"])


class EngagementTests(unittest.TestCase):
    def test_judge_reply_language(self):
        from backend.engagement.comment_intelligence.auto_reply import (
            judge_reply)

        bad = judge_reply(EN, agent=agent("es"))
        self.assertFalse(bad["passed"])
        self.assertTrue(wrong_language(bad["reasons"]))
        self.assertTrue(judge_reply(ES, agent=agent("es"))["passed"])
        self.assertTrue(judge_reply("Gracias!",
                                    agent=agent("es"))["passed"])
        self.assertTrue(judge_reply(EN)["passed"])  # no context

    def test_evaluate_auto_reply_language(self):
        from backend.engagement.comment_intelligence.auto_reply import (
            evaluate_auto_reply)

        rules = {"enabled": True, "categories": ["positive"],
                 "min_confidence": 0.5}
        comment = NS(content="great post", category="positive",
                     confidence=0.95, classification_category="positive",
                     classification_confidence=0.95)
        # stored_category/confidence read attrs; set both spellings.
        comment.category = "positive"
        bad = evaluate_auto_reply(
            agent("es", auto_reply_rules=rules), comment, EN)
        self.assertFalse(bad.allowed)
        self.assertIn("self-judge", bad.reason)
        good = evaluate_auto_reply(
            agent("es", auto_reply_rules=rules), comment, ES)
        self.assertTrue(good.allowed, good.reason)

    def test_judge_dm_language_and_page_override(self):
        from backend.engagement.dm_automation import judge_dm

        bad = judge_dm(EN, agent=agent("es"))
        self.assertFalse(bad["passed"])
        self.assertTrue(wrong_language(bad["reasons"]))
        self.assertTrue(judge_dm(ES, agent=agent("es"))["passed"])
        self.assertTrue(judge_dm("Hola!", agent=agent("es"))["passed"])
        page = NS(caption_language="ht")
        self.assertTrue(judge_dm(HT, agent=agent("es"),
                                 page=page)["passed"])
        self.assertFalse(judge_dm(ES, agent=agent("es"),
                                  page=page)["passed"])


class EvergreenTests(unittest.TestCase):
    def test_wrong_language_rewrite_rejected(self):
        from backend.evergreen import _varied_caption

        class FakeEngine:
            captured = {}
            reply = ""

            def __init__(self, user_id=None):
                pass

            def generate_json(self, agent=None, system_prompt=None,
                              user_prompt=None, purpose=None):
                FakeEngine.captured = {
                    "agent_language": agent.caption_language,
                    "purpose": purpose, "user_prompt": user_prompt}
                return {"caption": FakeEngine.reply}

        post = NS(content=ES)
        with patch("backend.content_engine.engine."
                   "ContentGenerationEngine", FakeEngine):
            FakeEngine.reply = EN
            self.assertEqual(_varied_caption(agent("es"), post), ES)
            self.assertEqual(FakeEngine.captured["agent_language"],
                             "es")
            FakeEngine.reply = ES.replace("domingo", "sábado")
            self.assertNotEqual(_varied_caption(agent("es"), post), ES)
            # Inconclusive rewrite is not hard-rejected on language.
            FakeEngine.reply = "Dinero claro, paso a paso."
            self.assertEqual(_varied_caption(agent("es"), post),
                             "Dinero claro, paso a paso.")


class SeriesTests(unittest.TestCase):
    def setUp(self):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.pool import StaticPool

        import backend.models  # noqa: F401
        from backend.models.agent import Agent
        from backend.models.base import Base
        from backend.models.page import Page
        from backend.models.user import User

        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(self.engine, autoflush=False,
                               expire_on_commit=False)()
        self.addCleanup(self.db.close)
        self.db.add(User(id=1, email="w82@example.test",
                         password="x" * 20))
        self.db.flush()
        self.db.add(Page(id=1, user_id=1, platform="facebook",
                         page_id="pg-1", page_name="P",
                         access_token="t"))
        self.db.flush()
        self.db.add(Agent(id=1, user_id=1, page_id=1, name="Sofia",
                          status="active", caption_language="es"))
        self.db.commit()

    def _series(self, bodies):
        from backend.series_planner import create_series

        return create_series(
            self.db, user_id=1, title="Dinero claro", agent_id=1,
            page_id=1, part_count=len(bodies),
            parts=[{"title": f"Parte {i + 1}", "body": b}
                   for i, b in enumerate(bodies)])

    def test_wrong_language_part_never_schedules(self):
        from backend.series_planner import (
            preview_schedule_series, schedule_series)

        series = self._series([ES, EN])
        with self.assertRaises(ValueError) as ctx:
            preview_schedule_series(self.db, user_id=1, series=series)
        self.assertIn("different language", str(ctx.exception))
        with self.assertRaises(ValueError):
            schedule_series(self.db, user_id=1, series=series)

    def test_correct_and_inconclusive_parts_schedule(self):
        from backend.series_planner import schedule_series

        series = self._series([ES, "Dinero claro, paso a paso."])
        result = schedule_series(self.db, user_id=1, series=series)
        self.assertEqual(len(result["scheduled"]), 2)


if __name__ == "__main__":
    unittest.main()
