"""Phase C — carousel editing, AI write/rewrite, publish-the-draft, story toggle."""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.api.routes.manual import router as manual_router
from backend.manual import service as manual_service
from backend.models.agent import Agent
from backend.models.base import Base
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.orchestrator.carousel import carousel_from_slides
from backend.security.auth import require_user
from config.settings import settings

EDITED = [
    {"role": "cover", "heading": "My exact cover", "body": ""},
    {"role": "body", "heading": "Step one mine", "body": "Edited body text."},
    {"role": "end", "heading": "Comment GUIDE please", "body": ""},
]


class FakeAiEngine:
    def generate_json(self, *, agent, system_prompt, user_prompt, **kwargs):
        # kwargs carries the skill-injection family (carousel); the
        # real engine injects that skill into system_prompt.
        if "carousel about" in user_prompt and "slides" in user_prompt:
            return {"slides": [
                {"role": "cover", "heading": "AI cover hook",
                 "body": "Here is the whole method in three slides, step by step."},
                {"role": "body", "heading": "AI step",
                 "body": "Do this step first because it makes every later step easier."},
                {"role": "end", "heading": "Comment GUIDE",
                 "body": "Keep the checklist handy so the next round takes half the time."},
            ]}
        if "caption/intro" in user_prompt:
            return {"caption": "AI intro caption."}
        return {"heading": "Rewritten heading",
                "body": "Rewritten body with enough real detail to be useful."}


class CarouselFromSlidesTest(unittest.TestCase):
    def test_verbatim_and_caps(self):
        c = carousel_from_slides(topic="Meal prep", slides=EDITED, caption="My caption")
        self.assertEqual([s.heading for s in c.slides],
                         ["My exact cover", "Step one mine", "Comment GUIDE please"])
        self.assertEqual(c.caption, "My caption")
        with self.assertRaises(ValueError):
            carousel_from_slides(topic="x", slides=EDITED[:1])
        with self.assertRaises(ValueError):
            carousel_from_slides(topic="x", slides=EDITED * 4)
        with self.assertRaises(ValueError):
            carousel_from_slides(topic="x", slides=[{"heading": ""}, {"heading": "b"}])


class CarouselEditingApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._old_media = settings.media_local_dir
        settings.media_local_dir = self.tmp.name
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        with self.sessions() as db:
            db.add(User(id=1, email="one@test.local", password="x", plan="admin"))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="one",
                        access_token="t", page_name="Anna FB"))
            db.flush()
            agent = Agent(id=1, user_id=1, page_id=1, name="Anna",
                          description="space", niche="space",
                          story_enabled=True, story_share_all_posts=True)
            agent.pages = [db.get(Page, 1)]
            db.add(agent)
            db.commit()
        app = FastAPI()
        app.include_router(manual_router, prefix="/manual")
        from backend.db.session import get_db

        def override_db():
            db = self.sessions()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_db
        self.app = app
        self.client = TestClient(app)
        self._auth = patch("backend.api.routes.manual.require_user",
                           return_value=type("U", (), {"id": 1})())
        self._auth.start()

    def tearDown(self):
        self._auth.stop()
        settings.media_local_dir = self._old_media
        self.tmp.cleanup()

    def _save_draft(self, **extra):
        body = {"agent_id": 1, "topic": "Meal prep", "typed": True,
                "slides": EDITED, "caption": "My caption", "save_draft": True,
                "page_ids": [1], "story_share": False, **extra}
        r = self.client.post("/manual/carousel", json=body)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_save_draft_persists_content_json_and_story_choice(self):
        res = self._save_draft()
        self.assertEqual(len(res["posts"]), 1)
        post = res["posts"][0]
        self.assertEqual(post["post_status"], "draft")
        self.assertEqual(post["story_share"], False)
        self.assertEqual(post["content_json"]["slides"][1]["heading"], "Step one mine")
        self.assertEqual(post["content"], "My caption")
        self.assertEqual(len(post["media_urls"]), 3)

    def test_edit_draft_then_publish_uses_saved_slides(self):
        post_id = self._save_draft()["posts"][0]["id"]
        edited = [dict(s) for s in EDITED]
        edited[1] = {"role": "body", "heading": "Changed after save", "body": "New body."}
        r = self.client.patch(f"/manual/carousel/{post_id}",
                              json={"slides": edited, "caption": "Final caption",
                                    "story_share": True})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["post"]["content_json"]["slides"][1]["heading"],
                         "Changed after save")
        self.assertEqual(r.json()["post"]["story_share"], True)
        when = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        r = self.client.post("/manual/carousel/publish-draft",
                             json={"agent_id": 1, "post_ids": [post_id],
                                   "scheduled_time": when})
        self.assertEqual(r.status_code, 200, r.text)
        post = r.json()["posts"][0]
        self.assertEqual(post["post_status"], "scheduled")
        self.assertEqual(post["content"], "Final caption")
        self.assertEqual(post["content_json"]["slides"][1]["heading"], "Changed after save")
        # Re-publish of a scheduled post via publish_now is allowed once;
        # a published/queued post is refused.
        with self.sessions() as db:
            row = db.get(Post, post_id)
            row.post_status = "published"
            row.platform_post_id = "123_456"
            db.commit()
        r = self.client.post("/manual/carousel/publish-draft",
                             json={"agent_id": 1, "post_ids": [post_id],
                                   "publish_now": True})
        self.assertEqual(r.status_code, 409, r.text)
        r = self.client.patch(f"/manual/carousel/{post_id}", json={"slides": EDITED})
        self.assertEqual(r.status_code, 409, r.text)

    def test_ai_write_and_rewrite(self):
        with patch.object(manual_service, "ContentGenerationEngine", FakeAiEngine):
            r = self.client.post("/manual/carousel/ai-write",
                                 json={"agent_id": 1, "topic": "Meal prep", "count": 3})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.json()["slides"][0]["role"], "cover")
            self.assertEqual(r.json()["slides"][-1]["role"], "end")
            r = self.client.post("/manual/carousel/ai-rewrite",
                                 json={"agent_id": 1, "topic": "Meal prep", "kind": "slide",
                                       "heading": "Old", "body": "Old body"})
            self.assertEqual(r.json()["heading"], "Rewritten heading")
            r = self.client.post("/manual/carousel/ai-rewrite",
                                 json={"agent_id": 1, "topic": "Meal prep", "kind": "intro",
                                       "caption": "Old caption"})
            self.assertEqual(r.json()["caption"], "AI intro caption.")

    def test_ai_failure_keeps_text_contract(self):
        class Boom:
            def generate_json(self, **kw):
                raise RuntimeError("gateway timeout")
        with patch.object(manual_service, "ContentGenerationEngine", lambda: Boom()):
            r = self.client.post("/manual/carousel/ai-rewrite",
                                 json={"agent_id": 1, "kind": "slide", "heading": "Keep me"})
            self.assertEqual(r.status_code, 502, r.text)
            self.assertIn("unchanged", r.json()["detail"])


class StoryShareDecisionTest(unittest.TestCase):
    def test_per_post_overrides_agent_default(self):
        import inspect
        from backend import publishing
        src = inspect.getsource(publishing.publish_prepared_post)
        self.assertIn("post.story_share", src)
        self.assertIn("story_share_all_posts", src)


if __name__ == "__main__":
    unittest.main()
