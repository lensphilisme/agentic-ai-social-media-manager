"""Proposal 1 tests — background-job AI-video render + engine-agnostic registry.

Covers: the provider registry (``get_provider`` / ``register_provider`` /
``list_providers``, ``AI_VIDEO_PROVIDER`` setting, no silent fallback),
``FakeProvider`` (real FFmpeg solid-colour clips, $0.00, no network),
chaining through ``generate_chained_video`` with the fake engine, the
``AiVideoJob`` enqueue/status routes (eager Celery runs inline, so the
202 already carries a finished job), the judge gate blocking a paid
generation inside a job, draft-Post stamping from a job, and the
proposal-4 route caveat — ``AiVideoRequest.captions_mode`` now defaults
to None, so a Studio API call renders a wordless template wordless
(tested with a wordless copy of crayo-style — the comedy template
that used to carry the wordless default was removed 2026-12-01).

No real API calls: the LLM engine and Kokoro are stubbed (same pattern
as test_p5_ai_video.py); the fake provider uses local FFmpeg only.
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.content_engine.models import ContentResponse
from backend.video_pipeline import ai_video as ai_video_mod
from backend.video_pipeline.ai_video import (
    AIProviderError,
    AIProviderNotConfiguredError,
    FakeProvider,
    FalProvider,
    generate_chained_video,
    get_provider,
    list_providers,
    register_provider,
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
    # P4's canned script: passes both the AI-path judge gate and the
    # moneyprinter §6.5 gate (question/number hook, quotable middle).
    "hook": "Did you know the Moon is drifting away from Earth?",
    "beats": [
        "It moves about 3.8 cm further away every year, and Houston tracked it in 2026.",
        "That slow drift is changing our tides and the future of space travel.",
    ],
    "call_to_action": "What do you think we should explore next?",
    "caption": "The Moon is drifting away, 3.8 cm every year.",
}
SPAM_OUTPUT = {
    "hook": "Check this out!",
    "insight": "",
    "body": "Check this out! #a #b #c #d #e #f #g #h #i #j #k",
    "call_to_action": "",
    "hashtags": ["#a", "#b", "#c", "#d", "#e", "#f", "#g", "#h", "#i", "#j", "#k"],
    "beats": ["#a #b #c #d #e #f #g #h #i #j #k"],
}


def _probe_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, timeout=60,
    )
    return float(out.stdout.strip())


class SegmentTimingTests(unittest.TestCase):
    """Wave 120: caption segments split by line length, not equally."""

    def test_long_beat_gets_more_time_than_short_hook(self):
        from backend.manual.video_service import _segments_for_cues

        cues = ["Short hook?",
                "It moves about 3.8 cm further away every year, and "
                "Houston tracked it in 2026.",
                "What next?"]
        segments = _segments_for_cues(cues, 12.0)
        self.assertEqual(segments[0].start, 0.0)
        self.assertEqual(segments[-1].end, 12.0)
        spans = [s.end - s.start for s in segments]
        self.assertGreater(spans[1], spans[0])
        self.assertGreater(spans[1], spans[2])
        # Every cue stays near the overall chars/sec (no cue is
        # squeezed to a multiple of the narration rate).
        overall = sum(len(c) for c in cues) / 12.0
        for cue, span in zip(cues, spans):
            self.assertAlmostEqual(len(cue) / span, overall, delta=0.6)
        # Contiguous, monotonic.
        for prev, nxt in zip(segments, segments[1:]):
            self.assertEqual(prev.end, nxt.start)


class RegistryTests(unittest.TestCase):
    def test_list_providers_names_fal_and_fake(self):
        providers = list_providers()
        self.assertIn("fal", providers)
        self.assertIn("fake", providers)

    def test_unknown_provider_names_the_known_engines_never_silently_falls_back(self):
        with self.assertRaises(ValueError) as ctx:
            get_provider("replicate")
        self.assertIn("replicate", str(ctx.exception))
        self.assertIn("fal", str(ctx.exception))
        self.assertIn("fake", str(ctx.exception))

    def test_default_provider_is_fal_from_settings(self):
        with patch.object(settings, "ai_video_provider", "fal"), \
                patch.object(settings, "fal_api_key", None):
            with self.assertRaises(AIProviderNotConfiguredError):
                get_provider()

    def test_settings_select_fake_engine(self):
        with patch.object(settings, "ai_video_provider", "fake"):
            provider = get_provider()
        self.assertIsInstance(provider, FakeProvider)
        self.assertEqual(provider.name, "fake")

    def test_explicit_name_wins_over_settings(self):
        with patch.object(settings, "ai_video_provider", "fake"):
            provider = get_provider("fake")
        self.assertIsInstance(provider, FakeProvider)

    def test_register_provider_adds_an_engine_and_restores(self):
        class StubEngine:
            name = "stub"

            def generate_clip(self, **kw):
                return {"path": "x", "seconds": 5.0, "estimated_cost_usd": 0.0}

        original = dict(ai_video_mod._PROVIDER_FACTORIES)
        try:
            register_provider("stub", StubEngine)
            self.assertIn("stub", list_providers())
            self.assertIsInstance(get_provider("stub"), StubEngine)
        finally:
            ai_video_mod._PROVIDER_FACTORIES.clear()
            ai_video_mod._PROVIDER_FACTORIES.update(original)
        self.assertNotIn("stub", list_providers())

    def test_register_provider_rejects_empty_name_and_non_callable(self):
        with self.assertRaises(ValueError):
            register_provider("", FakeProvider)
        with self.assertRaises(ValueError):
            register_provider("nope", "not-a-factory")  # type: ignore[arg-type]


class FakeProviderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "clip.mp4"

    def tearDown(self):
        self.tmp.cleanup()

    def test_fake_clip_is_a_real_5s_video_costing_nothing(self):
        provider = FakeProvider()
        record = provider.generate_clip(prompt="a moon clip", out_path=self.out)
        self.assertEqual(record["kind"], "text-to-video")
        self.assertEqual(record["seconds"], 5.0)
        self.assertEqual(record["estimated_cost_usd"], 0.0)
        self.assertIsNone(record["video_url"])
        self.assertTrue(self.out.is_file())
        self.assertGreater(self.out.stat().st_size, 0)
        self.assertAlmostEqual(_probe_duration(self.out), 5.0, delta=0.2)

    def test_fake_clip_with_first_frame_is_image_to_video(self):
        provider = FakeProvider()
        record = provider.generate_clip(
            prompt="second beat", out_path=self.out,
            image_data_uri="data:image/jpeg;base64,/9j/",
        )
        self.assertEqual(record["kind"], "image-to-video")
        self.assertTrue(self.out.is_file())

    def test_fake_clip_duration_other_than_5_or_10_rejected(self):
        with self.assertRaises(ValueError):
            FakeProvider().generate_clip(prompt="x", out_path=self.out, duration_s=7)

    def test_chaining_with_fake_engine_is_real_ffmpeg_end_to_end(self):
        from backend.video_pipeline.ai_video import plan_clips

        provider = FakeProvider()
        tpl = get_video_template("zack-d-style")
        clips = plan_clips(["beat one", "beat two", "beat three"], [2.0, 2.0, 2.0])
        result = generate_chained_video(
            provider, template=tpl, clips=clips,
            out_dir=Path(self.tmp.name), job_id="test123",
        )
        self.assertEqual(result["provider"], "fake")
        self.assertEqual(result["clip_count"], 2)
        self.assertEqual(result["total_seconds"], 10.0)
        self.assertEqual(result["estimated_cost_usd"], 0.0)
        self.assertEqual(result["clips"][0]["kind"], "text-to-video")
        self.assertEqual(result["clips"][1]["kind"], "image-to-video")
        combined = Path(result["video_path"])
        self.assertTrue(combined.is_file())
        self.assertAlmostEqual(_probe_duration(combined), 10.0, delta=0.5)


class AiVideoJobRouteTests(unittest.TestCase):
    """POST /manual/ai-video/jobs + GET status, via the TestClient harness.

    Celery runs eager here, so enqueue executes the whole render inline
    (fake engine + stubbed LLM + fixture narration) and the 202 already
    carries a finished job — the same row/polling contract the Studio
    uses in real Celery mode.
    """

    def setUp(self):
        from backend.tests.test_manual_studio import ManualStudioTestBase

        self.base = ManualStudioTestBase("setUp")
        self.base.setUp()
        self.patches = [
            patch.object(settings, "ai_video_provider", "fake"),
            patch.object(settings, "media_local_dir", self.base.tmp.name),
            patch("backend.manual.video_service.ContentGenerationEngine",
                  lambda: _FakeEngine(GOOD_OUTPUT)),
            patch("backend.manual.video_service._kokoro_speak",
                  side_effect=_copy_fixture_wav),
            # Wordless variant under test: crayo-style with "none".
            patch.dict(
                "backend.video_pipeline.video_templates.VIDEO_TEMPLATES",
                {"crayo-style": _wordless_copy()},
            ),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.base.tearDown()

    def _enqueue(self, client, **overrides):
        body = {
            "agent_id": 1, "prompt": "Why the Moon is drifting away",
            "video_template": "zack-d-style",
        }
        body.update(overrides)
        return client.post("/manual/ai-video/jobs", json=body)

    def test_enqueue_fake_job_finishes_eager_and_returns_video_and_cost(self):
        client = self.base.api_client()
        res = self._enqueue(client)
        self.assertEqual(res.status_code, 202, res.text)
        body = res.json()
        # Eager mode: the task already ran inline before the 202.
        self.assertEqual(body["status"], "done")
        self.assertEqual(body["progress"], 100)
        self.assertEqual(body["provider"], "fake")
        self.assertEqual(body["estimated_cost_usd"], 0.0)
        video = Path(body["video_path"])
        self.assertTrue(video.is_file(), body)
        self.assertGreater(video.stat().st_size, 0)
        self.assertIsNone(body["post_id"])  # no page -> local artefact only
        result = body["result"]
        self.assertEqual(result["provider"], "fake")
        self.assertEqual(result["render_style"], "ai")
        self.assertGreaterEqual(result["clip_count"], 1)
        self.assertTrue(result["judge"]["passed"])

    def test_status_endpoint_polls_the_same_finished_job(self):
        client = self.base.api_client()
        job_id = self._enqueue(client).json()["job_id"]
        status = client.get(f"/manual/ai-video/jobs/{job_id}")
        self.assertEqual(status.status_code, 200, status.text)
        body = status.json()
        self.assertEqual(body["job_id"], job_id)
        self.assertEqual(body["status"], "done")
        self.assertEqual(body["state"], "done")
        self.assertTrue(Path(body["video_path"]).is_file())

    def test_job_with_page_stamps_a_draft_post(self):
        client = self.base.api_client()
        res = self._enqueue(client, page_id=1)
        self.assertEqual(res.status_code, 202, res.text)
        body = res.json()
        self.assertEqual(body["status"], "done")
        self.assertIsNotNone(body["post_id"])
        self.assertEqual(self.base.post_count(), 1)
        with self.base.sessions() as db:
            from backend.models.post import Post

            post = db.get(Post, body["post_id"])
            self.assertEqual(post.post_status, "draft")
            self.assertFalse(post.approved)
            self.assertEqual(post.media_url, body["video_path"])

    def test_failing_script_fails_the_job_and_never_calls_the_provider(self):
        client = self.base.api_client()
        with patch("backend.manual.video_service.ContentGenerationEngine",
                   lambda: _FakeEngine(SPAM_OUTPUT)), \
                patch.object(FakeProvider, "generate_clip",
                            side_effect=AssertionError("paid call must not happen")):
            res = self._enqueue(client)
        self.assertEqual(res.status_code, 202, res.text)
        body = res.json()
        self.assertEqual(body["status"], "failed")
        self.assertIn("judge", (body["error"] or "").lower())
        self.assertIsNone(body["video_path"])
        self.assertEqual(self.base.post_count(), 0)

    def test_unknown_provider_is_400_before_any_render(self):
        client = self.base.api_client()
        res = self._enqueue(client, provider="replicate")
        self.assertEqual(res.status_code, 400, res.text)
        self.assertIn("replicate", res.json()["detail"])
        self.assertIn("fal", res.json()["detail"])

    def test_fal_without_a_key_is_400_at_enqueue_not_a_failed_job(self):
        client = self.base.api_client()
        with patch.object(settings, "fal_api_key", None):
            res = self._enqueue(client, provider="fal")
        self.assertEqual(res.status_code, 400, res.text)
        self.assertIn("FAL_API_KEY", res.json()["detail"])

    def test_unknown_job_id_is_404(self):
        client = self.base.api_client()
        res = client.get("/manual/ai-video/jobs/999999")
        self.assertEqual(res.status_code, 404)

    def test_job_row_persists_with_request_and_result(self):
        from backend.models.ai_video_job import AiVideoJob

        client = self.base.api_client()
        job_id = self._enqueue(client).json()["job_id"]
        with self.base.sessions() as db:
            job = db.get(AiVideoJob, job_id)
            self.assertEqual(job.status, "done")
            self.assertEqual(job.provider, "fake")
            self.assertEqual(job.video_template, "zack-d-style")
            self.assertIn("Moon is drifting", job.request_json)
            self.assertIn("video_path", job.result_json)


def _wordless_copy():
    """crayo-style with captions_mode="none" — the wordless variant the
    removed comedy template used to carry, as a test-only stand-in."""
    from backend.video_pipeline.video_templates import VIDEO_TEMPLATES

    base = VIDEO_TEMPLATES["crayo-style"]
    return base.model_copy(update={
        "pipeline": base.pipeline.model_copy(update={"captions_mode": "none"}),
    })


class WordlessRouteTests(unittest.TestCase):
    """Proposal 4 route caveat: the sync route no longer overrides a
    template's wordless default with "captions"."""

    def setUp(self):
        from backend.tests.test_manual_studio import ManualStudioTestBase

        self.base = ManualStudioTestBase("setUp")
        self.base.setUp()
        self.patches = [
            patch.object(settings, "ai_video_provider", "fake"),
            patch.object(settings, "media_local_dir", self.base.tmp.name),
            patch("backend.manual.video_service.ContentGenerationEngine",
                  lambda: _FakeEngine(GOOD_OUTPUT)),
            patch("backend.manual.video_service._kokoro_speak",
                  side_effect=_copy_fixture_wav),
            # Wordless variant under test: crayo-style with "none".
            patch.dict(
                "backend.video_pipeline.video_templates.VIDEO_TEMPLATES",
                {"crayo-style": _wordless_copy()},
            ),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.base.tearDown()

    def _sync_body(self, **overrides):
        body = {
            "agent_id": 1, "prompt": "Why the Moon is drifting away",
            "video_template": "crayo-style",
        }
        body.update(overrides)
        return body

    def test_sync_route_wordless_renders_by_default(self):
        """No captions_mode sent -> template default "none" applies on the
        moneyprinter path: no .ass sidecar, report says none."""
        client = self.base.api_client()
        res = client.post("/manual/ai-video", json=self._sync_body())
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["render_style"], "moneyprinter")
        self.assertIsNone(body["ass_path"])
        self.assertFalse(Path(body["video_path"]).with_suffix(".ass").exists())
        self.assertEqual(body["report"]["captions_mode"], "none")

    def test_sync_route_explicit_captions_still_wins_for_wordless(self):
        client = self.base.api_client()
        res = client.post("/manual/ai-video",
                          json=self._sync_body(captions_mode="captions"))
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertIsNotNone(body["ass_path"])
        self.assertTrue(Path(body["ass_path"]).is_file())
        self.assertEqual(body["report"]["captions_mode"], "captions")

    def test_background_job_wordless_renders_through_the_ai_path(self):
        """Wordless template + render_style="ai" (the job always uses
        ai): the AI branch burns with the resolved "none" mode — no
        .ass sidecar next to the finished video."""
        client = self.base.api_client()
        res = client.post("/manual/ai-video/jobs", json={
            "agent_id": 1, "prompt": "Why the Moon is drifting away",
            "video_template": "crayo-style",
        })
        self.assertEqual(res.status_code, 202, res.text)
        body = res.json()
        self.assertEqual(body["status"], "done", body)
        video = Path(body["video_path"])
        self.assertTrue(video.is_file())
        self.assertFalse(video.with_suffix(".ass").exists(),
                         f"unexpected ASS sidecar next to {video}")
        self.assertEqual(body["result"]["video_template"], "crayo-style")


if __name__ == "__main__":
    unittest.main()
