"""Wave 5 child C: content-quality round 4 + security fuzz.

Judge calibration (canned What-If on estimated timings), caption
readability, hook strength, duplicate-content detection, and security
regressions: team-role tenant isolation on sensitive routes, upload
validation, gateway/quota bypass attempts. Local only, no live calls.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import asyncio
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi import HTTPException, UploadFile
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.models.base import Base
from backend.models.user import User


def _estimated(script: str, wpm: float = 150.0):
    from backend.video_pipeline.tts import estimated_word_timings

    return estimated_word_timings(script, len(script.split()) / (wpm / 60.0))


class JudgeCalibrationTests(unittest.TestCase):
    def test_canned_what_if_passes_on_estimated_timings(self):
        from backend.orchestrator.judge import score_draft
        from backend.video_pipeline.video_templates import CANNED_SCRIPTS

        canned = CANNED_SCRIPTS["zack-d-style"]  # the What-If (Moon)
        for thr in (4.0, 5.0):  # what-if niche interval + global default
            result = score_draft(
                canned["script"], topic=canned["topic"],
                transcript=_estimated(canned["script"]),
                payoff_threshold_s=thr, timings_estimated=True)
            self.assertTrue(result["passed"], (thr, result))
            self.assertGreaterEqual(result["score"], 60)

    def test_all_canned_scripts_pass_on_estimated_timings(self):
        from backend.orchestrator.judge import score_draft
        from backend.video_pipeline.video_templates import CANNED_SCRIPTS

        for key, canned in CANNED_SCRIPTS.items():
            result = score_draft(
                canned["script"], topic=canned["topic"],
                transcript=_estimated(canned["script"]),
                timings_estimated=True)
            self.assertTrue(result["passed"], (key, result))

    def test_silence_gap_still_hard_fails(self):
        from backend.orchestrator.judge import score_draft

        timings = [(0.0, 0.4, "Did"), (0.5, 0.9, "you"), (0.9, 1.3, "know?"),
                   (8.0, 8.4, "The"), (8.5, 8.9, "Moon.")]
        result = score_draft(
            "Did you know the Moon is drifting away from Earth? It moves fast.",
            topic="space", word_timings=timings)
        self.assertFalse(result["passed"], result)
        self.assertFalse(result["checks"]["payoff_gaps"])

    def test_extreme_run_on_still_hard_fails(self):
        from backend.orchestrator.judge import score_draft

        words = ("the moon keeps drifting further away from earth every "
                 "single year and nobody notices until the tides stop "
                 "coming in at all anymore today").split()
        timings = [(i * 0.6, i * 0.6 + 0.55, w) for i, w in enumerate(words)]
        result = score_draft(" ".join(words) + ".", topic="space",
                             word_timings=timings)
        self.assertFalse(result["passed"], result)
        self.assertFalse(result["checks"]["payoff_gaps"])

    def test_moderate_sentence_is_soft_not_hard(self):
        from backend.orchestrator.judge import score_draft

        words = "the moon keeps drifting further away from earth every single year now".split()
        timings = [(i * 0.5, i * 0.5 + 0.45, w) for i, w in enumerate(words)]
        result = score_draft(" ".join(words).capitalize() + ".",
                             topic="space", word_timings=timings)
        self.assertTrue(result["checks"]["payoff_gaps"], result)
        self.assertGreater(result["checks"]["payoff_deduction"], 0)

    def test_title_only_and_caption_only_still_hard_fail(self):
        from backend.orchestrator.judge import score_carousel, score_draft

        slides = [
            {"role": "cover", "heading": "Five ways to save more money",
             "body": "Start with the first small step today."},
            {"role": "body", "heading": "Track every dollar", "body": ""},
            {"role": "end", "heading": "Save this post",
             "body": "Save this for your next payday."},
        ]
        self.assertFalse(score_carousel(slides, topic="saving money")["passed"])
        result = score_draft(
            "What if the Moon vanished tonight? Tides collapse in hours.",
            topic="moon", visual_qa={"passed": False, "visual_layer": False,
                                     "caption_only": True, "blank": False,
                                     "reasons": ["caption-only"]})
        self.assertFalse(result["passed"], result)


class CaptionReadabilityTests(unittest.TestCase):
    def test_readable_cues_pass_with_metrics(self):
        from backend.content_qa import check_caption_readability

        out = check_caption_readability([
            {"text": "What if the Moon vanished?", "start": 0.0, "end": 2.0},
            {"text": "The tides would collapse fast.", "start": 2.0, "end": 4.0},
        ])
        self.assertTrue(out["passed"], out)
        self.assertLessEqual(out["metrics"]["max_chars_per_second"], 17)
        self.assertGreaterEqual(out["metrics"]["contrast_ratio"], 4.5)

    def test_fast_long_low_contrast_cues_fail(self):
        from backend.content_qa import check_caption_readability

        out = check_caption_readability(
            [{"text": "x" * 90, "start": 0.0, "end": 1.0}],
            fg="#777777", bg="#888888")
        self.assertFalse(out["passed"], out)
        joined = " ".join(out["reasons"]).lower()
        self.assertIn("chars/sec", joined)
        self.assertIn("contrast", joined)

    def test_judge_wires_caption_readability_soft(self):
        from backend.orchestrator.judge import score_draft

        result = score_draft(
            "What would happen if the Moon vanished tonight? "
            "The tides would collapse within hours in 2026.",
            topic="what if the Moon disappeared",
            caption_cues=[{"text": "x" * 90, "start": 0.0, "end": 1.0}])
        self.assertIn("caption_readability", result["checks"])
        self.assertFalse(result["checks"]["caption_readability"]["passed"])


class HookStrengthTests(unittest.TestCase):
    def test_strong_hook_beats_greeting(self):
        from backend.content_qa import hook_strength

        strong = hook_strength("What if the Moon vanished tonight?")
        weak = hook_strength("Hey guys, welcome back to my channel today")
        self.assertGreater(strong["score"], weak["score"] + 30)
        self.assertGreaterEqual(strong["score"], 60)
        self.assertLess(weak["score"], 40)

    def test_first_three_seconds_from_timings(self):
        from backend.content_qa import hook_strength

        timings = [(0.0, 0.4, "What"), (0.4, 0.8, "if"), (0.8, 1.2, "the"),
                   (1.2, 1.6, "Moon"), (3.5, 3.9, "later")]
        out = hook_strength("What if the Moon vanished tonight, later on?",
                            word_timings=timings)
        self.assertEqual(out["first_3s_text"], "What if the Moon")

    def test_judge_records_hook_strength(self):
        from backend.orchestrator.judge import score_draft

        result = score_draft(
            "What would happen if the Moon vanished tonight?\n"
            "The tides would collapse within hours in 2026.",
            topic="what if the Moon disappeared")
        self.assertGreaterEqual(result["checks"]["hook_strength"], 60)


class DuplicateContentTests(unittest.TestCase):
    RECENT = [{"id": 7, "text": "What if the Moon vanished tonight? "
                "The tides would collapse within hours. #space #moon"}]

    def test_near_duplicate_holds_despite_hashtags_case_punct(self):
        from backend.content_qa import check_duplicate_content

        out = check_duplicate_content(
            "what if the moon vanished tonight!! The tides would collapse "
            "within hours #viral", self.RECENT)
        self.assertTrue(out["duplicate"], out)
        self.assertEqual(out["action"], "hold")
        self.assertEqual(out["matched_id"], 7)
        self.assertGreaterEqual(out["similarity"], 0.9)

    def test_distinct_post_passes(self):
        from backend.content_qa import check_duplicate_content

        out = check_duplicate_content(
            "Maria saved $2,400 in twelve months with a simple weekly "
            "transfer she never had to think about.", self.RECENT)
        self.assertFalse(out["duplicate"], out)
        self.assertEqual(out["action"], "ok")

    def test_judge_hard_fails_duplicate(self):
        from backend.orchestrator.judge import score_draft

        result = score_draft(self.RECENT[0]["text"], topic="moon",
                             recent_posts=self.RECENT)
        self.assertFalse(result["passed"], result)
        self.assertTrue(result["checks"]["duplicate_content"]["duplicate"])


def _fake_request(role: str, method: str, path: str):
    return SimpleNamespace(
        state=SimpleNamespace(workspace=(2, role)), headers={},
        method=method, url=SimpleNamespace(path=path))


class TeamRoleIsolationTests(unittest.TestCase):
    def _enforce(self, role, method, path):
        from backend.security.roles import enforce_workspace_role

        return enforce_workspace_role(_fake_request(role, method, path))

    def test_viewer_cannot_export_workspace(self):
        with self.assertRaises(HTTPException) as ctx:
            self._enforce("viewer", "GET", "/workspace/export")
        self.assertEqual(ctx.exception.status_code, 403)

    def test_editor_cannot_import_or_export_workspace(self):
        for method, path in (("POST", "/workspace/import"),
                             ("GET", "/workspace/export")):
            with self.assertRaises(HTTPException):
                self._enforce("editor", method, path)

    def test_admin_can_export_import_owner_unaffected(self):
        self._enforce("admin", "GET", "/workspace/export")
        self._enforce("admin", "POST", "/workspace/import")
        self._enforce("owner", "POST", "/workspace/import")

    def test_editor_still_edits_content_viewer_reads(self):
        self._enforce("editor", "POST", "/posts")
        self._enforce("editor", "POST", "/workspace/hashtags/suggest")
        self._enforce("viewer", "GET", "/posts")

    def test_double_slash_cannot_bypass_admin_paths(self):
        with self.assertRaises(HTTPException):
            self._enforce("editor", "POST", "/api//pages")
        with self.assertRaises(HTTPException):
            self._enforce("admin", "GET", "/api//account")

    def test_viewer_mutation_and_editor_pages_team_blocked(self):
        for role, method, path in (
                ("viewer", "DELETE", "/agents/1"),
                ("editor", "POST", "/team/invite"),
                ("editor", "DELETE", "/pages/1"),
                ("admin", "PATCH", "/account")):
            with self.assertRaises(HTTPException, msg=(role, method, path)):
                self._enforce(role, method, path)


class UploadValidationTests(unittest.TestCase):
    def test_captions_upload_rejects_script_and_svg_types(self):
        from backend.captions import service
        from config.settings import settings

        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(settings, "media_local_dir", tmp):
                for name in ("evil.svg", "evil.html", "evil.py",
                             "../../evil.sh"):
                    with self.assertRaises(ValueError, msg=name):
                        service._save_bytes(b"<script>alert(1)</script>",
                                            name, user_id=5)
                ok = service._save_bytes(b"\x00\x00\x00\x18ftypmp42",
                                         "clip.mp4", user_id=5)
                self.assertTrue(ok.is_file())
                self.assertIn("user_5", str(ok))

    def test_manual_upload_sanitizes_traversal_filename(self):
        from backend.api.routes import manual

        storage = MagicMock()
        storage.put_bytes.return_value = "/media-files/x"
        upload = UploadFile(
            filename="..\\..\\evil name.png",
            file=io.BytesIO(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x02\x00\x00\x00\x02\x08\x02\x00\x00\x00\xfd\xd4\x9as\x00\x00\x00\x16IDATx\x9cc\xfc\xcf\xc0\xc0\xc0\xc0\xc0\xc4\xc0\xc0\xc0\xc0\xc0\x00\x00\r\x1d\x01\x03j\xc2\x9b\xe9\x00\x00\x00\x00IEND\xaeB`\x82'))  # real 2x2 PNG (wave 19 decode check)
        request = SimpleNamespace(state=SimpleNamespace(), headers={})
        with patch.object(manual, "require_user",
                          return_value=SimpleNamespace(id=5)), \
                patch.object(manual, "effective_owner_id", return_value=5), \
                patch.object(manual, "get_media_storage", return_value=storage):
            out = asyncio.run(manual.manual_upload(request, file=upload))
        key = storage.put_bytes.call_args.kwargs["key"]
        self.assertNotIn("\\", key)
        self.assertNotIn("..", key)
        self.assertNotIn(" ", key)
        self.assertTrue(out["ok"])

    def test_manual_upload_rejects_svg_and_oversize_and_wrong_magic(self):
        from backend.api.routes import manual

        request = SimpleNamespace(state=SimpleNamespace(), headers={})
        cases = [
            ("x.svg", b"<svg onload=alert(1)>"),
            ("x.png", b"<html>not a png</html>"),
            ("x.png", b"\x89PNG\r\n\x1a\n" + b"0" * (manual.MAX_UPLOAD_BYTES + 1)),
        ]
        for name, data in cases:
            upload = UploadFile(filename=name, file=io.BytesIO(data))
            with patch.object(manual, "require_user",
                              return_value=SimpleNamespace(id=5)), \
                    patch.object(manual, "effective_owner_id", return_value=5):
                with self.assertRaises(HTTPException, msg=name):
                    asyncio.run(manual.manual_upload(request, file=upload))

    def test_pool_upload_rejects_pixel_bomb(self):
        from PIL import Image

        from backend.media_pools import MediaPoolError, validate_pool_upload

        buf = io.BytesIO()
        Image.new("L", (7000, 6500), 128).save(buf, format="PNG")
        with self.assertRaises(MediaPoolError):
            validate_pool_upload("product", "bomb.png", buf.getvalue())


class GatewayQuotaTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(
            self.engine, autoflush=False, expire_on_commit=False)
        self.db = self.sessions()
        self.db.add(User(id=2, email="o@test", password="x" * 12,
                         plan="free", daily_image_limit=2,
                         daily_text_limit=2))
        self.db.commit()
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.db.close)

    def test_system_bucket_cannot_bypass_per_user_cap(self):
        from backend.gateway import service
        from config.settings import settings

        with patch.object(settings, "muse_gateway_max_pending", 50), \
                patch.object(settings, "muse_gateway_max_pending_per_user", 2):
            service.enqueue(self.db, kind="text", prompt={"p": "a"})
            service.enqueue(self.db, kind="text", prompt={"p": "b"})
            with self.assertRaises(service.GatewayQueueFull):
                service.enqueue(self.db, kind="text", prompt={"p": "c"})

    def test_ttl_is_capped(self):
        from backend.gateway import service

        row = service.enqueue(self.db, kind="text", prompt={"p": "a"},
                              user_id=2, ttl_seconds=10 ** 9)
        span = (row.expires_at - row.created_at).total_seconds() \
            if row.created_at else None
        # expires_at must be within a day of now, not year 2058.
        from datetime import datetime, timedelta, timezone

        self.assertLess(row.expires_at.replace(
            tzinfo=row.expires_at.tzinfo or timezone.utc),
            datetime.now(timezone.utc) + timedelta(days=1))
        self.assertIsNotNone(span)

    def test_reserve_rejects_non_integer_amount(self):
        from backend.security.quotas import reserve_generation

        for amount in (1.5, True, 0, -1, 101, "1"):
            with self.assertRaises(ValueError, msg=repr(amount)):
                reserve_generation(2, "text", amount)

    def test_reserve_charges_owner_and_caps(self):
        from backend.security.quotas import reserve_generation

        with patch("backend.db.session.SessionLocal", self.sessions):
            reserve_generation(2, "text", 2)
            with self.assertRaises(HTTPException) as ctx:
                reserve_generation(2, "text", 1)
            self.assertEqual(ctx.exception.status_code, 429)


if __name__ == "__main__":
    unittest.main()


class TestCapabilityDecryptDegradation(unittest.TestCase):
    """Sweep-found: missing TOKEN_ENCRYPTION_KEY must degrade, not 500."""

    def test_dm_and_ig_capability_degrade_without_key(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from backend.analytics import instagram_insights
        from backend.engagement import dm_automation
        page = SimpleNamespace(platform="facebook", access_token="enc",
                               instagram_id="123", page_id="9")
        with patch.object(dm_automation, "decrypt_token",
                          side_effect=RuntimeError("key required")):
            out = dm_automation.check_capability(page)
        self.assertFalse(out["capable"])
        self.assertIn("cannot be read", out["reason"])
        with patch.object(instagram_insights, "decrypt_token",
                          side_effect=RuntimeError("key required")):
            out = instagram_insights.check_capability(page)
        self.assertFalse(out["capable"])
        self.assertIn("unmeasured", out["reason"])
