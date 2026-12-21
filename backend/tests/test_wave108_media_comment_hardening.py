"""Wave 108: media generation + comment-ignore hardening.

Bugs pinned here:
- Media validation failures (unknown template skill, provider not
  configured, missing render text, bad image count) charged the daily
  image quota even though no provider was ever called. Content
  generation already validates skill+provider pre-quota; media did not.
- SkillInjectionError/ValueError from the media engine escaped the
  /media routes as a bare 500 instead of a clean 400.
- MediaGenerateRequest strings/items were unbounded (16 MiB body of
  render text / list items straight into Pillow + the prompt column).
- A provider returning non-image bytes raised PIL's
  UnidentifiedImageError (500) after an asset row was already
  committed; a storage failure left an orphan asset with no URL, and
  a mid-batch failure left earlier assets behind with no response.
- Single comment ignore overwrote reply_status='replied' with
  'skipped' (bulk ignore already refuses replied comments).
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave108_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import io
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from PIL import Image
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.api.routes import comments as comments_route
from backend.api.routes import media as media_route
from backend.media_engine import engine as media_engine
from backend.media_engine.models import MediaGenerateRequest
from backend.models.agent import Agent
from backend.models.base import Base
from backend.models.comment import Comment
from backend.models.media_asset import MediaAsset
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (10, 20, 30)).save(buf, format="PNG")
    return buf.getvalue()


class _DbBase(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.factory()
        user = User(email="w108@local", password="x")
        self.db.add(user)
        self.db.flush()
        page = Page(user_id=user.id, platform="facebook", page_id="p1",
                    access_token="t")
        self.db.add(page)
        self.db.flush()
        self.agent = Agent(user_id=user.id, page_id=page.id, name="Wave108")
        self.db.add(self.agent)
        self.db.flush()
        self.post = Post(agent_id=self.agent.id, page_id=page.id,
                         content="hello")
        self.db.add(self.post)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def comment(self, status="pending", cid="c1"):
        c = Comment(post_id=self.post.id, comment_id=cid, content="hi",
                    reply_status=status)
        self.db.add(c)
        self.db.commit()
        return c


class CommentIgnoreTests(_DbBase):
    def test_ignore_replied_refused_and_state_kept(self):
        c = self.comment(status="replied")
        with self.assertRaises(HTTPException) as ctx:
            comments_route.ignore_comment(c.id, db=self.db)
        self.assertEqual(ctx.exception.status_code, 409)
        self.db.expire_all()
        self.assertEqual(self.db.get(Comment, c.id).reply_status, "replied")

    def test_ignore_pending_and_idempotent_skipped(self):
        c = self.comment(status="pending")
        self.assertTrue(comments_route.ignore_comment(c.id, db=self.db)["ok"])
        # Second ignore is a no-op success, not an error.
        self.assertTrue(comments_route.ignore_comment(c.id, db=self.db)["ok"])
        self.db.expire_all()
        self.assertEqual(self.db.get(Comment, c.id).reply_status, "skipped")


class MediaRequestBoundsTests(unittest.TestCase):
    def test_oversized_fields_rejected(self):
        base = dict(agent_id=1, kind="quote_image", text="ok")
        for field, value in [
            ("text", "x" * 10001),
            ("title", "x" * 1001),
            ("image_prompt", "x" * 10001),
            ("items", ["x"] * 21),
            ("items", ["x" * 501]),
            ("stability_image_b64", "A" * (12 * 1024 * 1024 + 1)),
            ("stability_strength", 1.5),
            ("stability_cfg_scale", 99.0),
        ]:
            with self.subTest(field=field):
                with self.assertRaises(ValidationError):
                    MediaGenerateRequest(**{**base, field: value})

    def test_normal_request_still_valid(self):
        req = MediaGenerateRequest(
            agent_id=1, kind="list_card", title="Tips",
            items=["one", "two"], text="x" * 500,
            verified=True, stability_seed=3, stability_strength=0.5)
        self.assertEqual(req.items, ["one", "two"])


class MediaRouteErrorMappingTests(_DbBase):
    def _call(self, exc):
        payload = MediaGenerateRequest(agent_id=self.agent.id,
                                       kind="quote_image", text="hi")
        fake = MagicMock()
        fake.generate.side_effect = exc
        fake.generate_many.side_effect = exc
        with patch.object(media_route, "MediaGenerationEngine",
                          return_value=fake):
            return media_route.generate_media(payload, db=self.db)

    def test_value_error_is_400_not_500(self):
        from backend.skill_injection import SkillInjectionError
        for exc in [SkillInjectionError("unknown template"),
                    ValueError("Generation agent not found")]:
            with self.subTest(exc=type(exc).__name__):
                with self.assertRaises(HTTPException) as ctx:
                    self._call(exc)
                self.assertEqual(ctx.exception.status_code, 400)

    def test_http_exception_passes_through(self):
        # Quota 429 from reserve_generation must not be flattened to 400.
        with self.assertRaises(HTTPException) as ctx:
            self._call(HTTPException(429, "Daily image generation quota "
                                           "exhausted (25/25 used)."))
        self.assertEqual(ctx.exception.status_code, 429)


class MediaQuotaPrevalidationTests(unittest.TestCase):
    """Validation failures must not reserve (charge) image quota."""

    def _engine(self):
        eng = media_engine.MediaGenerationEngine.__new__(
            media_engine.MediaGenerationEngine)
        eng._storage = MagicMock()
        eng._renderer = MagicMock()
        eng._openai = None
        eng._gemini = None
        eng._imagen = None
        eng._stability = None
        eng._sd = None
        return eng

    def _run(self, req):
        eng = self._engine()
        reserve = MagicMock(return_value="tok")

        @contextmanager
        def slot(_uid):
            yield

        fake_db = MagicMock()
        fake_db.get.return_value = SimpleNamespace(user_id=7)
        fake_db.__enter__ = MagicMock(return_value=fake_db)
        fake_db.__exit__ = MagicMock(return_value=False)
        with patch.object(media_engine, "SessionLocal",
                          return_value=fake_db), \
                patch("backend.security.quotas.reserve_generation", reserve), \
                patch("backend.security.quotas.generation_slot", slot):
            with self.assertRaises((RuntimeError, ValueError)):
                eng.generate_many(req)
        return reserve

    def test_provider_not_configured_does_not_charge(self):
        reserve = self._run(MediaGenerateRequest(
            agent_id=1, kind="quote_image", text="hi", provider="openai"))
        reserve.assert_not_called()

    def test_missing_render_text_does_not_charge(self):
        reserve = self._run(MediaGenerateRequest(
            agent_id=1, kind="quote_image", provider="render"))
        reserve.assert_not_called()

    def test_bad_image_count_does_not_charge(self):
        reserve = self._run(MediaGenerateRequest(
            agent_id=1, kind="meme", provider="render",
            number_of_images=2))
        reserve.assert_not_called()

    def test_unknown_template_does_not_charge(self):
        eng_req = MediaGenerateRequest(
            agent_id=1, kind="quote_image", text="hi", provider="openai",
            template="no-such-template-wave108")
        reserve = self._run(eng_req)
        reserve.assert_not_called()


class MediaSaveAtomicityTests(_DbBase):
    def _engine_with_provider(self, payloads):
        eng = media_engine.MediaGenerationEngine.__new__(
            media_engine.MediaGenerationEngine)
        eng._storage = MagicMock()
        eng._storage.put_png.side_effect = (
            lambda key, png_bytes: f"/media/{key}")
        eng._renderer = MagicMock()
        eng._gemini = None
        eng._stability = None
        eng._sd = None
        eng._imagen = MagicMock()
        eng._imagen._model = "imagen-4.0-generate-001"
        eng._imagen.generate.return_value = payloads
        eng._openai = MagicMock()
        eng._openai.generate.return_value = payloads[0]
        return eng

    def _req(self, **kw):
        return MediaGenerateRequest(agent_id=self.agent.id,
                                    kind="quote_image", text="hi", **kw)

    def test_non_image_bytes_clean_error_no_orphan_asset(self):
        eng = self._engine_with_provider([b"not an image"])
        with patch.object(media_engine, "SessionLocal", self.factory):
            with self.assertRaises(RuntimeError):
                eng._generate_many(self._req(provider="openai"))
        self.assertEqual(self.db.query(MediaAsset).count(), 0)

    def test_storage_failure_leaves_no_orphan_asset(self):
        eng = self._engine_with_provider([_png_bytes()])
        eng._storage.put_png.side_effect = RuntimeError("disk full")
        with patch.object(media_engine, "SessionLocal", self.factory):
            with self.assertRaises(RuntimeError):
                eng._generate_many(self._req(provider="openai"))
        self.assertEqual(self.db.query(MediaAsset).count(), 0)

    def test_mid_batch_failure_rolls_back_earlier_assets(self):
        eng = self._engine_with_provider([_png_bytes(), b"junk"])
        with patch.object(media_engine, "SessionLocal", self.factory):
            with self.assertRaises(RuntimeError):
                eng._generate_many(self._req(provider="imagen",
                                             number_of_images=2))
        self.assertEqual(self.db.query(MediaAsset).count(), 0)
        # Encode-first: nothing was ever stored for this batch.
        eng._storage.put_png.assert_not_called()

    def test_storage_failure_on_second_rolls_back_first(self):
        eng = self._engine_with_provider([_png_bytes(), _png_bytes()])
        calls = {"n": 0}

        def flaky_put(key, png_bytes):
            calls["n"] += 1
            if calls["n"] == 2:
                raise RuntimeError("disk full")
            return f"/media/{key}"

        eng._storage.put_png.side_effect = flaky_put
        with patch.object(media_engine, "SessionLocal", self.factory):
            with self.assertRaises(RuntimeError):
                eng._generate_many(self._req(provider="imagen",
                                             number_of_images=2))
        self.assertEqual(self.db.query(MediaAsset).count(), 0)
        # Both keys (stored first + attempted second) are cleaned up.
        self.assertEqual(eng._storage.delete.call_count, 2)

    def test_happy_path_still_saves(self):
        eng = self._engine_with_provider([_png_bytes(), _png_bytes()])
        with patch.object(media_engine, "SessionLocal", self.factory):
            out = eng._generate_many(self._req(provider="imagen",
                                               number_of_images=2))
        self.assertEqual(len(out), 2)
        self.assertEqual(self.db.query(MediaAsset).count(), 2)
        self.assertTrue(all(a.storage_url for a in
                            self.db.query(MediaAsset).all()))


if __name__ == "__main__":
    unittest.main()
