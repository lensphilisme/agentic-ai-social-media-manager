"""Wave 116 bounds/path audit round 2.

- Agent create/update strings were unbounded vs their columns
  (description/instructions Text, niche/tone/... String(255/500));
  hashtag/template list items, mix keys and guardrails were unbounded
  too. Same for a sweep of other request schemas (prompts, b64 inputs,
  tokens, topics, manual-studio fields, ...): generous caps now.
- Gateway respond media_url accepted private/reserved http hosts
  (later fetched server-side by the renderers = SSRF), %-encoded
  traversal in /media-files/ keys, and another tenant's media key
  (pasted into the requester's render = IDOR). All rejected now;
  renderer fetches go through safe_get (DNS-pinned, bounded).
- validate_media_url accepted /media-files/../../ traversal.
- Admin X/YouTube path inputs were arbitrary server files; confined
  to the media root.
"""
from __future__ import annotations

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.api.schemas.agent import AgentCreateRequest, AgentUpdateRequest
from backend.gateway import service as gateway
from backend.models.gateway_request import GatewayRequest
from backend.validation import validate_media_url, validate_posting_schedule

HUGE = "x" * 300_000


def _agent_create(**over):
    base = {"user_id": 1, "page_ids": [1], "name": "A"}
    base.update(over)
    return AgentCreateRequest(**base)


class AgentBoundsTests(unittest.TestCase):
    def test_create_string_bounds_vs_columns(self):
        ok = _agent_create(description="d" * 10_000,
                           instructions="i" * 20_000,
                           personality="p" * 500, niche="n" * 255)
        self.assertEqual(len(ok.instructions), 20_000)
        for field, cap in (("description", 10_000), ("instructions", 20_000),
                           ("personality", 500), ("niche", 255),
                           ("tone", 255), ("writing_style", 255),
                           ("hashtags_strategy", 255),
                           ("engagement_style", 255), ("name", 255)):
            with self.assertRaises(ValidationError, msg=field):
                _agent_create(**{field: "x" * (cap + 1)})

    def test_update_string_bounds(self):
        AgentUpdateRequest(instructions="i" * 20_000)
        with self.assertRaises(ValidationError):
            AgentUpdateRequest(instructions="i" * 20_001)
        with self.assertRaises(ValidationError):
            AgentUpdateRequest(tone="t" * 256)

    def test_list_items_mix_keys_guardrails_bounded(self):
        with self.assertRaises(ValidationError):
            _agent_create(permanent_hashtags=["#" + "x" * 100])
        with self.assertRaises(ValidationError):
            _agent_create(preferred_templates=["t" * 129])
        with self.assertRaises(ValidationError):
            _agent_create(page_ids=list(range(1, 52)))
        with self.assertRaises(ValidationError):
            _agent_create(content_mix={"k" * 129: 1})
        with self.assertRaises(ValidationError):
            _agent_create(guardrails={"note": HUGE})
        _agent_create(guardrails={"preview_mode": True},
                      content_mix={"memes": 1},
                      permanent_hashtags=["#ok"])

    def test_posting_schedule_extra_values_bounded(self):
        validate_posting_schedule(
            {"type": "frequency", "posts_per_day": 2, "timezone": "UTC"})
        with self.assertRaises(ValueError):
            validate_posting_schedule(
                {"type": "frequency", "posts_per_day": 2,
                 "timezone": "UTC", "blob": HUGE})


class OtherSchemaBoundsTests(unittest.TestCase):
    def test_request_schemas_reject_huge_free_form(self):
        from backend.api.routes.ab import ABTestCreate
        from backend.api.routes.captions import TranscribeRequest
        from backend.api.routes.integrations import (
            CrawlRequest, XPostRequest, YouTubeUploadRequest)
        from backend.api.routes.manual import (
            AiVideoRequest, KeywordActionRequest, ManualPostRequest)
        from backend.api.schemas.browser import BrowserCaptureRequest
        from backend.api.schemas.draft import DraftGenerateRequest
        from backend.api.schemas.facebook_probe import FacebookGroupProbeRequest
        from backend.api.schemas.image import ImageGenerateRequest
        from backend.api.schemas.page import PageConnectRequest
        from backend.api.schemas.stability import StabilityImageInput
        from backend.api.schemas.topic import (
            DiscoverRssRequest, TopicCreateRequest, TopicSourceCreateRequest)
        from backend.api.schemas.video import VeoGenerateRequest
        from backend.api.schemas.vision import CaptionImageRequest

        cases = [
            lambda: BrowserCaptureRequest(agent_id=1, url="https://e.test/" + HUGE),
            lambda: DraftGenerateRequest(agent_id=1, topic=HUGE),
            lambda: ImageGenerateRequest(prompt=HUGE),
            lambda: CaptionImageRequest(image_b64=HUGE * 50),
            lambda: StabilityImageInput(image_url="https://e.test/" + HUGE),
            lambda: VeoGenerateRequest(prompt=HUGE),
            lambda: TopicCreateRequest(agent_id=1, title=HUGE),
            lambda: TopicSourceCreateRequest(
                agent_id=1, kind="rss", config={"url": HUGE}),
            lambda: DiscoverRssRequest(url=HUGE),
            lambda: PageConnectRequest(
                user_id=1, page_id="123", access_token=HUGE),
            lambda: FacebookGroupProbeRequest(
                user_id=1, group_id=HUGE, user_access_token="t"),
            lambda: ABTestCreate(niche=HUGE, kind="k",
                                 template_a="a", template_b="b"),
            lambda: TranscribeRequest(source_path="/" + HUGE),
            lambda: CrawlRequest(urls=["https://e.test/" + HUGE]),
            lambda: XPostRequest(text="hi", media_paths=["/" + HUGE]),
            lambda: YouTubeUploadRequest(video_path="/" + HUGE, title="t"),
            lambda: ManualPostRequest(agent_id=1, text=HUGE),
            lambda: AiVideoRequest(agent_id=1, prompt=HUGE),
            lambda: KeywordActionRequest(agent_id=1, keyword="k" * 33),
        ]
        for make in cases:
            with self.assertRaises(ValidationError):
                make()


class MediaUrlTraversalTests(unittest.TestCase):
    def test_traversal_rejected_own_key_ok(self):
        self.assertEqual(
            validate_media_url("/media-files/manual_uploads/user_1/a.png"),
            "/media-files/manual_uploads/user_1/a.png")
        for bad in ("/media-files/../secret.png",
                    "/media-files/%2e%2e/secret.png",
                    "/media-files/manual_uploads/user_1/../../user_2/a.png",
                    "/media-files//etc/passwd", "/media-files/"):
            with self.assertRaises(ValueError, msg=bad):
                validate_media_url(bad)


class GatewayRespondPathTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite:///:memory:")
        GatewayRequest.__table__.create(engine)
        self.db = sessionmaker(bind=engine)()

    def tearDown(self):
        self.db.close()

    def _row(self, user_id):
        row = gateway.enqueue(self.db, kind="image",
                              prompt={"prompt": "cat"}, params={},
                              user_id=user_id)
        return row.id

    def test_private_and_traversal_media_url_rejected(self):
        rid = self._row(1)
        for bad in ("http://127.0.0.1/admin.png",
                    "http://169.254.169.254/latest/meta-data/",
                    "https://localhost/x.png",
                    "/media-files/%2e%2e/secret.png",
                    "/media-files/manual_uploads/user_1/../../user_2/a.png"):
            with self.assertRaises(gateway.GatewayValidationError, msg=bad):
                gateway.respond(self.db, request_id=rid, media_url=bad)

    def test_foreign_media_key_rejected_own_accepted(self):
        rid = self._row(1)
        with self.assertRaises(gateway.GatewayValidationError):
            gateway.respond(
                self.db, request_id=rid,
                media_url="/media-files/manual_uploads/user_2/cat.png")
        done = gateway.respond(
            self.db, request_id=rid,
            media_url="/media-files/manual_uploads/user_1/cat.png")
        self.assertEqual(done.status, "done")

    def test_system_row_only_gateway_media(self):
        rid = self._row(None)
        with self.assertRaises(gateway.GatewayValidationError):
            gateway.respond(
                self.db, request_id=rid,
                media_url="/media-files/manual_uploads/user_1/cat.png")
        done = gateway.respond(
            self.db, request_id=rid,
            media_url=f"/media-files/gateway/image/{rid}.png")
        self.assertEqual(done.status, "done")

    def test_public_https_still_accepted(self):
        rid = self._row(1)
        done = gateway.respond(self.db, request_id=rid,
                               media_url="https://example.com/cat.png")
        self.assertEqual(done.status, "done")


class AdminPathConfinementTests(unittest.TestCase):
    def test_youtube_and_x_paths_confined_in_production(self):
        from backend.integrations import x as x_mod
        from backend.integrations import youtube as yt_mod
        from config.settings import settings
        with patch.object(settings, "environment", "production"):
            with self.assertRaises(RuntimeError):
                yt_mod.upload_video("/etc/passwd", title="t")
            with patch.object(x_mod, "_client", return_value=object()), \
                    patch.dict(os.environ, {}):
                # media_paths validated before any upload attempt;
                # tweepy import/config may fail first on bare hosts,
                # so only assert it never uploads the raw path.
                try:
                    x_mod.post_tweet("hi", media_paths=["/etc/passwd"])
                    self.fail("expected refusal")
                except RuntimeError:
                    pass


if __name__ == "__main__":
    unittest.main()
