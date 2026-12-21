"""Workstream D — Manual Studio tests (unittest, in-memory SQLite).

Covers: typed posts bypass the judge; AI-assisted drafts are judge-scored
(pass → publishable, fail → held with reasons, nothing created); scheduling
creates a scheduled Post; link→post works with a stubbed fetch (no network);
the AI-video path fails clearly without keys; page selection validation
(unknown page → 400); media upload.
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import io
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401  (register all models)
from backend.api.routes.manual import router as manual_router
from backend.content_engine.models import ContentResponse
from backend.integrations.discovery import DiscoveredPage
from backend.models.agent import Agent
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.security.auth import require_user, token_digest
from config.settings import settings

GOOD_DRAFT = (
    "Did you know the Moon is drifting away from Earth?\n\n"
    "It moves about 3.8 cm further away every year, and that slow drift "
    "is changing our tides and our future in space. Here is what it means "
    "for the next generation of explorers.\n\n"
    "What do you think we should explore next? #space #moon"
)
SPAM_DRAFT = "Check this out! #a #b #c #d #e #f #g #h #i #j #k"


class FakeEngine:
    """Stand-in for ContentGenerationEngine returning a canned draft."""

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


def _good_output():
    return {
        "hook": "Did you know the Moon is drifting away from Earth?",
        "insight": "It moves about 3.8 cm further away every year.",
        "body": "That slow drift is changing our tides and our future in space.",
        "call_to_action": "What do you think we should explore next?",
        "hashtags": ["#space", "#moon"],
    }


def _spam_output():
    return {
        "hook": "Check this out!",
        "insight": "",
        "body": SPAM_DRAFT,
        "call_to_action": "",
        "hashtags": ["#a", "#b", "#c", "#d", "#e", "#f", "#g", "#h", "#i", "#j", "#k"],
    }


class ManualStudioTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        with self.sessions() as db:
            db.add_all([
                User(id=1, email="one@test.local", password="x", plan="admin"),
                User(id=2, email="two@test.local", password="x"),
            ])
            db.flush()
            db.add_all([
                Page(id=1, user_id=1, platform="facebook", page_id="one", access_token="x", page_name="Anna FB"),
                Page(id=2, user_id=2, platform="facebook", page_id="two", access_token="x"),
                Page(id=3, user_id=1, platform="instagram", page_id="anna-ig", access_token="x", page_name="Anna IG"),
            ])
            db.flush()
            agent = Agent(id=1, user_id=1, page_id=1, name="Anna",
                          description="Test influencer about space", niche="space")
            agent.pages = [db.get(Page, 1), db.get(Page, 3)]
            db.add(agent)
            db.add(Agent(id=2, user_id=2, page_id=2, name="two", description="Other agent"))
            db.add(AuthSession(token_hash=token_digest("one-token"), user_id=1,
                               expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
            db.commit()
        self.patches = [patch("backend.db.session.SessionLocal", self.sessions)]
        for p in self.patches:
            p.start()
        self.media_patch = patch.object(settings, "media_local_dir", self.tmp.name)
        self.media_patch.start()

    def tearDown(self):
        self.media_patch.stop()
        for p in reversed(self.patches):
            p.stop()
        self.engine.dispose()
        self.tmp.cleanup()

    def api_client(self):
        app = FastAPI()
        app.include_router(manual_router, prefix="/manual", dependencies=[Depends(require_user)])
        client = TestClient(app)
        client.headers["Authorization"] = "Bearer " + "one" + "-token"
        return client

    def post_count(self):
        with self.sessions() as db:
            return db.query(Post).count()


class TypedPostTests(ManualStudioTestBase):
    def test_typed_post_bypasses_judge_and_creates_one_post_per_page(self):
        client = self.api_client()
        res = client.post("/manual/typed", json={
            "agent_id": 1, "page_ids": [1, 3],
            "text": "My own words, typed by hand. No AI involved at all.",
        })
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertFalse(body["judged"])
        self.assertIsNone(body["judge"])
        self.assertEqual(len(body["posts"]), 2)
        self.assertEqual({p["page_id"] for p in body["posts"]}, {1, 3})
        self.assertEqual({p["post_status"] for p in body["posts"]}, {"draft"})
        self.assertEqual(self.post_count(), 2)

    def test_typed_post_defaults_to_all_selected_pages(self):
        client = self.api_client()
        res = client.post("/manual/typed", json={
            "agent_id": 1, "text": "Hello to every page I selected.",
        })
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(len(res.json()["posts"]), 2)

    def test_typed_post_with_quote_template_renders_image(self):
        client = self.api_client()
        res = client.post("/manual/typed", json={
            "agent_id": 1, "page_ids": [1],
            "text": "Less noise. More signal.", "template_id": "minimal",
        })
        self.assertEqual(res.status_code, 200, res.text)
        post = res.json()["posts"][0]
        self.assertEqual(post["content_type"], "image_post")
        self.assertTrue((post["media_url"] or "").startswith("/media-files/manual_uploads/"))

    def test_typed_post_unknown_template_is_400(self):
        client = self.api_client()
        res = client.post("/manual/typed", json={
            "agent_id": 1, "page_ids": [1],
            "text": "Hello.", "template_id": "nope",
        })
        self.assertEqual(res.status_code, 400)

    def test_typed_post_empty_text_is_400(self):
        client = self.api_client()
        res = client.post("/manual/typed", json={"agent_id": 1, "text": "   "})
        self.assertEqual(res.status_code, 400)

    def test_unknown_page_is_400(self):
        client = self.api_client()
        res = client.post("/manual/typed", json={
            "agent_id": 1, "page_ids": [999], "text": "Hello.",
        })
        self.assertEqual(res.status_code, 400, res.text)
        self.assertEqual(self.post_count(), 0)

    def test_page_not_selected_for_influencer_is_400(self):
        # Page 2 exists but belongs to another user / is not selected for Anna.
        client = self.api_client()
        res = client.post("/manual/typed", json={
            "agent_id": 1, "page_ids": [2], "text": "Hello.",
        })
        self.assertEqual(res.status_code, 400, res.text)
        self.assertEqual(self.post_count(), 0)

    def test_schedule_creates_scheduled_post_with_chosen_time(self):
        client = self.api_client()
        when = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
        res = client.post("/manual/typed", json={
            "agent_id": 1, "page_ids": [1], "text": "See you soon.",
            "scheduled_time": when,
        })
        self.assertEqual(res.status_code, 200, res.text)
        post = res.json()["posts"][0]
        self.assertEqual(post["post_status"], "scheduled")
        self.assertTrue(post["approved"])
        got = datetime.fromisoformat(post["scheduled_time"].replace("Z", "+00:00"))
        want = datetime.fromisoformat(when)
        self.assertLess(abs((got - want).total_seconds()), 2)
        with self.sessions() as db:
            row = db.get(Post, post["id"])
            self.assertEqual(row.post_status, "scheduled")
            self.assertIsNotNone(row.scheduled_time)

    def test_schedule_in_the_past_is_rejected(self):
        client = self.api_client()
        when = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        res = client.post("/manual/typed", json={
            "agent_id": 1, "page_ids": [1], "text": "Too late.",
            "scheduled_time": when,
        })
        self.assertEqual(res.status_code, 422)  # WAVE 2D: one past policy, schema-validated


class DraftJudgeTests(ManualStudioTestBase):
    def test_prompt_draft_is_judge_scored_and_publishable(self):
        client = self.api_client()
        with patch("backend.manual.service.ContentGenerationEngine",
                   lambda: FakeEngine(_good_output())):
            res = client.post("/manual/draft", json={"agent_id": 1, "topic": "the Moon drifting away"})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertIn("Moon", body["draft"])
        self.assertTrue(body["publishable"])
        self.assertGreaterEqual(body["judge"]["score"], 60)
        self.assertTrue(body["judge"]["passed"])

    def test_passing_draft_approves_and_creates_post(self):
        client = self.api_client()
        res = client.post("/manual/draft/approve", json={
            "agent_id": 1, "page_ids": [1], "text": GOOD_DRAFT,
        })
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertTrue(body["judged"])
        self.assertGreaterEqual(body["judge"]["score"], 60)
        self.assertEqual(len(body["posts"]), 1)
        self.assertEqual(self.post_count(), 1)

    def test_failing_draft_is_held_with_reasons_and_creates_nothing(self):
        client = self.api_client()
        res = client.post("/manual/draft/approve", json={
            "agent_id": 1, "page_ids": [1], "text": SPAM_DRAFT,
        })
        self.assertEqual(res.status_code, 422, res.text)
        detail = res.json()["detail"]
        self.assertIn("Hashtag spam", " ".join(detail["reasons"]))
        self.assertEqual(self.post_count(), 0)

    def test_spam_prompt_draft_scores_fail(self):
        client = self.api_client()
        with patch("backend.manual.service.ContentGenerationEngine",
                   lambda: FakeEngine(_spam_output())):
            res = client.post("/manual/draft", json={"agent_id": 1, "topic": "spammy"})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertFalse(body["publishable"])
        self.assertFalse(body["judge"]["passed"])


class LinkDraftTests(ManualStudioTestBase):
    def test_link_draft_with_stubbed_fetch_no_network(self):
        client = self.api_client()
        fake_page = DiscoveredPage(
            url="https://example.com/moon",
            title="Moon drifting away",
            text="The Moon moves 3.8 cm further from Earth every year. "
                 "That slow drift is changing our tides and our future in space.",
        )
        with patch("backend.manual.service.fetch_article", return_value=fake_page), \
             patch("backend.manual.service.ContentGenerationEngine",
                   lambda: FakeEngine(_good_output())):
            res = client.post("/manual/link", json={
                "agent_id": 1, "url": "https://example.com/moon",
            })
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["source_url"], "https://example.com/moon")
        self.assertEqual(body["source_title"], "Moon drifting away")
        self.assertIn("3.8 cm", body["source_excerpt"])
        self.assertTrue(body["judge"]["passed"])

    def test_link_fetch_failure_is_502_not_a_fake_draft(self):
        client = self.api_client()
        with patch("backend.manual.service.fetch_article",
                   side_effect=RuntimeError("Could not fetch https://example.com/x")):
            res = client.post("/manual/link", json={
                "agent_id": 1, "url": "https://example.com/x",
            })
        self.assertEqual(res.status_code, 502, res.text)
        self.assertEqual(self.post_count(), 0)


class AiVideoTests(ManualStudioTestBase):
    def test_ai_video_without_keys_fails_with_clear_error(self):
        # Test env has no LLM key and no Kokoro URL: the engine must fail
        # loudly instead of producing a fake video. An explicit template is
        # passed so the request reaches the provider check (no silent
        # default is applied when none is given).
        client = self.api_client()
        res = client.post("/manual/ai-video", json={
            "agent_id": 1, "prompt": "Why the Moon is drifting away",
            "video_template": "zack-d-style",
        })
        self.assertEqual(res.status_code, 400, res.text)
        detail = res.json()["detail"]
        self.assertIn("No AI providers configured", detail)
        self.assertEqual(self.post_count(), 0)


class LongToShortsTests(ManualStudioTestBase):
    def test_url_without_ownership_flag_is_422(self):
        client = self.api_client()
        res = client.post("/manual/long-to-shorts", json={
            "agent_id": 1, "source_url": "https://example.com/video.mp4",
            "own_or_licensed": False,
        })
        self.assertEqual(res.status_code, 422, res.text)

    def test_long_to_shorts_enqueues_and_reports_status(self):
        client = self.api_client()
        res = client.post("/manual/long-to-shorts", json={
            "agent_id": 1, "source_path": "/nonexistent/video.mp4",
        })
        self.assertEqual(res.status_code, 202, res.text)
        task_id = res.json()["task_id"]
        self.assertTrue(task_id)
        status = client.get(f"/manual/long-to-shorts/{task_id}")
        self.assertEqual(status.status_code, 200, status.text)
        self.assertEqual(status.json()["task_id"], task_id)
        self.assertIn(status.json()["state"], {"PENDING", "SUCCESS", "FAILURE", "STARTED", "RETRY"})


class UploadAndPagesTests(ManualStudioTestBase):
    def test_upload_image_returns_media_url(self):
        client = self.api_client()
        # Minimal valid PNG bytes (1x1, PIL-generated; the previous
        # hand-typed fixture had a bad IDAT checksum and Wave 19's
        # decode-verify correctly rejected it as unreadable).
        png = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00"
            b"\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        res = client.post("/manual/upload", files={"file": ("test.png", io.BytesIO(png), "image/png")})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertTrue(body["url"].startswith("/media-files/manual_uploads/user_1/"))
        self.assertEqual(body["filename"], "test.png")

    def test_upload_unsupported_type_is_400(self):
        client = self.api_client()
        res = client.post("/manual/upload", files={"file": ("notes.txt", io.BytesIO(b"hi"), "text/plain")})
        self.assertEqual(res.status_code, 400, res.text)

    def test_pages_endpoint_lists_selected_pages(self):
        client = self.api_client()
        res = client.get("/manual/pages", params={"agent_id": 1})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual([p["id"] for p in res.json()["pages"]], [1, 3])

    def test_pages_endpoint_unknown_agent_is_404(self):
        client = self.api_client()
        res = client.get("/manual/pages", params={"agent_id": 999})
        self.assertEqual(res.status_code, 404)

    def test_unauthenticated_is_401(self):
        app = FastAPI()
        app.include_router(manual_router, prefix="/manual", dependencies=[Depends(require_user)])
        anon = TestClient(app)
        res = anon.get("/manual/pages", params={"agent_id": 1})
        self.assertEqual(res.status_code, 401)


if __name__ == "__main__":
    unittest.main()
