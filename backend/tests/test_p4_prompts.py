"""P4 prompt rebuild tests: every video template's prompt_block is a
COMPLETE AI-video-generation prompt (2026-11-29 rebuild).

The user corrected P4: a "template" is the ACTUAL VIDEO RENDER, not only
the caption — each prompt_block must be the exact prompt to feed an AI
video model so it generates a video in that style. The 3D what-if
template is built DIRECTLY from frames watched live in the browser,
frame by frame, 2026-11-29 19:35-19:39 EST (two vertical 9:16 what-if
Shorts); the other five were rebuilt the same way from 10 videos per
system watched live 2026-11-29 21:57-22:18 EST
(docs/research/watched-visuals-02-faceless.md through -06-storyteller.md),
folded into docs/research/video-visuals.md §§2-6 — see
WatchedCorrectionsTests below, which pins each correction.

Unittest style. Covers: every prompt_block carries all seven AI-video
prompt fields (framing, camera, render look, colour palette, shot
rhythm, on-screen text rules, script guidance) as labelled sections;
no creator names and no "not 3D"-style disclaimers in any prompt_block;
the What-If prompt and grammar carry the observed frame measurements
(hard cuts only, locked-off camera, in-place transformations, one
palette, 60-90% frame height, ~1/12 text); the rebuilt prompt is still
composed into the generation prompt by the loader; the What-If template
— the one whose pipeline changed (ZoomIn -> hard cuts) — still renders
a real clip through the local pipeline. The other five templates render
in test_p4_video_templates.py (per-template render tests, run in the
same suite); their pipelines did not change in this rebuild, only their
prompt text did.

The render test needs the Kokoro TTS service (services/kokoro-tts/ on
:8880, or KOKORO_BASE_URL). When it is unreachable it SKIPS with a
clear message — a skipped render test is honest, a faked voice is not.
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

from backend.video_pipeline.video_templates import (
    VIDEO_TEMPLATES,
    get_video_template,
)

KOKORO_BASE_URL = os.environ.get("KOKORO_BASE_URL", "http://127.0.0.1:8880")


def _kokoro_available() -> bool:
    try:
        with urllib.request.urlopen(KOKORO_BASE_URL + "/docs", timeout=5) as resp:
            return resp.status == 200
    except Exception:
        return False


#: The seven labelled sections every AI-video prompt must carry.
REQUIRED_LABELS = (
    "FRAMING:",
    "CAMERA:",
    "LOOK:",
    "COLOUR:",
    "RHYTHM:",
    "TEXT:",
    "SCRIPT:",
)

#: Creator / channel names that must never appear in a prompt_block.
#: The prompt is the deliverable the user reads and feeds to a video
#: model — short professional names only, no creator names.
BANNED_CREATORS = [
    "Zack", "Crayo", "Kurzgesagt", "Hormozi", "MrBallen", "JCS",
    "Zach King", "Khaby", "MagnatesMedia", "ColdFusion",
    "Economics Explained", "Alux", "Colin Amazing", "Daniel LaBelle",
    "PandaStudio",
]

#: Disclaimers about what a render is not, and over-worded apologies.
BANNED_DISCLAIMERS = [
    "not 3d", "no 3d", "never claimed", "no stock footage", "no faces",
    "no gameplay", "reproduces the editing grammar", "not the imitation",
    "no hype", "no stock b-roll", "no 3d engine", "cannot produce",
]


class AIVideoPromptTests(unittest.TestCase):
    def test_every_prompt_is_a_complete_ai_video_prompt(self):
        """All seven labelled fields present, in order, in every block."""
        for key, tpl in VIDEO_TEMPLATES.items():
            with self.subTest(template=key):
                self.assertIn("VIDEO TEMPLATE", tpl.prompt_block)
                self.assertIn("GENERATE THIS VIDEO", tpl.prompt_block)
                positions = []
                for label in REQUIRED_LABELS:
                    self.assertIn(
                        label, tpl.prompt_block,
                        f"{key}: prompt missing {label!r}",
                    )
                    positions.append(tpl.prompt_block.index(label))
                self.assertEqual(
                    positions, sorted(positions),
                    f"{key}: prompt sections out of order",
                )
                self.assertGreater(len(tpl.prompt_block), 200)

    def test_no_creator_names_or_disclaimers_in_prompt_blocks(self):
        for key, tpl in VIDEO_TEMPLATES.items():
            with self.subTest(template=key):
                lowered = tpl.prompt_block.lower()
                for name in BANNED_CREATORS:
                    self.assertNotIn(
                        name.lower(), lowered,
                        f"{key}: creator name {name!r} in prompt_block",
                    )
                for phrase in BANNED_DISCLAIMERS:
                    self.assertNotIn(
                        phrase, lowered,
                        f"{key}: disclaimer {phrase!r} in prompt_block",
                    )

    def test_what_if_prompt_is_built_from_observed_frames(self):
        """The observed measurements (watched live 2026-11-29) are in the
        prompt itself, not only in the research doc."""
        tpl = get_video_template("zack-d-style")
        prompt = tpl.prompt_block
        for fragment in (
            "60–90% of frame height",   # one subject, dead-centre
            "locked-off",               # camera: no orbit / whip-pan / handheld
            "hard cuts only",           # no fades, dissolves, or wipes
            "in place",                 # transformations replace the cut
            "1/12 of frame height",     # caption size, observed
            "15–20% up from the bottom",  # caption position, observed
            "one palette per video",    # warm/earthy OR cold blue
            "stylised-realistic, not photoreal",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, prompt)

    def test_what_if_prompt_carries_20_video_findings(self):
        """The 20-video watch (2026-11-29 19:59-20:14 EST, first 20 Shorts
        in Latest order) is in the prompt as fixed core + variables:
        same models, teal/cyan studio + one location, static camera,
        slow gestures, shared caption system; physics set, scale trick,
        key-object geometry, math as prop only."""
        tpl = get_video_template("zack-d-style")
        prompt = tpl.prompt_block
        for fragment in (
            "same stylised models",      # same man and woman, every video
            "teal/cyan",                 # flat studio background
            "ONE detailed interior or exterior",  # never more than one location
            "slow, deliberate hand and body gestures",
            "top-down",                  # close-up, medium, top-down, low-angle
            "Shallow depth of field",
            "SCALE TRICK",               # macro / miniature / cosmic / human-scale
            "miniature",
            "cosmic",
            "torus",                     # key-object geometry
            "MATH AS PROP ONLY",
            "no numbers at all",         # scale by comparison, not figures
            "21–31 seconds",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, prompt)
        grammar = tpl.visual_grammar
        self.assertIn("teal/cyan", grammar.framing)
        self.assertIn("drops out", grammar.caption_notes)

    def test_what_if_grammar_matches_observed_frames(self):
        """The grammar fields were corrected to the watched frames:
        caption ~1/12 of frame height, hard cuts only, locked-off camera,
        and the pipeline transition changed from ZoomIn to hard cuts."""
        tpl = get_video_template("zack-d-style")
        grammar = tpl.visual_grammar
        self.assertAlmostEqual(grammar.text_size_pct, 8.3, places=1)
        self.assertIn("Hard cuts only", grammar.transitions)
        # The observed rule is "no fades/wipes" — the words appear as a
        # negation, so assert the negation, not the absence of the word.
        self.assertIn("no fades", grammar.transitions.lower())
        self.assertIn("no fades, dissolves, or wipes", grammar.transitions.lower())
        self.assertNotIn("circle-open", grammar.transitions.lower())
        self.assertNotIn("slide", grammar.transitions.lower())
        self.assertIn("Locked-off", grammar.zoom_rules)
        self.assertIn("60–90%", grammar.framing)
        self.assertIsNone(
            tpl.pipeline.mpt_overrides.get("video_transition_mode"),
            "what-if renders hard cuts only — no ZoomIn transition",
        )

    def test_rebuilt_prompt_is_composed_into_generation_prompt(self):
        """The loader still composes the exact rebuilt block (not a
        paraphrase) into the generation prompt, for every template."""
        from backend.prompts.loader import compose_system_prompt

        for key, tpl in VIDEO_TEMPLATES.items():
            with self.subTest(template=key):
                prompt = compose_system_prompt(video_template=key)
                self.assertIn(tpl.prompt_block, prompt)
                self.assertIn("GENERATE THIS VIDEO", prompt)

    def test_what_if_still_renders_through_local_pipeline(self):
        """The template whose pipeline changed (ZoomIn -> None) still
        renders a real clip: canned script + real Kokoro TTS, hard cuts,
        frame extractable as a thumbnail."""
        if not _kokoro_available():
            self.skipTest(
                f"Kokoro TTS not reachable at {KOKORO_BASE_URL} — "
                "start services/kokoro-tts/ on :8880 to run render tests"
            )
        from backend.video_pipeline.video_templates import (
            extract_thumbnail_frame,
            render_template_clip,
        )

        with tempfile.TemporaryDirectory() as tmp:
            result = render_template_clip(
                key="zack-d-style",
                out_dir=Path(tmp) / "what-if",
                kokoro_base_url=KOKORO_BASE_URL,
            )
            video = Path(result["video_path"])
            self.assertTrue(video.is_file(), "render produced no video file")
            self.assertGreater(video.stat().st_size, 10_000)
            self.assertEqual(result["video_template"], "zack-d-style")
            thumb = extract_thumbnail_frame(video, Path(tmp) / "thumb.jpg")
            self.assertTrue(thumb.is_file())
            self.assertGreater(thumb.stat().st_size, 1_000)


def _grammar_prose(template) -> str:
    """All user-facing grammar prose for one template (the P0 caption
    key is an internal identifier, not prose — excluded, as in
    test_p4_video_templates.UserFacingCopyTests)."""
    return " ".join(
        value
        for field, value in template.visual_grammar.model_dump().items()
        if field != "caption_template" and isinstance(value, str)
    )


class WatchedCorrectionsTests(unittest.TestCase):
    """The five non-What-If templates rebuilt from WATCHED footage:
    10 videos per system, watched live 2026-11-29 21:57-22:18 EST
    (docs/research/watched-visuals-02-faceless.md through -06-storyteller.md).
    Each test pins one correction from those files — the old
    reconstruction claim must be gone from the prompt AND the grammar,
    and the observed replacement must be present. The What-If template
    is untouched by this rebuild (its tests above still pin the
    2-video + 20-video watches)."""

    def test_faceless_has_no_split_screen(self):
        """Watched 02: none of the 10 is a split screen — gameplay fills
        the whole frame full-bleed and the text is an overlay on top.
        The old 'split screen — top half text / bottom half gameplay'
        description was wrong."""
        tpl = get_video_template("crayo-style")
        for text in (tpl.prompt_block, _grammar_prose(tpl)):
            self.assertNotIn("split screen", text.lower())
            self.assertNotIn("split-screen", text.lower())
        self.assertIn("full-bleed", tpl.prompt_block)
        self.assertIn("no cuts in the gameplay", tpl.prompt_block)
        # The loop IS observed for faceless (9 of 10) — it stays here.
        self.assertIn("loops seamlessly", tpl.prompt_block)
        # Three observed text treatments, not one fixed caption rule.
        for treatment in ("white card", "word-by-word captions", "fake-chat"):
            self.assertIn(treatment, tpl.prompt_block)

    def test_documentary_title_card_and_payoff(self):
        """Watched 03: a huge title card in the first ~2 s in every
        video; the payoff lands in the last ~10-15%, not 'withheld to
        the final third'. Burned-in type is a graphic object (pill /
        ribbon / cloud) and BOTH modes are real — text-heavy diagrams
        AND near-wordless scale."""
        tpl = get_video_template("documentary-style")
        prompt = tpl.prompt_block
        self.assertIn("first ~2 seconds", prompt)
        self.assertIn("10–15%", prompt)
        self.assertIn("pill", prompt)
        self.assertIn("text- and number-heavy", prompt)
        self.assertIn("near-wordless", prompt)
        for old_claim in (
            "almost no on-screen text",
            "text is rare",
            "final third",
            "no caption, no title card",
            "End in silence",
        ):
            self.assertNotIn(old_claim, prompt)
            self.assertNotIn(old_claim, _grammar_prose(tpl))
        self.assertNotIn("60–90", _grammar_prose(tpl))

    def test_motivation_no_zoom_drift(self):
        """Watched 04: no smooth zoom drift observed anywhere — cuts and
        punch-ins only. The default caption is white bold LOWERCASE;
        yellow is reserved for money figures and quoted speech."""
        tpl = get_video_template("motivation-style")
        for text in (tpl.prompt_block, _grammar_prose(tpl)):
            self.assertNotIn("zoom drift", text.lower())
        self.assertIn("110–120%", tpl.prompt_block)
        self.assertIn("lowercase", tpl.prompt_block)
        self.assertIn("money figures", tpl.prompt_block)
        self.assertIn("quoted speech", tpl.prompt_block)
        self.assertIn("Captions can gap", tpl.prompt_block)
        # The local ZoomIn is a slow zoompan — the exact smooth zoom the
        # watch found nowhere. Punch-ins are instant reframings by cut,
        # which hard cuts already express, so the override is gone.
        self.assertIsNone(
            tpl.pipeline.mpt_overrides.get("video_transition_mode"),
            "motivation renders hard cuts only — no ZoomIn transition",
        )

    def test_finance_no_charts_or_maps(self):
        """Watched 05: no chart, map, graph or presenter in any of the
        10. Numbers are giant headline words or spoken only; motion is
        a slow Ken Burns zoom on stills or native footage motion."""
        tpl = get_video_template("finance-authority-style")
        pattern = re.compile(r"\b(chart|charts|map|maps|graph|graphs)\b", re.IGNORECASE)
        for text in (tpl.prompt_block, _grammar_prose(tpl)):
            self.assertIsNone(
                pattern.search(text),
                f"finance still carries chart/map/graph language: {text[:200]!r}",
            )
        self.assertIn("headline", tpl.prompt_block)
        self.assertIn("Ken Burns", tpl.prompt_block)
        self.assertIn("20 seconds or more", tpl.prompt_block)
        # Two text systems, honestly described — not one caption rule.
        self.assertIn("Two text systems", tpl.prompt_block)
        self.assertIn("highlight word", tpl.prompt_block)

    def test_storyteller_no_push_in_no_silence(self):
        """Watched 06: no push-ins anywhere — the document is held
        still, full-frame. The voice is continuous in all 10; the
        stillness is visual, not audible. The base is the consistent
        official host system (medium close-up, orange/white serif
        captions); the interrogation footage is the evidence variant."""
        tpl = get_video_template("story-style")
        for text in (tpl.prompt_block, _grammar_prose(tpl)):
            self.assertNotIn("push-in", text.lower())
            self.assertNotIn("silence before the payoff", text.lower())
            self.assertNotIn("long pauses before the important line", text.lower())
        self.assertIn("locked-off", tpl.prompt_block)
        self.assertIn("continuous", tpl.prompt_block)
        self.assertIn("medium close-up", tpl.prompt_block)
        self.assertIn("key word in orange", tpl.prompt_block)

    def test_five_changed_templates_render_through_local_pipeline(self):
        """The five rebuilt templates still render a real clip each:
        canned script + real Kokoro TTS, frame extractable as a
        thumbnail. Skips cleanly when Kokoro is unreachable — a skipped
        render test is honest, a faked voice is not."""
        if not _kokoro_available():
            self.skipTest(
                f"Kokoro TTS not reachable at {KOKORO_BASE_URL} — "
                "start services/kokoro-tts/ on :8880 to run render tests"
            )
        from backend.video_pipeline.video_templates import (
            extract_thumbnail_frame,
            render_template_clip,
        )

        changed = (
            "crayo-style",
            "documentary-style",
            "motivation-style",
            "finance-authority-style",
            "story-style",
        )
        with tempfile.TemporaryDirectory() as tmp:
            for key in changed:
                with self.subTest(template=key):
                    result = render_template_clip(
                        key=key,
                        out_dir=Path(tmp) / key,
                        kokoro_base_url=KOKORO_BASE_URL,
                    )
                    video = Path(result["video_path"])
                    self.assertTrue(video.is_file(), f"{key}: render produced no video file")
                    self.assertGreater(video.stat().st_size, 10_000)
                    self.assertEqual(result["video_template"], key)
                    thumb = extract_thumbnail_frame(video, Path(tmp) / f"{key}-thumb.jpg")
                    self.assertTrue(thumb.is_file())
                    self.assertGreater(thumb.stat().st_size, 1_000)


class VideoTestFixesTests(unittest.TestCase):
    """Prompts fixed after being fed to a real video model (Muse's own
    generator, 2026-11-30): 6 clips, one per template, frames inspected
    against docs/P4-WATCHED.md. Each test pins one fix the generated
    video proved necessary — the model ignored the old wording, so the
    wording got stronger. See docs/VIDEO-TEST.md."""

    def test_what_if_is_3d_not_photoreal(self):
        """Generated clip was photorealistic live-action: a real-looking
        man, not a 3D model. The prompt now says 3D animation and NOT
        live-action/photorealistic up front and in LOOK."""
        tpl = get_video_template("zack-d-style")
        self.assertIn("NOT live-action", tpl.prompt_block)
        self.assertIn("NOT photorealistic", tpl.prompt_block)
        # Strengthened 2026-11-30 (visuals-only round): "is a 3D model"
        # became "is a stylised 3D animated model" — the round-1 wording
        # still produced a photorealistic talking man.
        self.assertIn("is a stylised 3D animated model", tpl.prompt_block)

    def test_faceless_is_first_person_and_few_words(self):
        """Generated clip showed the player from behind (third-person)
        and full 3–4-line sentences at once. The prompt now says the
        camera IS the player and caps on-screen words at 3–4."""
        tpl = get_video_template("crayo-style")
        self.assertIn("camera IS the player", tpl.prompt_block)
        self.assertIn("never the player seen from behind", tpl.prompt_block)
        self.assertIn("never more than 3–4 words on screen at once", tpl.prompt_block)

    def test_documentary_is_flat_vector_and_always_moving(self):
        """Generated clip rendered the Sun/Betelgeuse as realistic fiery
        plasma and froze for ~2.5 s stretches (frames 1=2, 4=5
        identical). The prompt now demands flat 2D vector and motion
        in every beat."""
        tpl = get_video_template("documentary-style")
        self.assertIn("flat 2D vector cartoon", tpl.prompt_block)
        self.assertIn("NOT photographic texture", tpl.prompt_block)
        self.assertIn("never hold a completely frozen still", tpl.prompt_block)

    def test_motivation_yellow_only_for_money_or_quotes(self):
        """Generated clip put yellow bold italic on an ordinary emphasis
        word ('save you'). The watched rule reserves yellow for money
        figures and quoted speech; the prompt now says ONLY."""
        tpl = get_video_template("motivation-style")
        self.assertIn("quoted speech ONLY", tpl.prompt_block)
        self.assertIn("never for ordinary emphasis", tpl.prompt_block)

    def test_finance_no_diagram_background_one_highlight_frozen_stills(self):
        """Generated clip put the headline card on a map background,
        held the headline still frozen (frames 1=2 identical), and
        used two highlight colours in one caption. The prompt now
        forbids diagram backdrops, demands a visible Ken Burns move
        on every still, and allows one highlight word in one colour."""
        tpl = get_video_template("finance-authority-style")
        self.assertIn("never a diagram", tpl.prompt_block)
        self.assertIn("never sit frozen", tpl.prompt_block)
        self.assertIn("one highlight word per caption", tpl.prompt_block)
        self.assertIn("never two highlight colours", tpl.prompt_block)


class VisualsOnlyTests(unittest.TestCase):
    """Visuals-only rule (2026-11-30): the AI video generator produces
    VISUALS ONLY — no audio, no speech, no dialogue, no talking from the
    generator. The round-1 test clips had actors talking from the
    generator's built-in audio — that was wrong. Audio comes from our
    audio layer (Kokoro narration) and captions from our caption layer.
    See docs/VIDEO-TEST.md §'Visuals-only rule'."""

    def test_every_prompt_is_silent_visuals_only(self):
        """All 6 prompts carry the rule up front, in the GENERATE line."""
        for key, tpl in VIDEO_TEMPLATES.items():
            with self.subTest(template=key):
                self.assertIn("SILENT — visuals only", tpl.prompt_block)
                self.assertIn("added separately by our system", tpl.prompt_block)
                self.assertIn("never by the generator", tpl.prompt_block)

    def test_what_if_characters_are_silent_stylised_3d_models(self):
        """The round-1 fix ('3D animation, NOT live-action') still
        produced a photorealistic talking man. The prompt now says every
        character is a stylised 3D animated model and the characters
        never speak — no dialogue, no talking, no lip movement."""
        tpl = get_video_template("zack-d-style")
        for fragment in (
            "Every character is a stylised 3D animated model",
            "never photorealistic skin or hair",
            "The characters never speak",
            "no lip movement",
            "no talking",
        ):
            self.assertIn(fragment, tpl.prompt_block)

    def test_talking_head_templates_allow_silent_speaking_on_camera(self):
        """Motivation and Storyteller show a person speaking on camera,
        but the clip itself carries no audio from the generator."""
        for key in ("motivation-style", "story-style"):
            tpl = get_video_template(key)
            with self.subTest(template=key):
                self.assertIn("may be shown speaking on camera", tpl.prompt_block)
                self.assertIn("produces no sound", tpl.prompt_block)
                self.assertIn("no audio from the generator", tpl.prompt_block)

    def test_non_talking_head_templates_forbid_talking_entirely(self):
        """What-If, Faceless, Documentary, Finance: nobody talks
        at all — no dialogue, no talking, no lip movement."""
        for key in (
            "zack-d-style",
            "crayo-style",
            "documentary-style",
            "finance-authority-style",
        ):
            tpl = get_video_template(key)
            with self.subTest(template=key):
                self.assertIn("no talking", tpl.prompt_block)
                self.assertIn("no lip movement", tpl.prompt_block)


class VideoTestV2FixesTests(unittest.TestCase):
    """What-If v2 (2026-11-30): the strengthened 3D silent prompt
    produced a proper stylised 3D model who never speaks — but the
    clip never showed the flat teal/cyan studio (all 5 frames in the
    rock location) and the final frame stacked two captions
    ("EARTH'S HEART" + "WHAT NOW?"). Both fixed in the prompt; see
    docs/VIDEO-TEST.md §'What-If v2'."""

    def test_what_if_shows_the_studio_and_one_caption_at_a_time(self):
        tpl = get_video_template("zack-d-style")
        self.assertIn(
            "At least one shot is set in the flat teal/cyan studio",
            tpl.prompt_block,
        )
        self.assertIn(
            "never two captions on screen at once", tpl.prompt_block
        )


class NoTextTests(unittest.TestCase):
    """No-text rule (2026-11-30, user rule 19:28 EST): the AI video
    generator renders NO on-screen text — no captions, no titles, no
    words. Captions come afterwards, from Whisper timings, burned in by
    our system. The doubled captions on the round-1 finished clips (our
    burn over the generator's baked-in text) are why. See
    docs/VIDEO-TEST.md §'No-text rule'."""

    def test_every_prompt_bans_on_screen_text(self):
        """All 6 prompts carry the NO TEXT ON SCREEN rule up front, in
        the GENERATE line."""
        for key, tpl in VIDEO_TEMPLATES.items():
            with self.subTest(template=key):
                self.assertIn("NO TEXT ON SCREEN", tpl.prompt_block)
                self.assertIn("zero readable text", tpl.prompt_block)
                for banned in (
                    "no captions",
                    "no titles",
                    "no words",
                    "no letters",
                    "no numbers as text",
                    "no lower-thirds",
                    "no watermarks",
                ):
                    self.assertIn(banned, tpl.prompt_block)

    def test_text_sections_are_our_system_spec_not_generator_instructions(self):
        """Every TEXT section opens with the parenthetical that says the
        text spec is what OUR system burns in afterwards (from Whisper
        timings), NOT an instruction for the generator to render."""
        for key, tpl in VIDEO_TEMPLATES.items():
            with self.subTest(template=key):
                section = _prompt_section(tpl.prompt_block, "TEXT:")
                self.assertTrue(
                    section.startswith(
                        "(added by our system afterwards, NOT by the generator):"
                    ),
                    f"{key}: TEXT section does not open with the afterwards "
                    "parenthetical",
                )

    def test_text_specs_survived_the_rewording(self):
        """The caption specs themselves are intact — only the framing
        changed. Spot-check the distinctive spec per template."""
        specs = {
            "zack-d-style": ("1/12 of frame height", "15–20% up from the bottom"),
            "crayo-style": ("word-by-word captions", "fake-chat"),
            "documentary-style": ("pill", "text- and number-heavy", "near-wordless"),
            "motivation-style": ("lowercase", "quoted speech ONLY"),
            "finance-authority-style": ("Two text systems", "one highlight word per caption"),
            "story-style": ("key word in orange", "typewriter type"),
        }
        for key, fragments in specs.items():
            tpl = get_video_template(key)
            for fragment in fragments:
                with self.subTest(template=key, fragment=fragment):
                    self.assertIn(fragment, tpl.prompt_block)


def _prompt_section(prompt: str, label: str) -> str:
    """Text of one labelled section of a prompt_block."""
    labels = list(REQUIRED_LABELS)
    start = prompt.index(label)
    rest = prompt[start + len(label):]
    ends = [
        rest.index(other)
        for other in labels
        if other != label and other in rest
    ]
    end = min(ends) if ends else len(rest)
    return rest[:end].strip()


class TemplateDefinitionTests(unittest.TestCase):
    """User correction (2026-11-29): a template is a caption style + a
    visual format. Templates MAY share the same caption font and colour —
    that is normal and fine. The VISUAL is what must differ. Nothing
    forces a unique caption style per template."""

    def test_caption_styles_are_shared_by_design(self):
        """Fewer distinct caption templates than templates — sharing is
        the design, not a collision to fix."""
        captions = [t.pipeline.caption_template for t in VIDEO_TEMPLATES.values()]
        self.assertLess(len(set(captions)), len(captions))
        self.assertEqual(len(set(captions)), 4)  # bold_pop, karaoke_fill, clean_lower, hormozi_observed
        # karaoke_fill and clean_lower are each shared by two templates;
        # bold_pop is What-If only since the Visual Comedy template was
        # removed (2026-12-01) — sharing is still the design, the counts
        # just moved.
        for shared in ("karaoke_fill", "clean_lower"):
            self.assertGreaterEqual(captions.count(shared), 2)
        self.assertEqual(captions.count("bold_pop"), 1)

    def test_visuals_differ_between_every_template(self):
        """Framing, palette, cut rhythm and zoom rules are distinct for
        all 6 templates — the visual format is the differentiator."""
        for field in ("framing", "color_palette", "cut_rhythm_s", "zoom_rules"):
            values = [getattr(t.visual_grammar, field) for t in VIDEO_TEMPLATES.values()]
            self.assertEqual(
                len(set(values)), len(values),
                f"visual_grammar.{field} is not distinct across templates",
            )

    def test_templates_sharing_a_caption_differ_visually(self):
        """For every pair sharing a caption style, each visual section of
        the prompt (framing, camera, look, colour, rhythm) differs —
        the templates are not the same video with a different name."""
        visual_labels = ("FRAMING:", "CAMERA:", "LOOK:", "COLOUR:", "RHYTHM:")
        keys = list(VIDEO_TEMPLATES)
        for i, a in enumerate(keys):
            for b in keys[i + 1:]:
                if VIDEO_TEMPLATES[a].pipeline.caption_template != (
                    VIDEO_TEMPLATES[b].pipeline.caption_template
                ):
                    continue
                for label in visual_labels:
                    with self.subTest(pair=f"{a}/{b}", section=label):
                        self.assertNotEqual(
                            _prompt_section(VIDEO_TEMPLATES[a].prompt_block, label),
                            _prompt_section(VIDEO_TEMPLATES[b].prompt_block, label),
                            f"{a} vs {b} share a caption and their {label} is identical",
                        )


if __name__ == "__main__":
    unittest.main()
