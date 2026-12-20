"""P5 — automated AI-video generation tests (unittest, no real API calls).

Covers: fal.ai provider (mocked HTTP transport — no key, no network),
prompt composition (fal's 1500-char cap), the ~5 s clip planner, the
T2V/I2V chaining contract, the judge gate blocking a paid generation,
the no-key error path (route + service), and the three watched-rebuild
local-burn gaps (motivation caption, finance two-system burn,
documentary title size).
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from backend.captions.ass_templates import TEMPLATES, build_ass, get_template
from backend.captions.models import CaptionStyle, Word
from backend.content_engine.models import ContentResponse
from backend.video_pipeline.ai_video import (
    AIProviderError,
    AIProviderNotConfiguredError,
    FalProvider,
    compose_generation_prompt,
    estimate_cost_usd,
    generate_chained_video,
    plan_clips,
)
from backend.video_pipeline.video_templates import get_video_template
from config.settings import settings

REPO = Path(__file__).resolve().parents[2]
FIXTURE_WAV = REPO / "media" / "video_templates" / "zack-d-style" / "ed6fbbcb483b" / "narration.wav"


def _copy_fixture_wav(text, out_path):
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FIXTURE_WAV, out_path)
    return out_path


class _FakeEngine:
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


GOOD_OUTPUT = {
    "hook": "Did you know the Moon is drifting away from Earth?",
    "insight": "It moves about 3.8 cm further away every year.",
    "body": "That slow drift is changing our tides and our future in space.",
    "call_to_action": "What do you think we should explore next?",
    "hashtags": ["#space", "#moon"],
    "beats": [
        "It moves about 3.8 cm further away every year.",
        "That slow drift is changing our tides and our future in space.",
    ],
}
SPAM_OUTPUT = {
    "hook": "Check this out!",
    "insight": "",
    "body": "Check this out! #a #b #c #d #e #f #g #h #i #j #k",
    "call_to_action": "",
    "hashtags": ["#a", "#b", "#c", "#d", "#e", "#f", "#g", "#h", "#i", "#j", "#k"],
    "beats": ["#a #b #c #d #e #f #g #h #i #j #k"],
}


class FakeTransport:
    """Canned fal.ai queue API: submit -> COMPLETED -> download a fake clip."""

    def __init__(self, *, status="COMPLETED", fail_logs=None):
        self.posts = []
        self.gets = []
        self.downloads = []
        self.status = status
        self.fail_logs = fail_logs

    def post_json(self, url, payload, headers, timeout):
        self.posts.append((url, payload, headers))
        assert headers.get("Authorization") == "Key test-key", headers
        return {"request_id": "req-1"}

    def get_json(self, url, headers, timeout):
        self.gets.append(url)
        if url.endswith("/status"):
            body = {"status": self.status}
            if self.fail_logs:
                body["logs"] = self.fail_logs
            return body
        return {"video": {"url": "https://fal.media/fake-clip.mp4"}, "seed": 42}

    def download(self, url, dest_path, timeout):
        self.downloads.append(url)
        dest_path = Path(dest_path)
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        dest_path.write_bytes(b"fake-mp4-bytes")
        return dest_path


class StubProvider:
    """Records generate_clip calls; writes a fake clip file per call."""

    def __init__(self):
        self.calls = []
        self.t2v_endpoint = "fal-ai/wan-25-preview/text-to-video"
        self.i2v_endpoint = "fal-ai/wan-25-preview/image-to-video"
        self.resolution = "480p"

    def generate_clip(self, *, prompt, out_path, duration_s=5.0, image_data_uri=None):
        self.calls.append({"prompt": prompt, "image_data_uri": image_data_uri})
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(b"clip")
        return {
            "path": str(out_path),
            "video_url": "https://fal.media/x.mp4",
            "request_id": f"req-{len(self.calls)}",
            "kind": "image-to-video" if image_data_uri else "text-to-video",
            "seconds": float(duration_s),
            "estimated_cost_usd": 0.25,
        }


class FalProviderConfigTests(unittest.TestCase):
    def test_no_key_raises_before_any_http(self):
        with patch.object(settings, "fal_api_key", None):
            with self.assertRaises(AIProviderNotConfiguredError) as ctx:
                FalProvider(transport=FakeTransport())
        self.assertIn("FAL_API_KEY", str(ctx.exception))
        self.assertIn("nothing was charged", str(ctx.exception))

    def test_unknown_resolution_is_a_config_error(self):
        with self.assertRaises(ValueError) as ctx:
            FalProvider(api_key="test-key", resolution="4k", transport=FakeTransport())
        self.assertIn("4k", str(ctx.exception))

    def test_duration_other_than_5_or_10_rejected(self):
        provider = FalProvider(api_key="test-key", transport=FakeTransport())
        with self.assertRaises(ValueError):
            provider.submit_text_to_video("a clip", duration_s=7)


class FalCostTests(unittest.TestCase):
    def test_published_rates(self):
        self.assertEqual(estimate_cost_usd(5, "480p"), 0.25)
        self.assertEqual(estimate_cost_usd(10, "720p"), 1.0)
        self.assertEqual(estimate_cost_usd(60, "1080p"), 9.0)
        self.assertEqual(estimate_cost_usd(30, "480p"), 1.5)

    def test_unknown_resolution_rejected(self):
        with self.assertRaises(ValueError):
            estimate_cost_usd(5, "4k")


class ComposePromptTests(unittest.TestCase):
    def test_long_prompt_block_truncated_with_beat_kept(self):
        tpl = get_video_template("zack-d-style")
        self.assertGreater(len(tpl.prompt_block), 1500)
        prompt = compose_generation_prompt(tpl, "the Earth splits open")
        self.assertLessEqual(len(prompt), 1500)
        self.assertIn("the Earth splits open", prompt)
        self.assertNotIn("SCRIPT:", prompt)

    def test_short_prompt_block_kept_whole(self):
        tpl = SimpleNamespace(prompt_block="VIDEO TEMPLATE — X:\nGENERATE THIS VIDEO: abc\nSCRIPT: xyz")
        prompt = compose_generation_prompt(tpl, "beat one")
        self.assertIn("abc", prompt)
        self.assertIn("beat one", prompt)
        self.assertNotIn("xyz", prompt)


class PlanClipsTests(unittest.TestCase):
    def test_single_beat_is_a_single_clip(self):
        clips = plan_clips(["hello world"], [3.0])
        self.assertEqual(len(clips), 1)
        self.assertEqual(clips[0]["text"], "hello world")
        self.assertEqual(clips[0]["overrun_seconds"], 0.0)

    def test_beats_grouped_to_five_seconds(self):
        clips = plan_clips(["a", "b", "c"], [2.0, 2.0, 2.0])
        self.assertEqual(len(clips), 2)
        self.assertEqual(clips[0]["beats"], ["a", "b"])
        self.assertEqual(clips[1]["beats"], ["c"])

    def test_twelve_one_second_beats_make_three_clips(self):
        clips = plan_clips([f"beat {i}" for i in range(12)], [1.0] * 12)
        self.assertEqual(len(clips), 3)
        self.assertEqual([c["clip_seconds"] for c in clips], [5.0, 5.0, 5.0])

    def test_one_overlong_beat_is_its_own_clip_with_overrun(self):
        clips = plan_clips(["a very long beat"], [7.5])
        self.assertEqual(len(clips), 1)
        self.assertEqual(clips[0]["overrun_seconds"], 2.5)

    def test_empty_or_mismatched_input_rejected(self):
        with self.assertRaises(ValueError):
            plan_clips([], [])
        with self.assertRaises(ValueError):
            plan_clips(["a"], [1.0, 2.0])
        with self.assertRaises(ValueError):
            plan_clips(["a"], [0.0])

    def test_safety_cap_rejected(self):
        with self.assertRaises(ValueError) as ctx:
            plan_clips([f"b{i}" for i in range(7)], [1.0] * 7, max_clips=1)
        self.assertIn("safety cap", str(ctx.exception))


class FalProviderMockedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "clip.mp4"

    def tearDown(self):
        self.tmp.cleanup()

    def _provider(self, transport, **kw):
        return FalProvider(api_key="test-key", transport=transport,
                           poll_interval_s=0.0, **kw)

    def test_text_to_video_happy_path(self):
        transport = FakeTransport()
        provider = self._provider(transport)
        record = provider.generate_clip(prompt="a clip", out_path=self.out)
        self.assertEqual(record["kind"], "text-to-video")
        self.assertEqual(record["seconds"], 5.0)
        self.assertEqual(record["estimated_cost_usd"], 0.25)
        self.assertEqual(record["video_url"], "https://fal.media/fake-clip.mp4")
        self.assertTrue(Path(record["path"]).is_file())
        submit_url, payload, _ = transport.posts[0]
        self.assertIn("text-to-video", submit_url)
        self.assertEqual(payload["aspect_ratio"], "9:16")
        self.assertEqual(payload["resolution"], "480p")
        self.assertEqual(payload["duration"], "5")
        self.assertEqual(transport.downloads, ["https://fal.media/fake-clip.mp4"])

    def test_failed_generation_names_fal_logs(self):
        transport = FakeTransport(status="FAILED", fail_logs="out of credits")
        provider = self._provider(transport)
        with self.assertRaises(AIProviderError) as ctx:
            provider.generate_clip(prompt="a clip", out_path=self.out)
        self.assertIn("out of credits", str(ctx.exception))
        self.assertEqual(transport.downloads, [])

    def test_poll_timeout_is_a_clear_error_not_a_video(self):
        transport = FakeTransport(status="IN_QUEUE")
        provider = self._provider(transport, poll_timeout_s=0.05)
        with self.assertRaises(AIProviderError) as ctx:
            provider.generate_clip(prompt="a clip", out_path=self.out)
        self.assertIn("timed out", str(ctx.exception))
        self.assertFalse(self.out.exists())


class ChainingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out_dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _fake_concat(self, clip_paths, out_path, **kw):
        out_path = Path(out_path)
        out_path.write_bytes(b"combined")
        return out_path

    def _fake_frame(self, video_path, out_jpg, **kw):
        out_jpg = Path(out_jpg)
        out_jpg.write_bytes(b"\xff\xd8fake-jpg")
        return out_jpg

    def test_first_clip_t2v_later_clips_i2v_from_last_frame(self):
        provider = StubProvider()
        tpl = get_video_template("zack-d-style")
        clips = plan_clips(["beat one", "beat two", "beat three"], [2.0, 2.0, 2.0])
        with patch("backend.video_pipeline.ai_video.extract_last_frame", side_effect=self._fake_frame), \
                patch("backend.video_pipeline.ai_video.concat_clips", side_effect=self._fake_concat):
            result = generate_chained_video(
                provider, template=tpl, clips=clips,
                out_dir=self.out_dir, job_id="test123",
            )
        self.assertEqual(result["clip_count"], 2)
        self.assertEqual(result["total_seconds"], 10.0)
        self.assertEqual(result["estimated_cost_usd"], 0.5)
        self.assertEqual(len(provider.calls), 2)
        self.assertIsNone(provider.calls[0]["image_data_uri"])
        second = provider.calls[1]["image_data_uri"]
        self.assertTrue(second.startswith("data:image/jpeg;base64,"))
        self.assertIn("beat one", provider.calls[0]["prompt"])
        self.assertIn("beat three", provider.calls[1]["prompt"])

    def test_single_clip_never_touches_image_to_video(self):
        provider = StubProvider()
        tpl = get_video_template("zack-d-style")
        clips = plan_clips(["one short beat"], [3.0])
        with patch("backend.video_pipeline.ai_video.extract_last_frame", side_effect=AssertionError("no frame needed")), \
                patch("backend.video_pipeline.ai_video.concat_clips", side_effect=self._fake_concat):
            result = generate_chained_video(
                provider, template=tpl, clips=clips,
                out_dir=self.out_dir, job_id="test123",
            )
        self.assertEqual(result["clip_count"], 1)
        self.assertIsNone(provider.calls[0]["image_data_uri"])


class AiVideoServiceTests(unittest.TestCase):
    """generate_ai_video with render_style='ai': judge gate + happy path."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.media_patch = patch.object(settings, "media_local_dir", self.tmp.name)
        self.media_patch.start()
        self.key_patch = patch.object(settings, "fal_api_key", "test-key")
        self.key_patch.start()
        self.agent = SimpleNamespace(id=1, guardrails={}, name="Anna")

    def tearDown(self):
        self.key_patch.stop()
        self.media_patch.stop()
        self.tmp.cleanup()

    def _call(self, engine_output):
        from backend.manual.video_service import generate_ai_video

        with patch("backend.manual.video_service.ContentGenerationEngine",
                   lambda: _FakeEngine(engine_output)), \
                patch("backend.manual.video_service._kokoro_speak",
                      side_effect=_copy_fixture_wav):
            return generate_ai_video(
                agent=self.agent, prompt="Why the Moon is drifting away",
                render_style="ai", video_template="zack-d-style",
            )

    def test_failing_script_never_starts_a_paid_generation(self):
        with patch("backend.video_pipeline.ai_video.FalProvider.generate_clip",
                   side_effect=AssertionError("paid call must not happen")):
            with self.assertRaises(RuntimeError) as ctx:
                self._call(SPAM_OUTPUT)
        self.assertIn("judge", str(ctx.exception))
        self.assertIn("no paid", str(ctx.exception))

    def test_passing_script_chains_clips_and_reports_cost(self):
        seen = {}

        def fake_chain(provider, *, template, clips, out_dir, job_id):
            seen["template_key"] = template.key
            seen["clip_count"] = len(clips)
            combined = Path(out_dir) / "fal-combined.mp4"
            combined.write_bytes(b"combined")
            return {
                "ok": True, "job_id": job_id, "provider": "fal",
                "model": provider.t2v_endpoint, "image_model": provider.i2v_endpoint,
                "resolution": provider.resolution, "clips": [
                    {"path": str(combined), "seconds": 5.0, "estimated_cost_usd": 0.25}
                    for _ in clips
                ],
                "clip_count": len(clips), "video_path": str(combined),
                "total_seconds": 5.0 * len(clips),
                "estimated_cost_usd": round(0.25 * len(clips), 4),
            }

        def fake_mux(video_path, audio_path, out_path, **kw):
            return Path(out_path)

        def fake_burn(src, transcript, out, **kw):
            return Path(out)

        with patch("backend.video_pipeline.ai_video.generate_chained_video",
                   side_effect=fake_chain), \
                patch("backend.video_pipeline.ai_video.mux_narration",
                      side_effect=fake_mux), \
                patch("backend.manual.video_service.burn_in",
                      side_effect=fake_burn):
            result = self._call(GOOD_OUTPUT)
        self.assertTrue(result["ok"])
        self.assertEqual(result["render_style"], "ai")
        self.assertEqual(result["provider"], "fal")
        self.assertEqual(seen["template_key"], "zack-d-style")
        self.assertGreaterEqual(seen["clip_count"], 1)
        self.assertEqual(result["clip_count"], seen["clip_count"])
        self.assertEqual(result["estimated_cost_usd"], round(0.25 * seen["clip_count"], 4))
        self.assertEqual(result["post_id"], None)  # no page -> local artefact only
        self.assertTrue(result["judge"]["passed"])


class NoKeyRouteTests(unittest.TestCase):
    """POST /manual/ai-video with render_style='ai' and no FAL_API_KEY."""

    def test_ai_video_without_fal_key_is_400_with_setup_step(self):
        # Reuse the Manual Studio route harness (in-memory SQLite + auth).
        from backend.tests.test_manual_studio import ManualStudioTestBase

        base = ManualStudioTestBase("setUp")  # harness only; no test method runs
        base.setUp()
        try:
            client = base.api_client()
            res = client.post("/manual/ai-video", json={
                "agent_id": 1, "prompt": "Why the Moon is drifting away",
                "render_style": "ai", "video_template": "zack-d-style",
            })
            self.assertEqual(res.status_code, 400, res.text)
            detail = res.json()["detail"]
            self.assertIn("FAL_API_KEY", detail)
            self.assertIn("nothing was charged", detail)
            self.assertEqual(base.post_count(), 0)
        finally:
            base.tearDown()


class MotivationBurnTests(unittest.TestCase):
    def test_motivation_burn_matches_watched_default(self):
        tpl = get_video_template("motivation-style")
        self.assertEqual(tpl.pipeline.caption_template, "hormozi_observed")
        self.assertEqual(tpl.visual_grammar.caption_template, "hormozi_observed")
        observed = TEMPLATES["hormozi_observed"]
        self.assertFalse(observed.all_caps)  # watched: lowercase, not all-caps
        self.assertEqual(observed.accent, "#FFEB00")  # yellow reserved for money/quote
        self.assertEqual(observed.accent_mode, "money_only")  # yellow only for money/numbers


class FinanceBurnTests(unittest.TestCase):
    def test_finance_template_registers_secondary(self):
        tpl = get_video_template("finance-authority-style")
        self.assertEqual(tpl.pipeline.secondary_caption_template, "finance_headline")
        self.assertEqual(tpl.pipeline.caption_template, "finance_lower")

    def test_two_system_burn_number_groups_get_headline_cards(self):
        words = [
            Word(text="The", start=0.0, end=0.3),
            Word(text="deal", start=0.4, end=0.7),
            Word(text="was", start=0.8, end=1.0),
            Word(text="done", start=1.1, end=1.4),
            # 0.6 s gap -> a new caption group (max_gap_s 0.4).
            Word(text="$140", start=2.0, end=2.5),
            Word(text="million", start=2.6, end=3.1),
        ]
        style = CaptionStyle(template_key="clean_lower",
                             secondary_template_key="finance_headline")
        secondary = style.resolve_secondary_template()
        self.assertIsNotNone(secondary)
        self.assertEqual(secondary.key, "finance_headline")

        def group_template(group_index, group):
            text = " ".join(w.text for w in group.words)
            return secondary if any(ch.isdigit() for ch in text) else None

        subs, report = build_ass(
            words, get_template("clean_lower"), width=1080, height=1920,
            group_template=group_template,
        )
        self.assertEqual(report["override_template"], "finance_headline")
        self.assertGreaterEqual(report["override_groups"], 1)
        style_names = {ev.style for ev in subs.events}
        self.assertIn("P0Caption", style_names)
        self.assertIn("P0Caption2", style_names)

    def test_no_secondary_is_a_plain_single_track_burn(self):
        words = [
            Word(text="The", start=0.0, end=0.3),
            Word(text="deal", start=0.4, end=0.7),
            Word(text="was", start=0.8, end=1.0),
            Word(text="$140", start=1.1, end=1.6),
            Word(text="million", start=1.7, end=2.2),
        ]
        style = CaptionStyle(template_key="clean_lower")
        self.assertIsNone(style.resolve_secondary_template())
        subs, report = build_ass(
            words, get_template("clean_lower"), width=1080, height=1920,
        )
        self.assertIsNone(report["override_template"])
        self.assertEqual({ev.style for ev in subs.events}, {"P0Caption"})

    def test_unknown_secondary_key_fails_fast(self):
        style = CaptionStyle(template_key="clean_lower",
                             secondary_template_key="nope")
        with self.assertRaises(ValueError):
            style.resolve_secondary_template()


class DocumentaryTitleTests(unittest.TestCase):
    def test_title_size_is_the_burned_in_type_not_the_subtitle_track(self):
        tpl = get_video_template("documentary-style")
        # 3.4% is the small auto-caption track at the bottom; the watched
        # title cards (first 2 s, huge graphic type) run ~8% of frame height.
        self.assertEqual(tpl.visual_grammar.text_size_pct, 3.4)
        self.assertEqual(tpl.visual_grammar.title_size_pct, 8.0)


if __name__ == "__main__":
    unittest.main()
