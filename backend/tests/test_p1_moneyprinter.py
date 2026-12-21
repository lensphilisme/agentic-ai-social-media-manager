"""P1 tests: MoneyPrinterTurbo customization (spec §6).

Unittest style. Covers: §6 config defaults (every table value),
keyword accent in subtitle events, variable clip-duration clamps,
script-prompt hook rule, deleted ripped-music bundle, and the
below-threshold script gate (rejected before any render).

Run: .venv/bin/python -m unittest backend.tests.test_p1_moneyprinter
"""
from __future__ import annotations

import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SONGS_DIR = REPO_ROOT / "vendor" / "MoneyPrinterTurbo" / "resource" / "songs"

from backend.captions.ass_templates import (  # noqa: E402
    build_ass,
    get_template,
)
from backend.captions.models import Word  # noqa: E402
from backend.video_pipeline.moneyprinter import (  # noqa: E402
    ScriptRejectedError,
    bpm_for_category,
    ducking_filter,
    extract_search_terms,
    gate_script,
    insert_prosody_tags,
    match_footage,
    rank_materials,
    require_licensed_bgm,
    score_finished_video,
    sentence_rates,
    split_sentences,
    validate_script,
    variable_clip_duration,
    voice_for_influencer,
)
from backend.video_pipeline.moneyprinter_config import (  # noqa: E402
    HOLD_TABLE,
    MPT_DEFAULTS,
    mpt_video_params,
)


def _words(spec):
    return [Word(text=t, start=s, end=e, probability=p) for t, s, e, p in spec]


class TestConfigDefaults(unittest.TestCase):
    """Every value from the spec §6 table."""

    def test_subtitle_defaults(self):
        self.assertEqual(MPT_DEFAULTS["subtitle_display_mode"], "word_by_word")
        self.assertEqual(MPT_DEFAULTS["subtitle_animation"], "pop_spring")
        self.assertEqual(MPT_DEFAULTS["subtitle_pop_duration_s"], 0.18)
        self.assertEqual(MPT_DEFAULTS["subtitle_pop_overshoot_max"], 1.35)
        self.assertEqual(MPT_DEFAULTS["font_size"], 100)
        self.assertAlmostEqual(MPT_DEFAULTS["font_size_ratio"], 0.052)
        self.assertEqual(MPT_DEFAULTS["stroke_width"], 5.0)
        self.assertEqual(MPT_DEFAULTS["text_fore_color"], "#FFFFFF")
        self.assertEqual(MPT_DEFAULTS["keyword_accent"], "#FFD93D")
        self.assertEqual(MPT_DEFAULTS["subtitle_position"], "two_thirds_bottom")
        self.assertEqual(MPT_DEFAULTS["custom_position"], 65.0)
        self.assertFalse(MPT_DEFAULTS["subtitle_background_enabled"])

    def test_audio_defaults(self):
        self.assertEqual(MPT_DEFAULTS["bgm_volume"], 0.2)
        self.assertTrue(MPT_DEFAULTS["bgm_ducking"])
        self.assertEqual(MPT_DEFAULTS["bgm_duck_threshold"], 0.02)
        self.assertEqual(MPT_DEFAULTS["bgm_duck_ratio"], 8.0)
        self.assertEqual(MPT_DEFAULTS["voice_rate"], 1.0)
        self.assertEqual(MPT_DEFAULTS["voice_rate_min"], 0.95)
        self.assertEqual(MPT_DEFAULTS["voice_rate_max"], 1.05)

    def test_assembly_defaults(self):
        self.assertIsNone(MPT_DEFAULTS["video_transition_mode"])
        self.assertEqual(MPT_DEFAULTS["video_transition_emphasis"], "ZoomIn")
        self.assertEqual(MPT_DEFAULTS["max_clip_duration"], 5)
        self.assertEqual(MPT_DEFAULTS["video_concat_mode"], "sequential")
        self.assertTrue(MPT_DEFAULTS["unique_clips_only"])

    def test_mpt_video_params_match_table(self):
        params = mpt_video_params(template_key="hormozi_classic")
        self.assertEqual(params["subtitle_display_mode"], "word_by_word")
        self.assertEqual(params["subtitle_animation"], "pop_spring")
        self.assertEqual(params["font_size"], 100)
        self.assertEqual(params["stroke_width"], 5.0)
        self.assertEqual(params["subtitle_position"], "two_thirds_bottom")
        self.assertEqual(params["custom_position"], 65.0)
        self.assertEqual(params["video_concat_mode"], "sequential")
        self.assertIsNone(params["video_transition_mode"])
        self.assertEqual(params["keyword_accent"], "#FFD93D")
        # P0 font substitution, recorded: Archivo Black stands in for
        # Montserrat Black (variable font renders thin in libass).
        self.assertEqual(params["font_name"], "Archivo Black")

    def test_bpm_by_category(self):
        self.assertEqual(bpm_for_category("calm"), (60, 80))
        self.assertEqual(bpm_for_category("standard"), (90, 110))
        self.assertEqual(bpm_for_category("upbeat"), (120, 140))
        self.assertEqual(bpm_for_category("educational"), (70, 90))
        self.assertEqual(bpm_for_category("entertainment"), (110, 130))
        self.assertEqual(bpm_for_category("unknown-category"), (90, 110))

    def test_ducking_filter_is_sidechain_not_static_volume(self):
        spec = ducking_filter()
        self.assertIn("sidechaincompress", spec)
        self.assertIn("threshold=0.02", spec)
        self.assertIn("ratio=8", spec)
        self.assertIn("attack=100", spec)
        self.assertIn("release=500", spec)


class TestKeywordAccent(unittest.TestCase):
    """§6.1: keyword accent present in the subtitle events."""

    def test_keyword_word_carries_accent_override(self):
        # "40,000" is a number -> rule 1 keyword in the hormozi_classic
        # template (accent #FFD93D, accent_mode keyword).
        words = _words([
            ("You", 0.0, 0.3, 1.0), ("save", 0.3, 0.6, 1.0),
            ("40,000", 0.6, 1.0, 1.0), ("a", 1.0, 1.2, 1.0),
            ("year.", 1.2, 1.6, 1.0),
        ])
        template = get_template("hormozi_classic")
        subs, report = build_ass(words, template, width=1080, height=1920)
        # hormozi_classic groups max 3 words / 14 chars (Wave 111
        # frame-width cap), so "You save" / "40,000 a year." = 2
        # groups and one keyword PER GROUP (never two in one group —
        # spec §3). The number is the second group's keyword.
        self.assertEqual(report["groups"], 2)
        self.assertEqual(len(report["highlights"]), 2)
        self.assertEqual(report["highlights"][1]["word"], "40,000")
        self.assertEqual(report["highlights"][1]["rule"], "number")
        # The accent colour override (#FFD93D -> ASS BGR &H003DD9FF&) must
        # appear in at least one rendered event.
        accent_ass = "&H3DD9FF&"
        self.assertTrue(
            any(accent_ass in (event.text or "") for event in subs.events),
            "no event carries the #FFD93D keyword accent",
        )

    def test_no_two_keywords_in_one_group(self):
        # One group under the 3-word / 14-char caps, three emphasis
        # words: exactly one keyword may be highlighted (spec §3).
        words = _words([
            ("Free", 0.0, 0.4, 1.0), ("money", 0.4, 0.8, 1.0),
            ("now", 0.8, 1.1, 1.0),
        ])
        _, report = build_ass(
            words, get_template("hormozi_classic"), width=1080, height=1920)
        self.assertEqual(report["groups"], 1)
        self.assertLessEqual(len(report["highlights"]), 1)


class TestVariableClipDuration(unittest.TestCase):
    """§6.3: sentence duration + 0.5 s, clamped to the §4.4 hold table."""

    def test_standard_clamp(self):
        self.assertEqual(variable_clip_duration(2.0), 2.5)
        self.assertEqual(variable_clip_duration(4.4), 4.9)
        self.assertEqual(variable_clip_duration(4.6), 5.0)  # clamped high
        self.assertEqual(variable_clip_duration(0.5), 2.0)  # clamped low

    def test_kind_rows(self):
        self.assertEqual(HOLD_TABLE["chart"], (5.0, 12.0))
        self.assertEqual(variable_clip_duration(11.0, kind="chart"), 11.5)
        self.assertEqual(variable_clip_duration(12.0, kind="chart"), 12.0)
        self.assertEqual(variable_clip_duration(0.2, kind="impact"), 0.7)
        self.assertEqual(variable_clip_duration(1.2, kind="impact"), 1.5)
        self.assertEqual(variable_clip_duration(7.0, kind="emotional"), 7.5)

    def test_never_fixed_five(self):
        # Durations vary with the sentence; they are not all max_clip_duration.
        durations = {variable_clip_duration(s) for s in (1.0, 2.0, 3.0, 4.0)}
        self.assertGreater(len(durations), 1)
        self.assertNotEqual(durations, {5.0})


class TestSemanticMatching(unittest.TestCase):
    """§6.2: entity/action matching, >=2 entities preferred, unique only."""

    def test_entities_and_actions_extracted(self):
        terms = extract_search_terms("Why does your savings account pay 3%?")
        self.assertIn("3%", terms["entities"])
        self.assertIn("savings", terms["terms"])

    def test_two_entity_match_beats_one(self):
        terms = {"entities": ["savings", "bank"], "actions": [], "nouns": [],
                 "terms": ["savings", "bank"]}
        candidates = [
            {"path": "a.mp4", "tags": ["savings"]},
            {"path": "b.mp4", "tags": ["savings", "bank", "money"]},
        ]
        ranked = rank_materials(terms, candidates)
        self.assertEqual(ranked[0]["path"], "b.mp4")
        self.assertEqual(ranked[0]["match"]["score"], 4)
        self.assertIn("2 entit", ranked[0]["match"]["reason"])

    def test_unique_clips_only_pool_exhaustion_fails_loudly(self):
        clips = [{"path": "only.mp4", "tags": ["money"]}]
        with self.assertRaises(RuntimeError):
            match_footage(["Save money now.", "Invest money today."], clips)


class TestProsody(unittest.TestCase):
    """§6.4: pause tags, per-sentence rates, one voice per influencer."""

    def test_pause_before_number_and_after_hook(self):
        tagged = insert_prosody_tags(
            "Why do most people stay broke? You save $40,000 a year.")
        self.assertIn("[pause: 0.6s]", tagged)
        # After the hook (first sentence) and before the number sentence.
        self.assertEqual(tagged.count("[pause: 0.6s]"), 2)

    def test_sentence_rates_in_range_and_deterministic(self):
        rates = sentence_rates(5, seed="test-script")
        self.assertEqual(len(rates), 5)
        for r in rates:
            self.assertGreaterEqual(r, 0.95)
            self.assertLessEqual(r, 1.05)
        self.assertEqual(rates, sentence_rates(5, seed="test-script"))

    def test_one_voice_per_influencer(self):
        self.assertEqual(voice_for_influencer(None), "af_heart")
        self.assertEqual(voice_for_influencer("Anna"), "af_heart")


class TestScriptPrompt(unittest.TestCase):
    """§6.5: hook in the first line; greeting open rejected."""

    GOOD = (
        "Why do 9 out of 10 budgets fail in the first month?\n"
        "Most people track what they spent after the money is gone.\n"
        "Flip the order and the numbers finally add up for you."
    )
    GREETING = (
        "Hey guys, welcome back to the channel.\n"
        "Today we're going to talk about budgets and saving money.\n"
        "Thanks for watching, see you next time."
    )

    def test_question_open_accepted(self):
        check = validate_script(self.GOOD)
        self.assertTrue(check["ok"], check["violations"])
        self.assertEqual(check["hook_type"], "question")

    def test_number_open_accepted(self):
        check = validate_script(
            "3 mistakes drain $40,000 from your savings every year.\n"
            "The first one hides in your daily coffee run.\n"
            "Fix it and the money stays where it belongs.")
        self.assertTrue(check["ok"], check["violations"])
        self.assertEqual(check["hook_type"], "number")

    def test_greeting_open_rejected(self):
        check = validate_script(self.GREETING)
        self.assertFalse(check["ok"])
        self.assertTrue(any("greeting" in v for v in check["violations"]))

    def test_listicle_cadence_rejected(self):
        check = validate_script(
            "Why do budgets fail?\n"
            "Firstly, people overspend on food every single week.\n"
            "In conclusion, track every dollar you spend.")
        self.assertFalse(check["ok"])
        self.assertTrue(any("listicle" in v for v in check["violations"]))

    def test_below_threshold_script_rejected_before_render(self):
        # Greeting open + AI tells + no specifics: judge score is far
        # below 60, so gate_script must raise — the render never starts.
        bad = (
            "Hey guys, welcome back to the channel.\n"
            "In today's fast-paced world, it is important to delve into "
            "topics. Moreover, we will navigate the landscape together."
        )
        with self.assertRaises(ScriptRejectedError):
            gate_script(bad, topic="budgets")

    def test_good_script_passes_gate(self):
        result = gate_script(self.GOOD, topic="budgets")
        self.assertTrue(result["passed"])
        self.assertGreaterEqual(result["judge_score"], 60)


class TestRippedMusicDeleted(unittest.TestCase):
    """§0 principle 6: the bundled YouTube-ripped music is gone."""

    def test_no_ripped_music_files_remain(self):
        remaining = sorted(p.name for p in SONGS_DIR.glob("*.mp3")) if SONGS_DIR.exists() else []
        self.assertEqual(remaining, [], f"ripped music still present: {remaining}")

    def test_no_output_numbered_files_remain(self):
        remaining = sorted(p.name for p in SONGS_DIR.glob("output*.mp3")) if SONGS_DIR.exists() else []
        self.assertEqual(remaining, [])

    def test_bgm_from_deleted_bundle_refused(self):
        with self.assertRaises(RuntimeError):
            require_licensed_bgm(
                "vendor/MoneyPrinterTurbo/resource/songs/output000.mp3")

    def test_no_bgm_is_narration_only_not_an_error(self):
        self.assertIsNone(require_licensed_bgm(None))
        self.assertIsNone(require_licensed_bgm(""))

    def test_missing_bgm_file_fails_loudly(self):
        with self.assertRaises(RuntimeError):
            require_licensed_bgm("/tmp/does-not-exist-licensed-track.mp3")


class TestPostRenderScoring(unittest.TestCase):
    """§6.7: finished-video scoring routes below-threshold to review."""

    def test_strong_transcript_publishable(self):
        result = score_finished_video(
            "Why do 9 out of 10 budgets fail in the first month? "
            "Most people track spending after the money is gone. "
            "Flip the order and the numbers finally add up for you.",
            topic="budgets",
        )
        self.assertEqual(result["disposition"], "publishable")
        self.assertGreaterEqual(result["score"], 60)

    def test_weak_transcript_goes_to_review(self):
        result = score_finished_video(
            "Hey guys welcome back. In this video we will delve into stuff "
            "and navigate the landscape together.",
            topic="budgets",
        )
        self.assertEqual(result["disposition"], "review")
        self.assertFalse(result["passed"])

    def test_caption_only_visual_qa_blocks_publishable(self):
        # Strong transcript, caption-only frames: visual QA hard-fails.
        result = score_finished_video(
            "Why do 9 out of 10 budgets fail in the first month? "
            "Most people track spending after the money is gone. "
            "Flip the order and the numbers finally add up for you.",
            topic="budgets",
            visual_qa={"passed": False, "visual_layer": False,
                       "caption_only": True, "blank": False,
                       "reasons": ["caption-only video"]},
        )
        self.assertEqual(result["disposition"], "review")
        self.assertFalse(result["passed"])
        self.assertFalse(result["visual_layer"])

    def test_passing_visual_qa_keeps_publishable(self):
        result = score_finished_video(
            "Why do 9 out of 10 budgets fail in the first month? "
            "Most people track spending after the money is gone. "
            "Flip the order and the numbers finally add up for you.",
            topic="budgets",
            visual_qa={"passed": True, "visual_layer": True,
                       "caption_only": False, "blank": False, "reasons": []},
        )
        self.assertEqual(result["disposition"], "publishable")
        self.assertTrue(result["visual_layer"])

    def test_trend_never_faked(self):
        result = score_finished_video("Why do budgets fail? Save $40 a week.",
                                      topic="budgets")
        self.assertEqual(result["trend_score"], 0)


class TestZoomCutDuration(unittest.TestCase):
    """Regression: a 15 fps source must keep its duration through ZoomIn.

    zoompan emits one output frame per input frame at its own fps, so
    without an fps=30 step first, a 3.74 s 15 fps clip came out 1.9 s.
    """

    def test_zoom_in_keeps_duration_on_15fps_fixture(self):
        import tempfile

        from backend.captions.burn import probe_duration
        from backend.video_pipeline.moneyprinter import _cut_vertical

        fixture = REPO_ROOT / "phase1-proof" / "speech-input.mp4"
        with tempfile.TemporaryDirectory() as tmp:
            out = _cut_vertical(fixture, Path(tmp) / "zoom.mp4", 3.74,
                                zoom_in=True)
            self.assertAlmostEqual(probe_duration(out), 3.74, delta=0.15)
            out2 = _cut_vertical(fixture, Path(tmp) / "plain.mp4", 3.74,
                                 zoom_in=False)
            self.assertAlmostEqual(probe_duration(out2), 3.74, delta=0.15)


class TestStudioVisualSegments(unittest.TestCase):
    """Manual Studio wiring: per-sentence REAL visual segments.

    The solid-colour base segments are gone (caption-only defect):
    the Studio moneyprinter pool is ``build_visual_segments`` output —
    visual_layer True, generated_base False, honest visual_source —
    and match_footage carries that provenance into the plan/report.
    """

    def test_visual_segments_one_per_sentence(self):
        import tempfile

        from backend.video_pipeline.visuals import build_visual_segments

        with tempfile.TemporaryDirectory() as tmp:
            clips = build_visual_segments(
                "Why do budgets fail? Save money now.", Path(tmp),
                topic="budgets")
            self.assertEqual(len(clips), 2)
            for clip in clips:
                self.assertTrue(Path(clip["path"]).is_file())
                self.assertTrue(clip["visual_layer"])
                self.assertFalse(clip["generated_base"])
                self.assertEqual(clip["visual_source"], "local_motion_art")
            plan = match_footage(
                ["Why do budgets fail?", "Save money now."], clips)
            for item in plan:
                self.assertTrue(item["visual_layer"])
                self.assertFalse(item["generated_base"])
                self.assertEqual(item["visual_source"], "local_motion_art")


class TestScriptHelpers(unittest.TestCase):
    def test_split_sentences(self):
        self.assertEqual(
            split_sentences("Why now? Save money. Keep it."),
            ["Why now?", "Save money.", "Keep it."],
        )


if __name__ == "__main__":
    unittest.main()
