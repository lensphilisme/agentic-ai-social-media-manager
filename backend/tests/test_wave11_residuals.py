"""Wave 11 child A residuals (local only, no push/posting).

1. Manual invalid/huge URL -> 422 (scheme/host/length, no 500/hang).
2. Pydantic bool-as-int: JSON true/false rejected for numeric fields
   (ids/counts/limits, list items, int Literals) without breaking
   legit clients (numbers and numeric strings still parse).
3. Batch-param caps generalized beyond the gateway (bulk ids, carousel
   slides/ideas, RSS/seed/bulk-delete, engagement bulk-schedule,
   caption-ab has no batch param — fixed variant count, pinned here).
4. Gateway claim fairness window: a flood cannot push a waiting user
   out of the claim scan or starve them beyond the window.
5. x_post body font floor: shrink-to-fit stops at 28px, overflow copy
   truncates with a visible ellipsis instead.
6. Calendar past-move guard (server 422, plain) + undo move-back with
   revision CAS (the frontend Undo button drives exactly this).
"""
from __future__ import annotations

import os
import unittest
import uuid
from datetime import datetime, timedelta, timezone

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave11_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

HUGE_URL = "https://example.com/" + "a" * 3000
BAD_URLS = [
    "javascript:alert(1)",
    "data:text/html;base64,PHNjcmlwdD5hbGVydCgxKTwvc2NyaXB0Pg==",
    "file:///etc/passwd",
    "//example.com/protocol-relative",
    "example.com/no-scheme",
    "https://",
    "https://nodot/path",
    "https://user:pass@example.com/",
    "https://example.com:99999/",
    "https://exa mple.com/",
    "https://example.com\\@evil.example/",
    HUGE_URL,
    "",
]


class ManualUrlTests(unittest.TestCase):
    def test_link_and_screenshot_urls_validated(self):
        from backend.api.routes.manual import LinkDraftRequest, ScreenshotRepostRequest

        for url in BAD_URLS:
            with self.assertRaises(ValidationError, msg=url[:60]):
                LinkDraftRequest(agent_id=1, url=url)
            with self.assertRaises(ValidationError, msg=url[:60]):
                ScreenshotRepostRequest(agent_id=1, url=url, caption="hi")
        ok = LinkDraftRequest(agent_id=1, url="https://example.com/a?b=1")
        self.assertEqual(ok.url, "https://example.com/a?b=1")

    def test_optional_url_fields_validated_blank_is_omitted(self):
        from backend.api.routes.manual import (
            AiVideoJobRequest, AiVideoRequest, LongToShortsRequest,
        )

        for cls in (AiVideoRequest, AiVideoJobRequest):
            with self.assertRaises(ValidationError):
                cls(agent_id=1, url=HUGE_URL)
            self.assertIsNone(cls(agent_id=1, url="").url)
            self.assertIsNone(cls(agent_id=1).url)
        with self.assertRaises(ValidationError):
            LongToShortsRequest(source_url="ftp://example.com/v.mp4")
        self.assertIsNone(LongToShortsRequest(source_url="").source_url)

    def test_media_url_fields_validated(self):
        from backend.api.routes.manual import ManualPostRequest
        from backend.api.schemas.post import PostCreateRequest, PostUpdateRequest

        for bad in ("javascript:alert(1)", "data:image/png;base64,xx",
                    "/etc/passwd", "../secret.png", HUGE_URL):
            with self.assertRaises(ValidationError, msg=bad[:60]):
                ManualPostRequest(agent_id=1, text="x", media_url=bad)
            with self.assertRaises(ValidationError, msg=bad[:60]):
                ManualPostRequest(agent_id=1, text="x", media_urls=[bad])
            with self.assertRaises(ValidationError, msg=bad[:60]):
                PostCreateRequest(agent_id=1, page_id=1, content="x", media_url=bad)
            with self.assertRaises(ValidationError, msg=bad[:60]):
                PostUpdateRequest(media_urls=[bad])
        # Upload/template paths and real https media still work.
        ok = ManualPostRequest(
            agent_id=1, text="x",
            media_url="/media-files/manual_uploads/user_1/abc-photo.png",
            media_urls=["https://cdn.example.com/a.png"])
        self.assertTrue(ok.media_url.startswith("/media-files/"))
        self.assertIsNone(ManualPostRequest(agent_id=1, text="x", media_url="").media_url)

    def test_invalid_manual_url_is_422_not_500(self):
        from unittest.mock import patch

        from fastapi.testclient import TestClient

        from backend.api.main import create_app
        from backend.models.auth_session import AuthSession
        from backend.models.base import Base
        from backend.models.user import User
        from backend.security.auth import token_digest

        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        sessions = sessionmaker(engine, autoflush=False)
        for target in ("backend.db.session.SessionLocal",
                       "backend.api.routes.auth.SessionLocal"):
            patcher = patch(target, sessions)
            patcher.start()
            self.addCleanup(patcher.stop)
        with sessions() as db:
            db.add(User(id=1, email="w11u@example.test", password="x",
                        timezone="UTC", daily_text_limit=10,
                        daily_image_limit=4))
            db.add(AuthSession(
                user_id=1, token_hash=token_digest("w11u"),
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
            db.commit()
        client = TestClient(create_app(), raise_server_exceptions=False)
        self.addCleanup(client.close)
        headers = {"Authorization": "Bearer w11u"}
        for path, payload in (
            ("/manual/link", {"agent_id": 1, "url": HUGE_URL}),
            ("/manual/link", {"agent_id": 1, "url": "javascript:alert(1)"}),
            ("/manual/typed", {"agent_id": 1, "text": "x", "media_url": HUGE_URL}),
            ("/manual/ai-video", {"agent_id": 1, "url": "file:///etc/passwd"}),
            ("/manual/carousel", {"agent_id": 1, "topic": "t",
                                  "slides": [{"heading": "h"}] * 11}),
        ):
            r = client.post(path, json=payload, headers=headers)
            self.assertEqual(r.status_code, 422, (path, r.text[:200]))


class BoolAsIntTests(unittest.TestCase):
    def test_bool_rejected_for_ids_counts_limits(self):
        from backend.api.routes.account import SettingsRequest
        from backend.api.routes.manual import CarouselAiWriteRequest, ManualPostRequest
        from backend.api.routes.posts_bulk import BulkRequest
        from backend.api.schemas.engagement_task import EngagementBulkActionRequest

        cases = [
            lambda: ManualPostRequest(agent_id=True, text="x"),
            lambda: ManualPostRequest(agent_id=1, text="x", page_ids=[1, True]),
            lambda: CarouselAiWriteRequest(agent_id=1, topic="t", count=False),
            lambda: BulkRequest(action="approve", ids=[True]),
            lambda: BulkRequest(action="schedule", ids=[1], stagger_minutes=True),
            lambda: EngagementBulkActionRequest(task_ids=[1], action="priority",
                                                priority=True),  # Literal[0..3]
            lambda: SettingsRequest(timezone='UTC', daily_text_limit=True, daily_image_limit=4),
        ]
        for make in cases:
            with self.assertRaises(ValidationError):
                make()

    def test_bool_rejected_for_float_and_nested_override(self):
        from backend.captions.style_override import CaptionStyleOverride

        with self.assertRaises(ValidationError):
            CaptionStyleOverride(size_scale=True)
        self.assertEqual(CaptionStyleOverride(size_scale=1.5).size_scale, 1.5)

    def test_legit_clients_unaffected(self):
        from backend.api.routes.manual import ManualPostRequest

        self.assertEqual(ManualPostRequest(agent_id=5, text="x").agent_id, 5)
        # Lax numeric-string conversion is preserved (only bool is new).
        self.assertEqual(ManualPostRequest(agent_id="5", text="x").agent_id, 5)
        ok = ManualPostRequest(agent_id=1, text="x", publish_now=True,
                               story_share=False, page_ids=[1, 2])
        self.assertTrue(ok.publish_now)
        self.assertFalse(ok.story_share)

    def test_gateway_batch_bool_count_rejected(self):
        from backend.gateway.service import GatewayValidationError, validate_batch_params

        with self.assertRaises(GatewayValidationError):
            validate_batch_params("image", {"number_of_images": True})
        validate_batch_params("image", {"number_of_images": 4})  # at cap: fine


class BatchCapTests(unittest.TestCase):
    def test_caps_enforced(self):
        from backend.api.routes.ideas import IdeaRequest
        from backend.api.routes.integrations import PostizScheduleRequest, XPostRequest
        from backend.api.routes.manual import (
            CarouselDraftUpdate, CarouselPublishDraftRequest, CarouselRequest,
            ManualPostRequest,
        )
        from backend.api.schemas.engagement_task import EngagementBulkScheduleRequest
        from backend.api.schemas.influencer import InfluencerCreateRequest
        from backend.api.schemas.topic import BulkDeleteTopicsRequest, SeedTopicsRequest

        slide = {"heading": "h", "body": "b"}
        cases = [
            lambda: ManualPostRequest(agent_id=1, text="x", page_ids=list(range(101))),
            lambda: ManualPostRequest(agent_id=1, text="x",
                                      media_urls=["/media-files/a.png"] * 11),
            lambda: CarouselRequest(agent_id=1, topic="t", slides=[slide] * 11),
            lambda: CarouselRequest(agent_id=1, topic="t", ideas=["i"] * 11),
            lambda: CarouselDraftUpdate(slides=[slide] * 11),
            lambda: CarouselPublishDraftRequest(agent_id=1, post_ids=list(range(101))),
            lambda: SeedTopicsRequest(agent_id=1, topics=["t"] * 101),
            lambda: BulkDeleteTopicsRequest(agent_id=1, topic_ids=list(range(101))),
            lambda: EngagementBulkScheduleRequest(
                user_id=1, agent_id=1,
                target_urls=["https://example.com/"] * 101),
            lambda: IdeaRequest(title="t", tags=["x"] * 21),
            lambda: XPostRequest(text="hi", media_paths=["/a.png"] * 5),
            lambda: PostizScheduleRequest(integration_id="1", value=[{}] * 11),
            lambda: InfluencerCreateRequest(user_id=1, name="n",
                                            page_ids=list(range(101))),
            lambda: InfluencerCreateRequest(
                user_id=1, name="n", page_ids=[1],
                preferred_templates=["t"] * 101),
        ]
        for make in cases:
            with self.assertRaises(ValidationError):
                make()

    def test_at_cap_still_works(self):
        from backend.api.routes.manual import CarouselRequest, ManualPostRequest
        from backend.api.schemas.topic import BulkRssSourcesRequest

        slide = {"heading": "h", "body": "b"}
        CarouselRequest(agent_id=1, topic="t", slides=[slide] * 10)
        ManualPostRequest(agent_id=1, text="x",
                          media_urls=["/media-files/a.png"] * 10)
        BulkRssSourcesRequest(agent_id=1, urls=["https://example.com/feed"] * 100)

    def test_caption_ab_has_no_batch_param_fixed_variants(self):
        from backend.api.routes.workspace import CaptionABRequest
        from backend.caption_ab import generate_caption_variants

        self.assertNotIn("count", CaptionABRequest.model_fields)
        variants = generate_caption_variants(
            "A perfectly good caption about morning routines and coffee.")
        self.assertLessEqual(len(variants), 4)


class GatewayFairnessWindowTests(unittest.TestCase):
    def setUp(self):
        from backend.models.base import Base
        from backend.models.gateway_request import GatewayRequest  # noqa: F401

        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False)
        self.db = self.Session()
        self.addCleanup(self.db.close)
        self.now = datetime.now(timezone.utc)

    def _row(self, user_id, *, age_s, status="pending", claimed_age_s=None):
        from backend.models.gateway_request import GatewayRequest

        row = GatewayRequest(
            id=str(uuid.uuid4()), kind="text", status=status, user_id=user_id,
            prompt_json={"p": "x"}, params_json={},
            created_at=self.now - timedelta(seconds=age_s),
            claimed_at=(self.now - timedelta(seconds=claimed_age_s)
                        if claimed_age_s is not None else None),
            expires_at=self.now + timedelta(hours=1),
        )
        self.db.add(row)
        self.db.commit()
        return row

    def test_fair_order_window_bounds_flood(self):
        from backend.gateway.service import FAIRNESS_WINDOW, fair_order

        t0 = self.now
        pending = [(f"a{i}", 1, t0 + timedelta(seconds=i)) for i in range(50)]
        pending.append(("victim", 2, t0 + timedelta(seconds=100)))
        order = fair_order(pending)
        # Victim is second (after the flooder's first), never behind the
        # flooder's overflow rows however deep the flood is.
        self.assertEqual(order[0], "a0")
        self.assertEqual(order[1], "victim")
        self.assertEqual(len(order), 51)
        # Base level is capped at the window: a user with 100 in flight
        # is level FAIRNESS_WINDOW, not level 100.
        order = fair_order(
            [("a0", 1, t0), ("b0", 2, t0 + timedelta(seconds=1))],
            {1: 100, 2: FAIRNESS_WINDOW})
        self.assertEqual(order, ["a0", "b0"])  # tie at cap -> oldest first

    def test_claim_scan_cannot_be_flooded_out(self):
        from backend.gateway import service

        # 600 older flood rows: under the old oldest-500 scan the
        # victim was never even a candidate.
        for i in range(600):
            self._row(1, age_s=10000 - i)
        victim = self._row(2, age_s=1)
        claimed = service.claim(self.db, limit=5)
        self.assertIn(victim.id, [r.id for r in claimed])

    def test_recently_claimed_flooder_yields_to_waiting_user(self):
        from backend.gateway import service

        # Flooder was just served 4 times (done, claimed seconds ago)
        # and has older pending rows; the waiting user goes first.
        for i in range(4):
            self._row(1, age_s=300 - i, status="done", claimed_age_s=30 - i)
        self._row(1, age_s=200)
        victim = self._row(2, age_s=10)
        claimed = service.claim(self.db, limit=1)
        self.assertEqual([r.id for r in claimed], [victim.id])

    def test_single_user_still_fills_claim(self):
        from backend.gateway import service

        rows = [self._row(1, age_s=100 - i) for i in range(10)]
        claimed = service.claim(self.db, limit=10)
        self.assertEqual([r.id for r in claimed], [r.id for r in rows])


class XPostFontFloorTests(unittest.TestCase):
    def test_floor_constant_and_truncation(self):
        from PIL import Image, ImageDraw

        from backend.media_engine.providers.phase2_templates import (
            X_POST_BODY_MIN_FONT, _fit_block, _text_height, _truncate_lines,
        )

        self.assertEqual(X_POST_BODY_MIN_FONT, 28)
        img = Image.new("RGB", (1200, 675), (0, 0, 0))
        draw = ImageDraw.Draw(img)
        long_text = " ".join(
            ["readability matters more than squeezing in every word"] * 40)
        font, lines = _fit_block(draw, long_text, "sans", 32, 1080, 400,
                                 min_size=X_POST_BODY_MIN_FONT)
        self.assertGreaterEqual(font.size, X_POST_BODY_MIN_FONT)
        # Wave 20: _fit_block itself truncates visibly at the floor
        # (callers used to draw past the canvas), so its lines already
        # fit the box and end with "..."; re-truncating is a no-op.
        self.assertTrue(lines[-1].endswith("..."))
        self.assertLessEqual(
            sum(_text_height(draw, ln, font) for ln in lines), 400)
        self.assertEqual(_truncate_lines(draw, lines, font, 1080, 400),
                         lines)
        # _truncate_lines still cuts an over-height block directly.
        kept = _truncate_lines(draw, lines * 3, font, 1080, 400)
        self.assertLess(len(kept), len(lines) * 3)
        self.assertTrue(kept[-1].endswith("..."))
        self.assertLessEqual(
            sum(_text_height(draw, ln, font) for ln in kept), 400)
        # Short copy is untouched (no ellipsis, no truncation).
        font2, lines2 = _fit_block(draw, "Short and sweet.", "sans", 32,
                                   1080, 400, min_size=X_POST_BODY_MIN_FONT)
        self.assertEqual(_truncate_lines(draw, lines2, font2, 1080, 400), lines2)

    def test_long_copy_renders_within_card(self):
        from io import BytesIO

        from PIL import Image

        from backend.media_engine.providers.phase2_templates import (
            render_x_post_template,
        )

        long_text = " ".join(["a very long post that keeps going"] * 60)
        for size in ((1200, 675), (1080, 1080)):
            result = render_x_post_template(
                text=long_text, size=size,
                engagement={"likes": 5, "replies": 2})
            img = Image.open(BytesIO(result.png_bytes))
            self.assertEqual(img.size, size)


class CalendarPastMoveUndoTests(unittest.TestCase):
    """Server half of the calendar guard/undo (frontend drives this)."""

    def setUp(self):
        from unittest.mock import patch

        from fastapi.testclient import TestClient

        from backend.api.main import create_app
        from backend.models.agent import Agent
        from backend.models.auth_session import AuthSession
        from backend.models.base import Base
        from backend.models.page import Page
        from backend.models.post import Post
        from backend.models.user import User
        from backend.security.auth import token_digest

        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        sessions = sessionmaker(engine, autoflush=False)
        for target in ("backend.db.session.SessionLocal",
                       "backend.api.routes.auth.SessionLocal"):
            patcher = patch(target, sessions)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.now = datetime.now(timezone.utc)
        self.original = (self.now + timedelta(days=2)).replace(microsecond=0)
        with sessions() as db:
            db.add(User(id=1, email="w11@example.test", password="x",
                        timezone="UTC", daily_text_limit=10,
                        daily_image_limit=4))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="pg-1",
                        page_name="Page 1", access_token="x"))
            db.flush()
            db.add(Agent(id=1, user_id=1, page_id=1, name="Agent 1",
                         status="active"))
            db.add(AuthSession(user_id=1, token_hash=token_digest("w11"),
                               expires_at=self.now + timedelta(hours=1)))
            db.add(Post(id=11, agent_id=1, page_id=1, content="Move me",
                        post_status="scheduled", approved=True,
                        scheduled_time=self.original, revision=3))
            db.commit()
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)
        self.headers = {"Authorization": "Bearer w11"}

    def _patch(self, iso, revision):
        return self.client.patch(
            "/posts/11", headers=self.headers,
            json={"scheduled_time": iso, "post_status": "scheduled",
                  "approved": True, "expected_revision": revision})

    def test_past_move_rejected_plainly_and_nothing_moves(self):
        past = (self.now - timedelta(days=1)).isoformat()
        r = self._patch(past, 3)
        self.assertEqual(r.status_code, 422, r.text)
        self.assertIn("future", r.text)
        r = self.client.get("/posts/11", headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(
            datetime.fromisoformat(r.json()["scheduled_time"]), self.original)

    def test_move_then_undo_back_with_new_revision(self):
        moved_to = self.original + timedelta(days=1)
        r = self._patch(moved_to.isoformat(), 3)
        self.assertEqual(r.status_code, 200, r.text)
        new_revision = r.json()["revision"]
        self.assertGreater(new_revision, 3)
        # Undo with the stale revision is a plain 409, not a silent clobber.
        r = self._patch(self.original.isoformat(), 3)
        self.assertEqual(r.status_code, 409, r.text)
        # Undo with the revision from the move response restores it.
        r = self._patch(self.original.isoformat(), new_revision)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(
            datetime.fromisoformat(r.json()["scheduled_time"]), self.original)


if __name__ == "__main__":
    unittest.main()
