"""Acceptance: Sofia Barca FB+IG crosspost — one publish action sends the
Facebook feed post, the Instagram publish, and (story toggle on) both
Stories. Graph API is mocked; nothing leaves the machine."""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend import publishing
from backend.integrations.instagram import InstagramClient, InstagramPublishError
from backend.models.agent import Agent
from backend.models.agent_action_log import AgentActionLog
from backend.models.base import Base
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.security.crypto import encrypt_token
from config.settings import settings
from cryptography.fernet import Fernet

settings.token_encryption_key = Fernet.generate_key().decode()


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def json(self):
        return self._payload


class FakeGraph:
    """Records every Graph call; answers like the real API shapes."""

    def __init__(self, *, fail_media=False):
        self.calls = []
        self.fail_media = fail_media
        self._n = 0

    def post(self, url, data=None, files=None, **kw):
        self.calls.append(("POST", url, dict(data or {}), bool(files)))
        if self.fail_media and "/media" in url:
            return FakeResponse({"error": {"code": 10, "message": "nope"}}, 400)
        self._n += 1
        if url.endswith("/photos"):
            return FakeResponse({"id": f"photo-{self._n}"})
        if url.endswith("/media_publish"):
            return FakeResponse({"id": f"ig-media-{self._n}"})
        if url.endswith("/media"):
            return FakeResponse({"id": f"container-{self._n}"})
        return FakeResponse({"id": f"obj-{self._n}"})

    def get(self, url, params=None, **kw):
        self.calls.append(("GET", url, dict(params or {}), False))
        if (params or {}).get("fields") == "images":
            return FakeResponse({"images": [{"source": "https://cdn.example.com/img.jpg"}]})
        return FakeResponse({"status_code": "FINISHED"})

    def paths(self):
        return [c[1].split("graph.facebook.com/")[-1] for c in self.calls]


def _page(**kw):
    values = dict(id=1, user_id=1, platform="facebook", page_id="111",
                  access_token=encrypt_token("fake"), page_name="Sofia Barca",
                  instagram_id="9001", instagram_username="sofia.barca")
    values.update(kw)
    return Page(**values)


class InstagramClientTests(unittest.TestCase):
    def setUp(self):
        self.graph = FakeGraph()
        self.client = InstagramClient(
            _page(), http_post=self.graph.post, http_get=self.graph.get,
            sleep=lambda s: None)

    def test_single_image_feed_container_then_publish(self):
        result = self.client.publish_feed(
            media_urls=["https://example.com/pic.png"], caption="Hello IG")
        self.assertEqual(result["kind"], "image")
        paths = self.graph.paths()
        # Public PNG is converted via an unpublished FB photo (JPEG CDN),
        # then container -> status poll -> media_publish.
        self.assertTrue(any(p.endswith("/111/photos") for p in paths))
        media_calls = [c for c in self.graph.calls if c[1].endswith("/9001/media")]
        self.assertEqual(media_calls[0][2]["image_url"], "https://cdn.example.com/img.jpg")
        self.assertEqual(media_calls[0][2]["caption"], "Hello IG")
        self.assertTrue(any(p.endswith("/9001/media_publish") for p in paths))

    def test_carousel_children_then_parent(self):
        result = self.client.publish_feed(
            media_urls=[f"https://example.com/{i}.jpg" for i in range(3)],
            caption="Slides")
        self.assertEqual(result["kind"], "carousel")
        media_calls = [c for c in self.graph.calls if c[1].endswith("/9001/media")]
        children = [c for c in media_calls if c[2].get("is_carousel_item") == "true"]
        parent = [c for c in media_calls if c[2].get("media_type") == "CAROUSEL"]
        self.assertEqual(len(children), 3)
        self.assertEqual(len(parent), 1)
        self.assertEqual(len(parent[0][2]["children"].split(",")), 3)

    def test_reel_and_story(self):
        reel = self.client.publish_feed(
            media_urls=["https://example.com/clip.mp4"], caption="Reel")
        self.assertEqual(reel["kind"], "reel")
        reel_call = [c for c in self.graph.calls if c[2].get("media_type") == "REELS"][0]
        self.assertEqual(reel_call[2]["video_url"], "https://example.com/clip.mp4")
        story = self.client.publish_story(image_url="https://example.com/cover.jpg")
        self.assertEqual(story["kind"], "story")
        self.assertTrue(any(c[2].get("media_type") == "STORIES" for c in self.graph.calls))

    def test_caption_truncated_to_instagram_limit(self):
        self.client.publish_feed(
            media_urls=["https://example.com/pic.jpg"], caption="x" * 3000)
        media_call = [c for c in self.graph.calls if c[1].endswith("/9001/media")][0]
        self.assertLessEqual(len(media_call[2]["caption"]), 2200)

    def test_no_media_and_no_link_are_clear_errors(self):
        with self.assertRaises(InstagramPublishError):
            self.client.publish_feed(media_urls=[], caption="text only")
        with self.assertRaises(InstagramPublishError):
            InstagramClient(_page(instagram_id=None))

    def test_container_error_status_fails_loudly(self):
        graph = FakeGraph()
        graph.get = lambda url, params=None, **kw: FakeResponse(
            {"images": [{"source": "https://cdn.example.com/i.jpg"}]}
            if (params or {}).get("fields") == "images"
            else {"status_code": "ERROR"})
        client = InstagramClient(_page(), http_post=graph.post,
                                 http_get=graph.get, sleep=lambda s: None)
        with self.assertRaises(InstagramPublishError) as ctx:
            client.publish_feed(media_urls=["https://example.com/p.jpg"], caption="x")
        self.assertIn("could not process", str(ctx.exception))

    def test_graph_rejection_is_a_clear_error(self):
        graph = FakeGraph(fail_media=True)
        client = InstagramClient(_page(), http_post=graph.post,
                                 http_get=graph.get, sleep=lambda s: None)
        with self.assertRaises(InstagramPublishError) as ctx:
            client.publish_feed(media_urls=["https://example.com/p.jpg"], caption="x")
        self.assertIn("reconnect the Page", str(ctx.exception))


class SofiaCrosspostTests(unittest.TestCase):
    """One publish_prepared_post action = FB feed + IG feed + stories."""

    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.factory()
        user = User(email="sofia@local", password="unused")
        self.db.add(user)
        self.db.flush()
        self.page = Page(user_id=user.id, platform="facebook", page_id="111",
                         access_token=encrypt_token("fake"), page_name="Sofia Barca",
                         instagram_id="9001", instagram_username="sofia.barca")
        self.db.add(self.page)
        self.db.flush()
        self.agent = Agent(user_id=user.id, page_id=self.page.id, name="Sofia Barca",
                           guardrails={"preview_mode": True},
                           story_enabled=True, story_share_all_posts=True, story_delay_seconds=0)
        self.db.add(self.agent)
        self.db.commit()
        self.fb = MagicMock()
        self.fb.post_image_to_facebook = AsyncMock(return_value={"id": "fb-post-1"})
        self.fb.post_to_facebook = AsyncMock(return_value={"id": "fb-post-1"})
        self.fb.post_photo_story_to_facebook = AsyncMock(return_value={"id": "fb-story-1"})
        self.ig = MagicMock()
        self.ig.publish_feed.return_value = {"id": "ig-1", "kind": "image"}
        self.ig.publish_story.return_value = {"id": "ig-story-1", "kind": "story"}
        self.patchers = [
            patch.object(publishing, "SessionLocal", self.factory),
            patch.object(publishing, "build_facebook_mcp_client", return_value=self.fb),
            patch("backend.integrations.instagram.InstagramClient", return_value=self.ig),
        ]
        for p in self.patchers:
            p.start()

    def tearDown(self):
        for p in self.patchers:
            p.stop()
        self.db.close()
        self.engine.dispose()

    def _post(self, **kw):
        values = dict(agent_id=self.agent.id, page_id=self.page.id,
                      content="Valid content", approved=True, post_status="queued",
                      media_url="https://example.com/cover.jpg",
                      media_urls=["https://example.com/cover.jpg"])
        values.update(kw)
        post = Post(**values)
        self.db.add(post)
        self.db.commit()
        return post

    def test_one_action_fb_ig_and_both_stories(self):
        post = self._post(story_share=True)
        result = publishing.publish_prepared_post(post.id)
        self.assertTrue(result["ok"])
        self.fb.post_image_to_facebook.assert_awaited_once()
        self.ig.publish_feed.assert_called_once_with(
            media_urls=["https://example.com/cover.jpg"], caption="Valid content")
        self.fb.post_photo_story_to_facebook.assert_awaited_once()
        self.ig.publish_story.assert_called_once_with(
            image_url="https://example.com/cover.jpg")
        self.assertTrue(result["crosspost"]["instagram"]["ok"])
        self.assertTrue(result["crosspost"]["instagram_story"]["ok"])
        self.db.expire_all()
        stored = self.db.get(Post, post.id)
        self.assertEqual(stored.post_status, "published")
        self.assertIsNone(stored.error_message)
        actions = {r.action_type for r in self.db.query(AgentActionLog).all()}
        self.assertTrue({"publish_post", "publish_instagram",
                         "publish_story", "publish_instagram_story"} <= actions)

    def test_story_toggle_off_means_no_stories_but_ig_feed(self):
        post = self._post(story_share=False)
        result = publishing.publish_prepared_post(post.id)
        self.assertTrue(result["ok"])
        self.ig.publish_feed.assert_called_once()
        self.fb.post_photo_story_to_facebook.assert_not_awaited()
        self.ig.publish_story.assert_not_called()

    def test_ig_failure_is_visible_and_fb_not_resent(self):
        self.ig.publish_feed.side_effect = InstagramPublishError("IG down")
        post = self._post(story_share=False)
        result = publishing.publish_prepared_post(post.id)
        self.assertTrue(result["ok"])  # Facebook is live
        self.assertFalse(result["crosspost"]["instagram"]["ok"])
        self.db.expire_all()
        stored = self.db.get(Post, post.id)
        self.assertEqual(stored.post_status, "published")
        self.assertIn("Facebook published", stored.error_message)
        self.assertIn("Instagram cross-post failed", stored.error_message)
        # Second call is a no-op: FB is never sent twice.
        self.assertTrue(publishing.publish_prepared_post(post.id)["skipped"])
        self.fb.post_image_to_facebook.assert_awaited_once()

    def test_no_linked_instagram_no_crosspost(self):
        self.page.instagram_id = None
        self.db.commit()
        post = self._post(story_share=False)
        result = publishing.publish_prepared_post(post.id)
        self.assertTrue(result["ok"])
        self.ig.publish_feed.assert_not_called()
        self.assertEqual(result["crosspost"], {})

    def test_agent_opt_out_guardrail(self):
        self.agent.guardrails = {"preview_mode": True, "instagram_crosspost": False}
        self.db.commit()
        post = self._post(story_share=False)
        publishing.publish_prepared_post(post.id)
        self.ig.publish_feed.assert_not_called()


class SignedMediaTests(unittest.TestCase):
    def test_signed_url_round_trip_and_tamper_rejected(self):
        from backend.security.signed_media import signed_media_url, verify_signed_media
        from urllib.parse import parse_qs, urlsplit

        with patch.object(settings, "public_base_url", "https://backend.example.com"):
            url = signed_media_url("/media-files/agent_1/clip.mp4")
        self.assertTrue(url.startswith("https://backend.example.com/media-files/agent_1/clip.mp4?"))
        q = parse_qs(urlsplit(url).query)
        self.assertTrue(verify_signed_media("agent_1/clip.mp4", q["expires"][0], q["sig"][0]))
        self.assertFalse(verify_signed_media("agent_1/other.mp4", q["expires"][0], q["sig"][0]))
        self.assertFalse(verify_signed_media("agent_1/clip.mp4", "1", q["sig"][0]))

    def test_no_public_base_url_no_signed_url(self):
        from backend.security.signed_media import signed_media_url
        with patch.object(settings, "public_base_url", None):
            self.assertIsNone(signed_media_url("/media-files/agent_1/clip.mp4"))


if __name__ == "__main__":
    unittest.main()


class ResumableVideoTests(unittest.TestCase):
    """Local videos upload bytes directly (rupload); URL fetch is fallback."""

    def _client(self, graph):
        return InstagramClient(_page(), http_post=graph.post,
                               http_get=graph.get, sleep=lambda s: None)

    def test_local_reel_uses_resumable_upload(self):
        calls = []

        class G:
            def post(self, url, data=None, files=None, headers=None, **kw):
                calls.append((url, data, headers))
                if "rupload" in url:
                    return FakeResponse({"success": True})
                if url.endswith("/media_publish"):
                    return FakeResponse({"id": "ig-reel-1"})
                if url.endswith("/media"):
                    return FakeResponse({"id": "cont-1", "uri": "https://rupload.facebook.com/ig/cont-1"})
                return FakeResponse({"id": "x"})

            def get(self, url, params=None, **kw):
                return FakeResponse({"status_code": "FINISHED"})

        client = self._client(G())
        with patch("backend.security.media.check_media_owner"), \
             patch("backend.security.media.read_media", return_value=(b"VIDEOBYTES", "video/mp4")), \
             patch("backend.security.media.private_key", return_value="k"), \
             patch("backend.db.session.SessionLocal"):
            result = client.publish_feed(
                media_urls=["/media-files/manual_uploads/user_1/clip.mp4"],
                caption="Reel")
        self.assertEqual(result["id"], "ig-reel-1")
        init = [c for c in calls if c[0].endswith("/9001/media")][0]
        self.assertEqual(init[1]["upload_type"], "resumable")
        self.assertNotIn("video_url", init[1])
        upload = [c for c in calls if "rupload" in c[0]][0]
        self.assertEqual(upload[1], b"VIDEOBYTES")
        self.assertEqual(upload[2]["file_size"], "10")
        self.assertEqual(upload[2]["offset"], "0")

    def test_resumable_failure_falls_back_to_url_fetch(self):
        client = self._client(FakeGraph())
        with patch.object(InstagramClient, "_publish_video_resumable",
                          side_effect=InstagramPublishError("no uri")), \
             patch.object(InstagramClient, "_public_video_url",
                          return_value="https://cdn.example.com/clip.mp4"):
            result = client.publish_feed(
                media_urls=["/media-files/manual_uploads/user_1/clip.mp4"],
                caption="Reel")
        self.assertEqual(result["kind"], "reel")
