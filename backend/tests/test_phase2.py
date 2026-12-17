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

import backend.models
from backend.api.routes.influencers import router as influencers_router
from backend.api.routes.templates import router as templates_router
from backend.media_engine.ai_image import generate_ai_image
from backend.media_engine.providers.phase2_templates import TEMPLATES, render_template
from backend.models.agent import Agent
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.channel_asset import ChannelAsset
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.orchestrator.adapt import adapt_draft, forms_for_platform, pick_template
from backend.orchestrator.graph_v2 import run_cycle_v2
from backend.orchestrator.splitter import is_long_form, split_long_form
from backend.security.auth import require_user, token_digest
from backend.topics.service import ingest_for_influencer
from config.settings import settings

GOOD_DRAFT = (
    "Did you know the Moon is drifting away from Earth?\n\n"
    "It moves about 3.8 cm further away every year, and that slow drift "
    "is changing our tides and our future in space. Here is what it means "
    "for the next generation of explorers.\n\n"
    "What do you think we should explore next? #space #moon"
)
SPAM_CAPTION = "Check this out! #a #b #c #d #e #f #g #h #i #j #k"
LONG_TEXT = (
    "Did you know the Moon is drifting away from Earth? "
    "It moves about 3.8 cm further away every year, a slow retreat measured by laser reflectors left by Apollo astronauts. "
    "That drift is gradually changing our tides, because the Moon's pull is what raises the oceans twice a day. "
    "A billion years from now the Moon will look smaller in the sky, and total solar eclipses will no longer happen. "
    "Ancient rocks record a time when the Moon was much closer and days on Earth lasted only eighteen hours. "
    "The same forces that slow Earth's spin are pushing the Moon outward, like a skater extending their arms. "
    "Future lunar bases will need to account for this drift when they aim lasers and antennas back at Earth. "
    "Tidal energy companies already track the Moon's position to predict the strongest currents of the month. "
    "Astronomers use the drift to test theories of gravity with a precision no laboratory can match. "
    "The Moon's retreat is also a clock: it tells us the Earth-Moon system is about four and a half billion years old. "
    "Schoolchildren in the next century will learn the same fact with a slightly larger number attached. "
    "And the next generation of explorers will stand on a world that is still, very slowly, moving away."
)


class Phase2TestBase(unittest.TestCase):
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
                Page(id=4, user_id=1, platform="tiktok", page_id="anna-tt", access_token="x", page_name="Anna TT"),
            ])
            db.flush()
            db.add_all([
                Agent(id=1, user_id=1, page_id=1, name="Anna", description="Test influencer about space",
                      niche="space", persona={"username": "@anna", "adjectives": ["witty"]},
                      preferred_templates=["bold_type"]),
                Agent(id=2, user_id=2, page_id=2, name="two", description="Other agent"),
            ])
            db.add(AuthSession(token_hash=token_digest("one-token"), user_id=1, expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
            db.commit()
        self.patches = [patch("backend.db.session.SessionLocal", self.sessions)]
        for p in self.patches:
            p.start()
        # Adapt-rendered PNGs go to a temp media dir, never the real repo media/.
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
        app.include_router(influencers_router, prefix="/influencers", dependencies=[Depends(require_user)])
        app.include_router(templates_router, prefix="/templates", dependencies=[Depends(require_user)])
        client = TestClient(app)
        client.headers["Authorization"] = "Bearer " + "one" + "-token"
        return client


class AdaptMatrixTests(unittest.TestCase):
    def test_facebook_gets_all_three_forms(self):
        specs = adapt_draft(draft_text="Hello world", pages=[{"id": 1, "platform": "facebook"}])
        self.assertEqual(sorted(s.form for s in specs), ["quote_image", "story", "text"])

    def test_instagram_never_gets_text(self):
        specs = adapt_draft(draft_text="Hello world", pages=[{"id": 3, "platform": "instagram"}])
        self.assertEqual(sorted(s.form for s in specs), ["quote_image", "story"])

    def test_tiktok_never_gets_text(self):
        specs = adapt_draft(draft_text="Hello world", pages=[{"id": 4, "platform": "tiktok"}])
        self.assertEqual(sorted(s.form for s in specs), ["quote_image", "story"])

    def test_x_gets_text_and_quote_only(self):
        specs = adapt_draft(draft_text="Hello world", pages=[{"id": 9, "platform": "x"}])
        self.assertEqual(sorted(s.form for s in specs), ["quote_image", "text"])

    def test_unknown_platform_falls_back_to_text_and_quote(self):
        self.assertEqual(forms_for_platform("myspace"), ["text", "quote_image"])

    def test_empty_pages_produce_no_assets(self):
        self.assertEqual(adapt_draft(draft_text="Hello", pages=[]), [])

    def test_empty_draft_produces_no_assets(self):
        self.assertEqual(adapt_draft(draft_text="  ", pages=[{"id": 1, "platform": "facebook"}]), [])

    def test_preferred_template_wins_for_its_form(self):
        self.assertEqual(pick_template(form="quote_image", preferred_templates=["bold_type", "minimal"]), "bold_type")
        self.assertEqual(pick_template(form="story", preferred_templates=["bold_type"]), "story_9_16")
        self.assertEqual(pick_template(form="quote_image", preferred_templates=[]), "quote")
        self.assertEqual(pick_template(form="text", preferred_templates=["bold_type"]), "")


class SplitterTests(unittest.TestCase):
    def test_short_text_is_one_part(self):
        result = split_long_form("Short and sweet.")
        self.assertEqual(len(result["parts"]), 1)
        self.assertEqual(result["parts"][0]["label"], "Part 1 of 1")
        self.assertFalse(is_long_form("Short and sweet."))

    def test_long_text_splits_into_numbered_parts(self):
        result = split_long_form(LONG_TEXT)
        self.assertGreater(len(result["parts"]), 1)
        self.assertTrue(is_long_form(LONG_TEXT))
        for i, part in enumerate(result["parts"], start=1):
            self.assertEqual(part["index"], i)
            self.assertEqual(part["total"], len(result["parts"]))
            self.assertEqual(part["label"], f"Part {i} of {len(result['parts'])}")
            self.assertLessEqual(len(part["text"]), 400)
        # No sentence is cut in half: every part ends on a sentence boundary.
        joined = " ".join(p["text"] for p in result["parts"])
        self.assertEqual(joined, " ".join(LONG_TEXT.split()))

    def test_series_id_is_stable_for_the_same_text(self):
        self.assertEqual(split_long_form(LONG_TEXT)["series_id"], split_long_form(LONG_TEXT)["series_id"])
        self.assertNotEqual(split_long_form(LONG_TEXT)["series_id"], split_long_form(LONG_TEXT + " Extra.")["series_id"])

    def test_empty_text_has_no_parts(self):
        result = split_long_form("   ")
        self.assertEqual(result["parts"], [])
        self.assertEqual(result["series_id"], "")


class TemplateTests(unittest.TestCase):
    def test_all_templates_render_real_pngs(self):
        # Template bank: 22 templates (6 Phase 2 originals + 16 new).
        self.assertEqual(len(TEMPLATES), 22)
        for template_id in sorted(TEMPLATES):
            result = render_template(template_id, text="Every tune tells a story.")
            self.assertTrue(result.png_bytes.startswith(b"\x89PNG\r\n\x1a\n"), template_id)
            self.assertGreater(len(result.png_bytes), 1000, template_id)
            # Size matches the registry.
            from PIL import Image
            import io

            img = Image.open(io.BytesIO(result.png_bytes))
            self.assertEqual(img.size, tuple(TEMPLATES[template_id]["size"]), template_id)

    def test_story_template_is_9_16(self):
        self.assertEqual(TEMPLATES["story_9_16"]["size"], (1080, 1920))
        self.assertEqual(TEMPLATES["story_9_16"]["form"], "story")

    def test_unknown_template_raises_clear_error(self):
        with self.assertRaises(ValueError) as ctx:
            render_template("does_not_exist", text="hi")
        self.assertIn("Unknown template", str(ctx.exception))

    def test_empty_text_raises_clear_error(self):
        with self.assertRaises(ValueError):
            render_template("quote", text="   ")


class InfluencerModelTests(Phase2TestBase):
    def test_many_to_many_page_selection(self):
        with self.sessions() as db:
            agent = db.get(Agent, 1)
            fb = db.get(Page, 1)
            ig = db.get(Page, 3)
            tt = db.get(Page, 4)
            agent.pages = [fb, ig, tt]
            db.commit()
            db.refresh(agent)
            self.assertEqual([p.id for p in agent.pages], [1, 3, 4])
            # The reverse side works too: the page knows its influencers.
            self.assertEqual([a.id for a in ig.influencers], [1])
            # Same brand name across channels: one influencer, same niche.
            self.assertEqual(agent.niche, "space")
            self.assertEqual(agent.persona["username"], "@anna")
            self.assertEqual(agent.preferred_templates, ["bold_type"])

    def test_primary_page_stays_first_selected(self):
        with self.sessions() as db:
            agent = db.get(Agent, 1)
            agent.pages = [db.get(Page, 3), db.get(Page, 1)]
            agent.page_id = 3
            db.commit()
            self.assertEqual(agent.page_id, 3)


class InfluencerApiTests(Phase2TestBase):
    def test_create_influencer_with_pages_niche_and_templates(self):
        client = self.api_client()
        resp = client.post("/influencers", json={
            "user_id": 1, "name": "News Bot", "niche": "news",
            "persona": {"username": "@newsbot", "adjectives": ["direct"]},
            "page_ids": [1, 3], "preferred_templates": ["quote", "story_9_16"],
            "posting_frequency": 3,
        })
        self.assertEqual(resp.status_code, 200, resp.text)
        body = resp.json()
        self.assertEqual(body["page_ids"], [1, 3])
        self.assertEqual(body["page_id"], 1)
        self.assertEqual(body["niche"], "news")
        self.assertEqual(body["preferred_templates"], ["quote", "story_9_16"])
        self.assertEqual(body["status"], "paused")
        self.assertEqual([p["platform"] for p in body["pages"]], ["facebook", "instagram"])

    def test_create_rejects_unknown_template(self):
        client = self.api_client()
        resp = client.post("/influencers", json={
            "user_id": 1, "name": "Bad", "page_ids": [1], "preferred_templates": ["nope"],
        })
        self.assertEqual(resp.status_code, 400)
        self.assertIn("Unknown templates", resp.text)

    def test_create_rejects_other_users_page(self):
        # Tenant scoping makes another user's page invisible: it is reported
        # as not found (400), not leaked as forbidden (403).
        client = self.api_client()
        resp = client.post("/influencers", json={"user_id": 1, "name": "Bad", "page_ids": [2]})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("not found", resp.text.lower())

    def test_set_pages_replaces_selection(self):
        client = self.api_client()
        resp = client.post("/influencers/1/pages", json={"page_ids": [3, 4]})
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["page_ids"], [3, 4])
        self.assertEqual(resp.json()["page_id"], 3)

    def test_set_templates_validates(self):
        client = self.api_client()
        resp = client.post("/influencers/1/templates", json={"preferred_templates": ["minimal"]})
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["preferred_templates"], ["minimal"])
        resp = client.post("/influencers/1/templates", json={"preferred_templates": ["nope"]})
        self.assertEqual(resp.status_code, 400)

    def test_runs_and_assets_lists_are_empty_for_a_new_influencer(self):
        client = self.api_client()
        self.assertEqual(client.get("/influencers/1/runs").json(), {"items": []})
        self.assertEqual(client.get("/influencers/1/assets").json(), {"items": []})

    def test_templates_list_and_preview(self):
        client = self.api_client()
        resp = client.get("/templates")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()["templates"]), 22)  # template bank: 6 Phase 2 + 16 new
        preview = client.get("/templates/quote/preview", params={"text": "Hello world"})
        self.assertEqual(preview.status_code, 200)
        self.assertTrue(preview.content.startswith(b"\x89PNG"))
        self.assertGreater(len(preview.content), 1000)
        bad = client.get("/templates/nope/preview")
        self.assertEqual(bad.status_code, 400)

    def test_screenshot_with_failing_caption_is_held(self):
        client = self.api_client()
        # Hermetic DNS: validate_screenshot_url checks the public
        # destination (WAVE 2A SSRF); sandbox DNS may return
        # non-global fake IPs for real hosts (same mock as
        # test_p2_screenshot). Private/file rejection stays unmocked
        # in test_screenshot_rejects_private_and_file_urls.
        with patch("backend.orchestrator.screenshots.public_destination",
                   return_value=("example.com", 443, "93.184.216.34")):
            resp = client.post("/influencers/1/screenshot", json={
                "url": "https://example.com/post/1", "caption": SPAM_CAPTION,
                "handle": "NASA",
            })
        self.assertEqual(resp.status_code, 422, resp.text)
        self.assertIn("judge gate", resp.text)
        with self.sessions() as db:
            self.assertEqual(db.query(ChannelAsset).filter(ChannelAsset.agent_id == 1).count(), 0)
            self.assertEqual(db.query(Post).filter(Post.agent_id == 1).count(), 0)

    def test_screenshot_rejects_private_and_file_urls(self):
        client = self.api_client()
        for url in ("http://127.0.0.1:8000/post", "http://localhost/post", "file:///tmp/x.html"):
            resp = client.post("/influencers/1/screenshot", json={"url": url, "caption": GOOD_DRAFT})
            self.assertEqual(resp.status_code, 400, url)

    def test_screenshot_creates_assets_only_for_image_channels(self):
        client = self.api_client()
        with self.sessions() as db:
            agent = db.get(Agent, 1)
            agent.pages = [db.get(Page, 1), db.get(Page, 3)]
            db.commit()
        # P2: a repost caption is 1-2 sentences of the influencer's own
        # words, and the credit line names the author (handle supplied
        # here because example.com carries no derivable handle).
        caption = (
            "I have read this four times, and the Moon drifts 3.8 cm "
            "further from Earth every year. What should we explore next?"
        )

        def _fake_capture(*, url, output_path, **kwargs):
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            Path(output_path).write_bytes(b"\x89PNG\r\n\x1a\nfake")
            return Path(output_path), {"method": "viewport", "selector": None}

        # Hermetic DNS for the SSRF public-destination check (see
        # test_screenshot_with_failing_caption_is_held); capture is
        # already faked, so no network is touched either way.
        with patch("backend.orchestrator.screenshots.public_destination",
                   return_value=("example.com", 443, "93.184.216.34")), \
             patch("backend.orchestrator.screenshot_repost.capture_post_screenshot", _fake_capture):
            resp = client.post("/influencers/1/screenshot", json={
                "url": "https://example.com/post/1", "caption": caption,
                "handle": "NASA",
            })
        self.assertEqual(resp.status_code, 200, resp.text)
        body = resp.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["credit_line"], "via @NASA")
        self.assertTrue(body["preview_url"].startswith("/media-files/screenshots/"))
        self.assertEqual(len(body["assets"]), 2)  # facebook + instagram, both image-accepting
        self.assertEqual({a["form"] for a in body["assets"]}, {"quote_image"})
        with self.sessions() as db:
            assets = db.query(ChannelAsset).filter(ChannelAsset.agent_id == 1).all()
            self.assertEqual(len(assets), 2)
            self.assertTrue(all(a.source == "screenshot" for a in assets))
            self.assertTrue(all(a.source_url == "https://example.com/post/1" for a in assets))
            posts = db.query(Post).filter(Post.agent_id == 1).all()
            self.assertTrue(all(p.content_type == "screenshot_repost" for p in posts))
            self.assertTrue(all("via @NASA" in p.content for p in posts))


class ScreenshotCaptureTests(unittest.TestCase):
    def test_capture_local_html_fixture(self):
        from backend.orchestrator.screenshots import capture_screenshot, validate_screenshot_url

        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "comment.html"
            fixture.write_text(
                "<html><body><h1>Great post!</h1><p>This is a comment worth reposting.</p></body></html>",
                encoding="utf-8",
            )
            url = fixture.as_uri()
            self.assertEqual(validate_screenshot_url(url, allow_file=True), url)
            out = capture_screenshot(url=url, output_path=Path(tmp) / "shot.png", allow_file=True)
            self.assertTrue(out.exists())
            self.assertTrue(out.read_bytes().startswith(b"\x89PNG"))
            self.assertGreater(out.stat().st_size, 1000)

    def test_api_rejects_file_urls_but_module_allows_them_for_tests(self):
        from backend.orchestrator.screenshots import validate_screenshot_url

        with self.assertRaises(ValueError):
            validate_screenshot_url("file:///tmp/x.html", allow_file=False)
        with self.assertRaises(ValueError):
            validate_screenshot_url("http://127.0.0.1/x", allow_file=False)


class AiImageGateTests(unittest.TestCase):
    def test_disabled_by_default(self):
        self.assertFalse(settings.ai_image_enabled)
        with self.assertRaises(RuntimeError) as ctx:
            generate_ai_image(kind="illustration", prompt="a rocket")
        self.assertIn("disabled", str(ctx.exception))

    def test_no_key_errors_clearly_when_enabled(self):
        with patch.object(settings, "ai_image_enabled", True), \
             patch.object(settings, "openai_api_key", None), \
             patch.object(settings, "gemini_api_key", None):
            with self.assertRaises(RuntimeError) as ctx:
                generate_ai_image(kind="illustration", prompt="a rocket")
            self.assertIn("image-provider key", str(ctx.exception))

    def test_quote_kinds_are_never_ai_generated(self):
        with patch.object(settings, "ai_image_enabled", True), \
             patch.object(settings, "openai_api_key", "sk-test"):
            for kind in ("quote", "quote_image", "quote_with_text"):
                with self.assertRaises(ValueError) as ctx:
                    generate_ai_image(kind=kind, prompt="some words")
                self.assertIn("template PNG", str(ctx.exception))


class PerInfluencerIngestTests(Phase2TestBase):
    def test_ingest_with_no_sources_adds_nothing(self):
        with self.sessions() as db:
            result = ingest_for_influencer(db=db, agent_id=1)
        self.assertEqual(result, {"agent_id": 1, "niche": "space", "sources": 0, "topics_added": 0, "failed": 0, "results": []})

    def test_ingest_missing_agent_raises(self):
        with self.sessions() as db:
            with self.assertRaises(ValueError):
                ingest_for_influencer(db=db, agent_id=999)


class AdaptGraphTests(Phase2TestBase):
    def test_run_adapts_to_all_selected_channels(self):
        with self.sessions() as db:
            agent = db.get(Agent, 1)
            agent.pages = [db.get(Page, 1), db.get(Page, 3)]
            db.commit()
        result = run_cycle_v2(1, 1, draft_text=GOOD_DRAFT, require_approval=False)
        self.assertEqual(result["status"], "published", result["state"])
        assets = result["state"].get("adapted_assets") or []
        # facebook: text + quote_image + story; instagram: quote_image + story.
        self.assertEqual(len(assets), 5)
        by_platform = {}
        for a in assets:
            by_platform.setdefault(a["platform"], set()).add(a["form"])
        self.assertEqual(by_platform["facebook"], {"text", "quote_image", "story"})
        self.assertEqual(by_platform["instagram"], {"quote_image", "story"})
        with self.sessions() as db:
            self.assertEqual(db.query(ChannelAsset).filter(ChannelAsset.agent_id == 1).count(), 5)
            # 1 publish text post + 4 adapt posts (fb text links to the publish post).
            self.assertEqual(db.query(Post).filter(Post.agent_id == 1).count(), 5)
            image_assets = db.query(ChannelAsset).filter(
                ChannelAsset.agent_id == 1, ChannelAsset.form.in_(["quote_image", "story"])
            ).all()
            for asset in image_assets:
                self.assertTrue(asset.media_path)
                self.assertTrue(Path(asset.media_path).exists(), asset.media_path)
                self.assertGreater(Path(asset.media_path).stat().st_size, 1000)

    def test_long_draft_becomes_a_numbered_series(self):
        with self.sessions() as db:
            agent = db.get(Agent, 1)
            agent.pages = [db.get(Page, 1)]
            db.commit()
        result = run_cycle_v2(1, 1, draft_text=LONG_TEXT, require_approval=False)
        self.assertEqual(result["status"], "published", result["state"])
        series_id = result["state"].get("series_id")
        self.assertTrue(series_id)
        with self.sessions() as db:
            assets = db.query(ChannelAsset).filter(ChannelAsset.agent_id == 1).all()
            self.assertGreater(len(assets), 3)
            self.assertTrue(all(a.series_id == series_id for a in assets))
            parts = sorted({a.series_part for a in assets if a.series_part})
            self.assertEqual(parts, list(range(1, max(parts) + 1)))
            texts = {a.text for a in assets if a.form == "text"}
            self.assertTrue(any(t.startswith("Part 1 of") for t in texts))


if __name__ == "__main__":
    unittest.main()
