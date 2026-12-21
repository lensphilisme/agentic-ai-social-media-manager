"""Wave 13C template re-test regressions (local QA 2026-12-20).

Frame evidence: ~/workspace/agentic-template-qa/wave13/. These tests
pin the router/cache/gate behavior verified there so a later change
cannot silently re-break skill routing or the blank/caption-only
gates. No rendering here (slow); render proof lives in the QA dir.
"""
import unittest

from backend import ai_cache
from backend.content_qa import (
    CaptionReadabilityError,
    caption_readability_gate,
    enforce_caption_readability,
    check_caption_only_video,
    check_slide_bodies,
)
from backend.skill_injection import cache_info, resolve_skill
from backend.video_pipeline.threejs.router import route_beat


class RouterDecisions(unittest.TestCase):
    def test_simple_studio_beats_route_threejs(self):
        for topic, beat in [
            ("What if the moon vanished?",
             "The moon disappears and tides drop."),
            ("What if Earth stopped spinning?",
             "Earth's axis wobble ends; seasons freeze."),
            ("Studio coin",
             "A coin grows to the size of the sun in a teal studio."),
        ]:
            decision = route_beat(topic=topic, beat=beat)
            self.assertEqual(decision["route"], "threejs", beat)
            self.assertEqual(
                decision["cost_estimate"]["chosen_tokens_est"], 0)

    def test_complex_organic_beats_route_gateway(self):
        for topic, beat in [
            ("Ocean life",
             "A photoreal whale breaches in a crowded harbor at "
             "sunset, intricate water splash."),
            ("Inside you",
             "Microscopic cells inside the body fight blood infection."),
            ("City war",
             "A historical battle in a burning city, thousands of "
             "people flee."),
        ]:
            decision = route_beat(topic=topic, beat=beat)
            self.assertEqual(decision["route"], "gateway", beat)
            self.assertGreater(
                decision["cost_estimate"]["chosen_tokens_est"], 0)


class CacheHits(unittest.TestCase):
    def test_skill_prompt_built_once(self):
        ai_cache.clear_skill_cache()
        builds = []

        def build():
            builds.append(1)
            return "COMPOSED SKILL"

        first = ai_cache.get_skill_prompt(
            template_key="zack-d-style", skill_text="BODY", builder=build)
        second = ai_cache.get_skill_prompt(
            template_key="zack-d-style", skill_text="BODY", builder=build)
        self.assertEqual(first, second)
        self.assertEqual(len(builds), 1)
        # A skill edit is a new key, never a stale hit.
        ai_cache.get_skill_prompt(
            template_key="zack-d-style", skill_text="BODY v2",
            builder=build)
        self.assertEqual(len(builds), 2)

    def test_skill_injection_cache_hit(self):
        resolve_skill(template_id="zack-d-style", family="video")
        before = cache_info()
        resolve_skill(template_id="zack-d-style", family="video")
        after = cache_info()
        self.assertGreater(after["hits"], before["hits"])


class GatesStillFailClosed(unittest.TestCase):
    def test_title_only_slide_fails(self):
        result = check_slide_bodies(
            [{"role": "body", "heading": "Title only", "body": ""}])
        self.assertFalse(result["passed"])

    def test_unreadable_caption_raises_readable_passes(self):
        with self.assertRaises(CaptionReadabilityError):
            enforce_caption_readability(
                [{"text": "x" * 200, "start": 0, "end": 1}])
        enforce_caption_readability(
            [{"text": "Short readable line.", "start": 0, "end": 3}])

    def test_every_template_family_resolves_a_skill(self):
        for tid, family in [
            ("quote", "quote"), ("carousel_body", "carousel"),
            ("zack-d-style", "video"), ("big-number", "motion"),
            ("story_9_16", "story"),
        ]:
            block = resolve_skill(template_id=tid, family=family)
            self.assertTrue(block.text, tid)


if __name__ == "__main__":
    unittest.main()


class BigNumberCountUp(unittest.TestCase):
    """Wave13 frame QA: target 4 in 36 steps rendered -22 on screen."""

    def _motifs(self):
        import importlib.util
        import sys
        sys.dont_write_bytecode = True
        from pathlib import Path
        path = (Path(__file__).resolve().parents[2] / "motion-design"
                / "templates" / "big-number" / "motifs.py")
        spec = importlib.util.spec_from_file_location("bn_motifs", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_count_up_never_below_start(self):
        motifs = self._motifs()
        for target in (0, 1, 4, 21, 100, 100000):
            _js, _times, vals = motifs.count_up("n", target, 1.2, 7.0)
            self.assertEqual(vals[-1], target)
            self.assertTrue(all(0 <= v <= max(target, 0) for v in vals),
                            (target, vals))
            self.assertTrue(
                all(a <= b for a, b in zip(vals, vals[1:])), vals)

    def test_synth_growth_never_negative(self):
        motifs = self._motifs()
        for target in (1, 4, 100000):
            vals = motifs.synth_growth(target, 12)
            self.assertEqual(vals[-1], target)
            self.assertTrue(all(v >= 0 for v in vals), vals)
