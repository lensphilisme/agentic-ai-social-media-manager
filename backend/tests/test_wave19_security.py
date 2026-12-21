"""Wave 19 auth/security round regressions.

Covers: ab.py mean NameError + SQL performance aggregate, tenant
criteria for MediaPoolItem/InstagramMetric, role-matrix path variants
(backslash/encoded/trailing-slash) + DM toggle admin-only, API-key
stored role/scope corruption + lowercase bearer, origin canonicalisation,
SSRF credential-redirect rules, upload magic/format checks, secrets in
logs/errors, signed-media TTL cap, invite email binding, login
per-account throttle + session cap.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave19_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.models.base import Base
from config.settings import settings

if not settings.token_encryption_key:
    from cryptography.fernet import Fernet

    settings.token_encryption_key = Fernet.generate_key().decode()


def _sessions():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return engine, sessionmaker(engine, autoflush=False, expire_on_commit=False)


def _seed_user(db, user_id=1, email=None):
    from backend.models.user import User

    db.add(User(id=user_id, email=email or f"u{user_id}@t.local",
                password="x" * 12, plan="free", timezone="UTC",
                daily_text_limit=5, daily_image_limit=5))
    db.commit()


def _request(path="/", method="GET", headers=None, state=None):
    return SimpleNamespace(
        url=SimpleNamespace(path=path, query=""),
        method=method, headers=headers or {},
        cookies={}, state=state or SimpleNamespace(),
        base_url="http://testserver/")


class AbPerformanceTests(unittest.TestCase):
    def test_performance_aggregates_without_mean_nameerror(self):
        from backend.api.routes.ab import performance
        from backend.models.ab_test import ABTest, ABTestResult
        from backend.models.agent import Agent
        from backend.models.page import Page
        from backend.security.tenant import scope_session

        engine, sessions = _sessions()
        with sessions() as db:
            _seed_user(db, 1)
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="1",
                        access_token="enc", page_name="P"))
            db.flush()
            db.add(Agent(id=1, user_id=1, page_id=1, name="A", status="active"))
            db.flush()
            db.add(ABTest(id=1, agent_id=1, niche="food", kind="template",
                          template_a="a", template_b="b", status="decided"))
            db.flush()
            db.add_all([
                ABTestResult(ab_test_id=1, template_key="a", post_id=10,
                             impressions=100, engagement_rate=0.2,
                             engagement_points=5),
                ABTestResult(ab_test_id=1, template_key="a", post_id=10,
                             impressions=50, engagement_rate=0.4,
                             engagement_points=7),
                ABTestResult(ab_test_id=1, template_key="b", post_id=None,
                             impressions=10, engagement_rate=0.1,
                             engagement_points=1),
            ])
            db.commit()
            scope_session(db, 1)
            req = _request("/ab/performance")
            with patch("backend.api.routes.ab.require_user",
                       return_value=SimpleNamespace(id=1)):
                out = performance(req, db=db)
        by_key = {t["template_key"]: t for t in out["templates"]}
        self.assertEqual(by_key["a"]["posts"], 2)
        self.assertEqual(by_key["a"]["unique_posts"], 1)
        self.assertAlmostEqual(by_key["a"]["mean_engagement_rate"], 0.3)
        self.assertEqual(by_key["b"]["unique_posts"], 0)
        self.assertEqual(out["niches"][0]["tests"], 1)
        self.assertEqual(out["niches"][0]["templates"], ["a", "b"])
        engine.dispose()


class TenantCriteriaTests(unittest.TestCase):
    def test_media_pool_and_instagram_metric_scoped(self):
        from backend.models.agent import Agent
        from backend.models.instagram_metric import InstagramMetric
        from backend.models.media_pool import MediaPoolItem
        from backend.models.page import Page
        from backend.models.post import Post
        from backend.security.tenant import scope_session

        engine, sessions = _sessions()
        with sessions() as db:
            _seed_user(db, 1)
            _seed_user(db, 2)
            for uid in (1, 2):
                db.add(Page(id=uid, user_id=uid, platform="facebook",
                            page_id=str(uid), access_token="enc",
                            page_name=f"P{uid}"))
                db.flush()
                db.add(Agent(id=uid, user_id=uid, page_id=uid, name=f"A{uid}",
                             status="active"))
                db.flush()
                db.add(Post(id=uid, agent_id=uid, page_id=uid, content="x"))
                db.add(MediaPoolItem(
                    user_id=uid, pool_kind="product", filename="f.png",
                    storage_key=f"manual_uploads/user_{uid}/f.png",
                    media_url=f"/media-files/manual_uploads/user_{uid}/f.png"))
                db.flush()
                db.add(InstagramMetric(post_id=uid, page_id=uid,
                                       instagram_media_id=str(uid), reach=5))
            db.commit()
            scope_session(db, 1)
            self.assertEqual(
                [r.user_id for r in db.query(MediaPoolItem).all()], [1])
            self.assertEqual(
                [r.post_id for r in db.query(InstagramMetric).all()], [1])
            # Cross-tenant write through a scoped session is refused.
            db.add(MediaPoolItem(
                user_id=2, pool_kind="product", filename="g.png",
                storage_key="manual_uploads/user_2/g.png",
                media_url="/media-files/manual_uploads/user_2/g.png"))
            with self.assertRaises(HTTPException):
                db.flush()
            db.rollback()
        engine.dispose()


class RolePathVariantTests(unittest.TestCase):
    def test_normalize_variants(self):
        from backend.security.roles import normalize_route_path as n

        self.assertEqual(n("/api//pages"), "/pages")
        self.assertEqual(n("/api/./pages/"), "/pages")
        self.assertEqual(n("/api\\pages"), "/pages")
        self.assertEqual(n("/api%2fpages"), "/pages")
        self.assertEqual(n("/api%252fpages"), "/pages")
        self.assertEqual(n("/workspace/export/"), "/workspace/export")
        self.assertEqual(n("/apiary/pages"), "/apiary/pages")
        self.assertEqual(n("/api/api/pages"), "/pages")
        self.assertEqual(n("/pages;jsessionid=x/1"), "/pages/1")

    def _guard(self, role, method, path):
        from backend.security.roles import enforce_workspace_role

        req = _request(path, method,
                       state=SimpleNamespace(workspace=(9, role)))
        return enforce_workspace_role(req)

    def test_editor_dm_toggle_and_export_variants_blocked(self):
        for method, path in [
                ("PATCH", "/dm-automation/agents/1"),
                ("PATCH", "/api/dm-automation/agents/1"),
                ("GET", "/workspace/export/"),
                ("GET", "/api//workspace//export"),
                ("POST", "/api\\team\\invites")]:
            with self.assertRaises(HTTPException, msg=path) as ctx:
                self._guard("editor", method, path)
            self.assertEqual(ctx.exception.status_code, 403, path)

    def test_viewer_readonly_post_exact_only(self):
        self._guard("viewer", "POST", "/workspace/caption-ab")
        self._guard("viewer", "POST", "/workspace/caption-ab/")
        with self.assertRaises(HTTPException):
            self._guard("viewer", "POST", "/workspace/caption-ab/auto-apply")
        with self.assertRaises(HTTPException):
            self._guard("viewer", "GET", "/account")


class ApiKeyParsingTests(unittest.TestCase):
    def test_lowercase_bearer_and_empty_bearer(self):
        from backend.security.auth import request_token

        req = _request(headers={"authorization": "bearer  agk_abc_def"})
        self.assertEqual(request_token(req), "agk_abc_def")
        req = _request(headers={"authorization": "BEARER\tagk_xyz"})
        self.assertEqual(request_token(req), "agk_xyz")
        req = _request(headers={"authorization": "Bearer "})
        req.cookies = {"agentic_session": "cookie-token"}
        self.assertEqual(request_token(req), "")

    def test_corrupt_stored_role_and_scopes_fail_closed(self):
        from backend.external_access import api_key_dict, create_api_key
        from backend.security.auth import _require_api_key_user

        engine, sessions = _sessions()
        with sessions() as db:
            _seed_user(db, 1)
            row, plaintext = create_api_key(
                db, user_id=1, name="k", scopes=["read"], role="viewer")
            row.role = "owner"  # creation forbids; corrupt row defence
            db.commit()
            self.assertEqual(api_key_dict(row)["role"], "viewer")
        req = _request("/agents", "GET")
        with patch("backend.db.session.SessionLocal", sessions):
            with self.assertRaises(HTTPException) as ctx:
                _require_api_key_user(req, plaintext)
        self.assertEqual(ctx.exception.status_code, 403)
        engine.dispose()


class OriginTests(unittest.TestCase):
    def test_origin_with_path_or_null_rejected(self):
        from backend.security.auth import check_origin

        for origin in ("https://testserver.evil.example",
                       "https://testserver/path", "null",
                       "https://user@testserver"):
            req = _request("/posts", "POST", headers={"origin": origin})
            with self.assertRaises(HTTPException, msg=origin):
                check_origin(req)
        req = _request("/posts", "POST",
                       headers={"origin": "http://testserver"})
        check_origin(req)  # same-origin passes


class SsrfTests(unittest.TestCase):
    def test_long_url_and_private_literal_blocked(self):
        from backend.security.http import public_destination

        with self.assertRaises(RuntimeError):
            public_destination("https://example.com/" + "a" * 9000)
        with self.assertRaises(RuntimeError):
            public_destination("http://[::ffff:127.0.0.1]/")

    def test_credential_headers_block_cross_host_redirect(self):
        from backend.security import http as http_mod

        class FakeResponse:
            status_code = 302
            headers = {"location": "https://other.example/x"}

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def iter_content(self, n):
                return iter(())

        class FakeSession:
            trust_env = True

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def mount(self, *a):
                pass

            def request(self, *a, **kw):
                return FakeResponse()

        with patch.object(http_mod, "public_destination",
                          return_value=("example.com", 443, "93.184.216.34")), \
                patch.object(http_mod.requests, "Session", FakeSession):
            with self.assertRaises(RuntimeError):
                http_mod._fetch(
                    "https://example.com/x", max_bytes=1024,
                    deadline=10 ** 10,
                    headers={"X-Api-Key": "k"}, allowed_hosts=None,
                    max_redirects=4)


class UploadValidationTests(unittest.TestCase):
    def test_caption_container_magic(self):
        from backend.captions.service import _container_magic_ok as ok

        self.assertTrue(ok(".mp4", b"\x00\x00\x00\x18ftypmp42"))
        self.assertFalse(ok(".mp4", b"<html><script>"))
        self.assertFalse(ok(".mp3", b"RIFFxxxxWAVE"))
        self.assertTrue(ok(".wav", b"RIFF\x00\x00\x00\x00WAVE"))

    def test_pool_format_mismatch_rejected(self):
        import io

        from PIL import Image

        from backend.media_pools import MediaPoolError, validate_pool_upload

        buf = io.BytesIO()
        Image.new("RGB", (300, 300), "red").save(buf, format="JPEG")
        with self.assertRaises(MediaPoolError):
            validate_pool_upload("product", "shot.png", buf.getvalue())
        meta = validate_pool_upload("product", "shot.jpg", buf.getvalue())
        self.assertEqual(meta["content_type"], "image/jpeg")


class SecretsHygieneTests(unittest.TestCase):
    def test_log_redaction(self):
        from backend.security.log_redaction import redact

        line = redact("GET /media-files/a.png?expires=1&sig=abc123 200")
        self.assertNotIn("abc123", line)
        self.assertIn("sig=[redacted]", line)
        self.assertNotIn("agk_secret", redact("key agk_secret used"))
        self.assertNotIn("tok123456789", redact("Authorization: Bearer tok123456789"))

    def test_safe_error_secret_shapes(self):
        from backend.errors import safe_error_message

        for text in ("Bearer abc123secret", "failed agk_abc_def",
                     "sig=" + "a" * 32):
            self.assertEqual(safe_error_message(text, "FB"), "FB", text)
        self.assertEqual(
            safe_error_message("That file is not readable", "FB"),
            "That file is not readable")

    def test_signed_media_ttl_capped(self):
        from backend.security.signed_media import signed_media_url

        with patch.object(settings, "public_base_url",
                          "https://backend.example"):
            url = signed_media_url(
                "/media-files/agent_1/x.mp4", ttl_seconds=365 * 86400)
        self.assertIsNotNone(url)
        expires = int(url.split("expires=")[1].split("&")[0])
        now = int(datetime.now(timezone.utc).timestamp())
        self.assertLessEqual(expires - now, 24 * 3600 + 5)


class InviteBindingTests(unittest.TestCase):
    def test_addressed_invite_only_for_that_email(self):
        import hashlib

        from backend.api.routes.feature_stack import (
            AcceptRequest, accept_invite)
        from backend.models.feature_stack import TeamInvite

        engine, sessions = _sessions()
        with sessions() as db:
            _seed_user(db, 1)
            _seed_user(db, 2, email="other@t.local")
            db.add(TeamInvite(
                owner_id=1, role="editor",
                invited_email="invited@t.local",
                token_digest=hashlib.sha256(b"tok123456789").hexdigest(),
                expires_at=datetime.now(timezone.utc) + timedelta(days=1)))
            db.commit()
            req = _request("/team/invites/accept", "POST")
            with patch("backend.api.routes.feature_stack.require_user",
                       return_value=SimpleNamespace(
                           id=2, email="other@t.local")):
                with self.assertRaises(HTTPException) as ctx:
                    accept_invite(AcceptRequest(token="tok123456789"), req, db=db)
            self.assertEqual(ctx.exception.status_code, 403)
        engine.dispose()


class LoginThrottleTests(unittest.TestCase):
    def test_account_failure_throttle_and_session_cap(self):
        from fastapi import Response

        from backend.api.routes.auth import LoginRequest, login
        from backend.models.auth_session import AuthSession
        from backend.models.operations import SecurityEvent
        from backend.models.user import User
        from backend.security.auth import hash_password

        engine, sessions = _sessions()
        encoded = hash_password("correct-password-123")
        with sessions() as db:
            db.add(User(id=1, email="u1@t.local", password=encoded,
                        plan="free", timezone="UTC",
                        daily_text_limit=5, daily_image_limit=5))
            db.flush()
            for _ in range(30):
                db.add(SecurityEvent(user_id=1, event_type="login_failed",
                                     detail="actor=unauthenticated"))
            db.commit()
        req = _request("/auth/login", "POST")
        with patch("backend.api.routes.auth.SessionLocal", sessions):
            with self.assertRaises(HTTPException) as ctx:
                login(LoginRequest(email="u1@t.local",
                                   password="correct-password-123"),
                      req, Response())
        self.assertEqual(ctx.exception.status_code, 429)

        # Session cap: 25 live sessions -> login keeps at most 20.
        with sessions() as db:
            db.query(SecurityEvent).delete()
            now = datetime.now(timezone.utc)
            for i in range(25):
                db.add(AuthSession(
                    token_hash=f"{i:064d}", user_id=1, label="t",
                    expires_at=now + timedelta(hours=1),
                    created_at=now - timedelta(minutes=25 - i)))
            db.commit()
        with patch("backend.api.routes.auth.SessionLocal", sessions):
            out = login(LoginRequest(email="u1@t.local",
                                     password="correct-password-123"),
                        req, Response())
        self.assertEqual(out["user"]["id"], 1)
        with sessions() as db:
            self.assertLessEqual(db.query(AuthSession).count(), 20)
        engine.dispose()


if __name__ == "__main__":
    unittest.main()
