"""P0 tests: ASS caption engine (8 templates), EDL edit pass, no-captions
mode, and the shared burn-in path. Unittest style; uses the REAL Phase 1
speech fixture (phase1-proof/speech-input.mp4 + speech-transcript.json) —
never a faked transcript — plus a generated 9:16 testsrc video.

Judge tests live in backend/tests/test_p0_judge.py (separate file, judge
worker's). Run: .venv/bin/python -m unittest backend.tests.test_p0
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_VIDEO = REPO_ROOT / "phase1-proof" / "speech-input.mp4"
FIXTURE_TRANSCRIPT = REPO_ROOT / "phase1-proof" / "speech-transcript.json"

from backend.captions.ass_templates import (  # noqa: E402
    FONTS_DIR,
    TEMPLATES,
    group_words,
    list_templates,
    pick_keyword,
    write_ass,
)
from backend.captions.burn import burn_in, probe_dimensions, probe_duration  # noqa: E402
from backend.captions.edit import apply_cuts, apply_edl_to_transcript, compute_edl  # noqa: E402
from backend.captions.models import CaptionStyle, Transcript, Word  # noqa: E402
from backend.video_pipeline.clip import reframe_vertical  # noqa: E402
from backend.video_pipeline.moments import refine_moment_window  # noqa: E402


def _probe_streams(path: Path) -> list[str]:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, timeout=60,
    )
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def _make_words(spec: list[tuple[str, float, float, float]]) -> list[Word]:
    return [Word(text=t, start=s, end=e, probability=p) for t, s, e, p in spec]


def _group_keywords(groups) -> list[str | None]:
    """Keyword per group, tracking the previous keyword like build_ass does."""
    keywords: list[str | None] = []
    prev: str | None = None
    for g in groups:
        idx, _rule = pick_keyword(g.words, previous_keyword=prev)
        kw = g.words[idx].text.strip() if idx is not None else None
        keywords.append(kw)
        if kw is not None:
            prev = kw
    return keywords


class TestTemplates(unittest.TestCase):
    def test_templates_registered(self):
        templates = list_templates()
        keys = {t["key"] for t in templates}
        self.assertTrue(
            {
                "hormozi_classic", "hormozi_current", "hormozi_observed",
                "finance_headline", "bold_pop", "karaoke_fill",
                "single_word", "clean_lower", "boxed", "classic_line",
                # Dedicated per-video-template styles (alignment audit).
                "what_if_pop", "crayo_karaoke", "documentary_lower",
                "documentary_title", "finance_lower", "story_serif",
            } <= keys
        )
        for t in templates:
            self.assertIn("font_file", t)
            self.assertTrue(
                (FONTS_DIR / t["font_file"]).exists(),
                f"bundled font missing for {t['key']}: {t['font_file']}",
            )
            self.assertTrue(0.02 <= t["size_ratio"] <= 0.08)
            # Placement 55–70% height by default, never the bottom (except
            # the two legacy-style bottom templates).
            if t["position"] == "lower_middle":
                # What-If/Storyteller grammar sits 15-20% up from
                # the bottom, above the platform UI.
                self.assertGreaterEqual(t["margin_v_ratio"], 0.15)
                self.assertLessEqual(t["margin_v_ratio"], 0.50)

    def test_hormozi_variants_are_distinct(self):
        classic = TEMPLATES["hormozi_classic"]
        current = TEMPLATES["hormozi_current"]
        self.assertTrue(classic.all_caps)
        self.assertFalse(current.all_caps)
        self.assertEqual(classic.accent_mode, "keyword")
        self.assertEqual(current.accent_mode, "none")

    def test_each_template_renders_real_ass(self):
        transcript = Transcript.model_validate_json(FIXTURE_TRANSCRIPT.read_text())
        with tempfile.TemporaryDirectory() as tmp:
            for key, template in TEMPLATES.items():
                ass_path = Path(tmp) / f"{key}.ass"
                report = write_ass(
                    ass_path, transcript.words, template,
                    width=640, height=360,
                )[1]
                self.assertTrue(ass_path.exists(), key)
                text = ass_path.read_text(encoding="utf-8")
                self.assertIn("PlayResY: 360", text)
                self.assertIn(template.font_name, text)
                self.assertGreater(report["events"], 0, key)
                self.assertGreater(report["groups"], 0, key)
                # At most one keyword per group, never two.
                self.assertLessEqual(len(report["highlights"]), report["groups"], key)

    def test_ass_uses_bundled_fonts_only(self):
        transcript = Transcript.model_validate_json(FIXTURE_TRANSCRIPT.read_text())
        with tempfile.TemporaryDirectory() as tmp:
            ass_path = Path(tmp) / "x.ass"
            write_ass(ass_path, transcript.words, TEMPLATES["hormozi_classic"],
                      width=640, height=360)
            text = ass_path.read_text(encoding="utf-8")
            self.assertIn("Archivo Black", text)
            self.assertNotIn("Montserrat", text)


class TestWordGrouping(unittest.TestCase):
    def test_sentence_break_and_word_cap(self):
        words = _make_words([
            ("Hello", 0.0, 0.3, 0.9), ("world.", 0.3, 0.6, 0.9),
            ("This", 0.7, 1.0, 0.9), ("is", 1.0, 1.2, 0.9),
            ("a", 1.2, 1.3, 0.9), ("test", 1.3, 1.6, 0.9),
            ("of", 1.6, 1.8, 0.9), ("grouping", 1.8, 2.2, 0.9),
        ])
        groups = group_words(words, max_words=3)  # hormozi_classic cap
        self.assertEqual(len(groups), 3)  # sentence break + 3-word cap
        self.assertEqual([w.text for w in groups[0].words], ["Hello", "world."])
        for g in groups:
            self.assertLessEqual(len(g.words), 3)

    def test_gap_break(self):
        words = _make_words([
            ("One", 0.0, 0.3, 0.9), ("two", 0.3, 0.6, 0.9),
            ("three", 1.5, 1.8, 0.9), ("four", 1.8, 2.1, 0.9),
        ])
        groups = group_words(words, max_words=4, max_gap_s=0.4)  # bold_pop
        self.assertEqual(len(groups), 2)

    def test_keyword_rules(self):
        # Numbers win; never two keywords; never the same keyword twice.
        words = _make_words([
            ("I", 0.0, 0.2, 0.9), ("made", 0.2, 0.5, 0.9),
            ("$10,000", 0.5, 0.9, 0.9),
            ("then", 0.9, 1.2, 0.9), ("made", 1.2, 1.5, 0.9),
            ("$10,000", 1.5, 1.9, 0.9),
        ])
        groups = group_words(words, max_words=3)  # hormozi_classic cap
        self.assertEqual(len(groups), 2)
        keywords = _group_keywords(groups)
        self.assertEqual(keywords[0], "$10,000")
        # The next group must not repeat the previous keyword — the picker
        # falls through to the next rule instead of highlighting it again.
        self.assertNotEqual(keywords[1], "$10,000")

    def test_filler_never_keyword(self):
        words = _make_words([
            ("Um", 0.0, 0.3, 0.9), ("so", 0.3, 0.5, 0.9),
            ("basically", 0.5, 0.9, 0.9), ("yeah", 0.9, 1.2, 0.9),
        ])
        _, rule = pick_keyword(words, previous_keyword=None)
        self.assertIsNone(rule)  # no keyword in a filler-only group


class TestEditPass(unittest.TestCase):
    def test_silence_trim_leaves_room_tone(self):
        words = _make_words([
            ("Hello", 0.0, 0.5, 0.9), ("world", 1.7, 2.2, 0.9),
        ])
        edl = compute_edl(words, silence_threshold_s=0.5, leave_s=0.12)
        self.assertEqual(len(edl["cuts"]), 1)
        cut = edl["cuts"][0]
        self.assertAlmostEqual(cut["start"], 0.62, places=2)  # 0.5 + 0.12
        self.assertAlmostEqual(cut["end"], 1.7, places=2)
        self.assertAlmostEqual(cut["duration"], 1.08, places=2)

    def test_small_gap_not_trimmed(self):
        words = _make_words([
            ("Hello", 0.0, 0.5, 0.9), ("world", 0.9, 1.4, 0.9),
        ])
        edl = compute_edl(words, silence_threshold_s=0.5)
        self.assertEqual(edl["cuts"], [])

    def test_pre_punchline_pause_protected(self):
        words = _make_words([
            ("And", 0.0, 0.3, 0.9), ("then", 0.3, 0.6, 0.9),
            ("$50,000", 1.8, 2.4, 0.9),
        ])
        edl = compute_edl(words, silence_threshold_s=0.5)
        self.assertEqual(edl["cuts"], [])
        self.assertEqual(len(edl["protected_pauses"]), 1)

    def test_filler_removal(self):
        words = _make_words([
            ("Um", 0.0, 0.3, 0.9), ("so", 0.3, 0.5, 0.9),
            ("this", 0.5, 0.8, 0.9), ("looks", 0.8, 1.1, 0.9),
            ("like", 1.1, 1.3, 0.9), ("rain", 1.3, 1.6, 0.9),
        ])
        edl = compute_edl(words, remove_fillers=True, trim_silence=False)
        removed = [f["word"] for f in edl["removed_fillers"]]
        self.assertIn("Um", removed)
        # Lexical "like" ("looks like rain") is kept.
        self.assertNotIn("like", removed)
        self.assertEqual(len(edl["kept_words"]), 5)

    def test_discourse_like_removed(self):
        words = _make_words([
            ("It", 0.0, 0.2, 0.9), ("was", 0.2, 0.4, 0.9),
            ("like", 0.9, 1.1, 0.9), ("crazy", 1.1, 1.5, 0.9),
        ])
        edl = compute_edl(words, remove_fillers=True, trim_silence=False)
        removed = [f["word"] for f in edl["removed_fillers"]]
        self.assertIn("like", removed)  # after a pause -> discourse marker

    def test_apply_edl_shifts_timings(self):
        words = _make_words([
            ("Hello", 0.0, 0.5, 0.9), ("world", 1.7, 2.2, 0.9),
        ])
        transcript = Transcript(language="en", duration=2.5, words=words, text="Hello world")
        edl = compute_edl(words, silence_threshold_s=0.5, leave_s=0.12)
        shifted = apply_edl_to_transcript(transcript, edl)
        self.assertEqual(len(shifted.words), 2)
        self.assertAlmostEqual(shifted.words[1].start, 0.62, places=2)
        self.assertAlmostEqual(shifted.duration, 1.42, places=2)

    def test_apply_cuts_shortens_media(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "cut.mp4"
            apply_cuts(FIXTURE_VIDEO, [{"start": 1.0, "end": 2.0, "duration": 1.0}], out)
            self.assertTrue(out.exists())
            self.assertAlmostEqual(probe_duration(out), 3.0, delta=0.2)


class TestBurnIn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        # 9:16 test video with audio (burn copies the audio stream).
        cls.vertical = cls.dir / "vertical.mp4"
        cmd = [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30:duration=5",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=5",
            "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", str(cls.vertical),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        assert result.returncode == 0, result.stderr[-1000:]
        cls.transcript = Transcript.model_validate_json(FIXTURE_TRANSCRIPT.read_text())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_each_template_burns_a_captioned_clip(self):
        for key in TEMPLATES:
            with self.subTest(template=key):
                out = self.dir / f"burn-{key}.mp4"
                made = burn_in(
                    FIXTURE_VIDEO, self.transcript, out,
                    style=CaptionStyle(template_key=key),
                )
                self.assertTrue(made.exists())
                self.assertGreater(made.stat().st_size, 0)
                self.assertAlmostEqual(
                    probe_duration(made), probe_duration(FIXTURE_VIDEO), delta=0.3
                )
                streams = _probe_streams(made)
                self.assertIn("video", streams)
                self.assertIn("audio", streams)
                # Sidecars: the ASS actually burned + the SRT export.
                self.assertTrue(out.with_suffix(".ass").exists())
                self.assertTrue(out.with_suffix(".srt").exists())

    def test_vertical_burn_with_hormozi_classic(self):
        out = self.dir / "vertical-captioned.mp4"
        made = burn_in(
            self.vertical, self.transcript, out,
            style=CaptionStyle(template_key="hormozi_classic"),
        )
        width, height = probe_dimensions(made)
        self.assertEqual((width, height), (1080, 1920))
        self.assertAlmostEqual(probe_duration(made), 5.0, delta=0.3)

    def test_no_captions_mode_produces_clip_without_subtitles(self):
        out = self.dir / "nocap.mp4"
        made = burn_in(
            FIXTURE_VIDEO, self.transcript, out,
            style=CaptionStyle(captions_mode="none"),
        )
        self.assertTrue(made.exists())
        streams = _probe_streams(made)
        self.assertNotIn("subtitle", streams)
        self.assertFalse(out.with_suffix(".ass").exists())
        self.assertAlmostEqual(
            probe_duration(made), probe_duration(FIXTURE_VIDEO), delta=0.3
        )

    def test_no_captions_mode_on_wordless_clip(self):
        # A visual-first clip with no speech at all: explicit mode, not an error.
        empty = Transcript(language="en", duration=4.0, words=[], text="")
        out = self.dir / "nocap-wordless.mp4"
        made = burn_in(
            FIXTURE_VIDEO, empty, out, style=CaptionStyle(captions_mode="none")
        )
        self.assertTrue(made.exists())

    def test_captions_mode_with_no_speech_raises(self):
        empty = Transcript(language="en", duration=4.0, words=[], text="")
        with self.assertRaises(ValueError):
            burn_in(FIXTURE_VIDEO, empty, self.dir / "fail.mp4",
                    style=CaptionStyle())

    def test_burn_with_edl_trim(self):
        out = self.dir / "trimmed.mp4"
        made = burn_in(
            FIXTURE_VIDEO, self.transcript, out,
            style=CaptionStyle(template_key="hormozi_classic",
                               trim_silence=True, remove_fillers=True),
        )
        self.assertTrue(made.exists())
        # The fixture has a 0.42s gap (1.50 -> 1.92) — under the 0.5s
        # threshold, so nothing is cut and the duration is unchanged.
        self.assertAlmostEqual(
            probe_duration(made), probe_duration(FIXTURE_VIDEO), delta=0.3
        )

    def test_segment_only_transcript_burns_beats(self):
        # Manual AI-video path: segments, no word timings.
        from backend.captions.models import Segment

        transcript = Transcript(
            language="en", duration=4.0, text="Hook line. Beat one.",
            segments=[
                Segment(id=0, start=0.0, end=2.0, text="Hook line."),
                Segment(id=1, start=2.0, end=4.0, text="Beat one."),
            ],
        )
        out = self.dir / "beats.mp4"
        made = burn_in(FIXTURE_VIDEO, transcript, out,
                       style=CaptionStyle(template_key="hormozi_classic"))
        self.assertTrue(made.exists())
        ass = out.with_suffix(".ass").read_text(encoding="utf-8")
        # hormozi_classic renders ALL CAPS.
        self.assertIn("HOOK", ass)
        self.assertIn("BEAT", ass)

    def test_legacy_style_mapping(self):
        style = CaptionStyle(font_size=48, color="FF0000")
        template = style.resolve_template()
        self.assertEqual(template.key, "classic_line")
        self.assertAlmostEqual(template.size_ratio, 48 / 1920, places=3)
        self.assertEqual(template.primary, "FF0000")

    def test_reframe_vertical(self):
        out = self.dir / "reframed.mp4"
        made = reframe_vertical(FIXTURE_VIDEO, out, start=0.0, end=4.0)
        width, height = probe_dimensions(made)
        self.assertEqual((width, height), (1080, 1920))


class TestMomentRefine(unittest.TestCase):
    def test_refine_snaps_to_sentence_boundary(self):
        words = _make_words([
            ("First", 0.0, 0.3, 0.9), ("sentence", 0.3, 0.7, 0.9),
            ("here.", 0.7, 1.0, 0.9), ("Second", 1.1, 1.5, 0.9),
            ("sentence", 1.5, 1.9, 0.9), ("here.", 1.9, 2.2, 0.9),
            ("Third", 2.3, 2.6, 0.9), ("one.", 2.6, 2.9, 0.9),
        ])
        transcript = Transcript(language="en", duration=3.0, words=words, text="")
        # Window starts mid-sentence (0.5) and ends mid-sentence (2.4).
        start, end = refine_moment_window(transcript, 0.5, 2.4, min_seconds=1.0)
        self.assertEqual(start, 0.0)  # snapped back to "First"
        self.assertGreaterEqual(end, 2.2)  # snapped forward past "here."

    def test_refine_no_words_returns_input(self):
        transcript = Transcript(language="en", duration=10.0, words=[], text="")
        self.assertEqual(refine_moment_window(transcript, 1.0, 5.0), (1.0, 5.0))


if __name__ == "__main__":
    unittest.main()
