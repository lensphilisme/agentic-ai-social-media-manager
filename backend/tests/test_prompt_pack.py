import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from unittest.mock import MagicMock

from backend.content_engine.engine import ContentGenerationEngine
from backend.content_engine.models import ContentRequest, ViralPostSpec
from backend.content_engine.prompts import SYSTEM_PROMPT
from backend.models.agent import Agent
from backend.prompts.loader import (
    banned_patterns,
    compose_system_prompt,
    find_banned,
    load_pack,
    pack_versions,
    resolve_platform,
    resolve_tone,
)

EXPECTED_PACK_FILES = {
    "system",
    "facebook",
    "x",
    "instagram",
    "story",
    "tone_bold",
    "tone_warm",
    "tone_news",
    "banned_patterns",
    "carousel",  # P2: carousel drafting guidance (version 1, additive only)
}

SAMPLE_PERSONA = {
    "username": "@anna",
    "adjectives": ["witty", "warm"],
    "bio": ["Space news, plainly told."],
    "topics": ["space news"],
    "postExamples": ["The Moon is drifting away from Earth. What should we explore next?"],
    "style": {"post": ["Short lines. Plain words."]},
}


def _agent(**overrides):
    values = {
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
        "persona": dict(SAMPLE_PERSONA),
    }
    values.update(overrides)
    return Agent(**values)


def _request(**overrides):
    values = {
        "agent_id": 1,
        "platform": "facebook",
        "content_type": "text_post",
        "spec": ViralPostSpec(topic="The Moon is drifting away from Earth"),
    }
    values.update(overrides)
    return ContentRequest(**values)


class PackLoaderTests(unittest.TestCase):
    def test_pack_loads_every_file(self):
        pack = load_pack()
        self.assertEqual(set(pack), EXPECTED_PACK_FILES)
        for name, text in pack.items():
            with self.subTest(name=name):
                self.assertTrue(text.strip(), f"{name} is empty")

    def test_pack_version_is_one_everywhere(self):
        # P1 bumped the five edited files to version 2 (banned_patterns +
        # system/facebook/x/instagram/story); the three tones are still 1.
        versions = pack_versions()
        self.assertEqual(set(versions), EXPECTED_PACK_FILES)
        expected = {
            "system": 2,
            "facebook": 2,
            "x": 2,
            "instagram": 2,
            "story": 2,
            "tone_bold": 1,
            "tone_warm": 1,
            "tone_news": 1,
            "banned_patterns": 2,
            "carousel": 1,
        }
        for name, version in versions.items():
            with self.subTest(name=name):
                self.assertEqual(version, expected[name])

    def test_banned_patterns_list_names_the_required_tells(self):
        patterns = [entry["pattern"] for entry in banned_patterns()]
        self.assertGreaterEqual(len(patterns), 50)
        required = [
            "_word_",
            "it's not about X, it's about Y",
            "delve",
            "in today's fast-paced world",
            "unlock",
            "elevate",
            "game-changer / game-changing",
            "moreover",
            "furthermore",
            "it's important to note",
            "in conclusion",
            "navigate / navigating",
            "tapestry",
            "landscape",
            "crucial",
            "\u2014",
            "As an AI",
        ]
        for pattern in required:
            with self.subTest(pattern=pattern):
                self.assertIn(pattern, patterns)
        # Every entry carries a one-line why.
        for entry in banned_patterns():
            with self.subTest(pattern=entry["pattern"]):
                self.assertTrue(entry["why"].strip())

    def test_scanner_catches_banned_drafts(self):
        cases = {
            "Let us delve into this topic.": ["delve"],
            "In today's fast-paced world, everything changes.": ["in today's fast-paced world"],
            "Unlock the secret and elevate your game.": ["unlock", "elevate"],
            "This is a game-changer, moreover it is crucial.": ["game-changer / game-changing", "moreover", "crucial"],
            "Furthermore, it's important to note the tapestry of this landscape.": [
                "furthermore",
                "it's important to note",
                "tapestry",
                "landscape",
            ],
            "In conclusion, we navigate the future.": ["in conclusion", "navigate / navigating"],
            "As an AI, I think this is _really_ good.": ["As an AI", "_word_"],
            "It's not about luck, it's about timing.": ["it's not about X, it's about Y"],
            "One thing \u2014 and then another.": ["\u2014"],
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                found = find_banned(text)
                for pattern in expected:
                    self.assertIn(pattern, found, f"{pattern!r} not found in {found}")

    def test_scanner_leaves_clean_text_alone(self):
        clean = (
            "The Moon is drifting away from Earth, about 3.8 cm a year. "
            "What should we explore next?"
        )
        self.assertEqual(find_banned(clean), [])

    def test_pack_files_themselves_contain_no_banned_pattern(self):
        pack = load_pack()
        for name, text in pack.items():
            if name == "banned_patterns":
                continue
            with self.subTest(name=name):
                self.assertEqual(find_banned(text), [], f"{name} contains a banned pattern")

    def test_composed_prompt_contains_no_banned_pattern(self):
        for platform in ("facebook", "x", "instagram", "story"):
            for tone in ("bold", "warm", "news"):
                with self.subTest(platform=platform, tone=tone):
                    prompt = compose_system_prompt(
                        platform=platform, tone=tone, persona=SAMPLE_PERSONA, agent_name="Anna"
                    )
                    self.assertEqual(find_banned(prompt), [])

    def test_tone_variants_produce_different_prompt_text(self):
        prompts = {
            tone: compose_system_prompt(platform="facebook", tone=tone)
            for tone in ("bold", "warm", "news")
        }
        self.assertEqual(len(set(prompts.values())), 3)
        self.assertIn("Tone: bold", prompts["bold"])
        self.assertIn("Tone: warm", prompts["warm"])
        self.assertIn("Tone: news", prompts["news"])

    def test_platform_variants_produce_different_prompt_text(self):
        prompts = {
            platform: compose_system_prompt(platform=platform, tone="warm")
            for platform in ("facebook", "x", "instagram", "story")
        }
        self.assertEqual(len(set(prompts.values())), 4)
        self.assertIn("Facebook caption formula", prompts["facebook"])
        self.assertIn("X caption formula", prompts["x"])
        self.assertIn("Instagram caption formula", prompts["instagram"])
        self.assertIn("Story formula", prompts["story"])

    def test_unknown_tone_and_platform_fall_back_cleanly(self):
        self.assertEqual(resolve_platform("myspace"), "facebook")
        self.assertEqual(resolve_platform(None), "facebook")
        self.assertEqual(resolve_platform("twitter"), "x")
        self.assertEqual(resolve_tone("mysterious"), "warm")
        self.assertEqual(resolve_tone(None), "warm")
        self.assertEqual(resolve_tone(""), "warm")
        self.assertEqual(resolve_tone("bold sarcastic funny"), "bold")
        fallback = compose_system_prompt(platform="myspace", tone="mysterious")
        default = compose_system_prompt(platform="facebook", tone="warm")
        self.assertEqual(fallback, default)

    def test_persona_fields_feed_the_prompt(self):
        prompt = compose_system_prompt(
            platform="facebook", tone="warm", persona=SAMPLE_PERSONA, agent_name="Anna"
        )
        self.assertIn("@anna", prompt)
        self.assertIn("witty", prompt)
        self.assertIn("space news", prompt)
        self.assertIn("The Moon is drifting away from Earth", prompt)
        self.assertIn("Short lines. Plain words.", prompt)

    def test_legacy_system_prompt_constant_is_clean(self):
        self.assertEqual(find_banned(SYSTEM_PROMPT), [])


class EnginePromptPackTests(unittest.TestCase):
    def _engine_with_mock_provider(self):
        provider = MagicMock()
        provider.name = "mock"
        provider.generate_json.return_value = {"body": "Hello from the mock.", "hashtags": ["#space"]}
        engine = object.__new__(ContentGenerationEngine)
        engine._provider = provider
        return engine, provider

    def test_engine_loads_pack_and_passes_it_as_system_prompt(self):
        engine, provider = self._engine_with_mock_provider()
        response = engine._generate(agent=_agent(), req=_request())
        self.assertEqual(response.output, {"body": "Hello from the mock.", "hashtags": ["#space"]})
        provider.generate_json.assert_called_once()
        kwargs = provider.generate_json.call_args.kwargs
        system_prompt = kwargs["system_prompt"]
        # The composed pack prompt, not the old hardcoded constant.
        self.assertIn("Human voice: core system prompt", system_prompt)
        self.assertIn("Facebook caption formula", system_prompt)
        self.assertIn("Tone: bold", system_prompt)
        self.assertIn("@anna", system_prompt)
        self.assertIn("The Moon is drifting away from Earth", kwargs["user_prompt"])
        # Plumbing proof: the prompt the LLM would receive is itself clean.
        self.assertEqual(find_banned(system_prompt), [])

    def test_engine_story_content_uses_story_formula(self):
        engine, provider = self._engine_with_mock_provider()
        engine._generate(agent=_agent(), req=_request(content_type="story_image"))
        system_prompt = provider.generate_json.call_args.kwargs["system_prompt"]
        self.assertIn("Story formula", system_prompt)
        self.assertEqual(find_banned(system_prompt), [])

    def test_engine_unknown_tone_falls_back_to_warm(self):
        engine, provider = self._engine_with_mock_provider()
        req = _request(spec=ViralPostSpec(topic="The Moon is drifting away", tone=["mysterious"]))
        engine._generate(agent=_agent(tone="mysterious", persona={}), req=req)
        system_prompt = provider.generate_json.call_args.kwargs["system_prompt"]
        self.assertIn("Tone: warm", system_prompt)
        self.assertNotIn("Tone: bold", system_prompt)
        self.assertNotIn("Tone: news", system_prompt)


if __name__ == "__main__":
    unittest.main()
