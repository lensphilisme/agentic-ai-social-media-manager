"""Proposal 4 tests: the per-template wordless variant is real (P4 §5 open item).

``PipelineSettings.captions_mode`` (``"captions"`` | ``"none"``) is a real
per-template field, default ``"captions"``. A template that sets
``"none"`` renders wordless: no captions burned on any of the three
render paths (AI-provider, classic, moneyprinter). ``generate_ai_video``
resolves an effective mode: an explicit ``captions_mode`` wins; ``None``
(not passed) falls back to the template's pipeline mode.

History: the field was built for the Visual Comedy template, which set
``"none"`` — comedy was the template whose whole point was visual-first.
That template was REMOVED 2026-12-01 (user decision: comedy will use
the film template when added; anything needing real voice from the
video is a film/ads, not a template). No shipped template sets
``"none"`` today, so these tests exercise the mechanism through a
wordless COPY of crayo-style injected into the registry — the field
itself is generic and must keep working for whatever template opts in
next.

The render tests need the Kokoro TTS service (services/kokoro-tts/ on
:8880). When it is unreachable they SKIP with a clear message — the voice
is never faked. The render asserts the burn's own record: in ``"none"``
mode ``burn_in`` writes no ``.ass`` sidecar, so ``ass_path`` is ``None``
and no ``video.ass`` exists next to the output; with captions the sidecar
exists and is non-empty.
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401  (register all models)
from backend.content_engine.models import ContentResponse
from backend.models.agent import Agent
from backend.models.page import Page
from backend.models.user import User
from backend.models.base import Base
from backend.video_pipeline.video_templates import (
    VIDEO_TEMPLATES,
    list_video_templates,
    validate_video_template,
)
from config.settings import settings

KOKORO_BASE_URL = os.environ.get("KOKORO_BASE_URL", "http://127.0.0.1:8880")


def _kokoro_available() -> bool:
    try:
        with urllib.request.urlopen(KOKORO_BASE_URL + "/docs", timeout=5) as resp:
            return resp.status == 200
    except Exception:
        return False


def _wordless_copy():
    """crayo-style with captions_mode="none" — the wordless variant the
    removed comedy template used to carry, as a test-only stand-in."""
    base = VIDEO_TEMPLATES["crayo-style"]
    return base.model_copy(update={
        "pipeline": base.pipeline.model_copy(update={"captions_mode": "none"}),
    })


def _video_script_output():
    """Reel-script output that passes the moneyprinter §6.5 gate."""
    return {
        "hook": "Did you know the Moon is drifting away from Earth?",
        "beats": [
            "It moves about 3.8 cm further away every year, and Houston tracked it in 2026.",
            "That slow drift is changing our tides and the future of space travel.",
        ],
        "call_to_action": "What do you think we should explore next?",
        "caption": "The Moon is drifting away, 3.8 cm every year.",
    }


class FakeEngine:
    """Stand-in for ContentGenerationEngine returning a canned script."""

    def __init__(self, output):
        self._output = output

    def generate(self, *, agent, req):
        return ContentResponse(
            agent_id=req.agent_id,
            platform="facebook",
            content_type=req.content_type,
            topic=req.spec.topic,
            provider="fake",
            output=self._output,
        )


def _in_memory_db():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return engine, sessionmaker(engine, autoflush=False)


class RegistryTests(unittest.TestCase):
    def test_wordless_mode_is_a_real_per_template_field(self):
        copy = _wordless_copy()
        self.assertEqual(copy.pipeline.captions_mode, "none")
        self.assertEqual(validate_video_template(copy), [], copy.key)

    def test_all_templates_default_to_captions(self):
        # No shipped template opts in to "none" since the Visual Comedy
        # template was removed (2026-12-01); the field stays for any
        # template that opts in later.
        for key, tpl in VIDEO_TEMPLATES.items():
            with self.subTest(template=key):
                self.assertEqual(tpl.pipeline.captions_mode, "captions")

    def test_invalid_captions_mode_fails_validation(self):
        base = VIDEO_TEMPLATES["crayo-style"]
        tpl = base.model_copy(update={
            "pipeline": base.pipeline.model_copy(
                update={"captions_mode": "auto"}),
        })
        problems = validate_video_template(tpl)
        self.assertTrue(any("captions_mode" in p for p in problems), problems)

    def test_list_endpoint_exposes_captions_mode(self):
        by_key = {entry["key"]: entry for entry in list_video_templates()}
        for key, entry in by_key.items():
            with self.subTest(template=key):
                self.assertIn(entry["pipeline"]["captions_mode"],
                              ("captions", "none"))
        self.assertEqual(
            by_key["crayo-style"]["pipeline"]["captions_mode"], "captions")


class WordlessRenderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.engine, self.sessions = _in_memory_db()
        with self.sessions() as db:
            db.add(User(id=1, email="one@test.local", password="x", plan="admin"))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="one",
                        access_token="tok", page_name="Anna FB"))
            db.flush()
            db.add(Agent(id=1, user_id=1, page_id=1, name="Anna",
                         description="Test influencer about space", niche="space"))
            db.commit()
        self.patches = [
            patch("backend.db.session.SessionLocal", self.sessions),
            patch("backend.manual.video_service.ContentGenerationEngine",
                  lambda: FakeEngine(_video_script_output())),
            patch.object(settings, "kokoro_base_url", KOKORO_BASE_URL),
            patch.object(settings, "media_local_dir", self.tmp.name),
            # Wordless variant under test: crayo-style with "none".
            patch.dict(
                "backend.video_pipeline.video_templates.VIDEO_TEMPLATES",
                {"crayo-style": _wordless_copy()},
            ),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.engine.dispose()
        self.tmp.cleanup()

    def _render(self, **kwargs):
        from backend.manual.video_service import generate_ai_video

        with self.sessions() as db:
            agent = db.get(Agent, 1)
            return generate_ai_video(agent=agent, prompt="space exploration", db=db, **kwargs)

    def _assert_no_burned_captions(self, result):
        video = Path(result["video_path"])
        self.assertTrue(video.is_file(), result)
        # burn_in in "none" mode writes no .ass sidecar — that is the
        # burn's own record that no captions were written.
        self.assertIsNone(result["ass_path"], result)
        self.assertFalse(video.with_suffix(".ass").exists(),
                         f"unexpected ASS sidecar next to {video}")
        self.assertEqual(result["report"]["captions_mode"], "none")

    def _assert_captions_burned(self, result):
        video = Path(result["video_path"])
        self.assertTrue(video.is_file(), result)
        self.assertIsNotNone(result["ass_path"], result)
        ass = Path(result["ass_path"])
        self.assertTrue(ass.is_file(), result)
        self.assertGreater(ass.stat().st_size, 0)
        self.assertEqual(result["report"]["captions_mode"], "captions")

    def test_wordless_copy_renders_wordless_by_default(self):
        """Wordless template + no explicit captions_mode → wordless, via
        its moneyprinter path (crayo-style's pipeline render_style)."""
        if not _kokoro_available():
            self.skipTest(f"Kokoro TTS not reachable at {KOKORO_BASE_URL}")
        result = self._render(video_template="crayo-style")
        self.assertEqual(result["render_style"], "moneyprinter")
        self.assertEqual(result["video_template"], "crayo-style")
        self._assert_no_burned_captions(result)

    def test_explicit_captions_overrides_wordless_default(self):
        """An explicit captions_mode="captions" still wins over the
        template's wordless default."""
        if not _kokoro_available():
            self.skipTest(f"Kokoro TTS not reachable at {KOKORO_BASE_URL}")
        result = self._render(video_template="crayo-style",
                              captions_mode="captions")
        self.assertEqual(result["render_style"], "moneyprinter")
        self._assert_captions_burned(result)

    def test_other_template_still_burns_captions_by_default(self):
        """A template with no explicit mode keeps captions."""
        if not _kokoro_available():
            self.skipTest(f"Kokoro TTS not reachable at {KOKORO_BASE_URL}")
        result = self._render(video_template="documentary-style")
        self.assertEqual(result["render_style"], "moneyprinter")
        self._assert_captions_burned(result)


if __name__ == "__main__":
    unittest.main()
