"""Skill injection everywhere (2026-12-20 user directive).

All skills must go to any AI connected plus the gateway; every
template generation must always use its skill. These tests capture
the exact prompt a fake provider / gateway row receives on each
generation path and assert the governing skill marker (and, where it
matters, the skill text itself) is present -- plus fail-closed
behaviour for unknown templates and a prompt missing its skill.
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__test_no_env__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import sys
import types
import unittest
from contextlib import contextmanager
from unittest.mock import patch

from backend.content_engine.engine import ContentGenerationEngine
from backend.content_engine.models import ContentRequest, ViralPostSpec
from backend.models.agent import Agent
from backend.prompts.loader import find_banned
from backend.skill_injection import (
    SkillInjectionError,
    cache_info,
    clear_cache,
    inject_skill,
    require_skill,
    resolve_skill,
    template_family_of,
)


def _agent(**overrides):
    values = {
        "id": 1,
        "user_id": 1,
        "page_id": 1,
        "name": "Anna",
        "description": "Space news influencer.",
        "tone": "bold",
        "personality": "witty",
        "writing_style": "short and plain",
        "instructions": "",
        "hashtags_strategy": "few and relevant",
        "permanent_hashtags": ["#space"],
        "hashtag_bank": ["#moon"],
        "hashtags_per_post": 2,
        "engagement_style": "ask one specific question",
        "guardrails": {},
        "persona": {"username": "@anna", "adjectives": ["witty"]},
        "preferred_templates": [],
        "caption_styles": {},
    }
    values.update(overrides)
    return Agent(**values)


class CaptureProvider:
    name = "capture"

    def __init__(self, output=None):
        self.calls = []
        self.output = output or {
            "hook": "The Moon drifts 3.8 cm a year.",
            "beats": ["Houston tracked it in 2026."],
            "call_to_action": "Save this.",
            "caption": "The Moon is leaving, slowly.",
            "body": "The Moon drifts 3.8 cm a year. Houston tracked it.",
            "hashtags": ["#space"],
            "quote": "Small steps, checked twice.",
            "story_text": "The Moon is leaving.",
            "reply": "Good point, here is the number.",
            "slides": [],
        }

    def generate_json(self, *, system_prompt, user_prompt, user_id=None):
        self.calls.append(
            {"system_prompt": system_prompt, "user_prompt": user_prompt})
        return dict(self.output)


def _engine(provider):
    engine = object.__new__(ContentGenerationEngine)
    engine._provider = provider
    engine._user_id = 1
    engine._provider_cache = {}
    return engine


@contextmanager
def _no_quota():
    @contextmanager
    def slot(_user_id):
        yield

    with patch("backend.security.quotas.generation_slot", slot), patch(
            "backend.security.quotas.reserve_generation", lambda *a, **k: None):
        yield


class RegistryTests(unittest.TestCase):
    def setUp(self):
        clear_cache()

    def test_every_video_template_skill_is_its_prompt_block(self):
        from backend.video_pipeline.video_templates import VIDEO_TEMPLATES

        for key, tpl in VIDEO_TEMPLATES.items():
            block = resolve_skill(template_id=key)
            self.assertEqual(block.family, "video")
            self.assertIn(tpl.prompt_block, block.text)
            self.assertIn("VIDEO SCRIPT DELIVERY", block.text)
            self.assertTrue(block.sha256 and block.version)

    def test_every_motion_template_skill_carries_its_playbooks(self):
        from backend.video_pipeline.motion_design import TEMPLATE_SKILLS

        for key, entries in TEMPLATE_SKILLS.items():
            block = resolve_skill(template_id=key)
            self.assertEqual(block.family, "motion", key)
            for entry in entries:
                self.assertIn(
                    f"motion-design/skills/{entry['skill']}/SKILL.md",
                    block.sources, f"{key} missing {entry['skill']}")
            # Script-stage shared skills ride along for the writer.
            self.assertIn("script-studio", " ".join(block.sources) + block.text)
            self.assertGreater(len(block.text), 1500, key)

    def test_every_catalog_template_id_resolves_a_skill(self):
        from backend.template_catalog import all_template_ids

        ids = all_template_ids()
        self.assertGreater(len(ids), 40)
        for tid in sorted(ids):
            block = resolve_skill(template_id=tid)
            self.assertTrue(block.text.strip(), tid)
            self.assertIn(block.marker, block.render())

    def test_carousel_and_story_skills_are_the_pack_files(self):
        carousel = resolve_skill(family="carousel")
        self.assertIn("Carousel drafting", carousel.text)
        self.assertIn("backend/prompts/carousel.md", carousel.sources)
        story = resolve_skill(template_id="story_9_16")
        self.assertIn("Story formula", story.text)
        # Carousel slide ids belong to carousel, not quote.
        self.assertEqual(template_family_of("carousel_cover"), "carousel")
        # twitter cards are both quote and story; context decides.
        self.assertEqual(
            resolve_skill(template_id="twitter_dark",
                          content_type="story_image").family, "story")
        self.assertEqual(
            resolve_skill(template_id="twitter_dark",
                          content_type="quote_image").family, "quote")

    def test_unknown_template_family_purpose_fail_closed(self):
        with self.assertRaises(SkillInjectionError):
            resolve_skill(template_id="not-a-template")
        with self.assertRaises(SkillInjectionError):
            resolve_skill(family="not-a-family")
        with self.assertRaises(SkillInjectionError):
            resolve_skill(purpose="not-a-purpose")
        with self.assertRaises(SkillInjectionError):
            resolve_skill(template_id="zack-d-style", family="motion")
        with self.assertRaises(SkillInjectionError):
            resolve_skill(family="motion")  # no generic motion skill

    def test_inject_is_idempotent_and_require_fails_closed(self):
        block = resolve_skill(family="quote")
        once = inject_skill("Write it.", block)
        self.assertEqual(once.count(block.marker), 1)
        self.assertEqual(inject_skill(once, block), once)
        self.assertEqual(require_skill(once, block), once)
        with self.assertRaises(SkillInjectionError):
            require_skill("Write it with no skill.", block)

    def test_cache_hit_and_mtime_invalidation(self):
        from backend.skill_injection import PROMPTS_DIR

        first = resolve_skill(family="carousel")
        hits = cache_info()["hits"]
        again = resolve_skill(family="carousel")
        self.assertIs(first, again)
        self.assertEqual(cache_info()["hits"], hits + 1)

        path = PROMPTS_DIR / "carousel.md"
        stat = path.stat()
        try:
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
            misses = cache_info()["misses"]
            rebuilt = resolve_skill(family="carousel")
            self.assertEqual(cache_info()["misses"], misses + 1)
            self.assertEqual(rebuilt.sha256, first.sha256)  # same text
        finally:
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))

    def test_text_family_skills_are_banned_pattern_clean(self):
        for kwargs in (
            {"content_type": "text_post"},
            {"content_type": "quote_image"},
            {"content_type": "carousel_post"},
            {"content_type": "story_image"},
            {"content_type": "comment_reply"},
            {"purpose": "judge"},
            {"purpose": "series"},
            {"purpose": "caption_ab"},
        ):
            block = resolve_skill(**kwargs)
            self.assertEqual(find_banned(block.render()), [], kwargs)


class EngineInjectionTests(unittest.TestCase):
    def _generate(self, **req_kwargs):
        provider = CaptureProvider()
        engine = _engine(provider)
        values = {
            "agent_id": 1,
            "platform": "facebook",
            "content_type": "text_post",
            "spec": ViralPostSpec(topic="The Moon is drifting away"),
        }
        values.update(req_kwargs)
        with _no_quota():
            response = engine.generate(
                agent=_agent(), req=ContentRequest(**values))
        self.assertEqual(len(provider.calls), 1)
        return provider.calls[0]["system_prompt"], response

    def test_every_content_type_carries_its_family_skill(self):
        expected = {
            "text_post": "text",
            "image_post": "image_post",
            "meme_post": "meme",
            "quote_image": "quote",
            "carousel_post": "carousel",
            "story_image": "story",
            "reel_script": "video",
            "hashtags": "hashtags",
            "caption": "caption",
            "comment_reply": "engagement",
            "outreach_comment": "engagement",
        }
        for content_type, family in expected.items():
            prompt, response = self._generate(content_type=content_type)
            block = resolve_skill(content_type=content_type)
            self.assertIn(block.marker, prompt, content_type)
            self.assertEqual(response.skill["family"], family)
            self.assertEqual(response.skill["sha256"], block.sha256)

    def test_carousel_generation_gets_carousel_skill_text(self):
        prompt, _ = self._generate(content_type="carousel_post")
        self.assertIn("Carousel drafting", prompt)
        self.assertIn("Cover-hook formulas", prompt)

    def test_video_and_motion_template_generation(self):
        from backend.video_pipeline.video_templates import VIDEO_TEMPLATES

        prompt, response = self._generate(
            content_type="reel_script", video_template="zack-d-style")
        self.assertIn(VIDEO_TEMPLATES["zack-d-style"].prompt_block, prompt)
        self.assertEqual(prompt.count("VIDEO TEMPLATE"), 1)
        self.assertEqual(response.skill["skill_id"], "video:zack-d-style")

        prompt, response = self._generate(
            content_type="reel_script", template_id="mindsetvibrations")
        self.assertIn(
            resolve_skill(template_id="mindsetvibrations").marker, prompt)
        self.assertIn("Playbook: motion-reel-design", prompt)
        self.assertEqual(
            response.skill["skill_id"], "motion:mindsetvibrations")

    def test_quote_template_id_generation(self):
        prompt, response = self._generate(
            content_type="quote_image",
            template_id="quote_1_black_serif_big")
        self.assertIn("Quote template rules", prompt)
        self.assertEqual(response.skill["template_id"],
                         "quote_1_black_serif_big")

    def test_unknown_template_never_reaches_provider(self):
        provider = CaptureProvider()
        engine = _engine(provider)
        with _no_quota():
            with self.assertRaises(SkillInjectionError):
                engine.generate(
                    agent=_agent(),
                    req=ContentRequest(
                        agent_id=1, content_type="reel_script",
                        spec=ViralPostSpec(topic="x"),
                        template_id="not-a-template"))
        self.assertEqual(provider.calls, [])

    def test_generate_json_injects_named_and_default_skills(self):
        provider = CaptureProvider(output={"slides": []})
        engine = _engine(provider)
        with _no_quota():
            engine.generate_json(
                agent=_agent(), system_prompt="Write slides.",
                user_prompt="topic", family="carousel")
            engine.generate_json(
                agent=_agent(), system_prompt="Write.",
                user_prompt="topic")
            engine.generate_json(
                agent=_agent(), system_prompt="Rewrite.",
                user_prompt="caption", purpose="caption_rewrite")
        self.assertIn(resolve_skill(family="carousel").marker,
                      provider.calls[0]["system_prompt"])
        self.assertIn("Carousel drafting", provider.calls[0]["system_prompt"])
        self.assertIn(resolve_skill(purpose="general").marker,
                      provider.calls[1]["system_prompt"])
        self.assertIn(resolve_skill(purpose="caption_rewrite").marker,
                      provider.calls[2]["system_prompt"])

    def test_provider_choke_point_refuses_prompt_without_skill(self):
        from backend.content_engine.providers.base import call_generate_json

        provider = CaptureProvider()
        block = resolve_skill(family="carousel")
        with self.assertRaises(SkillInjectionError):
            call_generate_json(
                provider, system_prompt="no skill here",
                user_prompt="x", skill_block=block)
        self.assertEqual(provider.calls, [])


class CallerPathTests(unittest.TestCase):
    def test_manual_carousel_ai_uses_carousel_skill(self):
        from backend.manual import service as manual

        captured = {}

        class FakeEngine:
            def generate_json(self, *, agent, system_prompt, user_prompt,
                              family=None, **kwargs):
                captured.update(family=family, system_prompt=system_prompt)
                # The real engine injects; prove the family it is told.
                block = resolve_skill(family=family)
                captured["marker"] = block.marker
                return {"slides": [
                    {"role": "cover", "heading": "Save money weekly",
                     "body": "One small swap each week keeps real money "
                             "in your pocket."},
                    {"role": "end", "heading": "Start this week",
                     "body": "Pick the first swap today and check the "
                             "total on Sunday night."},
                ]}

        with patch.object(manual, "ContentGenerationEngine", FakeEngine):
            slides = manual.ai_write_carousel_slides(
                agent=_agent(), topic="saving money", count=2)
        self.assertEqual(len(slides), 2)
        self.assertEqual(captured["family"], "carousel")
        self.assertIn("carousel", captured["marker"])

    def test_autonomous_motion_script_uses_template_skill(self):
        from backend.orchestrator import motion_video

        captured = {}

        class FakeEngine:
            def generate(self, *, agent, req):
                captured["template_id"] = req.template_id
                captured["content_type"] = req.content_type
                return types.SimpleNamespace(output={
                    "hook": "Your brain rewires itself 90 minutes into sleep.",
                    "beats": [
                        "In 2026 Houston labs tracked 400 sleepers a night.",
                        "Cut sleep to 5 hours and recall drops 40 percent.",
                    ],
                    "call_to_action": "Save this for tonight.",
                    "caption": "Sleep is when the sorting happens.",
                })

        def fake_render(key, beats, out_dir, **kwargs):
            return {"video_path": "/nonexistent/motion.mp4"}

        with patch("backend.content_engine.engine.ContentGenerationEngine",
                   FakeEngine), patch(
                       "backend.video_pipeline.motion_design."
                       "render_motion_script", fake_render), patch.object(
                           motion_video, "_reserve_render_quota",
                           lambda *a, **k: None):
            outcome = motion_video._render_motion_template(
                _agent(), "how sleep rewires the brain",
                "mindsetvibrations", None)
        self.assertEqual(captured["template_id"], "mindsetvibrations")
        self.assertEqual(outcome.status, "rendered")

    def test_motion_art_prompts_carry_template_skill(self):
        from backend.video_pipeline.motion_design import (
            colored_pencil_illustration_prompt,
            storyboard_panel_prompt,
        )

        pencil = colored_pencil_illustration_prompt("a fox under a tree")
        self.assertIn(
            resolve_skill(template_id="colored-pencil",
                          compact=True).marker, pencil)
        self.assertIn("Colored pencil", pencil)
        board = storyboard_panel_prompt("a fox under a tree")
        self.assertIn(
            resolve_skill(template_id="storyboard-film",
                          compact=True).marker, board)
        self.assertIn("storyboard panel", board)

    def test_image_paths_carry_image_skill(self):
        from backend.media_engine import ai_image
        from backend.media_engine.prompting import build_image_prompt

        prompt = build_image_prompt(
            kind="infographic", title="t", text="saving money",
            top_text=None, bottom_text=None)
        self.assertIn(resolve_skill(family="image", compact=True).marker,
                      prompt)

        captured = {}

        class FakeImages:
            def generate(self, *, prompt, size):
                captured["prompt"] = prompt
                return b"png"

        with patch.object(ai_image.settings, "ai_image_enabled", True), \
                patch.object(ai_image, "_provider", lambda: FakeImages()):
            ai_image.generate_ai_image(kind="illustration", prompt="a fox")
        if True:
            self.assertIn(
                resolve_skill(family="image", compact=True).marker,
                captured["prompt"])

    def test_judge_stamps_rubric_skill(self):
        from backend.orchestrator.judge import score_draft

        result = score_draft(
            "The Moon drifts 3.8 cm a year. Houston tracked it in "
            "2026, and the gap keeps growing every single year.",
            guardrails={}, topic="the Moon")
        self.assertEqual(result["skill"]["skill_id"], "judge")
        self.assertEqual(result["skill"]["sha256"],
                         resolve_skill(purpose="judge").sha256)

    def test_autorubric_guidelines_carry_judge_skill(self):
        captured = {}

        class FakeCriterion:
            def __init__(self, **kwargs):
                pass

        class FakeRubric:
            def __init__(self, criteria, guidelines=None):
                captured["guidelines"] = guidelines

            async def grade(self, text, grader):
                return types.SimpleNamespace(
                    score=0.9, report=[], error=None)

        fake = types.ModuleType("autorubric")
        fake.Criterion = FakeCriterion
        fake.LLMConfig = lambda **kwargs: object()
        fake.Rubric = FakeRubric
        graders = types.ModuleType("autorubric.graders")
        graders.CriterionGrader = lambda **kwargs: object()
        fake.graders = graders

        from backend.integrations import autorubric_judge

        with patch.dict(sys.modules,
                        {"autorubric": fake, "autorubric.graders": graders}), \
                patch.object(autorubric_judge, "_require_config",
                             lambda: "openai/test"):
            result = autorubric_judge.score_draft_with_autorubric(
                "A draft.", topic="space")
        self.assertTrue(result["passed"])
        self.assertIn(resolve_skill(purpose="judge").marker,
                      captured["guidelines"])


class GatewayInjectionTests(unittest.TestCase):
    def setUp(self):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.pool import StaticPool

        import backend.models  # noqa: F401
        from backend.models.base import Base

        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)

    def _enqueue(self, **kwargs):
        from backend.gateway import service

        db = self.Session()
        try:
            return service.enqueue(db, **kwargs)
        finally:
            db.close()

    def test_template_media_row_carries_skill(self):
        row = self._enqueue(
            kind="image", prompt={"prompt": "draw a fox"},
            params={"template_id": "colored-pencil"}, user_id=7)
        block = resolve_skill(template_id="colored-pencil", compact=True)
        self.assertIn(block.marker, row.prompt_json["prompt"])
        self.assertEqual(row.params_json["skill_id"], block.skill_id)
        self.assertEqual(row.params_json["skill_hash"], block.sha256)

    def test_purpose_template_row_carries_skill_once(self):
        from backend.video_pipeline.motion_design import (
            colored_pencil_illustration_prompt)

        prompt = colored_pencil_illustration_prompt("a fox")
        row = self._enqueue(
            kind="image", prompt={"prompt": prompt},
            params={"purpose": "colored-pencil"}, user_id=7)
        block = resolve_skill(template_id="colored-pencil", compact=True)
        self.assertEqual(row.prompt_json["prompt"].count(block.marker), 1)

    def test_unknown_template_row_is_refused(self):
        from backend.gateway import service

        with self.assertRaises(service.GatewayValidationError):
            self._enqueue(
                kind="image", prompt={"prompt": "draw"},
                params={"template_id": "not-a-template"}, user_id=7)

    def test_generic_rows_get_family_skill(self):
        row = self._enqueue(
            kind="image", prompt={"prompt": "a cat"}, user_id=7)
        self.assertIn(resolve_skill(family="image", compact=True).marker,
                      row.prompt_json["prompt"])
        row = self._enqueue(
            kind="text",
            prompt={"system_prompt": "s", "user_prompt": "u"}, user_id=7)
        self.assertIn(resolve_skill(purpose="general").marker,
                      row.prompt_json["system_prompt"])


if __name__ == "__main__":
    unittest.main()
