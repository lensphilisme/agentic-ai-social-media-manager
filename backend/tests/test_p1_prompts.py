"""P1 prompt-pack update — new banned patterns (facebook-x.md §10(a)),
structural AI tells in the judge, and system/platform formula updates
(unittest, no DB needed)."""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from pathlib import Path

from backend.orchestrator.judge import _find_structural_tells, score_draft
from backend.prompts.loader import banned_patterns, find_banned, load_pack, pack_versions

# Every pattern added in P1, with a sample sentence the loader must catch.
# Source: docs/research/facebook-x.md §10(a). Items already covered by an
# existing entry (showcasing, seamlessly, delve into, a testament to,
# stands as a testament, in the realm of, the landscape of,
# plays a crucial role, As an AI language model, Great question!) were
# deliberately NOT added — see test_skipped_items_not_added_as_duplicates.
NEW_PATTERNS = {
    "underscore / underscores": "This underscores the importance of rest.",
    "meticulous / meticulously": "A meticulously kept plan.",
    "commendable": "A commendable effort by all.",
    "bolster / bolstered": "Bolstered by fans, the team won.",
    "garner": "We hope to garner support.",
    "resonate / resonated": "The speech resonated with crowds.",
    "illuminate / illuminating": "Let me illuminate the path ahead.",
    "encompass": "The plan will encompass every detail.",
    "unveil": "We unveil the new design today.",
    "catalyze": "New rules catalyze growth.",
    "holistic": "A holistic approach to health.",
    "cutting-edge": "Our cutting-edge tech wins.",
    "profound / profoundly": "A profoundly moving story.",
    "invaluable": "Your help was invaluable.",
    "notably": "Notably, sales rose in March.",
    "additionally": "Additionally, we hired two people.",
    "subsequently / consequently": "Consequently, we left early.",
    "significantly": "Costs rose significantly this year.",
    "journey": "My journey started in Lisbon.",
    "insight / insights": "Key insights from the data.",
    "ecosystem": "The startup ecosystem is buzzing.",
    "milestone": "A milestone for the whole team.",
    "prowess": "Her coding prowess is unmatched.",
    "it's important to remember": "It's important to remember the date.",
    "it's important to consider": "It's important to consider the cost.",
    "in today's digital age / in today's world": "In today's digital age, everything is online.",
    "when it comes to": "When it comes to cooking, salt matters.",
    "in order to": "In order to win, practice daily.",
    "a wide range of": "A wide range of options awaits.",
    "it is worth considering": "It is worth considering the risk.",
    "the truth is": "The truth is, nobody knows.",
    "the reality is": "The reality is, we guess.",
    "at its core": "At its core, this is simple.",
    "in summary / to sum up": "To sum up, thanks for reading.",
    "firstly, secondly, thirdly": "Firstly, secondly, thirdly, we move on.",
    "on the other hand": "On the other hand, it could rain.",
    "that's a fascinating point": "That's a fascinating point, thanks.",
    "absolutely": "Absolutely! That is right.",
    "hope this helps": "Hope this helps!",
    "feel free to": "Feel free to reach out.",
    "rest assured": "Rest assured we have it covered.",
    "it's a game of / it's not a sprint, it's a marathon": "It's not a sprint, it's a marathon.",
}

# Items the research lists that were NOT added because an existing entry
# already catches them through the loader's matching rules.
SKIPPED_AS_DUPLICATES = [
    "showcasing",
    "seamlessly",
    "delve into",
    "a testament to",
    "stands as a testament",
    "in the realm of",
    "the landscape of",
    "plays a crucial role",
    "As an AI language model",
    "Great question!",
]

TWO_NEW_TELLS_DRAFT = (
    "Did you know the Moon drifts 3.8 cm away every year?\n\n"
    "Our meticulous plan will garner support. This underscores the importance of rest.\n\n"
    "What should we explore next?"
)

ONE_NEW_TELL_DRAFT = (
    "Did you know the Moon drifts 3.8 cm away every year?\n\n"
    "Our meticulous plan took three winters to build in Lisbon, and 12 volunteers kept it going.\n\n"
    "What should we explore next?"
)

THREE_EM_DASH_DRAFT = (
    "Did you know the Moon drifts 3.8 cm away every year?\n\n"
    "That slow drift — it never stops — keeps pulling — and Lisbon tides feel it.\n\n"
    "What should we explore next?"
)

TWO_EM_DASH_DRAFT = (
    "Did you know the Moon drifts 3.8 cm away every year?\n\n"
    "That slow drift — it never stops — is changing our tides.\n\n"
    "What should we explore next?"
)

# Three sentences, 13 / 13 / 14 words: uniform length, no burstiness.
UNIFORM_DRAFT = (
    "The Lisbon garden project started in March with twelve volunteers from three streets. "
    "Every volunteer planted tomatoes in rows beside the old stone wall each morning. "
    "The harvest reached forty kilos by July and fed twenty families in the neighbourhood."
)

VARIED_DRAFT = (
    "Did you know the Moon is drifting away from Earth?\n\n"
    "It moves about 3.8 cm further away every year, and that slow drift "
    "is changing our tides and our future in space. Here is what it means "
    "for the next generation of explorers.\n\n"
    "What do you think we should explore next? #space #moon"
)

# Rule-of-three with parallel abstract nouns: deliberately NOT flagged by
# the judge yet (open item — needs POS tagging, not a comma count).
RULE_OF_THREE_DRAFT = (
    "Did you know the Moon drifts 3.8 cm away every year?\n\n"
    "It brings patience, courage, and hope to everyone who watches the tides in Lisbon.\n\n"
    "What should we explore next?"
)


class NewBannedPatternsTests(unittest.TestCase):
    def test_total_count_is_96(self):
        self.assertEqual(len(banned_patterns()), 96)

    def test_banned_patterns_version_is_two(self):
        self.assertEqual(pack_versions()["banned_patterns"], 2)

    def test_loader_finds_every_new_pattern(self):
        for pattern, sample in NEW_PATTERNS.items():
            with self.subTest(pattern=pattern):
                self.assertIn(pattern, find_banned(sample), f"{pattern!r} not found in {sample!r}")

    def test_new_pattern_count_is_42(self):
        self.assertEqual(len(NEW_PATTERNS), 42)

    def test_skipped_items_not_added_as_duplicates(self):
        patterns = [entry["pattern"] for entry in banned_patterns()]
        for skipped in SKIPPED_AS_DUPLICATES:
            with self.subTest(skipped=skipped):
                self.assertNotIn(skipped, patterns)

    def test_skipped_items_still_caught_by_existing_entries(self):
        # The skip is safe only because the old entries already catch them.
        self.assertIn("showcase", find_banned("We are showcasing the new kit."))
        self.assertIn("seamless", find_banned("It works seamlessly every day."))
        self.assertIn("delve", find_banned("Let us delve into the details."))
        self.assertIn("testament", find_banned("This is a testament to hard work."))
        self.assertIn("realm", find_banned("In the realm of science, things change."))
        self.assertIn("landscape", find_banned("The landscape of media is shifting."))
        self.assertIn("crucial", find_banned("She plays a crucial role here."))
        self.assertIn("As an AI", find_banned("As an AI language model, I can help."))
        self.assertIn("great question", find_banned("Great question! Here is my take."))


class NewPatternsJudgeTests(unittest.TestCase):
    def test_draft_with_two_new_tells_fails(self):
        result = score_draft(TWO_NEW_TELLS_DRAFT, guardrails={}, topic="space exploration")
        tells = result["checks"]["ai_tells"]
        self.assertGreaterEqual(len(tells), 2, result)
        self.assertIn("meticulous / meticulously", tells)
        self.assertIn("garner", tells)
        self.assertFalse(result["passed"], result)

    def test_draft_with_one_new_tell_does_not_fail_on_tells(self):
        result = score_draft(ONE_NEW_TELL_DRAFT, guardrails={}, topic="space exploration")
        self.assertEqual(result["checks"]["ai_tells"], ["meticulous / meticulously"])
        self.assertTrue(result["passed"], result)
        self.assertEqual(result["score"], 75)

    def test_judge_uses_the_pack_file_not_the_fallback(self):
        # A new pattern is only in the file, not in judge._FALLBACK_TELLS,
        # so finding it proves the file (not the fallback) is in use.
        from backend.orchestrator.judge import _FALLBACK_TELLS, _find_ai_tells

        self.assertNotIn("meticulous / meticulously", _FALLBACK_TELLS)
        self.assertIn("meticulous / meticulously", _find_ai_tells(ONE_NEW_TELL_DRAFT))
        self.assertLess(len(_FALLBACK_TELLS), len(banned_patterns()))


class StructuralTellTests(unittest.TestCase):
    def test_three_em_dash_clauses_add_a_structural_tell_and_fail(self):
        result = score_draft(THREE_EM_DASH_DRAFT, guardrails={}, topic="space exploration")
        self.assertIn("—", result["checks"]["ai_tells"])
        self.assertIn("three em-dash clauses (structural)", result["checks"]["ai_tells"])
        self.assertIn("three em-dash clauses (structural)", result["checks"]["structural_tells"])
        self.assertFalse(result["passed"], result)

    def test_two_em_dashes_add_no_structural_tell(self):
        result = score_draft(TWO_EM_DASH_DRAFT, guardrails={}, topic="space")
        self.assertEqual(result["checks"]["structural_tells"], [])
        self.assertEqual(result["checks"]["ai_tells"], ["—"])
        self.assertTrue(result["passed"], result)

    def test_uniform_sentence_length_is_flagged(self):
        self.assertIn("uniform sentence length (structural)", _find_structural_tells(UNIFORM_DRAFT))
        result = score_draft(UNIFORM_DRAFT, guardrails={}, topic="gardening")
        self.assertIn("uniform sentence length (structural)", result["checks"]["ai_tells"])
        # One tell alone deducts but never fails on tells.
        self.assertEqual(len(result["checks"]["ai_tells"]), 1)
        self.assertTrue(result["passed"], result)

    def test_varied_sentence_length_is_not_flagged(self):
        self.assertEqual(_find_structural_tells(VARIED_DRAFT), [])

    def test_rule_of_three_is_open_not_implemented(self):
        # Documents the honest gap: parallel-triple detection needs POS
        # tagging, so the judge does not flag it yet. If it ever gets
        # implemented, this test must be updated, not deleted silently.
        self.assertEqual(_find_structural_tells(RULE_OF_THREE_DRAFT), [])


class PromptFormulaUpdateTests(unittest.TestCase):
    def test_system_has_hook_payoff_conversation_and_no_captions_rules(self):
        system = load_pack()["system"]
        self.assertIn("specific, verifiable sentence", system)
        self.assertIn("Never open with a greeting, a logo, a summary", system)
        self.assertIn("at most 3 to 4 seconds apart", system)
        self.assertIn("Pacing is per niche, not one speed for all", system)
        self.assertIn("hold the payoff until the final third", system)
        self.assertIn("Write to earn a reply, not a like", system)
        self.assertIn("leave the clip without captions", system)
        self.assertIn("caption must add new information", system)

    def test_facebook_has_conversation_first_and_screenshot_rules(self):
        facebook = load_pack()["facebook"]
        self.assertIn("specific, verifiable sentence", facebook)
        self.assertIn("Write to earn a reply, not a like", facebook)
        self.assertIn("Keep the handle and timestamp in the crop", facebook)
        self.assertIn("must add something the screenshot does not already say", facebook)

    def test_x_has_conversation_first_rule(self):
        x = load_pack()["x"]
        self.assertIn("specific, verifiable sentence", x)
        self.assertIn("Write to earn a reply, not a like", x)
        self.assertIn("a reply is worth several times a like", x)

    def test_instagram_has_keyword_and_screenshot_rules(self):
        instagram = load_pack()["instagram"]
        self.assertIn("one-word keyword", instagram)
        self.assertIn("put the ask on the end slide", instagram)
        self.assertIn("must add new information, never repeat the screenshot text", instagram)

    def test_story_has_visual_first_no_text_rule(self):
        story = load_pack()["story"]
        self.assertIn("no text at all beats a line that repeats the image", story)

    def test_updated_pack_files_are_version_two(self):
        versions = pack_versions()
        for name in ("system", "facebook", "x", "instagram", "story"):
            with self.subTest(name=name):
                self.assertEqual(versions[name], 2)

    def test_tones_unchanged(self):
        # Warm-vs-bold default is still the user's undecided call; the
        # tones were not edited in P1.
        versions = pack_versions()
        for name in ("tone_bold", "tone_warm", "tone_news"):
            with self.subTest(name=name):
                self.assertEqual(versions[name], 1)


if __name__ == "__main__":
    unittest.main()
