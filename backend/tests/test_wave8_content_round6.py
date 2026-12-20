"""Wave 8 content round 6: judge regression corpus + hook insertion.

Known good/bad cases that must never flip again (the Dec 17 failures:
title-only carousel slides and a caption-only What-If video passed on
publishing proof), plus hook-library insertion quality over the whole
314-hook library: grammatical template, never the creator's verbatim
line, credit preserved, and no duplicate hook stacking.
"""
from __future__ import annotations

import re
import unittest

from backend.content_qa import hook_strength
from backend.orchestrator.carousel import build_carousel
from backend.orchestrator.judge import (
    HOOK_PASS_SCORE,
    PASS_THRESHOLD,
    score_carousel,
    score_draft,
)

GOOD_SCRIPT = (
    "Why do 3 tiny habits beat your 2-hour routine?\n"
    "In Lisbon, Ana repeated one 5-minute walk for 21 days and her "
    "resting heart rate dropped 6 beats.\n"
    "Start embarrassingly small tomorrow morning, then never miss "
    "twice in a row."
)
IDEAS = [
    {"heading": "Start tiny",
     "body": "Pick an action so small it feels almost too easy, then "
             "repeat it at the same time every day."},
    {"heading": "Stack it",
     "body": "Attach the new habit to something you already do, like "
             "morning coffee or brushing your teeth."},
    {"heading": "Never miss twice",
     "body": "One missed day is life. Two in a row is the start of a "
             "new, weaker pattern."},
]


def good_slides() -> list[dict]:
    carousel = build_carousel(
        topic="Tiny habits that stick", ideas=IDEAS, keyword="HABITS",
        style="educational", hook_formula="numbered")
    return [{"role": s.role, "heading": s.heading, "body": s.body}
            for s in carousel.slides]


class JudgeCorpusTests(unittest.TestCase):
    """Hard-fail / pass thresholds for known good and bad content."""

    def test_good_video_script_passes(self):
        out = score_draft(
            GOOD_SCRIPT, topic="tiny habits",
            visual_qa={"passed": True, "visual_layer": True,
                       "caption_only": False, "blank": False,
                       "reasons": []})
        self.assertTrue(out["passed"], out["reasons"])
        self.assertGreaterEqual(out["score"], PASS_THRESHOLD)
        self.assertGreaterEqual(out["checks"]["hook_score"],
                                HOOK_PASS_SCORE)
        self.assertTrue(out["checks"]["visual_layer"])

    def test_caption_only_and_blank_video_hard_fail(self):
        for qa in (
                {"passed": False, "visual_layer": False,
                 "caption_only": True, "blank": False,
                 "reasons": ["caption-only frames"]},
                {"passed": False, "visual_layer": False,
                 "caption_only": False, "blank": True,
                 "reasons": ["blank frames"]},
                # A contradictory passed=True cannot override a missing
                # visual layer.
                {"passed": True, "visual_layer": False,
                 "caption_only": True, "blank": False, "reasons": []}):
            out = score_draft(GOOD_SCRIPT, topic="tiny habits",
                              visual_qa=qa)
            self.assertFalse(out["passed"], qa)
            self.assertFalse(out["checks"]["visual_layer"])

    def test_good_carousel_passes_with_body_every_slide(self):
        slides = good_slides()
        self.assertTrue(all(len(s["body"]) >= 40 for s in slides))
        out = score_carousel(slides, topic="tiny habits")
        self.assertTrue(out["passed"], out["reasons"])
        self.assertGreaterEqual(out["score"], PASS_THRESHOLD)

    def test_title_only_carousel_hard_fails(self):
        slides = [dict(s, body="") for s in good_slides()]
        out = score_carousel(slides, topic="tiny habits")
        self.assertFalse(out["passed"])
        self.assertFalse(out["checks"]["slide_bodies_ok"])
        # A failing verdict never carries the base judge's pass line.
        self.assertNotIn("Draft passed all rubric checks.",
                         out["reasons"])

    def test_single_title_only_slide_hard_fails(self):
        for index in (0, 3, -1):  # cover, body, end — no exceptions
            slides = good_slides()
            slides[index] = dict(slides[index], body="")
            out = score_carousel(slides, topic="tiny habits")
            self.assertFalse(out["passed"], f"slide {index}")

    def test_carousel_formula_copy_is_grammatical(self):
        # Frame inspection round 6: "get Tiny habits that wrong".
        bodies = " ".join(s["body"] for s in good_slides())
        self.assertIn("get tiny habits right", bodies)
        self.assertIn("get tiny habits wrong", bodies)
        self.assertNotIn("habits that wrong", bodies)
        self.assertNotIn("habits that right", bodies)

    def test_stub_body_carousel_hard_fails(self):
        slides = [dict(s, body="More soon.") for s in good_slides()]
        self.assertFalse(
            score_carousel(slides, topic="tiny habits")["passed"])

    def test_measured_silence_hard_fails_estimated_does_not(self):
        words = [(0, 0.4, "Why"), (0.4, 0.8, "do"),
                 (8.8, 9.2, "habits."), (9.2, 9.6, "Start"),
                 (9.6, 10.0, "small.")]
        measured = score_draft(GOOD_SCRIPT, topic="tiny habits",
                               word_timings=words)
        self.assertFalse(measured["passed"])
        self.assertFalse(measured["checks"]["payoff_gaps"])
        estimated = score_draft(GOOD_SCRIPT, topic="tiny habits",
                                word_timings=words,
                                timings_estimated=True)
        # An estimate can deduct, never hard-fail on stretch/silence.
        self.assertTrue(estimated["checks"]["payoff_gaps"])

    def test_extreme_run_on_hard_fails_normal_sentence_passes(self):
        run_on = [(i * 0.5, i * 0.5 + 0.5, w) for i, w in enumerate(
            "one two three four five six seven eight nine ten eleven "
            "twelve thirteen fourteen fifteen sixteen seventeen "
            "eighteen nineteen twenty twentyone twentytwo twentythree "
            "twentyfour twentyfive twentysix twentyseven "
            "twentyeight".split())]
        out = score_draft(GOOD_SCRIPT, topic="tiny habits",
                          word_timings=run_on)
        self.assertFalse(out["passed"])
        self.assertFalse(out["checks"]["payoff_gaps"])
        normal = [(i * 0.4, i * 0.4 + 0.4, w) for i, w in enumerate(
            "In Lisbon Ana walked five minutes daily for twenty one "
            "days straight.".split())]
        out = score_draft(GOOD_SCRIPT, topic="tiny habits",
                          word_timings=normal)
        self.assertTrue(out["passed"], out["reasons"])

    def test_duplicate_content_hard_fails_distinct_passes(self):
        for recent in ([GOOD_SCRIPT],
                       [GOOD_SCRIPT.replace("Lisbon", "Porto")]):
            out = score_draft(GOOD_SCRIPT, topic="tiny habits",
                              recent_posts=recent)
            self.assertFalse(out["passed"])
            self.assertEqual(out["checks"]["duplicate_content"]["action"],
                             "hold")
        out = score_draft(
            GOOD_SCRIPT, topic="tiny habits",
            recent_posts=["A sourdough starter feeding schedule with "
                          "flour ratios for winter baking at home."])
        self.assertTrue(out["passed"], out["reasons"])

    def test_weak_hook_fails_strong_hook_passes(self):
        weak = score_draft(
            "Hey guys, welcome back to my channel.\n"
            "Today we talk about habits and routines and morning walks "
            "and small steps for everyone watching this.",
            topic="habits")
        self.assertFalse(weak["passed"])
        self.assertLess(weak["checks"]["hook_score"], HOOK_PASS_SCORE)
        self.assertEqual(hook_strength(
            "Hey guys welcome back, today we are going to talk about "
            "stuff.")["grade"], "none")
        strong = hook_strength(
            "Why do 3 tiny habits beat your 2-hour routine?")
        self.assertEqual(strong["grade"], "strong")
        self.assertGreaterEqual(strong["score"], 70)


class HookInsertionQualityTests(unittest.TestCase):
    """All 314 library hooks: template shape, verbatim, credit, stacking."""

    @classmethod
    def setUpClass(cls):
        from backend.hook_library import search_hooks
        cls.library = []
        offset = 0
        while True:
            page = search_hooks(limit=60, offset=offset)
            cls.library.extend(page["items"])
            offset += len(page["items"])
            if offset >= page["total"] or not page["items"]:
                break
        cls.total = page["library_total"]

    def test_library_is_the_full_314(self):
        self.assertEqual(self.total, 314)
        self.assertEqual(len(self.library), 314)
        self.assertEqual(len({h["id"] for h in self.library}), 314)

    def test_every_template_is_grammatical_and_fillable(self):
        from backend.hook_library import PATTERN_TEMPLATES
        for key, template in PATTERN_TEMPLATES.items():
            # Sentence-shaped: capital/bracket open, terminal
            # punctuation, at least one [bracket] the author must fill,
            # balanced brackets, no double spaces or dangling joins.
            self.assertRegex(template, r"^([A-Z]|\[)", key)
            self.assertRegex(template, r"[.?:]$", key)
            self.assertIn("[", template, key)
            self.assertEqual(template.count("["), template.count("]"),
                             key)
            self.assertNotIn("  ", template, key)
            self.assertNotRegex(template, r"\s[.,?:;]", key)
            self.assertGreaterEqual(len(template.split()), 5, key)

    def test_no_insert_is_verbatim_and_credit_preserved(self):
        from backend.hook_library import insert_hook
        for hook in self.library:
            for target in ("caption", "script", "instructions"):
                out = insert_hook("Body beat one. Body beat two.", hook,
                                  target=target)
                self.assertTrue(out["inserted"], (hook["id"], target))
                # Never the creator's own line, in any target.
                self.assertNotIn(hook["hook"].lower(),
                                 out["text"].lower(),
                                 (hook["id"], target))
                # Credit preserved: response always; instructions text
                # carries it inline with the do-not-copy rule.
                self.assertEqual(out["credit"], hook["credit"])
                self.assertTrue(hook["credit"])
                if target == "instructions":
                    self.assertIn(hook["credit"], out["text"])
                    self.assertIn("never copy the original line",
                                  out["text"])
                if target == "script":
                    self.assertTrue(out["text"].startswith("HOOK: "))
                    self.assertEqual(out["text"].count("HOOK:"), 1)
                # Body survives insertion.
                self.assertIn("Body beat one.", out["text"])

    def test_inserting_another_hook_replaces_never_stacks(self):
        from backend.hook_library import insert_hook
        by_pattern = {}
        for hook in self.library:
            by_pattern.setdefault(hook["pattern"], hook)
        hooks = list(by_pattern.values())
        self.assertGreaterEqual(len(hooks), 8)
        for target in ("caption", "script", "instructions"):
            text = "Original body stays."
            for hook in hooks:  # insert every pattern in sequence
                out = insert_hook(text, hook, target=target)
                text = out["text"]
            last = hooks[-1]
            self.assertIn("Original body stays.", text, target)
            if target == "caption":
                self.assertTrue(text.startswith(last["template"]))
                self.assertEqual(
                    len(re.findall(r"\[[^\]]+\]", text)),
                    len(re.findall(r"\[[^\]]+\]", last["template"])))
            elif target == "script":
                self.assertEqual(text.count("HOOK:"), 1)
                self.assertIn(last["template"], text)
            else:
                self.assertEqual(text.count("Hook style:"), 1)
                self.assertIn(last["credit"], text)

    def test_reinsert_same_hook_is_idempotent(self):
        from backend.hook_library import insert_hook
        hook = self.library[0]
        for target in ("caption", "script", "instructions"):
            once = insert_hook("Body.", hook, target=target)
            twice = insert_hook(once["text"], hook, target=target)
            self.assertFalse(twice["inserted"], target)
            self.assertEqual(twice["text"], once["text"], target)

    def test_stacked_legacy_hooks_collapse_to_one(self):
        from backend.hook_library import insert_hook
        first, second = self.library[0], next(
            h for h in self.library if h["pattern"] != self.library[0]["pattern"])
        stacked = (f"{first['template']}\n\n{second['template']}\n\n"
                   "Real body.")
        out = insert_hook(stacked, second, target="caption")
        self.assertEqual(out["text"],
                         f"{second['template']}\n\nReal body.")
        stacked_script = (f"HOOK: {first['template']}\n\n"
                          f"HOOK: {second['template']}\n\nBeat one.")
        out = insert_hook(stacked_script, second, target="script")
        self.assertEqual(out["text"].count("HOOK:"), 1)
        self.assertIn("Beat one.", out["text"])


if __name__ == "__main__":
    unittest.main()
