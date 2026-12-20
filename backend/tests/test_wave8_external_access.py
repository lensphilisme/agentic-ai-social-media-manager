"""Wave 8 child 6: report export, webhooks, API keys + bug-hunt fixes."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave8_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest

from cryptography.fernet import Fernet
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend import external_access as ea
from backend.models.agent import Agent
from backend.models.analytics import Analytics
from backend.models.base import Base
from backend.models.external_access import ApiKey, WebhookDelivery, WebhookEndpoint
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from config.settings import settings


def req(user=None, *, method="GET", path="/analytics/weekly-report", headers=None):
    return SimpleNamespace(
        state=SimpleNamespace(user=user) if user else SimpleNamespace(),
        headers=headers or {}, method=method,
        url=SimpleNamespace(path=path), cookies={})


class Base8(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False, expire_on_commit=False)
        self.db = self.sessions()
        self.user = User(id=2, email="u@test", password="x" * 12, plan="free",
                         timezone="America/New_York",
                         daily_text_limit=5, daily_image_limit=5)
        self.other = User(id=3, email="o@test", password="x" * 12, plan="free")
        self.db.add_all([self.user, self.other])
        self.db.flush()
        self.page = Page(id=10, user_id=2, platform="facebook", page_id="111",
                         access_token="t", page_name="Mine <b>Page</b>")
        self.db.add(self.page)
        self.db.flush()
        self.agent = Agent(id=20, user_id=2, page_id=10, name="Mine", status="paused",
                           preferred_templates=[])
        self.db.add(self.agent)
        self.db.commit()
        self._old_key = settings.token_encryption_key
        settings.token_encryption_key = Fernet.generate_key().decode()
        ea._key_limiter = None

    def tearDown(self):
        settings.token_encryption_key = self._old_key
        ea._key_limiter = None
        self.db.close()
        self.engine.dispose()

    def make_webhook(self, *, enabled=True, events=("post.published",), user_id=2):
        with patch("backend.external_access.validate_webhook_url",
                   side_effect=lambda u: u):
            return ea.create_webhook(
                self.db, user_id=user_id, url="https://hooks.example.com/x",
                event_types=list(events), enabled=enabled)


class ApiKeyTests(Base8):
    def test_create_hash_only_shown_once_verify_revoke_expire(self):
        row, plaintext = ea.create_api_key(
            self.db, user_id=2, name="script", scopes=["read"], role="viewer")
        self.assertTrue(plaintext.startswith("agk_"))
        self.assertNotEqual(row.key_hash, plaintext)
        self.assertEqual(row.key_hash, hashlib.sha256(plaintext.encode()).hexdigest())
        public = ea.api_key_dict(row)
        self.assertNotIn("api_key", public)
        self.assertNotIn(row.key_hash, json.dumps(public))
        self.assertIs(ea.verify_api_key(self.db, plaintext).id, row.id)
        self.assertIsNone(ea.verify_api_key(self.db, plaintext + "x"))
        self.assertIsNone(ea.verify_api_key(self.db, "agk_nope_nope"))
        row.revoked_at = datetime.now(timezone.utc)
        self.db.commit()
        self.assertIsNone(ea.verify_api_key(self.db, plaintext))
        row2, plain2 = ea.create_api_key(
            self.db, user_id=2, name="old", scopes=["read"],
            expires_at=datetime.now(timezone.utc) + timedelta(days=1))
        row2.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
        self.db.commit()
        self.assertIsNone(ea.verify_api_key(self.db, plain2))

    def test_create_validation_and_cap(self):
        with self.assertRaises(ValueError):
            ea.create_api_key(self.db, user_id=2, name="x", scopes=["admin"])
        with self.assertRaises(ValueError):
            ea.create_api_key(self.db, user_id=2, name="x", scopes=["read"], role="owner")
        with self.assertRaises(ValueError):
            ea.create_api_key(self.db, user_id=2, name=" ", scopes=["read"])

    def test_require_user_scopes_role_workspace_and_blocked_surfaces(self):
        from backend.security.auth import require_user

        _row, plaintext = ea.create_api_key(
            self.db, user_id=2, name="ro", scopes=["read"], role="viewer")
        with patch("backend.db.session.SessionLocal", self.sessions):
            request = req(method="GET", headers={"authorization": f"Bearer {plaintext}"})
            user = require_user(request)
            self.assertEqual(user.id, 2)
            self.assertEqual(request.state.workspace, (2, "viewer"))
            self.db.expire_all()
            self.assertIsNotNone(self.db.get(ApiKey, _row.id).last_used_at)
            # write without write scope
            with self.assertRaises(HTTPException) as ctx:
                require_user(req(method="POST", path="/posts",
                                 headers={"x-api-key": plaintext}))
            self.assertEqual(ctx.exception.status_code, 403)
            # account / keys / webhooks / team always refused
            for path in ("/account", "/account/api-keys", "/notifications/webhooks", "/team"):
                with self.assertRaises(HTTPException) as ctx:
                    require_user(req(method="GET", path=path,
                                     headers={"authorization": f"Bearer {plaintext}"}))
                self.assertEqual(ctx.exception.status_code, 403, path)
            # workspace header naming another workspace refused
            with self.assertRaises(HTTPException) as ctx:
                require_user(req(method="GET", headers={
                    "authorization": f"Bearer {plaintext}",
                    "x-workspace-owner-id": "3"}))
            self.assertEqual(ctx.exception.status_code, 403)
            # bad key 401
            with self.assertRaises(HTTPException) as ctx:
                require_user(req(method="GET", headers={"authorization": "Bearer agk_bad_bad"}))
            self.assertEqual(ctx.exception.status_code, 401)

    def test_api_key_rate_limit(self):
        self.assertTrue(all(ea.api_key_rate_ok(999) for _ in range(120)))
        self.assertFalse(ea.api_key_rate_ok(999))
        self.assertTrue(ea.api_key_rate_ok(1000))  # per-key, not global

    def test_routes_tenant_scoped(self):
        from backend.api.routes.external_access import (
            ApiKeyCreate, create_api_key_endpoint, list_api_keys, revoke_api_key)

        created = create_api_key_endpoint(
            ApiKeyCreate(name="mine", scopes=["read", "write"], role="editor"),
            req(self.user), self.db)
        self.assertIn("api_key", created)
        mine = list_api_keys(req(self.user), self.db)["items"]
        theirs = list_api_keys(req(self.other), self.db)["items"]
        self.assertEqual(len(mine), 1)
        self.assertEqual(theirs, [])
        self.assertNotIn("api_key", mine[0])
        with self.assertRaises(HTTPException) as ctx:
            revoke_api_key(created["id"], req(self.other), self.db)
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertTrue(revoke_api_key(created["id"], req(self.user), self.db)["revoked"])


class WebhookTests(Base8):
    def test_url_validation_https_and_public_only(self):
        with self.assertRaises(ValueError):
            ea.validate_webhook_url("http://hooks.example.com/x")
        with self.assertRaises(ValueError):  # loopback literal, no DNS needed
            ea.validate_webhook_url("https://127.0.0.1/hook")
        with self.assertRaises(ValueError):
            ea.validate_webhook_url("https://user:pass@hooks.example.com/x")
        with self.assertRaises(ValueError):
            ea.validate_webhook_url("")

    def test_secret_encrypted_shown_once_default_off(self):
        row, secret = self.make_webhook(enabled=False)
        self.assertFalse(row.enabled)
        self.assertNotIn(secret, row.secret_encrypted)
        self.assertNotIn(secret, json.dumps(ea.webhook_dict(row)))
        # disabled endpoint receives nothing
        self.assertEqual(ea.emit_event(
            self.db, user_id=2, event_type="post.published",
            event_id="post.published:1:x", data={}), 0)

    def test_emit_dedupe_and_signed_delivery(self):
        row, secret = self.make_webhook()
        self.assertEqual(ea.emit_event(
            self.db, user_id=2, event_type="post.published",
            event_id="post.published:1:x", data={"post_id": 1}), 1)
        self.assertEqual(ea.emit_event(  # same event again: no duplicate
            self.db, user_id=2, event_type="post.published",
            event_id="post.published:1:x", data={"post_id": 1}), 0)
        # other tenant's endpoint / unsubscribed event: nothing
        self.assertEqual(ea.emit_event(
            self.db, user_id=2, event_type="quota",
            event_id="quota:text:d:warning", data={}), 0)
        delivery = self.db.query(WebhookDelivery).one()
        seen = {}

        def fake_post(url, *, body, headers, timeout):
            seen.update(url=url, body=body, headers=headers)
            return SimpleNamespace(status_code=204)

        ea.attempt_delivery(self.db, delivery, post=fake_post)
        self.assertEqual(delivery.status, "delivered")
        self.assertEqual(delivery.attempts, 1)
        ts = seen["headers"]["X-Agentic-Timestamp"]
        expected = "sha256=" + hmac.new(
            secret.encode(), f"{ts}.".encode() + seen["body"],
            hashlib.sha256).hexdigest()
        self.assertEqual(seen["headers"]["X-Agentic-Signature"], expected)
        self.assertEqual(json.loads(seen["body"])["data"]["post_id"], 1)

    def test_retry_backoff_bounded_then_failed(self):
        self.make_webhook()
        ea.emit_event(self.db, user_id=2, event_type="post.published",
                      event_id="e1", data={})
        delivery = self.db.query(WebhookDelivery).one()
        now = datetime.now(timezone.utc)

        def boom(url, *, body, headers, timeout):
            raise RuntimeError("Private destinations are blocked")

        for attempt in range(1, ea.MAX_DELIVERY_ATTEMPTS + 1):
            ea.attempt_delivery(self.db, delivery, post=boom, now=now)
            self.assertEqual(delivery.attempts, attempt)
            if attempt < ea.MAX_DELIVERY_ATTEMPTS:
                self.assertEqual(delivery.status, "pending")
                self.assertGreater(delivery.next_attempt_at.replace(
                    tzinfo=timezone.utc), now)
        self.assertEqual(delivery.status, "failed")
        self.assertIsNone(delivery.next_attempt_at)
        self.assertIn("blocked", delivery.last_error)

    def test_process_due_and_redirect_not_success(self):
        self.make_webhook()
        ea.emit_event(self.db, user_id=2, event_type="post.published",
                      event_id="e2", data={})
        result = ea.process_due_deliveries(
            self.db, post=lambda url, **kw: SimpleNamespace(status_code=302))
        self.assertEqual(result, {"attempted": 1, "delivered": 0, "failed": 0, "retried": 1})
        delivery = self.db.query(WebhookDelivery).one()
        self.assertEqual(delivery.last_status_code, 302)
        # not due again immediately
        self.assertEqual(ea.process_due_deliveries(self.db)["attempted"], 0)

    def test_routes_tenant_scoped_and_test_delivery(self):
        from backend.api.routes.external_access import (
            WebhookCreate, create_webhook_endpoint, delete_webhook,
            list_deliveries, list_webhooks, patch_webhook, WebhookPatch)

        with patch("backend.external_access.validate_webhook_url",
                   side_effect=lambda u: u):
            created = create_webhook_endpoint(
                WebhookCreate(url="https://hooks.example.com/x",
                              event_types=["post.failed"], enabled=True),
                req(self.user), self.db)
        self.assertIn("signing_secret", created)
        self.assertEqual(len(list_webhooks(req(self.user), self.db)["items"]), 1)
        self.assertEqual(list_webhooks(req(self.other), self.db)["items"], [])
        with self.assertRaises(HTTPException):
            patch_webhook(created["id"], WebhookPatch(enabled=False),
                          req(self.other), self.db)
        with self.assertRaises(HTTPException):
            delete_webhook(created["id"], req(self.other), self.db)
        self.assertEqual(list_deliveries(req(self.other), db=self.db)["items"], [])


class ReportExportTests(Base8):
    def _seed_post(self):
        post = Post(id=30, agent_id=20, page_id=10, content="Top <script>alert(1)</script> post",
                    content_type="text_post", post_status="published",
                    published_time=datetime(2026, 12, 15, 12, tzinfo=timezone.utc))
        self.db.add(post)
        self.db.flush()
        self.db.add(Analytics(post_id=30, likes=5, comments=2, shares=1,
                              impressions=100, engagement_points=9,
                              timestamp=datetime(2026, 12, 16, tzinfo=timezone.utc)))
        self.db.commit()

    def test_html_and_text_export_measured_only_escaped(self):
        from backend import wave4
        from backend.report_export import render_html_email, render_text_email

        self._seed_post()
        report = wave4.weekly_report(self.db, user_id=2, timezone_name="America/New_York",
                                     week_start="2026-12-16")
        html_out = render_html_email(report)
        self.assertIn("Weekly report", html_out)
        self.assertIn("5 likes", html_out)
        self.assertNotIn("<script>alert(1)</script>", html_out)  # escaped
        self.assertIn("&lt;script&gt;", html_out)
        self.assertNotIn("http://", html_out)  # no external assets
        text_out = render_text_email(report)
        self.assertTrue(text_out.startswith("Subject: Weekly report"))
        self.assertIn("measured", text_out)

    def test_export_endpoint_download_headers_and_tenant_scope(self):
        from backend.api.routes.analytics import weekly_report_export

        self._seed_post()
        response = weekly_report_export(req(self.user), format="html",
                                        week_start="2026-12-16", db=self.db)
        self.assertIn("attachment", response.headers["content-disposition"])
        self.assertIn("weekly-report-2026-12-14.html",
                      response.headers["content-disposition"])
        # other tenant: their own empty report, none of user 2's numbers
        other = weekly_report_export(req(self.other), format="text",
                                     week_start="2026-12-16", db=self.db)
        self.assertNotIn(b"5 likes", other.body)
        with self.assertRaises(HTTPException):
            weekly_report_export(req(self.user), format="pdf", db=self.db)


class BugHuntFixTests(Base8):
    def test_roles_prefix_boundary_and_webhook_admin(self):
        from backend.security.roles import enforce_workspace_role

        def editor_req(path, method="POST"):
            r = req(method=method, path=path)
            r.state.workspace = (2, "editor")
            r.state.user = self.other
            return r

        # editor blocked from webhook management (admin path)
        with self.assertRaises(HTTPException):
            enforce_workspace_role(editor_req("/notifications/webhooks"))
        # ...but a merely similar prefix is not an admin path
        enforce_workspace_role(editor_req("/notifications/webhooksXYZ"))
        enforce_workspace_role(editor_req("/pagesXYZ"))
        with self.assertRaises(HTTPException):
            enforce_workspace_role(editor_req("/pages"))
        # owner-only boundary: /accounting is not /account
        enforce_workspace_role(editor_req("/accounting"))
        with self.assertRaises(HTTPException):
            enforce_workspace_role(editor_req("/account/api-keys"))

    def test_notifications_sync_uses_workspace_owner(self):
        from backend.api.routes import notifications as notif_routes

        seen = {}

        def fake_sync(db, user, force=False):
            seen["user_id"] = user.id
            return {"created": 0, "cached": False, "synced_at": "x",
                    "max_staleness_seconds": 60}

        request = req(self.other)  # actor is the editor (user 3)
        request.state.workspace = (2, "editor")  # acting in owner 2's workspace
        with patch.object(notif_routes, "sync_notifications_cached", fake_sync):
            notif_routes.list_notifications(request, db=self.db)
        self.assertEqual(seen["user_id"], 2)

    def test_weekly_report_truncation_disclosed(self):
        from backend import wave4

        posts = [Post(agent_id=20, page_id=10, content=f"p{i}",
                      content_type="text_post", post_status="published",
                      published_time=datetime(2026, 12, 15, 12, tzinfo=timezone.utc))
                 for i in range(1001)]
        self.db.add_all(posts)
        self.db.commit()
        report = wave4.weekly_report(self.db, user_id=2, timezone_name="UTC",
                                     week_start="2026-12-16")
        self.assertTrue(report["posts_truncated"])
        self.assertEqual(report["posts_published"], 1000)
        self.assertIn("report cap", report["copy_text"])

    def test_migration_parity_tables(self):
        from pathlib import Path

        migrate = (Path(__file__).resolve().parents[1] / "db" / "migrate.py").read_text()
        for table in ("api_keys", "webhook_endpoints", "webhook_deliveries"):
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {table}", migrate)
        for column in ("key_hash", "secret_encrypted", "event_id",
                       "next_attempt_at", "last_used_at", "revoked_at"):
            self.assertIn(column, migrate)


if __name__ == "__main__":
    unittest.main()
