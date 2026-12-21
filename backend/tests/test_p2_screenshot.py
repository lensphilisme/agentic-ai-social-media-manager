"""P2 — screenshot-repost tests (unittest, in-memory SQLite).

Covers: URL/handle derivation + credit line, caption validation (empty /
1-2 sentences), the judge credit gate, the 1-in-5 frequency guard, the
adapt matrix (image/story only, never text), element-aware capture
against a local HTML fixture, the Manual Studio route
(POST /manual/screenshot-repost), and the orchestrator wiring
(run_cycle_v2 screenshot mode: capture -> caption -> judge ->
approval-gate-respecting publish, guard enforced).

No network is used: public-URL capture is mocked at the capture function,
and the real Playwright path is exercised only against local fixtures.
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401  (register all models)
from backend.api.routes.manual import router as manual_router
from backend.models.agent import Agent
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.channel_asset import ChannelAsset
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.orchestrator.adapt import adapt_screenshot_repost
from backend.orchestrator.judge import score_draft
from backend.orchestrator.screenshot_repost import (
    ScreenshotFrequencyBlocked,
    check_frequency_guard,
    credit_line_for,
    derive_source,
    has_credit_line,
    recent_repost_positions,
    sentence_count,
    validate_repost_caption,
)
from backend.orchestrator.screenshots import capture_post_screenshot, looks_login_walled
from backend.security.auth import require_user, token_digest
from config.settings import settings

# A passing repost caption: 2 sentences, reaction + question, specific
# (Moon, 3.8 cm, Earth) so the swap-the-noun test passes on topic "space".
GOOD_CAPTION = (
    "I have read this four times, and the Moon drifts 3.8 cm further "
    "from Earth every year. What should we explore next?"
)
SPAM_CAPTION = "Check this out! #a #b #c #d #e #f #g #h #i #j #k"
X_URL = "https://x.com/NASA/status/1234567890"
EXAMPLE_URL = "https://example.com/post/1"


def _fake_capture(*, url, output_path, **kwargs):
    """Stand-in for capture_post_screenshot: writes a minimal PNG."""
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    Path(output_path).write_bytes(b"\x89PNG\r\n\x1a\nfake")
    return Path(output_path), {"method": "element", "selector": "article",
                               "handle_timestamp_visible": "best-effort — no OCR check; confirm in the preview"}


class P2ScreenshotTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        with self.sessions() as db:
            db.add_all([
                User(id=1, email="one@test.local", password="<redacted>", plan="admin"),
                User(id=2, email="two@test.local", password="<redacted>"),
            ])
            db.flush()
            db.add_all([
                Page(id=1, user_id=1, platform="facebook", page_id="one", access_token="<redacted>", page_name="Anna FB"),
                Page(id=2, user_id=2, platform="facebook", page_id="two", access_token="<redacted>"),
                Page(id=3, user_id=1, platform="instagram", page_id="anna-ig", access_token="<redacted>", page_name="Anna IG"),
                Page(id=4, user_id=1, platform="x", page_id="anna-x", access_token="<redacted>", page_name="Anna X"),
            ])
            db.flush()
            agent = Agent(id=1, user_id=1, page_id=1, name="Anna",
                          description="Test influencer about space", niche="space")
            agent.pages = [db.get(Page, 1), db.get(Page, 3), db.get(Page, 4)]
            db.add(agent)
            db.add(Agent(id=2, user_id=2, page_id=2, name="two", description="Other agent"))
            db.add(AuthSession(token_hash=token_digest("one-token"), user_id=1, expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
            db.commit()
        self.patches = [
            patch("backend.db.session.SessionLocal", self.sessions),
            # Hermetic DNS: validate_screenshot_url now checks the public
            # destination (WAVE 2A SSRF); sandbox DNS may return
            # non-global fake IPs for real hosts.
            patch("backend.orchestrator.screenshots.public_destination",
                  return_value=("x.com", 443, "93.184.216.34")),
        ]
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

    def _add_post(self, agent_id=1, page_id=1, content_type="text_post", content="Original post."):
        with self.sessions() as db:
            post = Post(agent_id=agent_id, page_id=page_id, content=content,
                        content_type=content_type, post_status="scheduled", approved=True)
            db.add(post)
            db.commit()
            db.refresh(post)
            return post.id


class DeriveSourceTests(unittest.TestCase):
    def test_x_url_derives_handle_and_platform(self):
        self.assertEqual(derive_source(X_URL), {"platform": "X", "handle": "NASA"})

    def test_instagram_and_facebook_urls(self):
        self.assertEqual(derive_source("https://www.instagram.com/nasa/p/abc/"),
                         {"platform": "Instagram", "handle": "nasa"})
        self.assertEqual(derive_source("https://www.facebook.com/nasa/posts/123"),
                         {"platform": "Facebook", "handle": "nasa"})

    def test_reddit_subreddit_is_not_an_author(self):
        self.assertEqual(derive_source("https://www.reddit.com/r/space/comments/abc/"),
                         {"platform": "Reddit", "handle": None})

    def test_unknown_host_derives_nothing(self):
        self.assertEqual(derive_source(EXAMPLE_URL), {"platform": None, "handle": None})

    def test_credit_line_from_url(self):
        self.assertEqual(credit_line_for(X_URL), "via @NASA on X")

    def test_credit_line_from_supplied_handle_when_url_has_none(self):
        self.assertEqual(credit_line_for(EXAMPLE_URL, handle="NASA"), "via @NASA")

    def test_credit_line_raises_when_no_handle_anywhere(self):
        with self.assertRaises(ValueError) as ctx:
            credit_line_for(EXAMPLE_URL)
        self.assertIn("Could not determine the source author", str(ctx.exception))

    def test_has_credit_line(self):
        self.assertTrue(has_credit_line("Great point.\n\nvia @NASA on X"))
        self.assertTrue(has_credit_line("via @nasa"))
        self.assertFalse(has_credit_line("Great point, no credit here."))


class CaptionValidationTests(unittest.TestCase):
    def test_empty_caption_rejected(self):
        for bad in ("", "   "):
            with self.assertRaises(ValueError) as ctx:
                validate_repost_caption(bad)
            self.assertIn("own caption", str(ctx.exception))

    def test_two_sentences_ok(self):
        self.assertEqual(validate_repost_caption(GOOD_CAPTION), GOOD_CAPTION)

    def test_three_sentences_rejected(self):
        with self.assertRaises(ValueError) as ctx:
            validate_repost_caption("One. Two. Three.")
        self.assertIn("1-2 sentences", str(ctx.exception))

    def test_decimal_does_not_split_sentences(self):
        # "3.8 cm" must not count as a sentence boundary.
        self.assertEqual(sentence_count(GOOD_CAPTION), 2)
        self.assertEqual(sentence_count("The value is 3.8 cm."), 1)


class JudgeCreditTests(unittest.TestCase):
    def test_judge_fails_repost_without_credit(self):
        result = score_draft(GOOD_CAPTION, topic="space", require_credit=True)
        self.assertFalse(result["passed"])
        self.assertFalse(result["checks"]["credit_line"])
        self.assertTrue(any("credit line" in r for r in result["reasons"]))

    def test_judge_passes_good_caption_with_credit(self):
        full = f"{GOOD_CAPTION}\n\nvia @NASA on X"
        result = score_draft(full, topic="space", require_credit=True)
        self.assertTrue(result["passed"], result)
        self.assertTrue(result["checks"]["credit_line"])

    def test_credit_not_required_by_default(self):
        # Ordinary drafts are unaffected by the P2 credit gate.
        result = score_draft(GOOD_CAPTION, topic="space")
        self.assertTrue(result["passed"], result)


class FrequencyGuardTests(P2ScreenshotTestBase):
    def test_first_repost_allowed(self):
        with self.sessions() as db:
            check_frequency_guard(db, 1)  # no exception

    def test_second_repost_in_window_refused(self):
        self._add_post(content_type="screenshot_repost", content="Repost 1.")
        with self.sessions() as db:
            with self.assertRaises(ScreenshotFrequencyBlocked) as ctx:
                check_frequency_guard(db, 1)
        self.assertEqual(
            str(ctx.exception),
            "Screenshot reposts are capped at 1 in 5 posts — post 5 more original posts first",
        )
        self.assertEqual(ctx.exception.posts_needed, 5)

    def test_posts_needed_shrinks_as_repost_ages(self):
        self._add_post(content_type="screenshot_repost", content="Repost 1.")
        for _ in range(4):
            self._add_post(content_type="text_post")
        with self.sessions() as db:
            with self.assertRaises(ScreenshotFrequencyBlocked) as ctx:
                check_frequency_guard(db, 1)
        self.assertEqual(ctx.exception.posts_needed, 1)

    def test_allowed_again_after_five_original_posts(self):
        self._add_post(content_type="screenshot_repost", content="Repost 1.")
        for _ in range(5):
            self._add_post(content_type="text_post")
        with self.sessions() as db:
            check_frequency_guard(db, 1)  # no exception

    def test_asset_only_marker_counts_as_repost(self):
        # Phase 2 endpoint marked assets (source="screenshot") while the
        # Post kept a form content_type — the guard must still see it.
        post_id = self._add_post(content_type="quote_image")
        with self.sessions() as db:
            db.add(ChannelAsset(user_id=1, agent_id=1, post_id=post_id,
                                platform="facebook", page_id=1, form="quote_image",
                                text="Repost.", source="screenshot",
                                source_url=X_URL, status="scheduled"))
            db.commit()
        with self.sessions() as db:
            self.assertEqual(recent_repost_positions(db, 1), [0])
            with self.assertRaises(ScreenshotFrequencyBlocked):
                check_frequency_guard(db, 1)

    def test_other_influencer_unaffected(self):
        self._add_post(agent_id=1, content_type="screenshot_repost")
        with self.sessions() as db:
            check_frequency_guard(db, 2)  # agent 2 has no reposts


class AdaptScreenshotTests(unittest.TestCase):
    def test_never_a_text_post(self):
        pages = [
            {"id": 1, "platform": "facebook"},
            {"id": 3, "platform": "instagram"},
            {"id": 4, "platform": "x"},
            {"id": 5, "platform": "tiktok"},
            {"id": 6, "platform": "linkedin"},
        ]
        specs = adapt_screenshot_repost(
            caption=GOOD_CAPTION, credit_line="via @NASA on X",
            pages=pages, source_url=X_URL,
        )
        self.assertTrue(specs)
        self.assertNotIn("text", {s.form for s in specs})
        self.assertEqual({s.form for s in specs}, {"quote_image", "story"})
        self.assertTrue(all(s.source == "screenshot" for s in specs))
        self.assertTrue(all(s.source_url == X_URL for s in specs))
        self.assertTrue(all("via @NASA on X" in s.text for s in specs))
        # facebook gets both image forms; x gets quote_image only.
        fb = sorted(s.form for s in specs if s.platform == "facebook")
        self.assertEqual(fb, ["quote_image", "story"])
        self.assertEqual([s.form for s in specs if s.platform == "x"], ["quote_image"])

    def test_empty_caption_produces_nothing(self):
        self.assertEqual(
            adapt_screenshot_repost(caption="  ", credit_line="via @NASA on X",
                                    pages=[{"id": 1, "platform": "facebook"}]),
            [],
        )


class LoginWallTests(unittest.TestCase):
    def test_explicit_wall_detected(self):
        self.assertTrue(looks_login_walled("Log in to continue to see this post"))
        self.assertTrue(looks_login_walled("This content isn't available right now"))
        self.assertTrue(looks_login_walled("Sign in to view this post"))

    def test_nav_login_link_alone_is_not_a_wall(self):
        self.assertFalse(looks_login_walled("Home Log in Sign up\nA public post about space."))
        self.assertFalse(looks_login_walled("A public post about the Moon."))


class ElementCaptureTests(unittest.TestCase):
    def _fixture(self, tmp, body):
        fixture = Path(tmp) / "post.html"
        fixture.write_text(f"<html><head><title>Post</title></head><body>{body}</body></html>", encoding="utf-8")
        return fixture.as_uri()

    def test_article_element_capture_keeps_handle_and_timestamp(self):
        body = (
            '<article style="width:900px;height:600px;background:#fff">'
            "<header><b>@NASA</b> <span>Nov 29, 2026</span></header>"
            "<p>The Moon drifts 3.8 cm further from Earth every year.</p>"
            "<footer>12K likes</footer></article>"
        )
        with tempfile.TemporaryDirectory() as tmp:
            url = self._fixture(tmp, body)
            out, report = capture_post_screenshot(url=url, output_path=Path(tmp) / "shot.png", allow_file=True)
            self.assertTrue(out.exists())
            self.assertTrue(out.read_bytes().startswith(b"\x89PNG"))
            self.assertGreater(out.stat().st_size, 1000)
            self.assertEqual(report["method"], "element")
            self.assertEqual(report["selector"], "article")

    def test_no_post_element_falls_back_to_viewport(self):
        body = "<div><h1>Just a page</h1><p>No article element here.</p></div>"
        with tempfile.TemporaryDirectory() as tmp:
            url = self._fixture(tmp, body)
            out, report = capture_post_screenshot(url=url, output_path=Path(tmp) / "shot.png", allow_file=True)
            self.assertTrue(out.exists())
            self.assertEqual(report["method"], "viewport")
            self.assertIsNone(report["selector"])


class ManualScreenshotRouteTests(P2ScreenshotTestBase):
    def _post(self, client, **overrides):
        payload = {"agent_id": 1, "url": X_URL, "caption": GOOD_CAPTION}
        payload.update(overrides)
        return client.post("/manual/screenshot-repost", json=payload)

    def test_rejects_private_and_file_urls(self):
        client = self.api_client()
        # Wave 105: a private-IP host is schema-invalid
        # (validate_http_url rejects internal hosts) -> 422 before any
        # fetch; "localhost" passes the schema's single-label exception
        # and is refused by the downstream SSRF guard -> 400. Neither
        # is ever fetched.
        resp = self._post(client, url="http://127.0.0.1:8000/post")
        self.assertEqual(resp.status_code, 422)
        resp = self._post(client, url="http://localhost/post")
        self.assertEqual(resp.status_code, 400)
        # Wave 11: non-http(s) scheme is schema-invalid -> 422 before fetch.
        resp = self._post(client, url="file:///tmp/x.html")
        self.assertEqual(resp.status_code, 422)

    def test_empty_caption_rejected(self):
        client = self.api_client()
        resp = self._post(client, caption="   ")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("own caption", resp.text)

    def test_three_sentence_caption_rejected(self):
        client = self.api_client()
        resp = self._post(client, caption="One. Two. Three.")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("1-2 sentences", resp.text)

    def test_missing_handle_on_underivable_url_rejected(self):
        client = self.api_client()
        resp = self._post(client, url=EXAMPLE_URL)
        self.assertEqual(resp.status_code, 400)
        self.assertIn("Could not determine the source author", resp.text)

    def test_failing_caption_held_422(self):
        client = self.api_client()
        resp = self._post(client, caption=SPAM_CAPTION)
        self.assertEqual(resp.status_code, 422, resp.text)
        self.assertIn("judge gate", resp.text)
        with self.sessions() as db:
            self.assertEqual(db.query(Post).filter(Post.agent_id == 1).count(), 0)

    def test_good_repost_creates_draft_with_preview_and_credit(self):
        client = self.api_client()
        with patch("backend.orchestrator.screenshot_repost.capture_post_screenshot", _fake_capture):
            resp = self._post(client)
        self.assertEqual(resp.status_code, 200, resp.text)
        body = resp.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["credit_line"], "via @NASA on X")
        self.assertEqual(body["caption"], GOOD_CAPTION)
        self.assertTrue(body["preview_url"].startswith("/media-files/screenshots/"))
        self.assertTrue(body["judge"]["passed"])
        self.assertEqual(body["capture"]["method"], "element")
        with self.sessions() as db:
            posts = db.query(Post).filter(Post.agent_id == 1).all()
            self.assertEqual(len(posts), 3)  # facebook + instagram + x
            self.assertTrue(all(p.content_type == "screenshot_repost" for p in posts))
            self.assertTrue(all("via @NASA on X" in p.content for p in posts))
            self.assertTrue(all(p.post_status == "draft" for p in posts))
            assets = db.query(ChannelAsset).filter(ChannelAsset.agent_id == 1).all()
            self.assertEqual(len(assets), 3)
            self.assertTrue(all(a.source == "screenshot" for a in assets))
            self.assertTrue(all(a.source_url == X_URL for a in assets))
            self.assertNotIn("text", {a.form for a in assets})

    def test_scheduled_repost(self):
        client = self.api_client()
        future = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
        with patch("backend.orchestrator.screenshot_repost.capture_post_screenshot", _fake_capture):
            resp = self._post(client, scheduled_time=future)
        self.assertEqual(resp.status_code, 200, resp.text)
        with self.sessions() as db:
            posts = db.query(Post).filter(Post.agent_id == 1).all()
            self.assertTrue(all(p.post_status == "scheduled" for p in posts))
            self.assertTrue(all(p.approved for p in posts))

    def test_second_repost_in_window_refused(self):
        client = self.api_client()
        with patch("backend.orchestrator.screenshot_repost.capture_post_screenshot", _fake_capture):
            first = self._post(client)
        self.assertEqual(first.status_code, 200, first.text)
        with patch("backend.orchestrator.screenshot_repost.capture_post_screenshot", _fake_capture):
            second = self._post(client)
        self.assertEqual(second.status_code, 400, second.text)
        self.assertIn("capped at 1 in 5 posts", second.text)
        self.assertIn("post 5 more original posts first", second.text)

    def test_login_required_capture_fails_visibly(self):
        client = self.api_client()

        def _login_wall(*, url, output_path, **kwargs):
            raise RuntimeError(f"Screenshot capture refused for {url}: the page requires login")

        with patch("backend.orchestrator.screenshot_repost.capture_post_screenshot", _login_wall):
            resp = self._post(client)
        self.assertEqual(resp.status_code, 502, resp.text)
        self.assertIn("login", resp.text.lower())
        with self.sessions() as db:
            self.assertEqual(db.query(Post).filter(Post.agent_id == 1).count(), 0)


class GraphScreenshotTests(P2ScreenshotTestBase):
    def test_autonomous_run_produces_screenshot_repost(self):
        from backend.orchestrator.graph_v2 import run_cycle_v2

        with patch("backend.orchestrator.screenshots.capture_post_screenshot", _fake_capture):
            result = run_cycle_v2(
                1, 1, draft_text=GOOD_CAPTION,
                screenshot_url=X_URL,
            )
        self.assertEqual(result["status"], "published", result["state"])
        state = result["state"]
        self.assertTrue(state["judge_passed"])
        self.assertIn("via @NASA on X", state["draft_text"])
        assets = state["adapted_assets"]
        self.assertTrue(assets)
        self.assertTrue(all(a["source"] == "screenshot" for a in assets))
        self.assertTrue(all(a["source_url"] == X_URL for a in assets))
        self.assertNotIn("text", {a["form"] for a in assets})
        with self.sessions() as db:
            posts = db.query(Post).filter(Post.agent_id == 1).all()
            self.assertTrue(any(p.content_type == "screenshot_repost" for p in posts))
            main = db.get(Post, state["post_id"])
            self.assertEqual(main.content_type, "screenshot_repost")
            self.assertTrue((main.media_urls or [None])[0].startswith("/media-files/screenshots/"))

    def test_graph_run_held_by_frequency_guard(self):
        from backend.orchestrator.graph_v2 import run_cycle_v2

        self._add_post(content_type="screenshot_repost", content="Repost 1.")
        with patch("backend.orchestrator.screenshots.capture_post_screenshot", _fake_capture):
            result = run_cycle_v2(
                1, 1, draft_text=GOOD_CAPTION,
                screenshot_url=X_URL,
            )
        self.assertEqual(result["status"], "held", result["state"])
        self.assertIn("capped at 1 in 5 posts", result["state"]["publish_decision"])
        with self.sessions() as db:
            self.assertEqual(db.query(Post).filter(Post.agent_id == 1).count(), 1)

    def test_graph_run_rejects_unknown_author(self):
        from backend.orchestrator.graph_v2 import run_cycle_v2

        with self.assertRaises(ValueError) as ctx:
            run_cycle_v2(1, 1, draft_text=GOOD_CAPTION, screenshot_url=EXAMPLE_URL)
        self.assertIn("Could not determine the source author", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
