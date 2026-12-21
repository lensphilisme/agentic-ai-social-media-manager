"""Wave 115 — What-If residuals from the Wave 106 frame check.

Residuals: tunic tee / scalloped collar / earmuff hair strands, coast
beats with little or no sea, caption word-pop churn (~0.3 s) instead of
the skill's 2-3 s group cadence, and no BGM bed (no free/local licensed
asset exists in the repo, so narration-only stays the honest default —
pinned here so a ripped/vendor track can never become the default).

Caption cadence honesty: the skill asks for 2-4 words changing every
2-3 s, but verbatim narration at ~2.9 words/s makes a 4-word group
last ~1.4 s at most. Wave 115 moves toward the grammar without
dropping words or desyncing: one static event per group (no per-word
pop) and balanced grouping (no 1-word orphan groups like "tonight?").
On the Wave 106 Sofia timings that is 65 events -> 23, shortest group
0.48 s -> 0.72 s, mean group ~0.98 s. Full 2-3 s groups would need
keyword-only captions or slower narration — not silently faked here.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave115_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from pathlib import Path
from types import SimpleNamespace

# Word timings transcribed from the Wave 106 Sofia Moon render ASS
# (estimated timings, 65 words / 22.43 s narration).
SOFIA_WORDS = [
    ("What", 0.00, 0.30), ("would", 0.30, 0.66), ("happen", 0.66, 1.08),
    ("if", 1.08, 1.26), ("the", 1.26, 1.50), ("Moon", 1.50, 1.80),
    ("vanished", 1.80, 2.34), ("tonight?", 2.34, 2.88),
    ("The", 2.88, 3.12), ("tides", 3.12, 3.48), ("would", 3.48, 3.84),
    ("shrink", 3.84, 4.26), ("within", 4.26, 4.68), ("hours", 4.68, 5.04),
    ("as", 5.04, 5.22), ("the", 5.22, 5.46), ("oceans", 5.46, 5.88),
    ("calmed.", 5.88, 6.36),
]


def _words():
    return [SimpleNamespace(text=t, start=s, end=e)
            for t, s, e in SOFIA_WORDS]


class BalancedCaptionTests(unittest.TestCase):
    def test_no_orphan_single_word_groups(self):
        from backend.captions.ass_templates import group_words

        groups = group_words(_words(), max_words=4, max_chars=20,
                             balanced=True)
        self.assertTrue(groups)
        for group in groups:
            self.assertGreaterEqual(len(group.words), 2, group.text)
            self.assertLessEqual(len(group.words), 4, group.text)
            self.assertLessEqual(len(group.text), 20, group.text)
        # Every word survives, in order — balancing never drops copy.
        self.assertEqual(
            [w.text for g in groups for w in g.words],
            [t for t, _s, _e in SOFIA_WORDS],
        )
        # Shortest group is no longer the 0.48 s orphan cadence.
        shortest = min(g.end - g.start for g in groups)
        self.assertGreaterEqual(shortest, 0.7)

    def test_unbalanced_default_unchanged(self):
        # Other templates keep the greedy grouping they were tuned with.
        from backend.captions.ass_templates import group_words

        groups = group_words(_words(), max_words=4, max_chars=20)
        self.assertIn("tonight?", [g.text for g in groups])

    def test_what_if_pop_is_one_static_event_per_group(self):
        from backend.captions.ass_templates import TEMPLATES, build_ass

        template = TEMPLATES["what_if_pop"]
        self.assertEqual(template.animation, "none")
        self.assertTrue(template.balanced_groups)
        subs, report = build_ass(_words(), template, width=720, height=1280)
        self.assertEqual(report["events"], report["groups"])
        for event in subs.events:
            self.assertNotIn("fscx", event.text)


class RecueFastGroupTests(unittest.TestCase):
    """The 2 p4 errors: Kokoro rushes the closing question
    ("What do you think" in 0.48 s = 35+ chars/sec), so the Wave 6
    readability gate refused both VideoFlow renders. Re-cueing
    merges the fast group with its neighbour; the gate is unchanged.
    """

    # Whisper timings measured on the p4 FakeEngine script narration.
    FAST_TAIL = [
        ("space", 12.70, 12.94), ("travel.", 12.94, 13.36),
        ("What", 13.84, 13.98), ("do", 13.98, 14.12),
        ("you", 14.12, 14.16), ("think", 14.16, 14.32),
        ("we", 14.32, 14.46), ("should", 14.46, 14.66),
        ("explore", 14.66, 15.00), ("next?", 15.00, 15.40),
    ]

    def test_fast_phrase_recues_below_egregious(self):
        from backend.captions.ass_templates import (
            MAX_CUE_CPS, TEMPLATES, group_words)

        words = [SimpleNamespace(text=t, start=s, end=e)
                 for t, s, e in self.FAST_TAIL]
        for key in ("crayo_karaoke", "karaoke_fill"):
            template = TEMPLATES[key]
            groups = group_words(
                words, max_words=template.max_words,
                max_gap_s=template.max_gap_s,
                max_chars=template.max_chars,
                balanced=template.balanced_groups)
            self.assertEqual(
                [w.text for g in groups for w in g.words],
                [t for t, _s, _e in self.FAST_TAIL], key)
            for group in groups:
                cps = len(group.text) / (group.end - group.start)
                self.assertLessEqual(cps, MAX_CUE_CPS,
                                     f"{key}: {group.text!r} {cps:.0f}cps")

    def test_genuinely_unreadable_stays_fast_for_the_gate(self):
        from backend.captions.ass_templates import MAX_CUE_CPS, group_words

        words = [
            SimpleNamespace(
                text="supercalifragilisticexpialidocious",
                start=0.0, end=0.2),
            SimpleNamespace(
                text="antidisestablishmentarianism",
                start=0.2, end=0.4),
        ]
        groups = group_words(words, max_words=4, max_chars=15)
        self.assertTrue(any(
            len(g.text) / (g.end - g.start) > MAX_CUE_CPS for g in groups))


class SceneJsWave115Tests(unittest.TestCase):
    def _scene(self) -> str:
        return (Path(__file__).resolve().parents[1]
                / "video_pipeline" / "threejs" / "scene.js").read_text()

    def test_tee_ends_above_belt_and_collar_is_ribbed_ring(self):
        scene = self._scene()
        # Hem sits above the belt; jeans pelvis fills the hip gap so
        # the tee no longer reads as a tunic over the hips.
        self.assertIn("hem.position.y = 1.56", scene)
        self.assertIn("belt.position.y = 1.44", scene)
        self.assertIn("const pelvis", scene)
        # Smooth high-segment torso/shoulders: no scalloped neckline.
        self.assertIn("CylinderGeometry(0.40, 0.35, 0.92, 24)", scene)
        self.assertIn("TorusGeometry(0.155, 0.032, 10, 24)", scene)

    def test_woman_hair_locks_behind_shoulders_not_earmuffs(self):
        scene = self._scene()
        self.assertNotIn("strand.position.set(0.4 * side, -0.42, 0.08)",
                         scene)
        self.assertIn("lock.position.set(0.37 * side, -0.48, -0.16)",
                      scene)

    def test_coast_beats_have_sea_except_tide_retreat(self):
        scene = self._scene()
        self.assertIn("coast sea backdrop", scene)
        self.assertIn("spec.effect !== 'tide_drop'", scene)
        # Tide foam follows the retreating water instead of stranding
        # white arcs on dry sand.
        self.assertIn("userData.foam", scene)


class BgmHonestyTests(unittest.TestCase):
    def test_no_bgm_asset_means_narration_only_not_a_ripped_track(self):
        from backend.video_pipeline.moneyprinter import require_licensed_bgm

        self.assertIsNone(require_licensed_bgm(None))
        self.assertIsNone(require_licensed_bgm(""))
        with self.assertRaises(Exception):
            require_licensed_bgm(
                "vendor/MoneyPrinterTurbo/resource/songs/track.mp3")


if __name__ == "__main__":
    unittest.main()
