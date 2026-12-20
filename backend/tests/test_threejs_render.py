"""Three.js What-If code renderer: spec builder, chain, cache, render.

The render test is skipped when Playwright Chromium / ffmpeg are
absent (the production fallback path is covered without them).
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

MOON_BEATS = [
    "What would happen if the Moon vanished tonight?",
    "The tides would shrink within hours as the oceans calmed.",
    "Nights would turn pitch dark without moonlight.",
    "Solar eclipses would be gone forever.",
    "The seasons would swing wild as the tilt drifted.",
    "Earth would wobble on its axis like a dying top.",
    "The Moon is our stabilizer, holding the tilt steady.",
    "So what would you miss first?",
]


def _specs():
    from backend.video_pipeline.threejs import build_scene_spec

    return [build_scene_spec(topic="what if the Moon disappeared", beat=beat,
                             template_key="zack-d-style", scene_index=i,
                             duration_s=4.0)
            for i, beat in enumerate(MOON_BEATS)]


class SceneSpecTests(unittest.TestCase):
    def test_moon_beat_sheet_maps_to_skill_scenes(self):
        specs = _specs()
        self.assertEqual(
            [s["effect"] for s in specs],
            ["vanish", "tide_drop", "darken", "eclipse_gone", "seasons",
             "wobble", "stabilize", "question"])
        self.assertEqual(
            [s["key_object"] for s in specs],
            ["moon", "ocean", "moon", "moon", "earth", "earth", "earth",
             "moon"])
        # Fixed core: same two models alternate; studio alternates with
        # the one location (coast); hook is the scale trick.
        self.assertEqual([s["character"]["gender"] for s in specs],
                         ["man", "woman"] * 4)
        self.assertEqual(specs[0]["setting"], "teal_studio")
        self.assertEqual(specs[1]["setting"], "coast")
        self.assertEqual(specs[2]["setting"], "night_studio")
        self.assertEqual(specs[0]["character"]["scale"], "tiny")
        self.assertEqual(specs[0]["camera"], "wide")
        self.assertEqual(specs[-1]["character"]["pose"], "shrug")
        for spec in specs:
            self.assertTrue(spec["character"]["present"])
            self.assertLessEqual(spec["duration_s"], 6.0)

    def test_unknown_beat_still_gets_fixed_core(self):
        from backend.video_pipeline.threejs import build_scene_spec

        spec = build_scene_spec(topic="what if gravity doubled",
                                beat="Everything would feel heavier.",
                                template_key="zack-d-style", scene_index=1)
        self.assertEqual(spec["setting"], "teal_studio")
        self.assertIn(spec["key_object"], ("earth", "moon"))
        self.assertTrue(spec["character"]["present"])

    def test_ai_spec_is_allowlist_sanitized(self):
        from backend.video_pipeline.threejs import (
            ai_scene_spec_prompt, build_scene_spec, parse_ai_scene_spec)

        parsed = parse_ai_scene_spec(
            '```json\n{"effect": "grow", "key_object": "sun", '
            '"setting": "evil", "character": {"pose": "wave", '
            '"scale": "huge"}, "code": "alert(1)"}\n```')
        self.assertIsNotNone(parsed)
        spec = build_scene_spec(topic="moon", beat=MOON_BEATS[0],
                                template_key="zack-d-style", scene_index=0,
                                ai_spec=parsed)
        self.assertEqual(spec["effect"], "grow")
        self.assertEqual(spec["key_object"], "sun")
        self.assertEqual(spec["setting"], "teal_studio")  # invalid rejected
        self.assertEqual(spec["character"]["pose"], "wave")
        self.assertEqual(spec["character"]["scale"], "tiny")  # invalid kept
        self.assertNotIn("code", spec)
        self.assertIsNone(parse_ai_scene_spec("no json here"))
        self.assertIn("ONLY a JSON object",
                      ai_scene_spec_prompt(topic="moon", beat=MOON_BEATS[0]))

    def test_cache_key_stable_and_sensitive(self):
        from backend.video_pipeline.threejs import spec_cache_key

        spec = _specs()[0]
        key = spec_cache_key(spec, width=720, height=1280, fps=12,
                             renderer_version="v1")
        self.assertEqual(key, spec_cache_key(
            dict(spec), width=720, height=1280, fps=12, renderer_version="v1"))
        self.assertNotEqual(key, spec_cache_key(
            spec, width=1080, height=1920, fps=12, renderer_version="v1"))
        self.assertNotEqual(key, spec_cache_key(
            spec, width=720, height=1280, fps=12, renderer_version="v2"))
        changed = {**spec, "duration_s": 3.0}
        self.assertNotEqual(key, spec_cache_key(
            changed, width=720, height=1280, fps=12, renderer_version="v1"))


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
class SupplyChainTests(unittest.TestCase):
    SCRIPT = "What would happen if the Moon vanished tonight?\nThe tides would collapse."

    def test_gateway_preferred_and_prompt_carries_skill(self):
        from backend.video_pipeline.visuals import (
            SOURCE_GATEWAY, build_visual_segments, render_scene_art)

        def fake_gateway(prompt, out_path):
            self.assertIn("no text", prompt.lower())
            self.assertIn("white t-shirts", prompt.lower())
            self.assertIn("teal/cyan", prompt.lower())
            self.assertIn("60–90%", prompt)  # en dash, verbatim skill
            return render_scene_art(topic="moon", sentence="moon scene",
                                    template_key="zack-d-style",
                                    scene_index=0, out_path=out_path)

        with tempfile.TemporaryDirectory() as tmp:
            clips = build_visual_segments(
                self.SCRIPT, Path(tmp), topic="moon",
                template_key="zack-d-style", image_provider=fake_gateway,
                segment_seconds=3)
            self.assertEqual([c["visual_source"] for c in clips],
                             [SOURCE_GATEWAY, SOURCE_GATEWAY])

    def test_threejs_failure_falls_back_to_local_never_blank(self):
        from backend.video_pipeline.visuals import (
            SOURCE_LOCAL, analyze_video_visuals, build_visual_segments)

        with patch("backend.video_pipeline.threejs.render_segments",
                   return_value=[None, None]):
            with tempfile.TemporaryDirectory() as tmp:
                clips = build_visual_segments(
                    self.SCRIPT, Path(tmp), topic="moon",
                    template_key="zack-d-style", segment_seconds=3)
                self.assertEqual([c["visual_source"] for c in clips],
                                 [SOURCE_LOCAL, SOURCE_LOCAL])
                for clip in clips:
                    self.assertTrue(
                        analyze_video_visuals(clip["path"])["passed"], clip)

    def test_env_flag_disables_threejs(self):
        from backend.video_pipeline.threejs import threejs_enabled
        from backend.video_pipeline.visuals import (
            SOURCE_LOCAL, build_visual_segments)

        with patch.dict(os.environ, {"THREEJS_VISUALS": "0"}):
            self.assertFalse(threejs_enabled())
            with tempfile.TemporaryDirectory() as tmp:
                clips = build_visual_segments(
                    self.SCRIPT, Path(tmp), topic="moon",
                    template_key="zack-d-style", segment_seconds=3)
                self.assertEqual([c["visual_source"] for c in clips],
                                 [SOURCE_LOCAL, SOURCE_LOCAL])

    def test_non_3d_template_untouched(self):
        from backend.video_pipeline.visuals import (
            SOURCE_LOCAL, build_visual_segments)

        with patch("backend.video_pipeline.threejs.render_segments") as render:
            with tempfile.TemporaryDirectory() as tmp:
                clips = build_visual_segments(
                    "Why do budgets fail? Save money now.", Path(tmp),
                    topic="budgets", template_key="finance-authority-style",
                    segment_seconds=3)
                self.assertEqual([c["visual_source"] for c in clips],
                                 [SOURCE_LOCAL, SOURCE_LOCAL])
                render.assert_not_called()


class ProviderTests(unittest.TestCase):
    def test_threejs_provider_registered(self):
        from backend.video_pipeline.ai_video import get_provider, list_providers

        self.assertIn("threejs", list_providers())
        self.assertEqual(get_provider("threejs").name, "threejs")

    def test_local_motion_routes_what_if_to_threejs(self):
        from backend.video_pipeline import ai_video

        fake = {"path": "/tmp/x.mp4", "visual_source": "threejs_code_render",
                "visual_layer": True, "estimated_cost_usd": 0.0}
        with patch.object(ai_video, "_threejs_clip", return_value=fake) as clip:
            record = ai_video.LocalMotionProvider().generate_clip(
                prompt="THIS CLIP: What if the Moon vanished tonight?",
                out_path="/tmp/x.mp4", duration_s=5)
            self.assertEqual(record["visual_source"], "threejs_code_render")
            clip.assert_called_once()


class GatewaySkillPromptTests(unittest.TestCase):
    """Prompt-capture: the FULL What-If skill reaches the gateway.

    Regression for the bypass: gateway_image_prompt truncated the
    5,323-char prompt_block to 1,100 chars (and dropped it silently
    on error); compose_generation_prompt applied fal's 1500-char cap
    to every provider; fetch_gateway_scene_image never stamped
    template_key, so gateway skill-injection used a generic skill;
    _local_motion_clip rendered with template_key=None.
    """

    def test_gateway_image_prompt_carries_full_prompt_block(self):
        from backend.video_pipeline.video_templates import get_video_template
        from backend.video_pipeline.visuals import gateway_image_prompt

        block = get_video_template("zack-d-style").prompt_block
        prompt = gateway_image_prompt(topic="what if the Moon disappeared",
                                      sentence=MOON_BEATS[0],
                                      template_key="zack-d-style")
        self.assertIn(block, prompt)  # verbatim, untruncated
        self.assertIn(MOON_BEATS[0], prompt)
        for marker in ("FRAMING", "CAMERA", "COLOUR", "RHYTHM",
                       "SCALE TRICK", "hard cuts", "60–90%",
                       "white t-shirts, jeans, red/brown shoes"):
            self.assertIn(marker, prompt)

    def test_gateway_image_prompt_unknown_template_raises(self):
        from backend.video_pipeline.visuals import gateway_image_prompt

        with self.assertRaises(ValueError):
            gateway_image_prompt(topic="x", sentence="y",
                                 template_key="no-such-template")

    def test_build_visual_segments_sends_full_skill_per_beat(self):
        from backend.video_pipeline.video_templates import get_video_template
        from backend.video_pipeline.visuals import (
            build_visual_segments, render_scene_art)

        block = get_video_template("zack-d-style").prompt_block
        captured = []

        def capture(prompt, out_path):
            captured.append(prompt)
            return render_scene_art(topic="moon", sentence="moon",
                                    template_key="zack-d-style",
                                    scene_index=0, out_path=out_path)

        with tempfile.TemporaryDirectory() as tmp:
            build_visual_segments(
                "\n".join(MOON_BEATS[:2]), Path(tmp), topic="moon",
                template_key="zack-d-style", image_provider=capture,
                segment_seconds=3)
        self.assertEqual(len(captured), 2)
        for prompt, beat in zip(captured, MOON_BEATS[:2]):
            self.assertIn(block, prompt)
            self.assertIn(beat, prompt)

    def test_compose_full_skill_mode_vs_fal_cap(self):
        from backend.video_pipeline.ai_video import compose_generation_prompt
        from backend.video_pipeline.video_templates import get_video_template

        tpl = get_video_template("zack-d-style")
        full = compose_generation_prompt(tpl, MOON_BEATS[0], max_chars=None)
        self.assertIn(tpl.prompt_block, full)
        self.assertIn(MOON_BEATS[0], full)
        capped = compose_generation_prompt(tpl, MOON_BEATS[0])
        self.assertLessEqual(len(capped), 1500)  # fal only

    def test_gateway_video_provider_sends_full_skill_and_template_key(self):
        from backend.video_pipeline.ai_video import GatewayVideoProvider
        from backend.video_pipeline.video_templates import get_video_template

        block = get_video_template("zack-d-style").prompt_block
        captured = {}

        def client(prompt, params, out_path):
            captured["prompt"] = prompt
            captured["params"] = params
            Path(out_path).write_bytes(b"\x00" * 2048)
            return out_path

        with tempfile.TemporaryDirectory() as tmp:
            record = GatewayVideoProvider(gateway_client=client).generate_clip(
                prompt=f"THIS CLIP: {MOON_BEATS[0]}",
                out_path=Path(tmp) / "clip.mp4", duration_s=5)
        self.assertEqual(record["visual_source"], "muse_gateway_video")
        self.assertIn(block, captured["prompt"])
        self.assertIn(MOON_BEATS[0], captured["prompt"])
        self.assertEqual(captured["params"]["template_key"], "zack-d-style")

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
    def test_local_motion_is_last_fallback_with_logged_reason(self):
        from backend.video_pipeline.visuals import build_visual_segments

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertLogs("backend.video_pipeline.visuals",
                                 level="WARNING") as logs:
                clips = build_visual_segments(
                    MOON_BEATS[0], Path(tmp), topic="moon",
                    template_key="zack-d-style", use_gateway=False,
                    use_threejs=False, segment_seconds=3)
        self.assertEqual(clips[0]["visual_source"], "local_motion_art")
        self.assertIn("gateway", clips[0]["fallback_reason"])
        joined = "\n".join(logs.output)
        self.assertIn("gateway image NOT attempted", joined)
        self.assertIn("local-motion LAST fallback", joined)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
    def test_ai_video_local_motion_logs_last_fallback(self):
        from backend.video_pipeline.ai_video import _local_motion_clip

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertLogs("backend.video_pipeline.ai_video",
                                 level="WARNING") as logs:
                record = _local_motion_clip(
                    prompt=f"THIS CLIP: {MOON_BEATS[0]}",
                    out_path=Path(tmp) / "clip.mp4", duration_s=2,
                    image_data_uri=None, ffmpeg="ffmpeg",
                    request_prefix="test")
        self.assertEqual(record["visual_source"], "local_motion_art")
        self.assertIn("LAST fallback", record["fallback_reason"])
        self.assertIn("LAST fallback", "\n".join(logs.output))


class RouterTests(unittest.TestCase):
    COMPLEX = ("A photoreal crowd floods the city as an explosion of "
               "smoke and fire tears through the forest.")

    def _decision(self, beat, **kw):
        from backend.video_pipeline.threejs import build_scene_spec, route_beat

        spec = build_scene_spec(topic="what if the Moon disappeared",
                                beat=beat, template_key="zack-d-style",
                                scene_index=0)
        return route_beat(topic="what if the Moon disappeared", beat=beat,
                          spec=spec, **kw)

    def test_simple_geometric_beat_routes_threejs_cheap(self):
        d = self._decision(MOON_BEATS[0])
        self.assertEqual(d["route"], "threejs")
        self.assertLess(d["complexity"], d["threshold"])
        self.assertEqual(d["cost_estimate"]["chosen_tokens_est"], 0)
        self.assertEqual(d["cost_estimate"]["chosen_usd"], 0.0)
        self.assertIn("Three.js", d["reason"])

    def test_complex_organic_beat_routes_gateway_with_estimate(self):
        with self.assertLogs("backend.video_pipeline.threejs.router",
                             level="INFO") as logs:
            d = self._decision(self.COMPLEX)
        self.assertEqual(d["route"], "gateway")
        self.assertGreaterEqual(d["complexity"], d["threshold"])
        self.assertGreater(d["cost_estimate"]["chosen_tokens_est"], 1000)
        self.assertIn("gateway", d["reason"])
        self.assertIn("route=gateway", "\n".join(logs.output))

    def test_ai_judge_complexity_dominates(self):
        self.assertEqual(
            self._decision(MOON_BEATS[0], ai_complexity=0.95)["route"],
            "gateway")
        self.assertEqual(
            self._decision(self.COMPLEX, ai_complexity=0.05)["route"],
            "threejs")

    def test_template_cache_key_ignores_unique_content(self):
        from backend.video_pipeline.threejs import (
            build_scene_spec, spec_template_key)

        a = build_scene_spec(topic="moon", beat=MOON_BEATS[0],
                             template_key="zack-d-style", scene_index=0,
                             duration_s=4.0)
        b = build_scene_spec(topic="other video",
                             beat="What if the Moon vanished forever?",
                             template_key="zack-d-style", scene_index=0,
                             duration_s=4.0)
        kw = dict(width=720, height=1280, fps=12, renderer_version="v1")
        self.assertEqual(spec_template_key(a, **kw),
                         spec_template_key(b, **kw))
        c = {**a, "effect": "grow"}
        self.assertNotEqual(spec_template_key(a, **kw),
                            spec_template_key(c, **kw))

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
    def test_build_segments_router_skips_gateway_for_simple_beat(self):
        from backend.video_pipeline import visuals

        def fake_threejs(specs, out_dir, **kw):
            out = []
            for spec in specs:
                path = Path(out_dir) / f"seg-{spec['scene_index']}.mp4"
                path.write_bytes(b"\x00" * 1024)
                out.append({"path": str(path), "still_path": None,
                            "cache_hit": True, "frames": 0, "render_ms": 0})
            return out

        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(visuals, "fetch_gateway_scene_image") as fetch, \
                    patch("backend.video_pipeline.threejs.render_segments",
                          side_effect=fake_threejs):
                clips = visuals.build_visual_segments(
                    MOON_BEATS[0], Path(tmp), topic="moon",
                    template_key="zack-d-style", db=object(),
                    use_gateway=True, segment_seconds=3)
            fetch.assert_not_called()  # cheap route spends no gateway quota
            self.assertEqual(clips[0]["visual_source"], "threejs_code_render")
            self.assertEqual(clips[0]["route_decision"]["route"], "threejs")

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
    def test_build_segments_router_sends_complex_beat_to_gateway(self):
        from backend.video_pipeline import visuals

        def fake_fetch(db, *, user_id, prompt, out_path, timeout_s=None,
                       template_key=None):
            self.assertEqual(template_key, "zack-d-style")
            return visuals.render_scene_art(
                topic="city", sentence="city", template_key="zack-d-style",
                scene_index=0, out_path=out_path)

        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(visuals, "fetch_gateway_scene_image",
                              side_effect=fake_fetch) as fetch:
                clips = visuals.build_visual_segments(
                    self.COMPLEX, Path(tmp), topic="disaster",
                    template_key="zack-d-style", db=object(),
                    use_gateway=True, segment_seconds=3)
            fetch.assert_called_once()
            self.assertEqual(clips[0]["visual_source"], "muse_gateway_image")
            self.assertEqual(clips[0]["route_decision"]["route"], "gateway")


def _chromium():
    try:
        from backend.video_pipeline.threejs import chromium_available

        return chromium_available()
    except Exception:  # noqa: BLE001
        return False


@unittest.skipUnless(shutil.which("ffmpeg") and _chromium(),
                     "ffmpeg + Playwright Chromium required")
class RenderTests(unittest.TestCase):
    def test_render_segment_visual_qa_and_cache(self):
        from backend.video_pipeline.threejs import build_scene_spec, render_segments
        from backend.video_pipeline.visuals import analyze_video_visuals

        spec = build_scene_spec(topic="what if the Moon disappeared",
                                beat=MOON_BEATS[0],
                                template_key="zack-d-style", scene_index=0,
                                duration_s=2.5)
        with tempfile.TemporaryDirectory() as tmp:
            env = {"THREEJS_RENDER_WIDTH": "360",
                   "THREEJS_CACHE_DIR": str(Path(tmp) / "cache")}
            with patch.dict(os.environ, env):
                first = render_segments([spec], Path(tmp) / "a",
                                        canvas_w=720, canvas_h=1280)[0]
                self.assertIsNotNone(first)
                self.assertFalse(first["cache_hit"])
                self.assertTrue(Path(first["path"]).is_file())
                self.assertTrue(Path(first["still_path"]).is_file())
                qa = analyze_video_visuals(first["path"])
                self.assertTrue(qa["passed"], qa)
                self.assertTrue(qa["motion"]["moving"], qa["motion"])
                second = render_segments([spec], Path(tmp) / "b",
                                         canvas_w=720, canvas_h=1280)[0]
                self.assertTrue(second["cache_hit"])
                self.assertEqual(second["render_ms"], 0)


if __name__ == "__main__":
    unittest.main()
