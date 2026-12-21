"""Wave 114 security/tenant fuzz: Wave 107-113 surfaces + IDOR sweep.

Found + fixed:
- watermark_logo was a free-form server path fed to Image.open at
  render: any user could paste another tenant's predictable media
  file (or any server image) into their own generated image. Now an
  own-media key only, validated at write (influencer create/update,
  workspace import) and again at render (legacy rows), with
  media-root confinement + file/pixel caps in draw_watermark.
- Influencer create/update strings/dicts were unbounded vs their
  columns (16 MiB persona echoed on every list); bounded generously.
- Influencer bulk: an id past int64 422'd the whole batch instead of
  per-item not-found. Posts bulk misreported it as a date error.
- MediaGenerateRequest.size was an unbounded string.
"""
from __future__ import annotations

import io
import os
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from PIL import Image
from pydantic import ValidationError

from backend.api.schemas.influencer import (
    InfluencerCreateRequest, InfluencerUpdateRequest, ScreenshotRequest)
from backend.media_engine.models import MediaGenerateRequest
from backend.media_engine.providers.phase2_templates import style_kwargs_for_agent
from backend.media_engine.providers.render_common import draw_watermark
from backend.security.media import validate_watermark_logo
from backend.tests.test_wave67_tenant_fuzz import TenantFuzzBase
from config.settings import settings

HUGE = 10 ** 30


class WatermarkLogoValidationTests(unittest.TestCase):
    def test_own_media_keys_accepted_and_normalized(self):
        self.assertEqual(validate_watermark_logo("", user_id=1), "")
        self.assertEqual(
            validate_watermark_logo("manual_uploads/user_1/logo.png", user_id=1),
            "manual_uploads/user_1/logo.png")
        self.assertEqual(
            validate_watermark_logo(
                "/media-files/manual_uploads/user_1/logo.png", user_id=1),
            "manual_uploads/user_1/logo.png")
        self.assertEqual(
            validate_watermark_logo("agent_100/quote_image/1.png",
                                    user_id=1, agent_id=100),
            "agent_100/quote_image/1.png")

    def test_foreign_and_path_values_rejected(self):
        for value in (
                "manual_uploads/user_2/MARK2.png",   # other tenant
                "agent_200/quote_image/1.png",        # other agent
                "/etc/some-image.png", "../secret.png",
                "manual_uploads/user_1/../../user_2/x.png",
                "https://example.test/logo.png", "logo.png",
                "manual_uploads\\user_1\\logo.png"):
            with self.assertRaises(ValueError, msg=value):
                validate_watermark_logo(value, user_id=1, agent_id=100)
        # agent_ keys cannot be claimed at create (no agent id yet).
        with self.assertRaises(ValueError):
            validate_watermark_logo("agent_100/quote_image/1.png", user_id=1)


class WatermarkRenderTests(unittest.TestCase):
    def _agent(self, logo):
        return {"id": 100, "user_id": 1, "name": "A", "persona": {},
                "template_colors": {}, "watermark_enabled": True,
                "watermark_text": "@a", "watermark_position": "bottom-right",
                "watermark_logo": logo}

    def test_legacy_foreign_logo_never_reaches_render(self):
        for logo in ("manual_uploads/user_2/MARK2.png", "/etc/hosts.png",
                     "agent_200/quote_image/1.png"):
            kwargs = style_kwargs_for_agent(self._agent(logo))
            self.assertNotIn("watermark_logo", kwargs, logo)

    def test_draw_watermark_confines_string_keys_to_media_root(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "media"
            (root / "manual_uploads/user_1").mkdir(parents=True)
            Image.new("RGB", (60, 60), (255, 0, 0)).save(
                root / "manual_uploads/user_1/logo.png")
            outside = Path(tmp) / "outside.png"
            Image.new("RGB", (60, 60), (255, 0, 0)).save(outside)
            with patch.object(settings, "media_local_dir", str(root)):
                inside = draw_watermark(
                    Image.new("RGB", (400, 400), (255, 255, 255)), "@a",
                    logo_path="manual_uploads/user_1/logo.png")
                escaped = draw_watermark(
                    Image.new("RGB", (400, 400), (255, 255, 255)), "@a",
                    logo_path=str(outside))
                traversal = draw_watermark(
                    Image.new("RGB", (400, 400), (255, 255, 255)), "@a",
                    logo_path="../outside.png")
            def reds(img):
                px = img.convert("RGB")
                return sum(1 for x in range(px.width) for y in range(px.height)
                           if px.getpixel((x, y))[0] - px.getpixel((x, y))[1] > 20)
            self.assertGreater(reds(inside), 100)
            self.assertEqual(reds(escaped), 0)
            self.assertEqual(reds(traversal), 0)


class InfluencerBoundsTests(unittest.TestCase):
    def test_create_update_bounds(self):
        base = {"user_id": 1, "name": "x", "page_ids": [100]}
        InfluencerCreateRequest(**base, niche="n" * 255,
                                persona={"bio": "b" * 1000})
        for extra in ({"niche": "n" * 256}, {"tone": "t" * 256},
                      {"personality": "p" * 501},
                      {"description": "d" * 10_001},
                      {"watermark_logo": "x" * 501},
                      {"persona": {"bio": "b" * 70_000}},
                      {"template_colors": {"background": "c" * 9000}},
                      {"caption_styles": {"default": {"x": "y" * 40_000}}}):
            with self.assertRaises(ValidationError, msg=str(extra)[:60]):
                InfluencerCreateRequest(**base, **extra)
        with self.assertRaises(ValidationError):
            InfluencerUpdateRequest(niche="n" * 256)
        with self.assertRaises(ValidationError):
            ScreenshotRequest(url="https://example.test/" + "x" * 2048,
                              caption="hi")
        with self.assertRaises(ValidationError):
            MediaGenerateRequest(agent_id=1, kind="quote_image",
                                 text="hi", size="0" * 100 + "64x64")


class TenantSurfaceTests(TenantFuzzBase):
    def test_watermark_logo_write_gate(self):
        for logo in ("manual_uploads/user_2/MARK2.png",
                     "agent_200/quote_image/1.png", "/etc/image.png"):
            response = self.client.patch(
                "/influencers/100", headers=self.h,
                json={"watermark_logo": logo})
            self.assertEqual(response.status_code, 400, logo)
            response = self.client.post(
                "/influencers", headers=self.h,
                json={"user_id": 1, "name": "x", "page_ids": [100],
                      "watermark_logo": logo})
            self.assertEqual(response.status_code, 400, logo)
        response = self.client.patch(
            "/influencers/100", headers=self.h,
            json={"watermark_logo": "manual_uploads/user_1/MARK1.png"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["watermark_logo"],
                         "manual_uploads/user_1/MARK1.png")
        self.victim_intact()

    def test_bulk_huge_ids_are_per_item_or_clean_422(self):
        response = self.client.post(
            "/influencers/bulk", headers=self.h,
            json={"action": "pause", "influencer_ids": [100, HUGE, 200]})
        self.assertEqual(response.status_code, 200, response.text)
        results = {r["id"]: r["ok"] for r in response.json()["results"]}
        self.assertEqual(results, {100: True, HUGE: False, 200: False})
        self.assert_no_victim(response)
        response = self.client.post(
            "/posts/bulk", headers=self.h,
            json={"ids": [HUGE], "action": "delete"})
        self.assertEqual(response.status_code, 422, response.text)
        self.assertNotIn("date", response.text.lower())
        self.victim_intact()

    def test_new_surfaces_foreign_unauth_and_roles(self):
        # Media generate (Wave 108 bounds) + pin (Wave 109) + bulk
        # (Wave 110): foreign ids, no auth, viewer workspace member.
        viewer = {"Authorization": "Bearer token-3",
                  "X-Workspace-Owner-Id": "2"}
        cases = [
            ("POST", "/media/generate",
             {"agent_id": 200, "kind": "quote_image", "text": "hi"}),
            ("POST", "/media/generate-many",
             {"agent_id": 200, "kind": "quote_image", "text": "hi"}),
            ("POST", "/comments/200/pin", None),
            ("POST", "/comments/200/unpin", None),
            ("POST", "/influencers/bulk",
             {"action": "pause", "influencer_ids": [200]}),
        ]
        for method, url, body in cases:
            response = self.client.request(method, url, headers=self.h, json=body)
            if url == "/influencers/bulk":  # per-item contract: 200, ok=false
                self.assertEqual(response.status_code, 200, url)
                self.assertFalse(response.json()["results"][0]["ok"], url)
            else:
                self.assertIn(response.status_code, (400, 404), url)
            self.assert_no_victim(response, url)
            response = self.client.request(method, url, json=body)
            self.assertEqual(response.status_code, 401, url)
            response = self.client.request(method, url, headers=viewer, json=body)
            self.assertEqual(response.status_code, 403, url)
        # Date bounds (Wave 109) stay clean 400s, never 500.
        for url in ("/analytics/top-posts?date_from=9999-12-31&date_to=9999-12-31",
                    "/analytics/top-posts?date_from=0001-01-01&date_to=9999-12-31",
                    "/analytics/weekly-report?week_start=9999-12-27"):
            response = self.client.get(url, headers=self.h)
            self.assertLess(response.status_code, 500, url)
            self.assert_no_victim(response, url)
        self.victim_intact()


if __name__ == "__main__":
    unittest.main()
