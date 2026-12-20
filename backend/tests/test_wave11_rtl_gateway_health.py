"""Wave 11-B: RTL Pillow cards (bundle-free) + gateway health roles.

RTL: no font binaries are bundled or downloaded. Arabic/Hebrew runs
are drawn per-run with system Noto fonts discovered at runtime
(Docker: apt fonts-noto-core) + Pillow's bundled libraqm shaping.
When the fonts are absent the Wave 10 honest strip applies — these
tests branch on rtl_font_support() so they pass on both kinds of
host, and force the no-font path via AGENTIC_SYSTEM_FONT_DIRS.

Gateway health: regular users get aggregate fields only; detail
fields (ages, last claim/answer times) are admin-only.
"""
from __future__ import annotations

import io
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

AR = "مرحبا بالعالم"
HE = "שלום עולם"
MIX = f"Great work 🔥 {AR} {HE} hello"


class TestRtlStripAndRuns(unittest.TestCase):
    def test_keep_rtl_matches_host_support(self):
        from backend.media_engine.providers.render_common import (
            rtl_font_support, strip_unsupported_glyphs)

        support = rtl_font_support()
        out = strip_unsupported_glyphs(MIX)
        self.assertNotIn("🔥", out)
        self.assertEqual(AR in out, support["arabic"])
        self.assertEqual(HE in out, support["hebrew"])
        self.assertIn("Great work", out)
        self.assertIn("hello", out)
        # Forced strip (drawtext watermark / gradient block path).
        self.assertEqual(
            strip_unsupported_glyphs(MIX, keep_rtl=False),
            "Great work hello")

    def test_no_system_fonts_strips_honestly(self):
        from backend.media_engine.providers import render_common as rc

        with patch.dict(os.environ,
                        {"AGENTIC_SYSTEM_FONT_DIRS": "/nonexistent-fonts"}):
            rc._clear_rtl_font_cache()
            try:
                support = rc.rtl_font_support()
                self.assertFalse(support["arabic"])
                self.assertFalse(support["hebrew"])
                self.assertEqual(rc.strip_unsupported_glyphs(MIX),
                                 "Great work hello")
            finally:
                rc._clear_rtl_font_cache()

    def test_bidi_runs_visual_order(self):
        from backend.media_engine.providers.render_common import bidi_runs

        runs = bidi_runs(f"hello {AR} world")
        self.assertEqual([d for _, d, _ in runs],
                         ["ltr", "rtl", "ltr"])
        self.assertEqual(runs[1][2], "arabic")
        # RTL-base line: runs reversed into visual order, digits LTR.
        runs = bidi_runs(f"{HE} 123")
        self.assertEqual(runs[0][1], "ltr")
        self.assertIn("123", runs[0][0])
        self.assertEqual(runs[-1][2], "hebrew")
        # Bidi controls never survive stripping.
        from backend.media_engine.providers.render_common import (
            strip_unsupported_glyphs)
        self.assertEqual(
            strip_unsupported_glyphs("pay \u202Eevil\u202C now",
                                     keep_rtl=False),
            "pay evil now")

    def test_mixed_measure_and_draw_pixels(self):
        from PIL import Image, ImageDraw

        from backend.media_engine.providers.render_common import (
            _bundled_font, draw_text_mixed, rtl_font_support,
            text_bbox_mixed, text_length_mixed)

        support = rtl_font_support()
        if not (support["arabic"] or support["hebrew"]):
            self.skipTest("no system RTL fonts on this host")
        text = f"Hello {AR} {HE}"
        font = _bundled_font("sans", 44, weight=600)
        img = Image.new("RGB", (1000, 160), "white")
        draw = ImageDraw.Draw(img)
        bbox = text_bbox_mixed(draw, (0, 0), text, font=font)
        self.assertGreater(bbox[2] - bbox[0], 200)
        self.assertAlmostEqual(
            text_length_mixed(draw, text, font=font),
            bbox[2] - bbox[0], delta=2)
        width = draw_text_mixed(draw, (10, 10), text, font=font,
                                fill=(0, 0, 0))
        self.assertGreater(width, 200)
        # Ink actually landed (not blank, not a single tofu box row).
        ink = sum(1 for px in img.convert("L").getdata() if px < 128)
        self.assertGreater(ink, 500)

    def test_ascii_punct_in_rtl_run_not_tofu_and_ordered(self):
        # Noto Sans Hebrew lacks "," — it must be drawn in the Latin
        # face, at the visual position left of the preceding word.
        from backend.media_engine.providers.render_common import (
            _bundled_font, _mixed_runs, rtl_font_support)

        if not rtl_font_support()["hebrew"]:
            self.skipTest("no system Hebrew font on this host")
        runs = [(r, d, s) for r, d, s, _ in _mixed_runs(
            "שלום עולם, זה פוסט", _bundled_font("sans", 40))]
        self.assertEqual(runs, [(" זה פוסט", "rtl", "hebrew"),
                                (",", "rtl", None),
                                ("שלום עולם", "rtl", "hebrew")])

    def test_templates_render_rtl_copy(self):
        from PIL import Image

        from backend.media_engine.providers.phase2_templates import (
            render_template)
        from backend.media_engine.providers.renderer import PillowRenderer

        for tid in ("quote", "carousel_body", "story_9_16", "x_post"):
            result = render_template(
                tid, text=MIX, body=MIX, attribution=f"Ana {AR}",
                display_name=f"Ana {HE}", handle="@ana",
                watermark_text=f"@ana {AR}")
            img = Image.open(io.BytesIO(result.png_bytes))
            self.assertGreater(
                len(set(list(img.convert("RGB").getdata())[::997])), 1,
                tid)
        result = PillowRenderer().render_quote_image(
            text=MIX, attribution="Ana", size=(1080, 1080),
            template="quote_1_black_serif_big")
        self.assertGreater(len(result.png_bytes), 1000)


class TestGatewayHealthRoles(unittest.TestCase):
    DETAIL = {"oldest_pending_age_s", "oldest_processing_age_s",
              "last_claimed_at", "last_answered_at",
              "last_activity_at", "stale_after_s"}
    AGGREGATE = {"status", "message", "pending", "processing",
                 "checked_at", "detail_available"}

    def setUp(self) -> None:
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.pool import StaticPool

        from backend.models.base import Base
        from backend.models.gateway_request import GatewayRequest  # noqa: F401

        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(
            bind=self.engine, autoflush=False, autocommit=False)
        patcher = patch("backend.api.routes.gateway.SessionLocal",
                        self.Session)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.db = self.Session()
        self.addCleanup(self.db.close)

    def _user_with_token(self, email, plan, token):
        from backend.models.auth_session import AuthSession
        from backend.models.user import User
        from backend.security.auth import token_digest

        user = User(email=email, password="x" * 24, plan=plan)
        self.db.add(user)
        self.db.flush()
        self.db.add(AuthSession(
            token_hash=token_digest(token), user_id=user.id,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
        self.db.commit()
        return user

    def test_service_detail_flag(self):
        from backend.gateway import service

        service.enqueue(self.db, kind="text",
                        prompt={"p": "secret-prompt-text"}, user_id=1)
        aggregate = service.hook_health(self.db, include_detail=False)
        self.assertEqual(set(aggregate), self.AGGREGATE)
        self.assertFalse(aggregate["detail_available"])
        self.assertEqual(aggregate["pending"], 1)
        detail = service.hook_health(self.db, include_detail=True)
        self.assertTrue(self.DETAIL <= set(detail))
        self.assertTrue(detail["detail_available"])
        self.assertNotIn("secret-prompt-text", repr(detail))

    def test_endpoint_regular_aggregate_admin_detail(self):
        from fastapi.testclient import TestClient

        from backend.api.main import app
        from backend.gateway import service
        from config.settings import settings

        self._user_with_token("regular@local", "free", "regular-token")
        self._user_with_token("admin@local", "admin", "admin-token")
        service.enqueue(self.db, kind="text",
                        prompt={"p": "secret-prompt-text"}, user_id=1)
        with patch.object(settings, "proxy_shared_secret", ""):
            client = TestClient(app, raise_server_exceptions=False)
            self.assertIn(client.get("/gateway/health").status_code,
                          (401, 403))
            with patch("backend.db.session.SessionLocal", self.Session):
                regular = client.get(
                    "/gateway/health",
                    headers={"Authorization": "Bearer regular-token"})
                admin = client.get(
                    "/gateway/health",
                    headers={"Authorization": "Bearer admin-token"})
        self.assertEqual(regular.status_code, 200, regular.text)
        health = regular.json()["health"]
        self.assertEqual(set(health), self.AGGREGATE)
        self.assertFalse(health["detail_available"])
        self.assertEqual(health["pending"], 1)
        self.assertNotIn("secret-prompt-text", regular.text)

        self.assertEqual(admin.status_code, 200, admin.text)
        health = admin.json()["health"]
        self.assertTrue(self.DETAIL <= set(health))
        self.assertTrue(health["detail_available"])
        self.assertNotIn("secret-prompt-text", admin.text)


if __name__ == "__main__":
    unittest.main()
