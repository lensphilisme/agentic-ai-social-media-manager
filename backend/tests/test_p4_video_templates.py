"""P4 tests: deep video templates — visuals, pixel by pixel.

Unittest style. Covers: the registry loads 6 templates; every template
has visual_grammar + prompt_block + pipeline settings with valid keys
(caption key exists, MoneyPrinter overrides are known AND honoured,
pacing niche exists in the P3 pacing table); each template renders a
real clip (short, canned script, real Kokoro TTS) with its pipeline
settings applied; the template's prompt block is present in the composed
generation prompt; thumbnails exist for every template and are real files
(non-empty, valid JPEG, 540x960); the video flow requires an explicit
``video_template`` choice (no silent default — a missing choice is a
400-style ValueError), and an unknown key is a 400-style ValueError.

The render tests need the Kokoro TTS service (services/kokoro-tts/ on
:8880, or KOKORO_BASE_URL). When it is unreachable they SKIP with a clear
message — a skipped render test is honest, a faked voice is not. The
voice is never substituted with a tone wav here: the point of the test
is the real Kokoro path.
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import re
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401  (register all models)
from backend.captions.ass_templates import TEMPLATES as CAPTION_TEMPLATES
from backend.content_engine.models import ContentResponse
from backend.models.agent import Agent
from backend.models.page import Page
from backend.models.user import User
from backend.models.base import Base
from backend.orchestrator.pacing import SEEDS as PACING_SEEDS
from backend.video_pipeline.moneyprinter_config import (
    BPM_BY_CATEGORY,
    HOLD_TABLE,
    MPT_DEFAULTS,
)
from backend.video_pipeline.video_templates import (
    CANNED_SCRIPTS,
    DEFAULT_VIDEO_TEMPLATE,
    VIDEO_TEMPLATES,
    get_video_template,
    list_video_templates,
    resolve_video_template,
    thumbnail_path,
    validate_mpt_overrides,
    validate_video_template,
)
from config.settings import settings

KOKORO_BASE_URL = os.environ.get("KOKORO_BASE_URL", "http://127.0.0.1:8880")

EXPECTED_KEYS = {
    "zack-d-style", "crayo-style", "documentary-style", "motivation-style",
    "finance-authority-style", "story-style",
}


def _kokoro_available() -> bool:
    try:
        with urllib.request.urlopen(KOKORO_BASE_URL + "/docs", timeout=5) as resp:
            return resp.status == 200
    except Exception:
        return False


def _is_jpeg(path: Path) -> bool:
    data = path.read_bytes()[:3]
    return data[:2] == b"\xff\xd8" and len(path.read_bytes()) > 1000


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
    def test_six_templates_load(self):
        self.assertEqual(set(VIDEO_TEMPLATES), EXPECTED_KEYS)
        self.assertGreaterEqual(len(VIDEO_TEMPLATES), 6)

    def test_default_template_is_explicit(self):
        # DEFAULT_VIDEO_TEMPLATE is the picker's starting selection, shown
        # in the UI — the backend never applies it on its own: no choice
        # raises instead of silently falling back.
        self.assertEqual(DEFAULT_VIDEO_TEMPLATE, "zack-d-style")
        for missing in (None, ""):
            with self.subTest(missing=missing):
                with self.assertRaises(ValueError) as ctx:
                    resolve_video_template(missing)
                self.assertIn("Pick a video template", str(ctx.exception))
        self.assertIs(resolve_video_template("zack-d-style"),
                      VIDEO_TEMPLATES["zack-d-style"])

    def test_unknown_key_raises(self):
        with self.assertRaises(ValueError) as ctx:
            get_video_template("not-a-template")
        self.assertIn("zack-d-style", str(ctx.exception))

    def test_every_template_validates(self):
        for key, tpl in VIDEO_TEMPLATES.items():
            with self.subTest(template=key):
                self.assertEqual(validate_video_template(tpl), [], key)

    def test_visual_grammar_complete(self):
        for key, tpl in VIDEO_TEMPLATES.items():
            with self.subTest(template=key):
                g = tpl.visual_grammar
                for field in ("framing", "text_placement", "broll_rules",
                              "cut_rhythm_s", "transitions", "color_palette",
                              "caption_notes", "shot_hold_s", "zoom_rules",
                              "sound", "ending"):
                    self.assertTrue(getattr(g, field).strip(), f"{key}.{field} empty")
                self.assertGreater(g.text_size_pct, 1.0)
                self.assertLessEqual(g.text_size_pct, 10.0)

    def test_prompt_block_present_and_real(self):
        for key, tpl in VIDEO_TEMPLATES.items():
            with self.subTest(template=key):
                self.assertIn("VIDEO TEMPLATE", tpl.prompt_block)
                self.assertGreater(len(tpl.prompt_block), 200)

    def test_caption_keys_exist(self):
        for key, tpl in VIDEO_TEMPLATES.items():
            with self.subTest(template=key):
                self.assertIn(tpl.visual_grammar.caption_template, CAPTION_TEMPLATES)
                self.assertIn(tpl.pipeline.caption_template, CAPTION_TEMPLATES)
                self.assertEqual(tpl.visual_grammar.caption_template,
                                 tpl.pipeline.caption_template)

    def test_mpt_overrides_are_known_and_honoured(self):
        for key, tpl in VIDEO_TEMPLATES.items():
            with self.subTest(template=key):
                for okey in tpl.pipeline.mpt_overrides:
                    self.assertIn(okey, MPT_DEFAULTS)
                # Re-validating must not raise.
                validate_mpt_overrides(tpl.pipeline.mpt_overrides)

    def test_mpt_override_validation_rejects(self):
        with self.assertRaises(ValueError):
            validate_mpt_overrides({"not_a_setting": 1})
        # Known MPT key, but NOT honoured by this render path (the
        # caption template owns the font size) — rejected, not ignored.
        with self.assertRaises(ValueError):
            validate_mpt_overrides({"font_size": 100})
        with self.assertRaises(ValueError):
            validate_mpt_overrides({"max_clip_duration": 99})
        with self.assertRaises(ValueError):
            validate_mpt_overrides({"video_transition_mode": "FadeIn"})

    def test_pacing_niche_exists_in_pacing_table(self):
        seeded = {row["niche"] for row in PACING_SEEDS}
        for key, tpl in VIDEO_TEMPLATES.items():
            with self.subTest(template=key):
                self.assertIn(tpl.pipeline.pacing_niche, seeded,
                              f"{key}: pacing niche {tpl.pipeline.pacing_niche!r} "
                              "has no row in the P3 pacing table")

    def test_bpm_category_and_hold_kind_exist(self):
        for key, tpl in VIDEO_TEMPLATES.items():
            with self.subTest(template=key):
                self.assertIn(tpl.pipeline.bpm_category, BPM_BY_CATEGORY)
                self.assertIn(tpl.pipeline.hold_kind, HOLD_TABLE)
                self.assertIn(tpl.pipeline.render_style, ("classic", "moneyprinter"))

    def test_canned_scripts_pass_the_script_gate(self):
        from backend.video_pipeline.moneyprinter import gate_script

        self.assertEqual(set(CANNED_SCRIPTS), EXPECTED_KEYS)
        for key, canned in CANNED_SCRIPTS.items():
            with self.subTest(template=key):
                result = gate_script(canned["script"], topic=canned["topic"])
                self.assertTrue(result["passed"])
                self.assertGreaterEqual(result["judge_score"], 60)


class PromptCompositionTests(unittest.TestCase):
    def test_prompt_block_is_composed_into_generation_prompt(self):
        from backend.prompts.loader import compose_system_prompt

        for key, tpl in VIDEO_TEMPLATES.items():
            with self.subTest(template=key):
                prompt = compose_system_prompt(video_template=key)
                # The exact block, not a paraphrase.
                self.assertIn(tpl.prompt_block, prompt)

    def test_no_template_leaves_prompt_unchanged(self):
        from backend.prompts.loader import compose_system_prompt

        base = compose_system_prompt()
        self.assertNotIn("VIDEO TEMPLATE", base)

    def test_unknown_template_in_prompt_raises(self):
        from backend.prompts.loader import compose_system_prompt

        with self.assertRaises(ValueError):
            compose_system_prompt(video_template="not-a-template")


class ThumbnailTests(unittest.TestCase):
    def test_thumbnails_exist_and_are_real_jpegs(self):
        from PIL import Image

        for key in sorted(VIDEO_TEMPLATES):
            with self.subTest(template=key):
                path = thumbnail_path(key)
                self.assertTrue(path.is_file(), f"no thumbnail for {key}")
                self.assertTrue(_is_jpeg(path), f"{key} thumbnail is not a JPEG")
                with Image.open(path) as img:
                    self.assertEqual(img.size, (540, 960), f"{key} thumbnail size")
                    self.assertEqual(img.format, "JPEG")

    def test_list_endpoint_shape(self):
        entries = list_video_templates()
        self.assertEqual(len(entries), len(VIDEO_TEMPLATES))
        by_key = {e["key"]: e for e in entries}
        self.assertTrue(by_key["zack-d-style"]["default"])
        for key, entry in by_key.items():
            with self.subTest(template=key):
                self.assertEqual(entry["thumbnail_url"], f"/templates/video/{key}/thumbnail")
                self.assertTrue(entry["thumbnail_exists"])
                self.assertIn("visual_grammar", entry)
                self.assertIn("pipeline", entry)


class UserFacingCopyTests(unittest.TestCase):
    """P4 rename (2026-11-29): short professional neutral display names,
    no creator/channel names, no "not 3D"-style disclaimers, no over-wording
    in anything the user sees — registry strings, the API list response,
    the Templates page and the Studio picker.

    Scope note: the scan covers PROSE strings only (name, description,
    system, visual_grammar). Internal keys are out of scope by design:
    template keys (``zack-d-style`` etc.) stay stable, prompt blocks are
    untouched (a later job), and the P0 caption key ``hormozi_classic``
    is an internal identifier, not display copy, so pipeline caption
    mappings are not scanned here.
    """

    # Creator / channel names that must never appear in user-facing copy.
    BANNED_CREATORS = [
        "Zack", "Crayo", "Kurzgesagt", "Hormozi", "MrBallen", "JCS",
        "Zach King", "Khaby", "MagnatesMedia", "ColdFusion",
        "Economics Explained", "Alux", "Colin Amazing", "Daniel LaBelle",
        "PandaStudio",
    ]
    # Disclaimers about what a render is not, and over-worded apologies.
    BANNED_DISCLAIMERS = [
        "not 3d", "no 3d", "never claimed", "no stock footage", "no faces",
        "no gameplay", "reproduces the editing grammar", "not the imitation",
        "no hype", "no stock b-roll",
    ]
    FRONTEND_FILES = [
        "frontend/web/src/app/(panel)/templates/page.tsx",
        "frontend/web/src/app/(panel)/studio/ManualStudio.tsx",
    ]

    def _user_facing_strings(self):
        """(key, field, text) for every prose string that reaches the UI."""
        for key, tpl in VIDEO_TEMPLATES.items():
            yield key, "name", tpl.name
            yield key, "description", tpl.description
            yield key, "system", tpl.system
            for field, value in tpl.visual_grammar.model_dump().items():
                # caption_template is a P0 code key (e.g. "hormozi_classic"),
                # not prose — the caption mapping is asserted separately.
                if field == "caption_template":
                    continue
                if isinstance(value, str):
                    yield key, f"visual_grammar.{field}", value

    def _assert_no_banned_copy(self, label, text):
        lowered = text.lower()
        for name in self.BANNED_CREATORS:
            self.assertNotIn(
                name.lower(), lowered,
                f"{label}: creator name {name!r} in {text!r}",
            )
        # "fern" is a whole-word check only — a substring match would
        # false-positive inside ordinary words.
        self.assertNotRegex(
            text, re.compile(r"\bfern\b", re.IGNORECASE),
            f"{label}: creator name 'fern' in {text!r}",
        )
        for phrase in self.BANNED_DISCLAIMERS:
            self.assertNotIn(
                phrase, lowered,
                f"{label}: disclaimer {phrase!r} in {text!r}",
            )

    def test_no_creator_names_or_disclaimers_in_user_facing_strings(self):
        for key, field, text in self._user_facing_strings():
            with self.subTest(template=key, field=field):
                self._assert_no_banned_copy(f"{key}.{field}", text)

    def test_api_list_response_has_no_banned_copy(self):
        """GET /templates/video returns list_video_templates() — the same
        prose the UI renders, so scan the response payload, not just the
        registry objects."""
        for entry in list_video_templates():
            key = entry["key"]
            for field in ("name", "description", "system"):
                with self.subTest(template=key, field=field):
                    self._assert_no_banned_copy(
                        f"list[{key}].{field}", entry[field])
            for field, value in entry["visual_grammar"].items():
                # caption_template is a P0 code key, not prose (see above).
                if field == "caption_template":
                    continue
                if isinstance(value, str):
                    with self.subTest(template=key, field=f"visual_grammar.{field}"):
                        self._assert_no_banned_copy(
                            f"list[{key}].visual_grammar.{field}", value)

    def test_names_and_descriptions_are_short(self):
        """One short name plus at most one short description line per
        template — no over-wording."""
        for key, tpl in VIDEO_TEMPLATES.items():
            with self.subTest(template=key):
                self.assertLessEqual(len(tpl.name), 30, f"{key}: name too long")
                self.assertNotIn("\n", tpl.description)
                self.assertLessEqual(
                    len(tpl.description), 160,
                    f"{key}: description is more than one short line",
                )

    def test_keys_prompt_blocks_pipeline_and_thumbnails_unchanged(self):
        """The rename touched display copy only: keys, prompt blocks,
        pipeline settings, caption mappings and thumbnails still intact."""
        self.assertEqual(set(VIDEO_TEMPLATES), EXPECTED_KEYS)
        # Dedicated caption styles per template grammar (skill
        # alignment audit 2026-12-20): shared styles contradicted
        # declared size/accent/word-count grammar.
        expected_captions = {
            "zack-d-style": "what_if_pop",
            "crayo-style": "crayo_karaoke",
            "documentary-style": "documentary_lower",
            "motivation-style": "hormozi_observed",  # P5: watched default (lowercase, yellow for money/quote)
            "finance-authority-style": "finance_lower",
            "story-style": "story_serif",
        }
        for key, tpl in VIDEO_TEMPLATES.items():
            with self.subTest(template=key):
                self.assertIn("VIDEO TEMPLATE", tpl.prompt_block)
                self.assertGreater(len(tpl.prompt_block), 200)
                self.assertEqual(
                    tpl.pipeline.caption_template, expected_captions[key])
                self.assertEqual(
                    tpl.visual_grammar.caption_template, expected_captions[key])
                self.assertTrue(thumbnail_path(key).is_file())

    # Display forms for the frontend scan: the stable internal key
    # "zack-d-style" legitimately remains in ManualStudio.tsx, so the
    # frontend check looks for the display form "Zack D", not bare "Zack".
    FRONTEND_BANNED_CREATORS = [
        "Zack D", "Crayo", "Kurzgesagt", "Hormozi", "MrBallen", "JCS",
        "Zach King", "Khaby", "MagnatesMedia", "ColdFusion",
        "Economics Explained", "Alux", "Colin Amazing", "Daniel LaBelle",
        "PandaStudio",
    ]

    def test_frontend_picker_and_templates_page_have_no_banned_copy(self):
        """The Studio picker and Templates page copy — the other two
        user-facing surfaces — carry no creator names or disclaimers.
        Scanned line by line so a failure names the offending line."""
        root = Path(__file__).resolve().parents[2]
        for rel in self.FRONTEND_FILES:
            path = root / rel
            self.assertTrue(path.is_file(), f"missing frontend file {rel}")
            for lineno, line in enumerate(path.read_text().splitlines(), 1):
                label = f"{rel}:{lineno}"
                lowered = line.lower()
                for name in self.FRONTEND_BANNED_CREATORS:
                    with self.subTest(file=label):
                        self.assertNotIn(
                            name.lower(), lowered,
                            f"{label}: creator name {name!r} in {line.strip()!r}",
                        )
                for phrase in self.BANNED_DISCLAIMERS:
                    with self.subTest(file=label):
                        self.assertNotIn(
                            phrase, lowered,
                            f"{label}: disclaimer {phrase!r} in {line.strip()!r}",
                        )


class RenderTests(unittest.TestCase):
    """Each template renders a real clip (canned script + real Kokoro TTS).

    Slow (~1 min per template: Kokoro synthesis + Whisper timings +
    FFmpeg assembly). Skipped with a clear message when Kokoro is down —
    the voice is never faked.
    """

    def test_each_template_renders_with_its_pipeline(self):
        if not _kokoro_available():
            self.skipTest(f"Kokoro TTS not reachable at {KOKORO_BASE_URL} — "
                          "start services/kokoro-tts/ on :8880 to run render tests")
        from backend.captions.burn import probe_duration
        from backend.video_pipeline.video_templates import render_template_clip

        for key in sorted(VIDEO_TEMPLATES):
            with self.subTest(template=key):
                tpl = VIDEO_TEMPLATES[key]
                with tempfile.TemporaryDirectory() as tmp:
                    result = render_template_clip(
                        key=key, out_dir=Path(tmp) / key,
                        kokoro_base_url=KOKORO_BASE_URL,
                    )
                    video = Path(result["video_path"])
                    self.assertTrue(video.is_file(), f"{key}: no video rendered")
                    self.assertGreater(video.stat().st_size, 10_000)
                    duration = probe_duration(video)
                    self.assertGreater(duration, 2.0)
                    self.assertLess(duration, 60.0)
                    # Pipeline settings actually applied (not just recorded).
                    self.assertEqual(result["video_template"], key)
                    self.assertEqual(result["report"]["video_template"], key)
                    self.assertEqual(result["report"]["template"],
                                     tpl.pipeline.caption_template)
                    self.assertEqual(result["report"]["mpt_overrides"],
                                     tpl.pipeline.mpt_overrides)
                    self.assertEqual(result["report"]["hold_kind"],
                                     tpl.pipeline.hold_kind)
                    self.assertEqual(result["report"]["timing_source"], "whisper")
                    # Segment durations honour max_clip_duration.
                    cap = tpl.pipeline.mpt_overrides.get("max_clip_duration")
                    if cap is not None:
                        for seg in result["report"]["segments"]:
                            self.assertLessEqual(seg["duration_s"], float(cap) + 0.01)
                    # Thumbnail is a real extracted frame.
                    thumb = Path(result["thumbnail_path"])
                    self.assertTrue(thumb.is_file())
                    self.assertTrue(_is_jpeg(thumb))


class VideoFlowTests(unittest.TestCase):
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

    def test_video_template_selects_pipeline(self):
        if not _kokoro_available():
            self.skipTest(f"Kokoro TTS not reachable at {KOKORO_BASE_URL}")
        result = self._render(video_template="crayo-style")
        self.assertTrue(Path(result["video_path"]).is_file())
        self.assertEqual(result["video_template"], "crayo-style")
        self.assertEqual(result["template_key"], "crayo_karaoke")
        self.assertEqual(result["render_style"], "moneyprinter")
        self.assertEqual(result["report"]["video_template"], "crayo-style")
        self.assertEqual(result["report"]["template"], "crayo_karaoke")

    def test_no_choice_raises_no_silent_default(self):
        # No video_template means no render: the choice is required, and
        # the failure happens before any LLM call, voice, or render.
        with self.assertRaises(ValueError) as ctx:
            self._render()
        self.assertIn("Pick a video template", str(ctx.exception))

    def test_explicit_template_key_still_wins_for_caption(self):
        if not _kokoro_available():
            self.skipTest(f"Kokoro TTS not reachable at {KOKORO_BASE_URL}")
        result = self._render(video_template="zack-d-style", template_key="karaoke_fill")
        self.assertEqual(result["video_template"], "zack-d-style")
        self.assertEqual(result["template_key"], "karaoke_fill")

    def test_engine_loads_prompt_block_into_system_prompt(self):
        """The template's prompt block reaches the LLM via the real
        generation path (ContentGenerationEngine._generate), not just
        the loader in isolation."""
        from backend.content_engine.engine import ContentGenerationEngine
        from backend.content_engine.models import ContentRequest, ViralPostSpec

        captured: dict = {}

        class CapProvider:
            name = "cap"

            def generate_json(self, *, system_prompt, user_prompt):
                captured["system_prompt"] = system_prompt
                return {"hook": "x", "beats": [], "call_to_action": "",
                        "caption": ""}

        engine = object.__new__(ContentGenerationEngine)
        engine._provider = CapProvider()
        with self.sessions() as db:
            agent = db.get(Agent, 1)
            engine._generate(
                agent=agent,
                req=ContentRequest(
                    agent_id=1, platform="facebook",
                    content_type="reel_script",
                    spec=ViralPostSpec(topic="space"),
                    video_template="crayo-style",
                ),
            )
        self.assertIn(
            VIDEO_TEMPLATES["crayo-style"].prompt_block,
            captured.get("system_prompt", ""),
        )

    def test_unknown_video_template_is_a_400_style_error(self):
        with self.assertRaises(ValueError) as ctx:
            self._render(video_template="not-a-template")
        self.assertIn("zack-d-style", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
