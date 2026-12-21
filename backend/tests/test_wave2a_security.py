"""WAVE 2A P0 security regressions.

1. SSRF: user URLs go through backend.security.http safe_get /
   public_destination (screenshots, captions download, discovery,
   yt-dlp ingest); private + redirect-to-private destinations rejected.
2. source_path: caller-scoped media roots only (own manual_uploads /
   agent dirs); production drops repo + /tmp for unscoped internal use.
3. Tenant criteria for previously-global models + AB route ownership +
   admin-only pacing PUT.
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///./__wave2a_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.models.ab_test import ABTest, ABTestResult
from backend.models.agent import Agent
from backend.models.ai_video_job import AiVideoJob
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.caption_job import CaptionJob
from backend.models.channel_asset import ChannelAsset
from backend.models.keyword_action import KeywordAction
from backend.models.orchestrator_run import OrchestratorRun
from backend.models.page import Page
from backend.models.sub_score import SubScore
from backend.models.user import User
from backend.security.auth import token_digest
from backend.security.tenant import scope_session
from config.settings import settings

PRIVATE_MSG = "Private, loopback, link-local, and reserved destinations are blocked"


def _fake_response(content=b"data", url="https://example.com/clip.mp4", status=200):
    return SimpleNamespace(
        content=content, url=url, status_code=status,
        headers={"Content-Type": "video/mp4"},
        raise_for_status=lambda: None,
    )


class ScreenshotSsrfTests(unittest.TestCase):
    def test_validate_rejects_private_literal_and_dns_private(self):
        from backend.orchestrator import screenshots

        with self.assertRaises(ValueError):
            screenshots.validate_screenshot_url("http://127.0.0.1/post")
        with self.assertRaises(ValueError):
            screenshots.validate_screenshot_url("http://10.0.0.5/post")
        # DNS name resolving to a private address: public_destination is
        # the authority, validate must surface it as ValueError.
        with patch.object(screenshots, "public_destination",
                          side_effect=RuntimeError(PRIVATE_MSG)):
            with self.assertRaises(ValueError):
                screenshots.validate_screenshot_url("https://evil.example/post")

    def test_validate_strips_fragment_and_checks_destination(self):
        from backend.orchestrator import screenshots

        with patch.object(screenshots, "public_destination",
                          return_value=("example.com", 443, "93.184.216.34")) as check:
            cleaned = screenshots.validate_screenshot_url(
                "https://example.com/post#comments")
        self.assertEqual(cleaned, "https://example.com/post")
        check.assert_called_once_with("https://example.com/post")

    def test_capture_uses_intercepted_js_off_context_and_aborts_private(self):
        from backend.orchestrator import screenshots

        manager = MagicMock()
        browser = manager.__enter__.return_value.chromium.launch.return_value
        context = browser.new_context.return_value
        page = context.new_page.return_value
        page.content.return_value = "<html>public</html>"
        page.title.return_value = "Post"
        page.locator.return_value.first.is_visible.return_value = False
        fake_package = ModuleType("playwright")
        fake_api = ModuleType("playwright.sync_api")
        fake_api.sync_playwright = MagicMock(return_value=manager)

        def write_shot(path=None, **kwargs):
            Path(path).write_bytes(b"\x89PNG" + b"x" * 32)

        page.screenshot.side_effect = write_shot
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(screenshots, "public_destination",
                              return_value=("example.com", 443, "93.184.216.34")), \
                 patch.object(screenshots, "safe_get",
                              side_effect=RuntimeError(PRIVATE_MSG)) as fetch, \
                 patch.dict("sys.modules",
                            {"playwright": fake_package,
                             "playwright.sync_api": fake_api}):
                screenshots.capture_post_screenshot(
                    url="https://example.com/post",
                    output_path=Path(tmp) / "shot.png")
                # Route handler must abort (redirect-to-private / private
                # subresource) rather than let Chromium fetch it.
                handler = context.route.call_args.args[1]
                route = MagicMock()
                route.request.method = "GET"
                route.request.url = "http://169.254.169.254/latest/meta-data/"
                handler(route)
                route.abort.assert_called_once()
                route.fulfill.assert_not_called()
                fetch.assert_called()
        self.assertFalse(browser.new_context.call_args.kwargs["java_script_enabled"])
        self.assertEqual(context.route.call_args.args[0], "**/*")
        self.assertEqual(context.route_web_socket.call_args.args[0], "**/*")
        browser.new_page.assert_not_called()

    def test_capture_file_url_requires_explicit_opt_in(self):
        from backend.orchestrator import screenshots

        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "post.html"
            fixture.write_text("<html><body>hi</body></html>")
            with self.assertRaises(ValueError):
                screenshots.capture_screenshot(
                    url=fixture.as_uri(), output_path=Path(tmp) / "s.png")


class CaptionsDownloadSsrfTests(unittest.TestCase):
    def test_download_uses_safe_get_with_cap(self):
        from backend.captions import service

        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(settings, "media_local_dir", tmp), \
                 patch.object(service, "safe_get",
                              return_value=_fake_response(b"\x00\x00\x00\x18ftypmp42vid")) as fetch:
                path = service.download_media_url("https://example.com/clip.mp4")
            self.assertEqual(path.read_bytes(), b"\x00\x00\x00\x18ftypmp42vid")
            fetch.assert_called_once()
            self.assertEqual(fetch.call_args.kwargs["max_bytes"],
                             service.MAX_DOWNLOAD_BYTES)

    def test_download_private_and_redirect_to_private_rejected(self):
        from backend.captions import service

        # Literal private IP: real safe_get/public_destination, no network.
        with self.assertRaises(ValueError):
            service.download_media_url("http://127.0.0.1/clip.mp4")
        # Redirect hop to private: safe_get raises, surfaced as ValueError.
        with patch.object(service, "safe_get",
                          side_effect=RuntimeError(PRIVATE_MSG)):
            with self.assertRaises(ValueError):
                service.download_media_url("https://example.com/clip.mp4")


class DiscoverySsrfTests(unittest.TestCase):
    def test_extract_article_fetches_via_safe_get(self):
        from backend.integrations import discovery

        html = ("<html><body><article><p>" + "word " * 200 +
                "</p></article></body></html>")
        with patch.object(discovery, "safe_get",
                          return_value=_fake_response(
                              html.encode(), url="https://example.com/a")) as fetch, \
             patch.object(discovery, "extract_html", return_value="clean text"):
            page = discovery.extract_article("https://example.com/a")
        self.assertEqual(page.text, "clean text")
        fetch.assert_called_once()

    def test_extract_article_private_rejected(self):
        from backend.integrations import discovery

        with patch.object(discovery, "safe_get",
                          side_effect=RuntimeError(PRIVATE_MSG)):
            with self.assertRaises(RuntimeError):
                discovery.extract_article("http://169.254.169.254/latest/")

    def test_crawl_rejects_private_before_any_fetch(self):
        from backend.integrations import discovery

        with patch.object(discovery, "safe_get") as fetch:
            with self.assertRaises(RuntimeError):
                discovery.crawl_urls(
                    ["https://example.com/a", "http://127.0.0.1/admin"])
        fetch.assert_not_called()

    def test_crawl_redirect_to_private_rejected_not_skipped(self):
        from backend.integrations import discovery

        with patch.object(discovery, "public_destination",
                          return_value=("example.com", 443, "93.184.216.34")), \
             patch.object(discovery, "safe_get",
                          side_effect=RuntimeError(PRIVATE_MSG)):
            with self.assertRaises(RuntimeError):
                discovery.crawl_urls(["https://example.com/redirector"])


class IngestSsrfTests(unittest.TestCase):
    def _fake_yt_dlp(self, info):
        calls = []

        class FakeYoutubeDL:
            def __init__(self, opts):
                calls.append(("opts", opts))

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def extract_info(self, url, download=True):
                calls.append(("extract", url, download))
                return info

            def prepare_filename(self, info):
                return info["_filename"]

        module = ModuleType("yt_dlp")
        module.YoutubeDL = FakeYoutubeDL
        return module, calls

    def test_download_private_destination_rejected_before_yt_dlp(self):
        from backend.video_pipeline import ingest

        module, calls = self._fake_yt_dlp({})
        with patch.dict("sys.modules", {"yt_dlp": module}):
            with self.assertRaises(RuntimeError):
                ingest.download("http://127.0.0.1/video", own_or_licensed=True)
        self.assertEqual(calls, [])

    def test_download_duration_precheck_and_filesize_cap(self):
        from backend.video_pipeline import ingest

        module, calls = self._fake_yt_dlp(
            {"id": "x", "duration": 99999, "_filename": "/tmp/x.mp4"})
        with patch.object(ingest, "public_destination",
                          return_value=("example.com", 443, "93.184.216.34")), \
             patch.dict("sys.modules", {"yt_dlp": module}):
            with self.assertRaises(RuntimeError) as ctx:
                ingest.download("https://example.com/video",
                                own_or_licensed=True, max_duration_seconds=60)
        self.assertIn("duration", str(ctx.exception).lower())
        opts = calls[0][1]
        self.assertIn("max_filesize", opts)
        self.assertTrue(opts.get("noplaylist"))
        # Precheck only: the media itself was never downloaded.
        self.assertEqual([c for c in calls if c[0] == "extract"],
                         [("extract", "https://example.com/video", False)])

    def test_download_filesize_precheck(self):
        from backend.video_pipeline import ingest

        module, calls = self._fake_yt_dlp(
            {"id": "x", "duration": 10,
             "filesize_approx": ingest.MAX_DOWNLOAD_BYTES + 1,
             "_filename": "/tmp/x.mp4"})
        with patch.object(ingest, "public_destination",
                          return_value=("example.com", 443, "93.184.216.34")), \
             patch.dict("sys.modules", {"yt_dlp": module}):
            with self.assertRaises(RuntimeError):
                ingest.download("https://example.com/video",
                                own_or_licensed=True)
        self.assertEqual([c for c in calls if c[0] == "extract"],
                         [("extract", "https://example.com/video", False)])


class SourcePathScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.media = Path(self.tmp.name) / "media"
        self.media.mkdir()
        self.patch = patch.object(settings, "media_local_dir", str(self.media))
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_caller_scoped_roots(self):
        from backend.captions.burn import validate_media_path

        own = self.media / "manual_uploads" / "user_1" / "clip.mp4"
        agent = self.media / "agent_10" / "clip.mp4"
        shot = self.media / "screenshots" / "agent_10" / "shot.png"
        for path in (own, agent, shot):
            self.assertEqual(
                validate_media_path(path, user_id=1, agent_ids=[10]),
                path.resolve())
        for path in (
            self.media / "manual_uploads" / "user_2" / "clip.mp4",
            self.media / "agent_11" / "clip.mp4",
            self.media / "screenshots" / "agent_11" / "shot.png",
            self.media / "captions" / "shared.mp4",
            self.media / "video_pipeline" / "shared.mp4",
            Path("/tmp/clip.mp4"),
            Path(__file__).resolve(),  # inside the repo
        ):
            with self.assertRaises(ValueError, msg=str(path)):
                validate_media_path(path, user_id=1, agent_ids=[10])

    def test_production_unscoped_drops_repo_and_tmp(self):
        from backend.captions.burn import validate_media_path

        with patch.object(settings, "environment", "production"):
            with self.assertRaises(ValueError):
                validate_media_path("/tmp/clip.mp4")
            with self.assertRaises(ValueError):
                validate_media_path(Path(__file__).resolve())
            inside = self.media / "agent_10" / "clip.mp4"
            self.assertEqual(validate_media_path(inside), inside.resolve())

    def test_caption_source_path_cross_tenant_rejected(self):
        from backend.captions.service import start_transcription

        other = self.media / "manual_uploads" / "user_2" / "clip.mp4"
        other.parent.mkdir(parents=True)
        other.write_bytes(b"fake")
        with self.assertRaises(ValueError):
            start_transcription(user_id=1, source_path=str(other))

    def test_long_to_shorts_source_path_cross_tenant_rejected(self):
        from backend.video_pipeline.service import long_to_shorts

        other = self.media / "manual_uploads" / "user_2" / "clip.mp4"
        other.parent.mkdir(parents=True)
        other.write_bytes(b"fake")
        with self.assertRaises((ValueError, RuntimeError)):
            long_to_shorts(source_path=str(other), user_id=1)


class TenantScopeTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        with self.sessions() as db:
            db.add_all([
                User(id=1, email="one@test.local", password="x", plan="admin"),
                User(id=2, email="two@test.local", password="x"),
            ])
            db.flush()
            db.add_all([
                Page(id=1, user_id=1, platform="facebook", page_id="one",
                     access_token="t"),
                Page(id=2, user_id=2, platform="facebook", page_id="two",
                     access_token="t"),
            ])
            db.flush()
            db.add_all([
                Agent(id=1, user_id=1, page_id=1, name="one"),
                Agent(id=2, user_id=2, page_id=2, name="two"),
            ])
            db.flush()
            db.add_all([
                ABTest(id=1, agent_id=1, niche="n", kind="template",
                       template_a="a", template_b="b"),
                ABTest(id=2, agent_id=2, niche="n", kind="template",
                       template_a="a", template_b="b"),
                ABTest(id=3, agent_id=None, niche="n", kind="template",
                       template_a="a", template_b="b"),
            ])
            db.flush()
            db.add_all([
                ABTestResult(id=1, ab_test_id=1, template_key="a"),
                ABTestResult(id=2, ab_test_id=2, template_key="a"),
                ABTestResult(id=3, ab_test_id=3, template_key="a"),
                KeywordAction(id=1, agent_id=1, keyword="GUIDE"),
                KeywordAction(id=2, agent_id=2, keyword="GUIDE"),
                ChannelAsset(id=1, user_id=1, agent_id=1, page_id=1,
                             platform="facebook", form="text"),
                ChannelAsset(id=2, user_id=2, agent_id=2, page_id=2,
                             platform="facebook", form="text"),
                SubScore(id=1, subject_type="draft", subject_id=1, agent_id=1),
                SubScore(id=2, subject_type="draft", subject_id=2, agent_id=2),
                SubScore(id=3, subject_type="draft", subject_id=3, agent_id=None),
                AiVideoJob(id=1, user_id=1, agent_id=1),
                AiVideoJob(id=2, user_id=2, agent_id=2),
                CaptionJob(id=1, user_id=1, agent_id=1,
                           source_path="/media/a.mp4"),
                CaptionJob(id=2, user_id=2, agent_id=2,
                           source_path="/media/b.mp4"),
                OrchestratorRun(id=1, user_id=1, agent_id=1, thread_id="t1"),
                OrchestratorRun(id=2, user_id=2, agent_id=2, thread_id="t2"),
                AuthSession(token_hash=token_digest("admin-token"), user_id=1,
                            expires_at=datetime.now(timezone.utc)
                            + timedelta(hours=1)),
                AuthSession(token_hash=token_digest("member-token"), user_id=2,
                            expires_at=datetime.now(timezone.utc)
                            + timedelta(hours=1)),
            ])
            db.commit()
        self.patches = [patch("backend.db.session.SessionLocal", self.sessions)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.engine.dispose()

    def test_scoped_reads_only_own_rows(self):
        models = [ABTest, ABTestResult, KeywordAction, ChannelAsset,
                  SubScore, AiVideoJob, CaptionJob, OrchestratorRun]
        with self.sessions() as db:
            scope_session(db, 1)
            for model in models:
                ids = [row.id for row in db.query(model).all()]
                self.assertEqual(ids, [1], model.__name__)
                self.assertIsNone(db.get(model, 2), model.__name__)
        with self.sessions() as db:
            scope_session(db, 2)
            for model in models:
                ids = [row.id for row in db.query(model).all()]
                self.assertEqual(ids, [2], model.__name__)

    def test_scoped_bulk_update_delete_and_forged_rows(self):
        with self.sessions() as db:
            scope_session(db, 1)
            self.assertEqual(
                db.query(ABTest).filter(ABTest.id == 2)
                .update({"winner": "a"}), 0)
            self.assertEqual(
                db.query(KeywordAction).filter(KeywordAction.id == 2)
                .delete(), 0)
            db.rollback()
            db.add(CaptionJob(user_id=2, source_path="/media/x.mp4"))
            with self.assertRaises(HTTPException):
                db.flush()
            db.rollback()
            db.add(ABTest(agent_id=2, niche="n", kind="template",
                          template_a="a", template_b="b"))
            with self.assertRaises(HTTPException):
                db.flush()
            db.rollback()
            db.add(ABTestResult(ab_test_id=2, template_key="a"))
            with self.assertRaises(HTTPException):
                db.flush()

    def _client(self):
        from backend.api.routes.ab import router as ab_router
        from backend.api.routes.pacing import router as pacing_router

        app = FastAPI()
        app.include_router(ab_router, prefix="/ab")
        app.include_router(pacing_router, prefix="/pacing")
        return TestClient(app)

    def test_ab_routes_ownership(self):
        client = self._client()
        member = {"Authorization": "Bearer member-token"}
        # Member (user 2) sees only their own test, not user 1's or global.
        listed = client.get("/ab/tests", headers=member)
        self.assertEqual(listed.status_code, 200, listed.text)
        self.assertEqual([t["id"] for t in listed.json()["tests"]], [2])
        self.assertEqual(client.get("/ab/tests/1", headers=member).status_code, 404)
        self.assertEqual(client.get("/ab/tests/3", headers=member).status_code, 404)
        self.assertEqual(
            client.post("/ab/tests/1/decide", headers=member).status_code, 404)
        perf = client.get("/ab/performance", headers=member)
        self.assertEqual(perf.status_code, 200, perf.text)
        # Creating for another user's agent, or with no agent, is refused.
        payload = {"niche": "n", "kind": "template",
                   "template_a": "a", "template_b": "b"}
        self.assertEqual(
            client.post("/ab/tests", json={**payload, "agent_id": 1},
                        headers=member).status_code, 404)
        self.assertIn(
            client.post("/ab/tests", json=payload, headers=member).status_code,
            (400, 422))
        created = client.post("/ab/tests", json={**payload, "agent_id": 2},
                              headers=member)
        self.assertEqual(created.status_code, 200, created.text)
        client.close()

    def test_pacing_put_admin_only(self):
        client = self._client()
        member = {"Authorization": "Bearer member-token"}
        admin = {"Authorization": "Bearer admin-token"}
        self.assertEqual(
            client.put("/pacing/finance", json={"payoff_interval_s": 6.0},
                       headers=member).status_code, 403)
        # Reads stay available to members.
        self.assertEqual(client.get("/pacing/finance", headers=member).status_code, 200)
        updated = client.put("/pacing/finance",
                             json={"payoff_interval_s": 6.0}, headers=admin)
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["payoff_interval_s"], 6.0)
        client.close()


if __name__ == "__main__":
    unittest.main()
