"""P0 judge upgrades — hook score, payoff gaps, AI tells, swap-the-noun,
no-captions mode (unittest, no DB needed)."""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest

from backend.captions.models import Transcript, Word
from backend.orchestrator.judge import derive_topic_noun, score_draft

GOOD_DRAFT = (
    "Did you know the Moon is drifting away from Earth?\n\n"
    "It moves about 3.8 cm further away every year, and that slow drift "
    "is changing our tides and our future in space. Here is what it means "
    "for the next generation of explorers.\n\n"
    "What do you think we should explore next? #space #moon"
)

GENERIC_DRAFT = (
    "This amazing thing will change your life forever.\n\n"
    "You need to try it today and see the difference for yourself."
)

SPECIFIC_DRAFT = (
    "Maria planted 12 tomato plants in her Lisbon garden on March 3.\n\n"
    "She harvested 40 kg by July, and the neighbours asked for her secret."
)


def _timed_words(words, *, start=0.0, step=0.35, dur=0.3):
    """(start, end, text) tuples, evenly spaced — no gap, short sentences."""
    out = []
    t = start
    for w in words:
        out.append((round(t, 2), round(t + dur, 2), w))
        t += step
    return out


class HookScoreTests(unittest.TestCase):
    def test_question_hook_passes(self):
        result = score_draft(GOOD_DRAFT, guardrails={}, topic="space exploration")
        self.assertTrue(result["checks"]["hook"], result)
        self.assertGreaterEqual(result["checks"]["hook_score"], 12)

    def test_number_hook_passes(self):
        text = (
            "The Moon drifts 3.8 cm away every year.\n\n"
            "That slow drift is changing our tides and our future in space."
        )
        result = score_draft(text, guardrails={}, topic="space")
        self.assertTrue(result["checks"]["hook"], result)
        self.assertGreaterEqual(result["checks"]["hook_score"], 12)

    def test_second_person_hook_passes(self):
        text = (
            "Your garden can feed you all summer.\n\n"
            "Here is the plan that actually works in a small backyard."
        )
        result = score_draft(text, guardrails={}, topic="gardening")
        self.assertTrue(result["checks"]["hook"], result)

    def test_greeting_hook_fails(self):
        text = (
            "Hey guys, welcome back to my channel!\n\n"
            "Today I want to talk about the Moon drifting 3.8 cm away "
            "from Earth every year."
        )
        result = score_draft(text, guardrails={}, topic="space")
        self.assertEqual(result["checks"]["hook_score"], 5)
        self.assertFalse(result["checks"]["hook"])
        self.assertIn("Weak hook", " ".join(result["reasons"]))

    def test_summary_opener_fails(self):
        text = (
            "In this video, we're going to explore the Moon drifting away.\n\n"
            "It moves 3.8 cm further from Earth every single year."
        )
        result = score_draft(text, guardrails={}, topic="space")
        self.assertEqual(result["checks"]["hook_score"], 5)
        self.assertFalse(result["checks"]["hook"])

    def test_weak_hook_deducts_more_than_strong_hook(self):
        strong = score_draft(GOOD_DRAFT, guardrails={}, topic="space")
        weak = score_draft(
            "Hey guys, welcome back to my channel!\n\n" + GOOD_DRAFT.split("\n\n", 1)[1],
            guardrails={}, topic="space",
        )
        self.assertLess(weak["score"], strong["score"])
        self.assertEqual(strong["score"], 100 - (25 - strong["checks"]["hook_score"]))

    def test_carousel_cover_hook_word_range(self):
        in_range = score_draft(GOOD_DRAFT, guardrails={}, topic="space", format="carousel")
        # First line is 10 words: inside the 5-10 word cover range.
        self.assertEqual(in_range["checks"]["hook_score"], 25)
        too_short = score_draft(
            "Moon drifts away?\n\nIt moves 3.8 cm further from Earth every year.",
            guardrails={}, topic="space", format="carousel",
        )
        too_long = score_draft(
            "Did you know the Moon is drifting away from Earth a little more every single year?\n\n"
            "It moves 3.8 cm further away every year.",
            guardrails={}, topic="space", format="carousel",
        )
        self.assertLess(too_short["checks"]["hook_score"], in_range["checks"]["hook_score"])
        self.assertLess(too_long["checks"]["hook_score"], in_range["checks"]["hook_score"])
        # Same drafts without the carousel format score higher.
        plain_short = score_draft(
            "Moon drifts away?\n\nIt moves 3.8 cm further from Earth every year.",
            guardrails={}, topic="space",
        )
        self.assertGreater(plain_short["checks"]["hook_score"], too_short["checks"]["hook_score"])


class PayoffGapTests(unittest.TestCase):
    def test_word_gap_over_5s_fails(self):
        timings = [
            (0.0, 0.4, "Did"), (0.5, 0.9, "you"), (0.9, 1.3, "know."),
            (6.9, 7.3, "The"), (7.4, 7.8, "Moon."),
        ]
        result = score_draft(GOOD_DRAFT, guardrails={}, topic="space", word_timings=timings)
        self.assertFalse(result["passed"], result)
        self.assertFalse(result["checks"]["payoff_gaps"])
        self.assertAlmostEqual(result["checks"]["max_payoff_gap_s"], 5.6, places=1)
        self.assertIn("Payoff gap", " ".join(result["reasons"]))

    def test_no_timings_skips_never_fabricates(self):
        result = score_draft(GOOD_DRAFT, guardrails={}, topic="space")
        self.assertTrue(result["checks"]["payoff_gaps"])
        self.assertEqual(result["checks"]["payoff_gap_note"], "no timing data — skipped")
        self.assertIsNone(result["checks"]["max_payoff_gap_s"])
        self.assertTrue(result["passed"], result)

    def test_tight_timings_pass(self):
        words = "Did you know the Moon is drifting away from Earth? It moves fast.".split()
        timings = _timed_words(words)
        result = score_draft(
            "Did you know the Moon is drifting away from Earth? It moves fast.",
            guardrails={}, topic="space", word_timings=timings,
        )
        self.assertTrue(result["checks"]["payoff_gaps"], result)
        self.assertTrue(result["passed"], result)

    def test_long_sentence_without_punctuation_fails(self):
        # Wave 5 recalibration: a normal spoken sentence over the payoff
        # interval is a graduated soft deduction, not a hard fail (the
        # canned What-If failed on exactly this). An extreme run-on
        # (>2x the interval) still hard-fails.
        words = "the moon keeps drifting further away from earth every single year now".split()
        timings = _timed_words(words, step=0.5, dur=0.45)
        result = score_draft(
            "The moon keeps drifting further away from earth every single year now.",
            guardrails={}, topic="space", word_timings=timings,
        )
        self.assertTrue(result["checks"]["payoff_gaps"], result)
        self.assertGreater(result["checks"]["payoff_deduction"], 0)
        self.assertGreater(result["checks"]["max_no_punctuation_s"], 5.0)
        run_on = _timed_words(words * 2, step=0.5, dur=0.45)
        extreme = score_draft(
            " ".join(words * 2) + ".",
            guardrails={}, topic="space", word_timings=run_on,
        )
        self.assertFalse(extreme["checks"]["payoff_gaps"], extreme)
        self.assertFalse(extreme["passed"], extreme)

    def test_transcript_object_with_words(self):
        transcript = Transcript(
            language="en", duration=8.0, text="Did you know. The Moon.",
            words=[
                Word(text="Did", start=0.0, end=0.4),
                Word(text="you", start=0.5, end=0.9),
                Word(text="know.", start=1.0, end=1.4),
                Word(text="The", start=7.0, end=7.4),
                Word(text="Moon.", start=7.5, end=7.9),
            ],
        )
        result = score_draft(GOOD_DRAFT, guardrails={}, topic="space", transcript=transcript)
        self.assertFalse(result["checks"]["payoff_gaps"], result)
        self.assertFalse(result["passed"], result)

    def test_transcript_without_words_skips(self):
        transcript = Transcript(language="en", duration=5.0, text="No timed words here.")
        result = score_draft(GOOD_DRAFT, guardrails={}, topic="space", transcript=transcript)
        self.assertTrue(result["checks"]["payoff_gaps"])
        self.assertEqual(result["checks"]["payoff_gap_note"], "no timing data — skipped")


class AiTellTests(unittest.TestCase):
    def test_clean_draft_unaffected(self):
        result = score_draft(GOOD_DRAFT, guardrails={}, topic="space")
        self.assertEqual(result["checks"]["ai_tells"], [])
        self.assertTrue(result["passed"], result)

    def test_two_tells_is_hard_fail_with_both_named(self):
        text = GOOD_DRAFT + "\n\nMoreover, we must delve into the details."
        result = score_draft(text, guardrails={}, topic="space")
        self.assertIn("delve", result["checks"]["ai_tells"])
        self.assertIn("moreover", result["checks"]["ai_tells"])
        self.assertFalse(result["passed"], result)
        joined = " ".join(result["reasons"])
        self.assertIn("delve", joined)
        self.assertIn("moreover", joined)

    def test_one_tell_is_deduction_only(self):
        clean = score_draft(GOOD_DRAFT, guardrails={}, topic="space")
        one_tell = score_draft(
            GOOD_DRAFT + "\n\nWe must delve into the details.",
            guardrails={}, topic="space",
        )
        self.assertEqual(one_tell["checks"]["ai_tells"], ["delve"])
        self.assertLess(one_tell["score"], clean["score"])
        self.assertEqual(clean["score"] - one_tell["score"], 10)
        self.assertTrue(one_tell["passed"], one_tell)

    def test_em_dash_counts_as_a_tell(self):
        text = (
            "Did you know the Moon drifts 3.8 cm away every year?\n\n"
            "That slow drift — it never stops — is changing our tides."
        )
        result = score_draft(text, guardrails={}, topic="space")
        self.assertIn("—", result["checks"]["ai_tells"])
        self.assertTrue(result["passed"], result)  # one tell: deduction only

    def test_banned_patterns_count(self):
        from backend.prompts.loader import banned_patterns

        self.assertEqual(len(banned_patterns()), 96)


class SwapNounTests(unittest.TestCase):
    def test_derive_topic_noun(self):
        self.assertEqual(derive_topic_noun("space exploration"), "exploration")
        self.assertEqual(derive_topic_noun("the Moon drifting away"), "drifting")
        self.assertIsNone(derive_topic_noun(None))
        self.assertIsNone(derive_topic_noun(""))

    def test_generic_interchangeable_copy_fails(self):
        result = score_draft(GENERIC_DRAFT, guardrails={}, topic="gardening")
        self.assertFalse(result["checks"]["swap_noun"], result)
        self.assertEqual(result["checks"]["swap_noun_specifics"], 0)
        self.assertFalse(result["passed"], result)
        self.assertIn("Swap-the-noun", " ".join(result["reasons"]))

    def test_specific_copy_with_numbers_and_names_passes(self):
        result = score_draft(SPECIFIC_DRAFT, guardrails={}, topic="gardening")
        self.assertTrue(result["checks"]["swap_noun"], result)
        self.assertGreaterEqual(result["checks"]["swap_noun_specifics"], 2)
        self.assertTrue(result["passed"], result)

    def test_explicit_topic_noun_is_used(self):
        result = score_draft(
            SPECIFIC_DRAFT, guardrails={}, topic="something else", topic_noun="gardening",
        )
        self.assertEqual(result["checks"]["swap_noun_topic"], "gardening")
        self.assertTrue(result["checks"]["swap_noun"], result)

    def test_no_topic_skips(self):
        result = score_draft(GENERIC_DRAFT, guardrails={})
        self.assertTrue(result["checks"]["swap_noun"])
        self.assertEqual(result["checks"]["swap_noun_note"], "no topic — skipped")
        # Generic copy without a topic is not failed by the swap test itself.
        self.assertTrue(result["passed"], result)


class NoCaptionsModeTests(unittest.TestCase):
    def test_video_script_in_none_mode_is_not_failed_for_captions(self):
        script = (
            "Did you know the Moon drifts 3.8 cm away every year?\n\n"
            "Watch it drift. No words on screen, just the Moon."
        )
        result = score_draft(script, guardrails={}, topic="space", captions_mode="none")
        self.assertEqual(result["checks"]["captions_mode"], "none")
        self.assertTrue(result["passed"], result)

    def test_default_mode_is_captions(self):
        result = score_draft(GOOD_DRAFT, guardrails={}, topic="space")
        self.assertEqual(result["checks"]["captions_mode"], "captions")

    def test_invalid_captions_mode_raises(self):
        with self.assertRaises(ValueError):
            score_draft(GOOD_DRAFT, guardrails={}, topic="space", captions_mode="auto")


class BackwardsCompatTests(unittest.TestCase):
    def test_old_call_signature_still_passes_good_draft(self):
        result = score_draft(GOOD_DRAFT, guardrails={}, topic="space exploration")
        self.assertTrue(result["passed"], result)
        self.assertGreaterEqual(result["score"], 60)
        self.assertTrue(result["checks"]["hook"])


if __name__ == "__main__":
    unittest.main()
