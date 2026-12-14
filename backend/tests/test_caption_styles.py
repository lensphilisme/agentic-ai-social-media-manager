"""Caption style editor tests — overrides, fonts, gradient rendering, burn.

The editor (user, 2026-11-30): the AI/template picks every caption style
by default; the user's override wins for exactly the fields they set.
Gradients render as Pillow PNG overlays (libass has no gradient fill);
solid overrides flow through the existing ASS path.
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import json
import tempfile
import unittest
import unittest.mock
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path

import numpy as np
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models
from backend.api.routes.captions import router as captions_router
from backend.api.routes.influencers import router as influencers_router
from backend.captions.ass_templates import get_template
from backend.captions.burn import burn_in, probe_duration
from backend.captions.fonts import (
    add_google_font,
    get_font,
    parse_ttf_family,
    scan_fonts,
)
from backend.captions.gradient import render_caption_block, render_preview
from backend.captions.models import CaptionStyle, Segment, Transcript, Word
from backend.captions.style_override import (
    CaptionStyleOverride,
    GradientSpec,
    apply_override,
    override_for_template,
    resolve_caption_styles,
)
from backend.models.agent import Agent
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.page import Page
from backend.models.user import User
from backend.security.auth import require_user, token_digest

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_VIDEO = REPO_ROOT / "phase1-proof" / "speech-input.mp4"
FIXTURE_TRANSCRIPT = REPO_ROOT / "phase1-proof" / "speech-transcript.json"


def _words():
    return [
        Word(text="What", start=0.0, end=0.4, probability=0.99),
        Word(text="if", start=0.5, end=0.7, probability=0.99),
        Word(text="the", start=0.8, end=1.0, probability=0.99),
        Word(text="Moon", start=1.1, end=1.5, probability=0.99),
        Word(text="vanished", start=1.6, end=2.1, probability=0.99),
        Word(text="tonight?", start=2.2, end=2.6, probability=0.99),
        Word(text="$40,000", start=2.7, end=3.1, probability=0.99),
    ]


def _transcript():
    words = _words()
    return Transcript(
        language="en", duration=3.1,
        segments=[Segment(id=0, start=0.0, end=3.1,
                          text="What if the Moon vanished tonight? $40,000",
                          words=words)],
        words=words,
        text="What if the Moon vanished tonight? $40,000",
    )


class OverrideModelTests(unittest.TestCase):
    def test_empty_override_is_empty(self):
        self.assertTrue(CaptionStyleOverride().is_empty())
        self.assertFalse(CaptionStyleOverride(fill="#FFE500").is_empty())
        self.assertFalse(CaptionStyleOverride(
            fill_gradient=GradientSpec(enabled=True)).is_empty())

    def test_bad_hex_rejected(self):
        for bad in ("red", "#FFF", "#GGGGGG", "123456"):
            with self.assertRaises(ValueError, msg=bad):
                CaptionStyleOverride(fill=bad)

    def test_hex_normalised_uppercase(self):
        self.assertEqual(CaptionStyleOverride(fill="#ffe500").fill, "#FFE500")

    def test_size_scale_range(self):
        with self.assertRaises(ValueError):
            CaptionStyleOverride(size_scale=0.4)
        with self.assertRaises(ValueError):
            CaptionStyleOverride(size_scale=2.5)
        self.assertEqual(CaptionStyleOverride(size_scale=1.5).size_scale, 1.5)

    def test_stroke_width_range(self):
        with self.assertRaises(ValueError):
            CaptionStyleOverride(stroke_width=13.0)
        self.assertEqual(CaptionStyleOverride(stroke_width=0.0).stroke_width, 0.0)

    def test_bad_gradient_direction(self):
        with self.assertRaises(ValueError):
            GradientSpec(enabled=True, direction="radial")

    def test_apply_override_only_touched_fields(self):
        base = get_template("hormozi_observed")
        eff = apply_override(base, CaptionStyleOverride(fill="#FFE500", stroke_width=7.0))
        self.assertEqual(eff.primary, "#FFE500")
        self.assertEqual(eff.outline_width, 7.0)
        self.assertEqual(eff.font_name, base.font_name)  # untouched
        self.assertEqual(eff.accent, base.accent)  # untouched
        self.assertEqual(eff.key, base.key)

    def test_apply_override_font_and_size(self):
        base = get_template("hormozi_observed")
        eff = apply_override(
            base, CaptionStyleOverride(font_family="Bebas Neue", size_scale=1.5))
        self.assertEqual(eff.font_name, "Bebas Neue")
        self.assertEqual(eff.font_file, "BebasNeue-Regular.ttf")
        self.assertAlmostEqual(eff.size_ratio, base.size_ratio * 1.5, places=4)

    def test_apply_override_unknown_font_raises_with_choices(self):
        base = get_template("hormozi_observed")
        with self.assertRaises(ValueError) as ctx:
            apply_override(base, CaptionStyleOverride(font_family="Nope"))
        self.assertIn("Anton", str(ctx.exception))

    def test_resolve_and_template_priority(self):
        styles = resolve_caption_styles({
            "default": {"fill": "#111111"},
            "zack-d-style": {"fill": "#222222"},
        })
        self.assertEqual(
            override_for_template(styles, "zack-d-style").fill, "#222222")
        self.assertEqual(
            override_for_template(styles, "crayo-style").fill, "#111111")
        self.assertIsNone(override_for_template({}, "zack-d-style"))

    def test_resolve_drops_empty_entries(self):
        styles = resolve_caption_styles({"zack-d-style": {}, "default": None})
        self.assertEqual(styles, {})

    def test_resolve_rejects_bad_values(self):
        with self.assertRaises(ValueError):
            resolve_caption_styles({"zack-d-style": {"fill": "red"}})


class FontRegistryTests(unittest.TestCase):
    def test_scan_finds_bundled_families(self):
        families = {e.family for e in scan_fonts()}
        for expected in ("Anton", "Archivo Black", "Archivo", "Inter",
                         "Montserrat", "Oswald", "Caveat", "Playfair Display",
                         "Source Serif 4", "IBM Plex Mono", "Bebas Neue"):
            self.assertIn(expected, families)

    def test_parse_family_from_file(self):
        from backend.captions.ass_templates import FONTS_DIR

        self.assertEqual(
            parse_ttf_family(FONTS_DIR / "ArchivoBlack-Regular.ttf"),
            "Archivo Black",
        )
        self.assertEqual(
            parse_ttf_family(FONTS_DIR / "Inter[opsz,wght].ttf"), "Inter")

    def test_get_font_unknown_lists_available(self):
        with self.assertRaises(ValueError) as ctx:
            get_font("Comic Sans")
        self.assertIn("Anton", str(ctx.exception))

    def test_add_google_font_mocked(self):
        metadata = (
            'name: "Test Font"\nlicense: "OFL"\n'
            'fonts {\n  name: "Test Font"\n  style: "normal"\n  weight: 400\n'
            '  filename: "TestFont-Regular.ttf"\n}\n'
        )
        real = (REPO_ROOT / "backend" / "media_engine" / "fonts"
                / "ArchivoBlack-Regular.ttf").read_bytes()

        def fake_get(url):
            if url.endswith("METADATA.pb"):
                return metadata.encode()
            return real

        # Point the registry at temp dirs so the test registers nothing
        # in the real font dirs.
        import backend.captions.fonts as fonts_mod

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            frontend_tmp = tmp_path / "frontend"
            frontend_tmp.mkdir()
            readme = tmp_path / "README.md"
            readme.write_text("# fonts\n")
            with unittest.mock.patch.object(fonts_mod, "FONTS_DIR", tmp_path), \
                 unittest.mock.patch.object(fonts_mod, "FRONTEND_FONTS_DIR", frontend_tmp), \
                 unittest.mock.patch.object(fonts_mod, "FONTS_README", readme):
                entry = add_google_font("Test Font", http_get=fake_get)
            self.assertEqual(entry.family, "Archivo Black")
            self.assertTrue((tmp_path / "TestFont-Regular.ttf").exists())
            self.assertTrue((frontend_tmp / "TestFont-Regular.ttf").exists())
            self.assertIn("TestFont-Regular.ttf", readme.read_text())

    def test_add_google_font_unknown_family(self):
        def fake_get(url):
            raise ValueError("Download failed (404)")

        with self.assertRaises(ValueError) as ctx:
            add_google_font("No Such Font XYZ", http_get=fake_get)
        self.assertIn("Unknown Google Font", str(ctx.exception))

    def test_add_google_font_refuses_non_ofl(self):
        metadata = 'name: "Closed Font"\nlicense: "APACHE2"\nfonts {\n  name: "Closed Font"\n  style: "normal"\n  weight: 400\n  filename: "ClosedFont-Regular.ttf"\n}\n'

        def fake_get(url):
            return metadata.encode()

        with self.assertRaises(ValueError) as ctx:
            add_google_font("Closed Font", http_get=fake_get)
        self.assertIn("non-OFL", str(ctx.exception))


class GradientRenderTests(unittest.TestCase):
    def test_vertical_gradient_varies_top_to_bottom(self):
        base = get_template("hormozi_observed")
        ov = CaptionStyleOverride(fill_gradient=GradientSpec(
            enabled=True, color1="#FFD93D", color2="#FF4D2E", direction="vertical"))
        tpl = apply_override(base, ov)
        block = render_caption_block(
            ["WHAT", "IF", "THE", "MOON"], tpl, ov,
            keyword_index=None, width=1080, height=1920)
        arr = np.array(Image.open(BytesIO(block.png_bytes)).convert("RGB"))
        alpha = np.array(Image.open(BytesIO(block.png_bytes)).convert("RGBA"))[..., 3] > 128
        # The widest glyph column (a vertical stem): sample its face at
        # 25% and 75% down — top must be yellower than the bottom.
        counts = alpha.sum(axis=0)
        x = int(np.argmax(counts))
        ys = np.where(alpha[:, x])[0]
        self.assertGreater(len(ys), 40, "no tall glyph column found")
        top = arr[ys[len(ys) // 4], x].astype(int)
        bottom = arr[ys[3 * len(ys) // 4], x].astype(int)
        self.assertGreater(top[1], bottom[1] + 30)  # green channel fades down
        self.assertLess(abs(int(top[0]) - int(bottom[0])), 40)  # red stays

    def test_keyword_word_is_highlight_colour(self):
        base = get_template("hormozi_observed")
        ov = CaptionStyleOverride(highlight="#31E981")
        tpl = apply_override(base, ov)
        block = render_caption_block(
            ["WHAT", "IF", "THE", "MOON"], tpl, ov,
            keyword_index=3, width=1080, height=1920)
        arr = np.array(Image.open(BytesIO(block.png_bytes)).convert("RGBA"))
        # Green pixels (highlight #31E981) must exist; they belong to MOON.
        green = (arr[..., 1] > 150) & (arr[..., 0] < 120) & (arr[..., 3] > 128)
        self.assertGreater(int(green.sum()), 500)
        # And the non-keyword words stay white.
        white = (arr[..., 0] > 200) & (arr[..., 1] > 200) & (arr[..., 2] > 200) & (arr[..., 3] > 128)
        self.assertGreater(int(white.sum()), 500)

    def test_stroke_ring_present(self):
        base = get_template("hormozi_observed")
        ov = CaptionStyleOverride(stroke="#000000", stroke_width=5.0)
        tpl = apply_override(base, ov)
        block = render_caption_block(
            ["MOON"], tpl, ov, keyword_index=None, width=1080, height=1920)
        arr = np.array(Image.open(BytesIO(block.png_bytes)).convert("RGBA"))
        black = (arr[..., 0] < 40) & (arr[..., 1] < 40) & (arr[..., 2] < 40) & (arr[..., 3] > 128)
        self.assertGreater(int(black.sum()), 500)

    def test_horizontal_and_diagonal_directions(self):
        base = get_template("bold_pop")
        for direction in ("horizontal", "diagonal"):
            ov = CaptionStyleOverride(fill_gradient=GradientSpec(
                enabled=True, color1="#FFFFFF", color2="#000000",
                direction=direction))
            tpl = apply_override(base, ov)
            block = render_caption_block(
                ["HELLO"], tpl, ov, keyword_index=None, width=1080, height=1920)
            arr = np.array(Image.open(BytesIO(block.png_bytes)).convert("RGB"))
            self.assertGreater(int((arr.sum(axis=2) > 0).sum()), 100)

    def test_preview_is_full_frame_with_highlight(self):
        base = get_template("hormozi_observed")
        ov = CaptionStyleOverride(
            fill_gradient=GradientSpec(enabled=True, color1="#FFD93D", color2="#FF4D2E"),
            highlight="#31E981")
        # render_preview takes the EFFECTIVE template (override applied),
        # like the preview endpoint does.
        png = render_preview(
            "What if the Moon vanished tonight? $40,000",
            apply_override(base, ov), ov)
        img = Image.open(BytesIO(png))
        self.assertEqual(img.size, (1080, 1920))
        arr = np.array(img.convert("RGBA"))
        green = (arr[..., 1] > 150) & (arr[..., 0] < 120) & (arr[..., 3] > 128)
        self.assertGreater(int(green.sum()), 200)  # $40,000 highlighted


class BurnIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.outdir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_solid_override_flows_through_ass(self):
        if not FIXTURE_VIDEO.exists():
            self.skipTest("phase1 fixture video missing")
        transcript = json.loads(FIXTURE_TRANSCRIPT.read_text())
        words = [Word(**w) for w in transcript["words"]]
        tr = Transcript(words=words, segments=[
            Segment(id=0, start=0.0, end=transcript["duration"],
                    text=transcript["text"], words=words)])
        style = CaptionStyle(
            template_key="hormozi_observed",
            caption_override=CaptionStyleOverride(
                font_family="Bebas Neue", fill="#FFE500", stroke="#112233",
                stroke_width=7.0, highlight="#31E981", size_scale=1.2),
        )
        out = self.outdir / "solid.mp4"
        burn_in(FIXTURE_VIDEO, tr, out, style=style)
        self.assertTrue(out.exists() and out.stat().st_size > 0)
        ass = out.with_suffix(".ass").read_text()
        self.assertIn("Bebas Neue", ass)
        sidecar = json.loads(out.with_suffix(".caption_style.json").read_text())
        self.assertEqual(sidecar["font"], "Bebas Neue")
        self.assertEqual(sidecar["primary"], "#FFE500")
        self.assertEqual(sidecar["outline"], "#112233")
        self.assertEqual(sidecar["render_path"], "ass")
        self.assertFalse(sidecar["gradient"])

    def test_gradient_override_uses_png_overlay_path(self):
        if not FIXTURE_VIDEO.exists():
            self.skipTest("phase1 fixture video missing")
        transcript = json.loads(FIXTURE_TRANSCRIPT.read_text())
        words = [Word(**w) for w in transcript["words"]]
        tr = Transcript(words=words, segments=[
            Segment(id=0, start=0.0, end=transcript["duration"],
                    text=transcript["text"], words=words)])
        style = CaptionStyle(
            template_key="hormozi_observed",
            caption_override=CaptionStyleOverride(
                fill_gradient=GradientSpec(
                    enabled=True, color1="#FFD93D", color2="#FF4D2E",
                    direction="vertical"),
                highlight="#31E981"),
        )
        out = self.outdir / "gradient.mp4"
        burn_in(FIXTURE_VIDEO, tr, out, style=style)
        self.assertTrue(out.exists() and out.stat().st_size > 0)
        self.assertGreater(probe_duration(out), 3.0)
        self.assertFalse(out.with_suffix(".ass").exists())
        sidecar = json.loads(out.with_suffix(".caption_style.json").read_text())
        self.assertTrue(sidecar["gradient"])
        self.assertEqual(sidecar["render_path"], "gradient_png_overlay")
        self.assertGreater(sidecar["groups"], 0)

    def test_no_override_is_unchanged_default(self):
        style = CaptionStyle(template_key="hormozi_observed")
        self.assertEqual(style.resolve_template().key, "hormozi_observed")
        self.assertEqual(style.resolve_template().primary, "#FFFFFF")


class CaptionStylesApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        with self.sessions() as db:
            db.add(User(id=1, email="one@test.local", password="x", plan="admin"))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="one",
                        access_token="x"))
            db.flush()
            db.add(Agent(id=1, user_id=1, page_id=1, name="one"))
            db.add(AuthSession(token_hash=token_digest("one-token"), user_id=1,
                               expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
            db.commit()
        # Patch every SessionLocal binding the code can reach (same pattern
        # as test_captions.CaptionTestBase) so auth + routes use this
        # in-memory DB instead of the real engine.
        self.patches = [
            unittest.mock.patch("backend.db.session.SessionLocal", self.sessions),
            unittest.mock.patch("backend.captions.service.SessionLocal", self.sessions),
            unittest.mock.patch("backend.api.routes.captions.SessionLocal", self.sessions),
        ]
        for p in self.patches:
            p.start()
        app = FastAPI()

        def _db():
            db = self.sessions()
            try:
                yield db
            finally:
                db.close()

        from backend.db.session import get_db as _session_get_db

        app.dependency_overrides[_session_get_db] = _db
        app.include_router(captions_router, prefix="/captions")
        app.include_router(influencers_router, prefix="/influencers")
        self.client = TestClient(app, raise_server_exceptions=False)
        self.headers = {"Authorization": "Bearer one-token"}

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.client.close()

    def test_fonts_list_includes_bebas(self):
        res = self.client.get("/captions/fonts", headers=self.headers)
        self.assertEqual(res.status_code, 200)
        families = {f["family"] for f in res.json()["fonts"]}
        self.assertIn("Bebas Neue", families)
        self.assertIn("Anton", families)

    def test_add_font_unknown_is_400(self):
        res = self.client.post("/captions/fonts", json={"name": "No Such Font XYZ"},
                               headers=self.headers)
        self.assertEqual(res.status_code, 400)

    def test_style_preview_png(self):
        res = self.client.post(
            "/captions/styles/preview",
            json={"video_template": "zack-d-style",
                  "override": {"fill": "#FFE500", "highlight": "#31E981"}},
            headers=self.headers)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers["content-type"], "image/png")
        img = Image.open(BytesIO(res.content))
        self.assertEqual(img.size, (1080, 1920))

    def test_style_preview_unknown_font_is_400(self):
        res = self.client.post(
            "/captions/styles/preview",
            json={"caption_template": "hormozi_observed",
                  "override": {"font_family": "Nope"}},
            headers=self.headers)
        self.assertEqual(res.status_code, 400)

    def test_influencer_caption_styles_round_trip_and_reset(self):
        patch = self.client.patch(
            "/influencers/1",
            json={"caption_styles": {
                "zack-d-style": {"font_family": "Bebas Neue", "size_scale": 1.2},
                "default": {"highlight": "#FF4D2E"},
            }},
            headers=self.headers)
        self.assertEqual(patch.status_code, 200, patch.text)
        self.assertEqual(
            patch.json()["caption_styles"]["zack-d-style"]["font_family"],
            "Bebas Neue")
        eff = self.client.get("/influencers/1/caption-styles", headers=self.headers)
        self.assertEqual(eff.status_code, 200)
        by_key = {t["key"]: t for t in eff.json()["templates"]}
        self.assertTrue(by_key["zack-d-style"]["overridden"])
        self.assertEqual(by_key["zack-d-style"]["effective"]["font"], "Bebas Neue")
        self.assertTrue(by_key["crayo-style"]["overridden"])  # default entry
        # karaoke_fill's own accent is #31E981 — the default override wins.
        self.assertEqual(by_key["crayo-style"]["effective"]["highlight"], "#FF4D2E")
        # Reset one template: send the dict without that key.
        patch2 = self.client.patch(
            "/influencers/1",
            json={"caption_styles": {"default": {"highlight": "#FF4D2E"}}},
            headers=self.headers)
        self.assertEqual(patch2.status_code, 200)
        eff2 = self.client.get("/influencers/1/caption-styles", headers=self.headers)
        by_key2 = {t["key"]: t for t in eff2.json()["templates"]}
        self.assertTrue(by_key2["zack-d-style"]["overridden"])  # default still applies
        # zack-d-style's caption template is bold_pop (Anton) — the font
        # override is gone with the key, the default highlight stays.
        self.assertEqual(by_key2["zack-d-style"]["effective"]["font"], "Anton")
        self.assertEqual(by_key2["zack-d-style"]["effective"]["highlight"], "#FF4D2E")

    def test_influencer_caption_styles_rejects_unknown_template(self):
        res = self.client.patch(
            "/influencers/1",
            json={"caption_styles": {"not-a-template": {"fill": "#FFFFFF"}}},
            headers=self.headers)
        self.assertEqual(res.status_code, 400)


class DescenderClippingTests(unittest.TestCase):
    """Anton's ascent+descent (1.51x size) overflowed the 1.2x line
    height, clipping the last line's descenders — "$40,000" rendered
    as "$40.000" (comma tail cut). The block must pad for descenders."""

    def test_comma_tail_not_clipped(self):
        import io

        import numpy as np
        from PIL import Image

        from backend.captions.ass_templates import get_template

        template = get_template("bold_pop")  # Anton
        blocks = {}
        for label, word in (("comma", "$40,000"), ("period", "$40.000")):
            block = render_caption_block(
                [word], template, None, keyword_index=0,
                width=1080, height=1920,
            )
            blocks[label] = np.array(
                Image.open(io.BytesIO(block.png_bytes)).convert("RGBA")
            )
        comma, period = blocks["comma"], blocks["period"]
        # Heights can differ by a rounding pixel; compare the overlap.
        h = min(comma.shape[0], period.shape[0])
        w = min(comma.shape[1], period.shape[1])
        comma, period = comma[:h, :w], period[:h, :w]
        # The comma's descender tail lives below the digits' baseline:
        # the bottom rows must differ between comma and period renders.
        # (When clipped, the two were near-identical blocks.)
        bottom = slice(int(comma.shape[0] * 0.8), None)
        diff = np.abs(
            comma[bottom].astype(int) - period[bottom].astype(int)
        ).sum()
        self.assertGreater(diff, 0, "comma tail clipped: renders identical")


if __name__ == "__main__":
    unittest.main()
