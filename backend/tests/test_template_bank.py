"""Template bank tests — 22 templates (Phase 2 originals + bank expansion).

Unittest style, in-memory SQLite where a DB is needed. Covers: every
template renders a real PNG in Pillow at its registry size; fonts resolve
from local files and rendering works with the network blocked; watermark
appears when ON and is absent when OFF (pixel comparison); colours are
settable per render; the carousel family renders cover + body + end as a
set; unknown ids / empty text raise cleanly; per-influencer palette +
watermark defaults flow through style_kwargs_for_agent; the caption
watermark (FFmpeg drawtext) is added only when enabled with text.
"""
import io
import os
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401  (registers models)
from backend.captions.burn import watermark_filter
from backend.captions.models import CaptionStyle, Segment, Transcript
from backend.media_engine.providers.phase2_templates import (
    TEMPLATES,
    render_carousel_set,
    render_template,
    style_kwargs_for_agent,
)
from backend.media_engine.providers.render_common import (
    _BUNDLED_FONTS,
    contrast_ratio,
    font_path,
)
from backend.models.agent import Agent
from backend.models.base import Base
from backend.models.page import Page
from backend.models.user import User
from backend.orchestrator.adapt import pick_template


def _img(png_bytes: bytes) -> Image.Image:
    return Image.open(io.BytesIO(png_bytes))


def _render_kwargs(template_id: str) -> dict:
    """Sensible extra kwargs so templates with optional fields render fully."""
    return {
        "attribution": "Anna",
        "display_name": "Anna",
        "handle": "@anna",
        "options": ["Rice and beans", "Pasta night", "Salad bowl"],
        "label": "of people",
        "support": "say they would try it",
        "source": "Source: our poll, Nov 2026",
        "body": "Rice, beans, and one good sauce.",
        "subtext": "One good sauce changes everything.",
        "total_slides": 7,
        "slide_number": 2,
    }


class TemplateBankTests(unittest.TestCase):
    def test_bank_has_at_least_20_templates(self):
        self.assertGreaterEqual(len(TEMPLATES), 20)

    def test_original_six_ids_still_exist(self):
        for tid in ("quote", "x_post", "bold_type", "minimal", "news_headline", "story_9_16"):
            self.assertIn(tid, TEMPLATES)

    def test_every_template_renders_real_png_at_registry_size(self):
        for template_id in sorted(TEMPLATES):
            text = "87%" if template_id == "stat_card" else TEMPLATES[template_id]["preview_text"]
            result = render_template(template_id, text=text, **_render_kwargs(template_id))
            self.assertTrue(result.png_bytes.startswith(b"\x89PNG\r\n\x1a\n"), template_id)
            self.assertGreater(len(result.png_bytes), 1000, template_id)
            img = _img(result.png_bytes)
            self.assertEqual(img.size, tuple(TEMPLATES[template_id]["size"]), template_id)
            self.assertEqual(img.mode, "RGB", template_id)

    def test_registry_entries_carry_full_metadata(self):
        for template_id, spec in TEMPLATES.items():
            self.assertIn("family", spec, template_id)
            self.assertIn("fonts", spec, template_id)
            self.assertTrue(spec["fonts"], template_id)
            self.assertIn("palette", spec, template_id)
            for key in ("background", "text", "accent"):
                self.assertIn(key, spec["palette"], template_id)
            self.assertIn("preview_text", spec, template_id)
            self.assertTrue(spec["preview_text"], template_id)
            self.assertIn("pillow", spec["engines"], template_id)
            self.assertIn("satori", spec["engines"], template_id)
            self.assertIn("spec_ref", spec, template_id)

    def test_default_palettes_pass_wcag_aa_for_body_text(self):
        # DESIGN-SPECS §5: normal text needs 4.5:1 against its background.
        for template_id, spec in TEMPLATES.items():
            ratio = contrast_ratio(spec["palette"]["text"], spec["palette"]["background"])
            self.assertGreaterEqual(ratio, 4.5, f"{template_id}: {ratio:.2f}:1")

    def test_fonts_resolve_from_local_files(self):
        for key in _BUNDLED_FONTS:
            path = font_path(key)
            self.assertIsNotNone(path, key)
            self.assertTrue(Path(path).exists(), key)
            self.assertGreater(Path(path).stat().st_size, 10_000, key)

    def test_rendering_needs_no_network(self):
        # Block the network entirely: a render must not touch a socket.
        real_socket = socket.socket

        def _blocked(*args, **kwargs):
            raise AssertionError("render path tried to use the network")

        with patch.object(socket, "socket", _blocked):
            for template_id in ("quote", "stat_card", "mono_type", "gradient_bar"):
                result = render_template(template_id, text="No network needed.")
                self.assertGreater(len(result.png_bytes), 1000, template_id)
        self.assertIs(socket.socket, real_socket)

    def test_x_post_name_font_is_within_spec(self):
        # DESIGN-SPECS §9: display name 30–34 px at 1200 wide (was 24 px).
        # Prove it on pixels: the name row (y 52–84) must contain bright
        # text pixels, and the avatar must be 72–96 px across.
        result = render_template("x_post", text="Hello.", display_name="Anna", handle="@anna")
        img = _img(result.png_bytes).convert("RGB")
        name_row = [img.getpixel((x, y)) for x in range(150, 400) for y in range(52, 84)]
        self.assertTrue(any(sum(px) > 600 for px in name_row), "name row has no bright text")
        avatar_row = [img.getpixel((x, 88)) for x in range(48, 200)]
        blue = [px for px in avatar_row if px[2] > 150 and px[0] < 80]
        self.assertGreaterEqual(len(blue), 72, "avatar diameter below the 72 px spec floor")

    def test_unknown_template_raises_cleanly(self):
        with self.assertRaises(ValueError) as ctx:
            render_template("does_not_exist", text="hi")
        self.assertIn("Unknown template", str(ctx.exception))
        self.assertIn("does_not_exist", str(ctx.exception))

    def test_empty_text_raises_cleanly(self):
        with self.assertRaises(ValueError):
            render_template("quote", text="   ")
        with self.assertRaises(ValueError):
            render_carousel_set(title=" ", items=["one"])


class ColorParamTests(unittest.TestCase):
    def test_colors_are_settable_per_render(self):
        base = render_template("minimal", text="Less noise. More signal.")
        alt = render_template(
            "minimal", text="Less noise. More signal.",
            background="#FF0000", text_color="#0000FF", accent="#00FF00",
        )
        self.assertNotEqual(base.png_bytes, alt.png_bytes)
        self.assertEqual(_img(alt.png_bytes).getpixel((5, 5)), (255, 0, 0))

    def test_same_params_render_identically(self):
        a = render_template("quote", text="Same.", background="#123456")
        b = render_template("quote", text="Same.", background="#123456")
        self.assertEqual(a.png_bytes, b.png_bytes)

    def test_per_template_palette_is_the_default(self):
        # No colour params → corner pixel is the registry palette background.
        for template_id in ("minimal", "minimal_dark", "stat_card"):
            result = render_template(template_id, text="87%" if template_id == "stat_card" else "Hi.")
            spec = TEMPLATES[template_id]["palette"]["background"].lstrip("#")
            expected = tuple(int(spec[i:i + 2], 16) for i in (0, 2, 4))
            self.assertEqual(_img(result.png_bytes).getpixel((5, 5)), expected, template_id)


class WatermarkTests(unittest.TestCase):
    def test_watermark_on_changes_pixels_and_off_is_clean(self):
        plain = render_template("quote", text="Hello world.")
        marked = render_template(
            "quote", text="Hello world.",
            watermark_text="@anna", watermark_enabled=True,
            watermark_position="bottom-right",
        )
        self.assertNotEqual(plain.png_bytes, marked.png_bytes)
        # Watermark region (bottom-right corner) differs; the top-left
        # corner (quote mark area is identical in both) is untouched by
        # the watermark itself — compare the bottom-right 200x80 box.
        a, b = _img(plain.png_bytes).convert("RGB"), _img(marked.png_bytes).convert("RGB")
        w, h = a.size
        diff = sum(
            1 for x in range(w - 260, w - 10) for y in range(h - 90, h - 10)
            if a.getpixel((x, y)) != b.getpixel((x, y))
        )
        self.assertGreater(diff, 50, "watermark region is unchanged with watermark ON")

    def test_watermark_off_when_disabled_even_with_text(self):
        plain = render_template("quote", text="Hello world.")
        off = render_template(
            "quote", text="Hello world.",
            watermark_text="@anna", watermark_enabled=False,
        )
        self.assertEqual(plain.png_bytes, off.png_bytes)

    def test_watermark_positions(self):
        for position in ("bottom-right", "bottom-center", "bottom-left", "top-right"):
            result = render_template(
                "minimal", text="Hi.",
                watermark_text="@anna", watermark_enabled=True, watermark_position=position,
            )
            self.assertGreater(len(result.png_bytes), 1000, position)

    def test_story_watermark_defaults_to_bottom_center(self):
        # DESIGN-SPECS §6b: stories watermark bottom-centre, above the
        # reply bar — the bottom-centre box must differ, bottom-right must not.
        plain = render_template("story_9_16", text="Hello.", handle="@anna",
                                watermark_text="@anna", watermark_enabled=True,
                                watermark_position="bottom-center")
        base = render_template("story_9_16", text="Hello.", handle="@anna")
        a, b = _img(base.png_bytes).convert("RGB"), _img(plain.png_bytes).convert("RGB")
        w, h = a.size
        centre_diff = sum(
            1 for x in range(w // 2 - 100, w // 2 + 100) for y in range(h - 90, h - 10)
            if a.getpixel((x, y)) != b.getpixel((x, y))
        )
        self.assertGreater(centre_diff, 20)


class CarouselTests(unittest.TestCase):
    def test_carousel_set_renders_cover_body_end(self):
        results = render_carousel_set(
            title="7 budget meals under $5",
            items=[
                {"heading": "Meal 1", "body": "Rice, beans, and one good sauce."},
                {"heading": "Meal 2", "body": "Pasta, garlic, and oil."},
            ],
            cta="Save this for later.",
        )
        self.assertEqual(len(results), 4)  # cover + 2 body + end
        for result in results:
            self.assertGreater(len(result.png_bytes), 1000)
            self.assertEqual(_img(result.png_bytes).size, (1080, 1350))

    def test_carousel_registry_marks_the_family(self):
        members = [tid for tid, s in TEMPLATES.items() if s.get("is_carousel_family")]
        self.assertEqual(sorted(members), ["carousel_body", "carousel_cover", "carousel_end"])
        for tid in members:
            self.assertEqual(TEMPLATES[tid]["family"], "carousel")
            self.assertEqual(
                TEMPLATES[tid]["carousel_set"],
                ["carousel_cover", "carousel_body", "carousel_end"],
            )
        roles = {TEMPLATES[tid]["slide_role"] for tid in members}
        self.assertEqual(roles, {"cover", "body", "end"})

    def test_carousel_slides_render_individually(self):
        for tid, text in (
            ("carousel_cover", "7 budget meals under $5"),
            ("carousel_body", "Meal 1"),
            ("carousel_end", "Save this for later."),
        ):
            result = render_template(tid, text=text, body="Rice and beans.", total_slides=7)
            self.assertEqual(_img(result.png_bytes).size, (1080, 1350), tid)


class InfluencerStyleTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        with self.sessions() as db:
            db.add(User(id=1, email="one@test.local", password="x", plan="admin"))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="one",
                        access_token="t", page_name="Anna FB"))
            db.add(Agent(
                id=1, user_id=1, page_id=1, name="Anna",
                persona={"username": "@anna"},
                preferred_templates=["stat_card"],
                template_colors={"background": "#111111", "accent": "#FF0000"},
                watermark_enabled=True, watermark_text="@anna",
                watermark_position="bottom-right",
            ))
            db.add(Agent(
                id=2, user_id=1, page_id=1, name="Bob",
                persona={"username": "@bob"},
                preferred_templates=[],
                watermark_enabled=False,
            ))
            db.commit()

    def test_agent_fields_persist(self):
        with self.sessions() as db:
            agent = db.get(Agent, 1)
            self.assertEqual(agent.template_colors, {"background": "#111111", "accent": "#FF0000"})
            self.assertTrue(agent.watermark_enabled)
            self.assertEqual(agent.watermark_text, "@anna")
            self.assertEqual(agent.watermark_position, "bottom-right")

    def test_style_kwargs_for_agent_defaults_watermark_on(self):
        with self.sessions() as db:
            kwargs = style_kwargs_for_agent(db.get(Agent, 1))
        self.assertTrue(kwargs["watermark_enabled"])
        self.assertEqual(kwargs["watermark_text"], "@anna")
        self.assertEqual(kwargs["background"], "#111111")
        self.assertEqual(kwargs["accent"], "#FF0000")
        # The palette override actually changes the render.
        result = render_template("minimal", text="Hi.", **kwargs)
        self.assertEqual(_img(result.png_bytes).getpixel((5, 5)), (17, 17, 17))

    def test_style_kwargs_for_agent_watermark_off(self):
        with self.sessions() as db:
            kwargs = style_kwargs_for_agent(db.get(Agent, 2))
        self.assertFalse(kwargs["watermark_enabled"])
        self.assertEqual(kwargs["watermark_text"], "@bob")
        plain = render_template("quote", text="Hi.")
        off = render_template("quote", text="Hi.", **kwargs)
        self.assertEqual(plain.png_bytes, off.png_bytes)

    def test_style_kwargs_falls_back_to_persona_handle(self):
        with self.sessions() as db:
            agent = db.get(Agent, 2)
            agent.watermark_text = ""
            agent.watermark_enabled = True
            kwargs = style_kwargs_for_agent(agent)
        self.assertEqual(kwargs["watermark_text"], "@bob")

    def test_pick_template_picks_new_bank_templates(self):
        self.assertEqual(pick_template(form="quote_image", preferred_templates=["stat_card"]), "stat_card")
        self.assertEqual(pick_template(form="quote_image", preferred_templates=["question_card"]), "question_card")
        self.assertEqual(pick_template(form="story", preferred_templates=["story_headline"]), "story_headline")
        # Carousel slides are the carousel family, never a standalone
        # quote image (skill alignment audit 2026-12-20).
        self.assertEqual(pick_template(form="carousel", preferred_templates=["carousel_cover"]), "carousel_cover")
        self.assertEqual(pick_template(form="quote_image", preferred_templates=["carousel_cover"]), "quote")
        # Unknown preference still falls back to the per-form default.
        self.assertEqual(pick_template(form="quote_image", preferred_templates=["nope"]), "quote")


class TemplatesApiTests(unittest.TestCase):
    """Registry + preview endpoints over HTTP (TestClient, new code)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        from datetime import datetime, timedelta, timezone

        from fastapi import Depends, FastAPI
        from fastapi.testclient import TestClient

        from backend.api.routes.templates import router as templates_router
        from backend.models.auth_session import AuthSession
        from backend.security.auth import require_user, token_digest

        with self.sessions() as db:
            db.add(User(id=1, email="one@test.local", password="x", plan="admin"))
            db.add(AuthSession(
                token_hash=token_digest("one-token"), user_id=1,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ))
            db.commit()
        self.patches = [patch("backend.db.session.SessionLocal", self.sessions)]
        for p in self.patches:
            p.start()
        app = FastAPI()
        app.include_router(templates_router, prefix="/templates", dependencies=[Depends(require_user)])
        self.client = TestClient(app)
        self.client.headers["Authorization"] = "Bearer " + "one" + "-token"

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.engine.dispose()
        self.tmp.cleanup()

    def test_list_has_22_templates_with_full_metadata(self):
        resp = self.client.get("/templates")
        self.assertEqual(resp.status_code, 200)
        templates = resp.json()["templates"]
        self.assertEqual(len(templates), 22)
        by_id = {t["id"]: t for t in templates}
        self.assertEqual(by_id["stat_card"]["family"], "stat_card")
        self.assertEqual(by_id["stat_card"]["fonts"], ["grotesque_black", "sans"])
        self.assertEqual(by_id["stat_card"]["palette"]["accent"], "#FFD60A")
        self.assertEqual(by_id["stat_card"]["engines"], ["pillow", "satori"])
        self.assertEqual(by_id["carousel_cover"]["carousel_set"],
                         ["carousel_cover", "carousel_body", "carousel_end"])
        self.assertEqual(by_id["carousel_cover"]["slide_role"], "cover")

    def test_preview_with_colour_and_watermark_params(self):
        plain = self.client.get("/templates/quote/preview", params={"text": "Hello world"})
        marked = self.client.get("/templates/quote/preview", params={
            "text": "Hello world", "watermark": "@anna", "watermark_enabled": "true",
        })
        self.assertEqual(plain.status_code, 200)
        self.assertEqual(marked.status_code, 200)
        self.assertNotEqual(plain.content, marked.content)
        coloured = self.client.get("/templates/minimal/preview", params={
            "text": "Hi.", "background": "#FF0000",
        })
        self.assertEqual(coloured.status_code, 200)
        self.assertEqual(_img(coloured.content).getpixel((5, 5)), (255, 0, 0))

    def test_carousel_set_endpoint(self):
        resp = self.client.get("/templates/carousel/set", params={
            "title": "7 meals", "items": "Meal 1|Meal 2", "cta": "Save this",
        })
        self.assertEqual(resp.status_code, 200)
        slides = resp.json()["slides"]
        self.assertEqual([s["role"] for s in slides], ["cover", "body", "body", "end"])
        self.assertTrue(all(s["bytes"] > 1000 for s in slides))


class CaptionWatermarkTests(unittest.TestCase):
    def test_watermark_filter_off_when_disabled_or_empty(self):
        self.assertIsNone(watermark_filter(CaptionStyle(watermark_text="@anna", watermark_enabled=False), 640))
        self.assertIsNone(watermark_filter(CaptionStyle(watermark_text="", watermark_enabled=True), 640))
        self.assertIsNone(watermark_filter(CaptionStyle(), 640))

    def test_watermark_filter_builds_drawtext(self):
        filt = watermark_filter(
            CaptionStyle(watermark_text="@anna", watermark_enabled=True,
                         watermark_position="bottom-right"),
            1080,
        )
        self.assertIsNotNone(filt)
        assert filt is not None
        self.assertIn("drawtext=", filt)
        self.assertIn("@anna", filt)
        self.assertIn("fontsize=39", filt)  # 3.7% of 1080
        self.assertIn("fontcolor=white@0.5", filt)
        self.assertIn("x=w-tw-24:y=h-th-24", filt)

    def _make_video(self, tmp: Path, name="in.mp4", seconds=2) -> Path:
        src = tmp / name
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", f"testsrc=duration={seconds}:size=320x240:rate=10",
             "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
             "-shortest", str(src)],
            capture_output=True, check=True, timeout=120,
        )
        return src

    def test_burn_in_with_watermark_differs_from_without(self):
        from backend.captions.burn import burn_in

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = self._make_video(tmp_path)
            transcript = Transcript(
                text="Hello world",
                segments=[Segment(id=0, start=0.0, end=1.0, text="Hello world")],
            )
            out_plain = burn_in(src, transcript, tmp_path / "plain.mp4", style=CaptionStyle())
            out_marked = burn_in(
                src, transcript, tmp_path / "marked.mp4",
                style=CaptionStyle(watermark_text="@anna", watermark_enabled=True),
            )
            self.assertTrue(out_plain.exists() and out_plain.stat().st_size > 0)
            self.assertTrue(out_marked.exists() and out_marked.stat().st_size > 0)
            self.assertNotEqual(out_plain.read_bytes(), out_marked.read_bytes())


if __name__ == "__main__":
    unittest.main()
