"""Wave 4 motion completion: last four templates, honest supplies.

colored-pencil + storyboard-film auto-render from gateway art
(user_id wired, AI storyboard label burned in); product-video +
raw_footage_topic_video auto-render only from the user's uploaded
media pools and stay out of rotation (upload reason + CTA) until
the pool is ready. AI art never stands in for product/footage.

Fake gateway supplier / fake storage throughout; raw assembly and
pool validation use real ffmpeg on tiny fixture clips.
"""
from __future__ import annotations

import io
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from backend.video_pipeline import motion_design as md

BEATS = [
    "Small steps every day beat big plans someday.",
    "Show up again tomorrow and the path gets clearer.",
    "Start today with the smallest honest step.",
]


def _png_bytes(size=(720, 1280), color=(13, 33, 23)):
    from PIL import Image, ImageDraw

    img = Image.new("RGB", size, color)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([80, 200, size[0] - 80, 700], radius=40,
                           fill=(237, 191, 63))
    draw.rectangle([80, 780, size[0] - 80, 860], fill=(244, 240, 229))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _fake_supplier_factory(calls):
    def supply(prompt, dest):
        calls.append(prompt)
        Path(dest).write_bytes(_png_bytes(color=(90, 120, 160)))
        return dest

    return supply


class _FakeStorage:
    def __init__(self):
        self.blobs = {}

    def put_bytes(self, *, key, data, content_type):
        self.blobs[key] = (data, content_type)
        return f"/media-files/{key}"

    def get_bytes(self, *, key):
        return self.blobs.get(key)

    def delete(self, *, key):
        self.blobs.pop(key, None)


def _make_clip(path: Path, color: str, seconds: int = 7):
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
         "-i", f"color=c={color}:s=360x640:r=30:d={seconds}",
         "-c:v", "libx264", "-preset", "ultrafast",
         "-pix_fmt", "yuv420p", str(path)],
        check=True, capture_output=True, timeout=120)
    return path


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
class GatewayArtBuilderTests(unittest.TestCase):
    def test_colored_pencil_dispatch_via_build_motion_script_html(self):
        calls = []
        with tempfile.TemporaryDirectory() as tmp:
            result = md.build_motion_script_html(
                "colored-pencil", BEATS, tmp, title="Small Steps",
                user_id=42,
                image_supplier=_fake_supplier_factory(calls))
            self.assertEqual(result["key"], "colored-pencil")
            self.assertEqual(result["scenes"], 3)
            self.assertEqual(len(calls), 3)
            html = Path(result["index_html"]).read_text(
                encoding="utf-8")
            self.assertIn("beat1.png", html)

    def test_storyboard_panels_labeled_ai_storyboard(self):
        calls = []
        with tempfile.TemporaryDirectory() as tmp:
            result = md.build_motion_script_html(
                "storyboard-film", BEATS, tmp, title="Small Steps",
                user_id=42,
                image_supplier=_fake_supplier_factory(calls))
            self.assertEqual(result["ai_label"], "AI STORYBOARD")
            self.assertEqual(result["scenes"], 3)
            self.assertTrue(all("no text" in p for p in calls))
            html = Path(result["index_html"]).read_text(
                encoding="utf-8")
            self.assertIn("panel1.png", html)
            # Regression (wave-4 frame QA): vendored Film bakes
            # layer opacity 0 after shot 1 -> black frames. Layers
            # must be opaque; the shot div controls visibility.
            self.assertNotIn(
                'data-layer="bg" '
                'style="position:absolute;inset:0;opacity:0;"',
                html)
            # Label is burned into the panel pixels, not just HTML:
            # the panel is a full 1080x1920 frame.
            from PIL import Image

            panel = Path(result["work_dir"]) / "panel1.png"
            with Image.open(panel) as img:
                self.assertEqual(img.size, (1080, 1920))

    def test_storyboard_supplier_failure_no_fallback(self):
        def boom(prompt, dest):
            raise RuntimeError("gateway down")

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(md.MotionDesignError) as ctx:
                md.build_storyboard_gateway_html(
                    BEATS, tmp, image_supplier=boom)
            self.assertIn("refusing to substitute",
                          str(ctx.exception))

    def test_gateway_supplier_carries_user_id_and_purpose(self):
        seen = {}

        def fake_enqueue(db, *, kind, prompt, params, user_id):
            seen.update(kind=kind, params=params, user_id=user_id)
            return SimpleNamespace(id="req-1")

        def fake_wait(db, *, request_id, timeout_s=None):
            return SimpleNamespace(
                media_url="/media-files/gateway/image/req-1.png")

        storage = _FakeStorage()
        storage.blobs["gateway/image/req-1.png"] = (
            _png_bytes(), "image/png")
        fake_db = MagicMock()
        with patch("backend.db.session.SessionLocal",
                   return_value=fake_db), \
                patch("backend.gateway.service.enqueue", fake_enqueue), \
                patch("backend.gateway.service.wait_for_result",
                      fake_wait), \
                patch("backend.media_engine.storage.get_media_storage",
                      return_value=storage):
            supplier = md.gateway_image_supplier(
                user_id=99, purpose="storyboard-film")
            with tempfile.TemporaryDirectory() as tmp:
                dest = Path(tmp) / "panel.png"
                out = supplier("a prompt", dest)
                self.assertTrue(out.is_file())
                self.assertGreater(out.stat().st_size, 0)
        self.assertEqual(seen["user_id"], 99)
        self.assertEqual(seen["kind"], "image")
        self.assertEqual(seen["params"]["purpose"], "storyboard-film")
        self.assertEqual(seen["params"]["aspect_ratio"], "9:16")


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
class PoolBuilderTests(unittest.TestCase):
    def test_product_builds_from_pool_images_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            shot = Path(tmp) / "lobby.png"
            shot.write_bytes(_png_bytes())
            result = md.build_motion_script_html(
                "product-video", BEATS, Path(tmp) / "out",
                title="Domino Club", pool_media=[shot],
                pool_labels=["Lobby screen"])
            self.assertEqual(result["media_source"],
                             "user-product-pool")
            html = Path(result["index_html"]).read_text(
                encoding="utf-8")
            self.assertIn("product1.png", html)
            self.assertIn("DOMINO CLUB", html)
            # Shipped Domino example assets never leak in.
            self.assertNotIn("hero-viewport", html)

    def test_product_empty_pool_upload_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(md.MotionDesignError) as ctx:
                md.build_motion_script_html(
                    "product-video", BEATS, tmp, pool_media=[])
            message = str(ctx.exception)
            self.assertIn("product media pool", message)
            self.assertIn("never substituted", message)

    def test_raw_assembles_two_pool_clips(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = _make_clip(Path(tmp) / "a.mp4", "red")
            b = _make_clip(Path(tmp) / "b.mp4", "blue")
            result = md.build_motion_script_html(
                "raw_footage_topic_video", BEATS, Path(tmp) / "out",
                title="Then And Now", pool_media=[a, b],
                pool_labels=["Then", "Now"])
            self.assertEqual(result["media_source"],
                             "user-footage-pool")
            self.assertIsNone(result["audio"])
            video = Path(result["video_path"])
            self.assertTrue(video.is_file())
            info = md._probe_video(video)
            self.assertGreater(info["duration"], 5)

    def test_raw_one_clip_is_not_enough(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = _make_clip(Path(tmp) / "a.mp4", "red")
            with self.assertRaises(md.MotionDesignError) as ctx:
                md.build_motion_script_html(
                    "raw_footage_topic_video", BEATS,
                    Path(tmp) / "out", pool_media=[a])
            self.assertIn("at least 2", str(ctx.exception))


class RotationEligibilityTests(unittest.TestCase):
    def test_pool_templates_wait_for_uploads(self):
        from backend.orchestrator.motion_video import (
            choose_template_for_slot,
            selected_motion_video,
            supported_motion_ids,
            unsupported_motion_selected,
        )

        empty = {"product": 0, "footage": 0}
        ready = {"product": 1, "footage": 2}
        self.assertIn("colored-pencil", supported_motion_ids(empty))
        self.assertIn("storyboard-film", supported_motion_ids(empty))
        self.assertNotIn("product-video", supported_motion_ids(empty))
        self.assertNotIn("raw_footage_topic_video",
                         supported_motion_ids(empty))
        self.assertIn("product-video", supported_motion_ids(ready))
        self.assertIn("raw_footage_topic_video",
                      supported_motion_ids(ready))
        # Unknown counts never assume uploads exist.
        self.assertNotIn("product-video", supported_motion_ids(None))
        self.assertEqual(
            unsupported_motion_selected(
                ["product-video", "colored-pencil"], empty),
            ["product-video"])
        self.assertEqual(
            unsupported_motion_selected(["product-video"], ready), [])
        self.assertEqual(
            selected_motion_video(["raw_footage_topic_video"], empty),
            [])
        self.assertEqual(
            selected_motion_video(["raw_footage_topic_video"], ready),
            [("motion", "raw_footage_topic_video")])
        base = dict(agent_id=1, page_id=2,
                    slot_iso="2026-12-19T00:00:00+00:00")
        self.assertIsNone(choose_template_for_slot(
            ["product-video"], pool_counts=empty, **base))
        self.assertEqual(
            choose_template_for_slot(
                ["product-video"], pool_counts=ready, **base),
            ("motion", "product-video"))

    def test_picker_annotates_pool_readiness(self):
        from backend.template_catalog import picker_families

        families = {f["id"]: f["templates"] for f in picker_families(
            {"product": 0, "footage": 3})}
        motion = {t["id"]: t for t in families["motion"]}
        self.assertFalse(motion["product-video"]["autonomous"])
        self.assertEqual(motion["product-video"]["pool_kind"],
                         "product")
        self.assertEqual(motion["product-video"]["pool_count"], 0)
        self.assertIn("upload", motion["product-video"]
                      ["autonomous_note"])
        self.assertTrue(
            motion["raw_footage_topic_video"]["autonomous"])
        self.assertTrue(motion["colored-pencil"]["autonomous"])
        self.assertEqual(motion["colored-pencil"]["autonomous_mode"],
                         "gateway-art")
        self.assertTrue(motion["storyboard-film"]["autonomous"])


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
class MediaPoolServiceTests(unittest.TestCase):
    def setUp(self):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        import backend.models  # noqa: F401
        from backend.models.base import Base
        from backend.models.user import User

        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(
            bind=self.engine, expire_on_commit=False)()
        self.owner = User(email="owner@local", password="x" * 12)
        self.other = User(email="other@local", password="x" * 12)
        self.db.add_all([self.owner, self.other])
        self.db.commit()
        self.storage = _FakeStorage()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_product_upload_list_count_delete_ownership(self):
        from backend import media_pools

        item = media_pools.add_pool_item(
            self.db, user_id=self.owner.id, kind="product",
            filename="lobby.png", data=_png_bytes(),
            label="Lobby", storage=self.storage)
        self.assertEqual(item.width, 720)
        self.assertTrue(item.storage_key.startswith(
            f"manual_uploads/user_{self.owner.id}/media-pools/"))
        self.assertEqual(
            media_pools.pool_counts(self.db, self.owner.id),
            {"product": 1, "footage": 0})
        self.assertEqual(
            media_pools.pool_counts(self.db, self.other.id),
            {"product": 0, "footage": 0})
        # Another user cannot delete (or see) it.
        self.assertFalse(media_pools.delete_pool_item(
            self.db, user_id=self.other.id, kind="product",
            item_id=item.id, storage=self.storage))
        self.assertEqual(
            len(media_pools.list_pool_items(self.db, self.other.id)),
            0)
        self.assertTrue(media_pools.delete_pool_item(
            self.db, user_id=self.owner.id, kind="product",
            item_id=item.id, storage=self.storage))
        self.assertEqual(self.storage.blobs, {})

    def test_validation_rejects_fakes(self):
        from backend import media_pools

        with self.assertRaises(media_pools.MediaPoolError):
            media_pools.add_pool_item(
                self.db, user_id=self.owner.id, kind="product",
                filename="fake.png", data=b"not an image",
                storage=self.storage)
        with self.assertRaises(media_pools.MediaPoolError):
            media_pools.add_pool_item(
                self.db, user_id=self.owner.id, kind="footage",
                filename="clip.png", data=_png_bytes(),
                storage=self.storage)
        with self.assertRaises(media_pools.MediaPoolError):
            media_pools.add_pool_item(
                self.db, user_id=self.owner.id, kind="footage",
                filename="clip.mp4", data=b"not a video",
                storage=self.storage)

    def test_footage_upload_pick_lru_and_materialize(self):
        from backend import media_pools

        with tempfile.TemporaryDirectory() as tmp:
            clip = _make_clip(Path(tmp) / "street.mp4", "green")
            data = clip.read_bytes()
            # Distinct bytes: identical uploads dedupe to one item
            # (wave 99), so LRU rotation needs two real clips.
            clip2 = _make_clip(Path(tmp) / "street2.mp4", "blue")
            data2 = clip2.read_bytes()
        first = media_pools.add_pool_item(
            self.db, user_id=self.owner.id, kind="footage",
            filename="street.mp4", data=data, label="Street",
            storage=self.storage)
        second = media_pools.add_pool_item(
            self.db, user_id=self.owner.id, kind="footage",
            filename="street2.mp4", data=data2, label="Street 2",
            storage=self.storage)
        self.assertAlmostEqual(first.duration_seconds, 7, delta=0.6)
        picked = media_pools.pick_pool_items(
            self.db, user_id=self.owner.id, kind="footage", limit=2)
        self.assertEqual([i.id for i in picked],
                         [first.id, second.id])
        media_pools.mark_pool_items_used(self.db, [first])
        picked = media_pools.pick_pool_items(
            self.db, user_id=self.owner.id, kind="footage", limit=2)
        self.assertEqual(picked[0].id, second.id)  # LRU rotation
        with tempfile.TemporaryDirectory() as tmp:
            paths = media_pools.materialize_pool_items(
                picked, tmp, storage=self.storage)
            self.assertTrue(all(p.is_file() for p in paths))

    def test_api_routes_upload_list_delete(self):
        import asyncio

        from fastapi import UploadFile

        from backend.api.routes import media_pools as routes

        request = SimpleNamespace(
            state=SimpleNamespace(user=self.owner))
        upload = UploadFile(
            filename="lobby.png", file=io.BytesIO(_png_bytes()))
        with patch("backend.media_engine.storage.get_media_storage",
                   return_value=self.storage):
            result = asyncio.run(routes.upload_pool_item(
                "product", request, file=upload, label="Lobby",
                db=self.db))
            self.assertTrue(result["pools"]["product"]["ready"])
            item_id = result["item"]["id"]
            listed = routes.get_media_pools(request, db=self.db)
            self.assertEqual(
                listed["pools"]["product"]["count"], 1)
            deleted = routes.delete_pool_item(
                "product", item_id, request, db=self.db)
            self.assertEqual(
                deleted["pools"]["product"]["count"], 0)


class MotionRenderDispatchTests(unittest.TestCase):
    def _agent(self):
        return SimpleNamespace(
            id=5, user_id=99, tone="bold", writing_style="",
            guardrails={})

    def test_colored_pencil_render_passes_owner_user_id(self):
        from backend.orchestrator.motion_video import default_renderer

        import os, tempfile as _tf
        fd, video = _tf.mkstemp(suffix=".mp4")
        os.write(fd, b"fake"); os.close(fd)
        self.addCleanup(lambda: os.path.exists(video) and os.unlink(video))
        engine = MagicMock()
        engine.generate.return_value = SimpleNamespace(output={
            "hook": "Small steps.", "beats": BEATS,
            "call_to_action": "Start today.", "caption": "cap"})
        with patch(
                "backend.content_engine.engine."
                "ContentGenerationEngine", return_value=engine), \
                patch("backend.orchestrator.judge.score_draft",
                      return_value={"score": 90, "passed": True}), \
                patch("backend.security.quotas.reserve_generation"), \
                patch("backend.video_pipeline.motion_design."
                      "render_motion_script",
                      return_value={"video_path": video}
                      ) as render, \
                patch("backend.video_pipeline.visuals."
                      "analyze_video_visuals",
                      return_value={"passed": True,
                                    "visual_layer": "art",
                                    "frames": [], "reasons": []}):
            outcome = default_renderer(
                self._agent(), "small steps", "motion",
                "colored-pencil", db=MagicMock())
        self.assertEqual(outcome.status, "rendered")
        self.assertEqual(render.call_args.kwargs["user_id"], 99)

    def test_product_empty_pool_fails_before_script_and_quota(self):
        from backend.orchestrator.motion_video import render_slot

        with patch("backend.security.quotas.reserve_generation") as q, \
                patch("backend.content_engine.engine."
                      "ContentGenerationEngine") as engine_cls:
            outcome = render_slot(
                db=MagicMock(), agent=self._agent(), topic="t",
                family="motion", template_key="product-video")
        self.assertEqual(outcome.status, "render_failed")
        self.assertIn("product media pool", outcome.error)
        q.assert_not_called()
        engine_cls.assert_not_called()


if __name__ == "__main__":
    unittest.main()
