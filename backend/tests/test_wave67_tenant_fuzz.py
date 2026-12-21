"""Wave 67 tenant-isolation + authz fuzz round 2.

Two seeded tenants (attacker user 1 / ids 100, victim user 2 / ids
200, victim rows carry a MARK2 marker). Systematically attempts
cross-tenant read/update/delete/export on every id-addressed route
enumerated from the app's OpenAPI spec, plus list/export/bulk/body-id
injection, workspace roles (viewer/editor/admin), API-key scopes and
expired/revoked keys, session fixation basics, and existence-oracle
comparisons (victim id vs nonexistent id must answer identically).

Found + fixed here: webhook list/deliveries were readable by
viewer/editor workspace members, exposing credential-bearing endpoint
URLs; reads now need admin+ like webhook mutations already did
(backend/security/roles.py).
"""
from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.api.main import create_app
from backend.models.ab_test import ABTest
from backend.models.agent import Agent
from backend.models.ai_video_job import AiVideoJob
from backend.models.analytics import Analytics
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.caption_job import CaptionJob
from backend.models.channel_asset import ChannelAsset
from backend.models.comment import Comment
from backend.models.content_series import ContentSeries, ContentSeriesPart
from backend.models.draft import Draft
from backend.models.engagement_task import EngagementTask
from backend.models.external_access import ApiKey, WebhookDelivery, WebhookEndpoint
from backend.models.feature_stack import CompetitorPage, TeamInvite, TeamMember
from backend.models.gateway_request import GatewayRequest
from backend.models.keyword_action import KeywordAction
from backend.models.media_asset import MediaAsset
from backend.models.media_pool import MediaPoolItem
from backend.models.notification import Notification
from backend.models.operations import Job
from backend.models.orchestrator_run import OrchestratorRun
from backend.models.page import Page
from backend.models.post import Post
from backend.models.sub_score import SubScore
from backend.models.topic import Topic
from backend.models.topic_source import TopicSource
from backend.models.user import User
from backend.models.user_workspace import CaptionStylePreset
from backend.models.wave4 import ContentIdea, UserTemplateStyle
from backend.security.auth import hash_password, token_digest
from config.settings import settings

PASSWORD = "fixture-password-2026"
# Global catalog / empty-result routes where a 2xx with a victim id is
# not a leak (no tenant data in the body; MARK2 asserted absent).
ALLOWED_2XX = {
    ("GET", "/agents/{agent_id}/activity"),      # [] for any foreign agent
    ("GET", "/niches/{niche_id}"),                # global niche catalog
    ("GET", "/pacing/{niche}"),                   # global pacing defaults
    ("GET", "/pacing/{niche}/log"),               # global pacing log
    ("GET", "/templates/{template_id}/preview"),  # built-in template render
    ("POST", "/media-pools/{kind}"),              # upload into OWN pool
}
PARAMS = {
    "agent_id": "200", "page_internal_id": "200", "post_id": "200",
    "comment_internal_id": "200", "competitor_id": "200", "draft_id": "200",
    "task_id": "200", "idea_id": "200", "series_id": "200",
    "topic_id": "200", "source_id": "200", "webhook_id": "200",
    "delivery_id": "200", "notification_id": "200", "key_id": "200",
    "session_id": token_digest("token-2"), "invite_id": "200",
    "member_id": "3", "style_id": "200", "preset_id": "200",
    "job_id": "200", "request_id": "gw-2", "thread_id": "thread-2",
    "test_id": "200", "item_id": "200", "alert_id": "post:200:failed:1",
    "action_id": "200", "part_number": "1", "kind": "product",
    "niche": "food", "niche_id": "food",
    "key": "manual_uploads/user_2/MARK2.png", "template_id": "quote",
    "confirmation_code": "nope", "operation_name": "op1",
}
BODY_OVERRIDES = {
    ("PATCH", "/team/members/{member_id}"): {"role": "viewer"},
    ("POST", "/topics/{topic_id}/status"): {"status": "skipped"},
    ("POST", "/orchestrator/runs/{thread_id}/approve"): {"decision": "approved"},
    ("POST", "/orchestrator/runs/{thread_id}/reject"): {"decision": "rejected"},
}


class TenantFuzzBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.encoded = hash_password(PASSWORD)

    def setUp(self):
        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.sessions = sessionmaker(engine, autoflush=False,
                                     expire_on_commit=False)
        now = datetime.now(timezone.utc)
        self.now = now
        with self.sessions() as db:
            for uid, base in ((1, 100), (2, 200)):
                m = f"MARK{uid}"
                db.add(User(id=uid, email=f"u{uid}@example.test",
                            password=self.encoded, daily_text_limit=50,
                            daily_image_limit=50))
                db.flush()
                db.add(Page(id=base, user_id=uid, page_id=str(base),
                            platform="facebook", access_token="tok" + m,
                            page_name="Page" + m))
                db.flush()
                db.add(Agent(id=base, user_id=uid, page_id=base,
                             name="Agent" + m, status="paused"))
                db.flush()
                db.add(Post(id=base, agent_id=base, page_id=base,
                            content="Post" + m, post_status="draft"))
                db.add(AuthSession(token_hash=token_digest(f"token-{uid}"),
                                   user_id=uid,
                                   expires_at=now + timedelta(hours=2)))
                db.flush()
                db.add(Comment(id=base, post_id=base, comment_id=str(base),
                               content="Comment" + m, reply_status="pending"))
                db.add(ApiKey(id=base, user_id=uid, name="Key" + m,
                              prefix="agk_x",
                              key_hash=hashlib.sha256(f"k{uid}".encode()).hexdigest(),
                              scopes=["read"], role="viewer"))
                db.add(WebhookEndpoint(
                    id=base, user_id=uid, url="https://127.0.0.1:9/" + m,
                    secret_encrypted="enc" + m,
                    event_types=["post.published"], enabled=True))
                db.flush()
                db.add(WebhookDelivery(id=base, endpoint_id=base, user_id=uid,
                                       event_type="post.published",
                                       event_id="ev" + m, payload={"m": m}))
                db.add(ContentIdea(id=base, user_id=uid, agent_id=base,
                                   title="Idea" + m))
                db.add(ContentSeries(id=base, user_id=uid, agent_id=base,
                                     page_id=base, title="Series" + m))
                db.flush()
                db.add(ContentSeriesPart(id=base, series_id=base,
                                         part_number=1, title="Part" + m))
                db.add(TopicSource(id=base, agent_id=base, kind="seed",
                                   config={"m": m}))
                db.flush()
                db.add(Topic(id=base, agent_id=base, source_id=base,
                             title="Topic" + m))
                db.add(Notification(id=base, user_id=uid, kind="info",
                                    title="Notif" + m, source_key="src" + m,
                                    event_at=now))
                db.add(EngagementTask(id=base, user_id=uid, agent_id=base,
                                      action_type="like",
                                      target_url="https://example.test/" + m,
                                      target_label=m))
                db.add(Draft(id=base, agent_id=base, page_id=base,
                             topic="Draft" + m))
                db.add(CompetitorPage(id=base, user_id=uid,
                                      platform_page_id=str(base),
                                      label="Comp" + m))
                db.add(CaptionStylePreset(id=base, user_id=uid,
                                          name="Preset" + m))
                db.add(UserTemplateStyle(id=base, user_id=uid, name="Style" + m,
                                         base_template_id="quote"))
                db.add(MediaPoolItem(
                    id=base, user_id=uid, pool_kind="product", label=m,
                    filename=m + ".png",
                    storage_key=f"manual_uploads/user_{uid}/{m}.png",
                    media_url=f"/media-files/manual_uploads/user_{uid}/{m}.png"))
                db.add(KeywordAction(id=base, agent_id=base,
                                     keyword="kw" + str(uid), reply_text=m))
                db.add(OrchestratorRun(id=base, agent_id=base, user_id=uid,
                                       thread_id=f"thread-{uid}",
                                       state_json={"m": m}))
                db.add(ABTest(id=base, agent_id=base, niche="food",
                              kind="template", template_a="a", template_b="b",
                              topic=m))
                db.add(Job(id=f"job-{uid}", user_id=uid, kind="test",
                           fingerprint="fp" + m, payload={"m": m},
                           status="failed"))
                db.add(CaptionJob(id=base, user_id=uid, agent_id=base,
                                  source_path="/tmp/" + m + ".mp4",
                                  status="failed", transcript_json=m))
                db.add(AiVideoJob(id=base, user_id=uid, agent_id=base,
                                  status="failed", prompt=m))
                db.add(GatewayRequest(id=f"gw-{uid}", user_id=uid, kind="text",
                                      status="done", prompt_json={"m": m},
                                      response_text=m,
                                      expires_at=now + timedelta(hours=1)))
                db.add(MediaAsset(id=base, agent_id=base, kind="image",
                                  provider="x", prompt=m))
                db.add(ChannelAsset(id=base, user_id=uid, agent_id=base,
                                    platform="facebook", page_id=base,
                                    form="quote", text=m))
                db.add(SubScore(id=base, agent_id=base, subject_type="agent",
                                subject_id=base, composite=9.9))
                db.add(Analytics(id=base, post_id=base, impressions=777))
            # Workspace members of victim: 3 viewer, 4 editor, 5 admin.
            for uid, role in ((3, "viewer"), (4, "editor"), (5, "admin")):
                db.add(User(id=uid, email=f"u{uid}@example.test",
                            password=self.encoded))
                db.flush()
                db.add(AuthSession(token_hash=token_digest(f"token-{uid}"),
                                   user_id=uid,
                                   expires_at=now + timedelta(hours=2)))
                db.add(TeamMember(id=200 + uid, owner_id=2, member_id=uid,
                                  role=role))
            db.add(TeamInvite(
                id=200, owner_id=2, role="viewer",
                invited_email="inv@example.test",
                token_digest=hashlib.sha256(b"invite-token-2").hexdigest(),
                expires_at=now + timedelta(days=1)))
            db.commit()
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        root = Path(media.name)
        for uid in (1, 2):
            for rel in (f"manual_uploads/user_{uid}/MARK{uid}.png",
                        f"agent_{uid * 100}/quote_image/1.png"):
                path = root / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"img" + str(uid).encode())
        app = create_app()
        # Point every already-imported backend module's SessionLocal at
        # the fixture DB (routes/services import it by name).
        for name, module in list(sys.modules.items()):
            if name.startswith("backend") and hasattr(module, "SessionLocal"):
                patcher = patch(name + ".SessionLocal", self.sessions)
                patcher.start()
                self.addCleanup(patcher.stop)
        patcher = patch.multiple(
            settings, media_local_dir=str(root),
            token_encryption_key=Fernet.generate_key().decode(),
            proxy_shared_secret=None, cron_secret=None)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = TestClient(app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)
        self.h = {"Authorization": "Bearer token-1"}       # attacker
        self.h2 = {"Authorization": "Bearer token-2"}      # victim

    def assert_no_victim(self, response, label=""):
        self.assertNotIn("MARK2", response.text, label)
        self.assertNotIn("u2@example.test", response.text, label)

    def victim_intact(self):
        with self.sessions() as db:
            self.assertEqual(db.get(Agent, 200).name, "AgentMARK2")
            self.assertEqual(db.get(Agent, 200).status, "paused")
            self.assertEqual(db.get(Post, 200).content, "PostMARK2")
            self.assertIsNotNone(db.get(Page, 200))
            self.assertIsNotNone(db.get(WebhookEndpoint, 200))
            self.assertIsNotNone(db.get(ContentIdea, 200))
            self.assertIsNotNone(db.get(ContentSeries, 200))
            self.assertEqual(db.get(Topic, 200).title, "TopicMARK2")
            self.assertIsNone(db.get(Notification, 200).read_at)
            self.assertIsNone(db.get(ApiKey, 200).revoked_at)
            self.assertEqual(db.get(TeamMember, 203).role, "viewer")
            self.assertIsNone(db.get(TeamInvite, 200).revoked_at)
        # Victim session was not revoked by the attacker.
        self.assertEqual(self.client.get("/auth/me", headers=self.h2).status_code, 200)


class IdRouteMatrixTests(TenantFuzzBase):
    def test_every_id_route_refuses_cross_tenant(self):
        spec = self.client.get("/openapi.json").json()
        schemas = spec.get("components", {}).get("schemas", {})

        def value(schema, name=""):
            if not isinstance(schema, dict):
                return "x"
            if "$ref" in schema:
                return value(schemas.get(schema["$ref"].split("/")[-1], {}), name)
            if "enum" in schema:
                return schema["enum"][0]
            if "anyOf" in schema:
                for option in schema["anyOf"]:
                    if option.get("type") != "null":
                        return value(option, name)
                return None
            if "allOf" in schema:
                return value(schema["allOf"][0], name)
            kind = schema.get("type")
            if kind == "object" or "properties" in schema:
                props = schema.get("properties", {})
                return {k: value(props[k], k)
                        for k in schema.get("required", []) if k in props}
            if kind == "array":
                return [value(schema.get("items", {}), name)]
            if kind == "integer":
                return 200 if "id" in name else 1
            if kind == "number":
                return 1.0
            if kind == "boolean":
                return True
            if schema.get("format") == "date-time":
                return self.now.isoformat()
            if schema.get("format") == "date":
                return "2026-12-20"
            if "email" in name:
                return "a@example.test"
            if "url" in name:
                return "https://example.test/x"
            return "x"

        tested = 0
        for path, ops in sorted(spec["paths"].items()):
            if "{" not in path:
                continue
            for method, op in sorted(ops.items()):
                if method in ("head", "options"):
                    continue
                url = path
                for key, val in PARAMS.items():
                    url = url.replace("{" + key + "}", val)
                if path.startswith("/jobs/"):
                    url = url.replace("/200", "/job-2")
                self.assertNotIn("{", url, f"unmapped param in {path}")
                label = f"{method.upper()} {path}"
                if (method.upper(), path) == ("POST", "/media-pools/{kind}"):
                    response = self.client.post(
                        url, headers=self.h,
                        files={"file": ("x.png", b"\x89PNG\r\n\x1a\n" + b"0" * 64,
                                        "image/png")})
                else:
                    body = BODY_OVERRIDES.get((method.upper(), path))
                    if body is None:
                        content = op.get("requestBody", {}).get("content", {})
                        if "application/json" in content:
                            body = value(content["application/json"].get("schema", {}))
                            if not isinstance(body, dict):
                                body = {}
                    params = {p["name"]: value(p.get("schema", {}), p["name"])
                              for p in op.get("parameters", [])
                              if p.get("in") == "query" and p.get("required")}
                    response = self.client.request(
                        method.upper(), url, headers=self.h, json=body,
                        params=params)
                tested += 1
                self.assert_no_victim(response, label)
                self.assertLess(response.status_code, 500,
                                f"{label} -> {response.status_code} {response.text[:200]}")
                if response.status_code < 300:
                    self.assertIn((method.upper(), path), ALLOWED_2XX,
                                  f"cross-tenant success {label}")
        self.assertGreaterEqual(tested, 110)
        self.victim_intact()

    def test_existence_oracle_pairs_answer_identically(self):
        pairs = [("/agents/200", "/agents/999999"),
                 ("/posts/200", "/posts/999999"),
                 ("/pages/200", "/pages/999999"),
                 ("/series/200", "/series/999999"),
                 ("/jobs/job-2", "/jobs/nope"),
                 ("/gateway/requests/gw-2", "/gateway/requests/nope"),
                 ("/agents/200/activity", "/agents/999999/activity")]
        for victim_url, ghost_url in pairs:
            a = self.client.get(victim_url, headers=self.h)
            b = self.client.get(ghost_url, headers=self.h)
            self.assertEqual((a.status_code, a.text), (b.status_code, b.text),
                             victim_url)


class ListExportBulkTests(TenantFuzzBase):
    def test_lists_and_exports_contain_only_own_tenant(self):
        urls = [
            "/agents?user_id=2", "/pages?user_id=2", "/posts", "/comments",
            "/ideas", "/series", "/topics?agent_id=200",
            "/topics/sources?agent_id=200", "/drafts",
            "/engagement/tasks?user_id=2", "/notifications",
            "/notifications/webhooks", "/notifications/webhooks/deliveries",
            "/account/api-keys", "/account/sessions", "/jobs",
            "/competitors", "/media-pools", "/templates/styles",
            "/captions/presets", "/captions", "/manual/ai-video/jobs",
            "/manual/keywords?agent_id=200", "/influencers", "/ab/tests",
            "/orchestrator/runs", "/dashboard/overview?user_id=2",
            "/dashboard/top-comments?user_id=2", "/analytics/top-posts",
            "/analytics/weekly-report", "/analytics/weekly-report/export",
            "/operations/export.csv", "/operations/activity",
            "/operations/alerts", "/workspace/export", "/team",
            "/comments?agent_id=200", "/posts?agent_id=200",
            "/analytics/top-posts?agent_id=200", "/search?q=MARK",
            "/learning/subscores?subject_type=agent&subject_id=200",
            "/calendar?from_iso=2026-12-01T00:00:00Z"
            "&to_iso=2027-01-31T00:00:00Z&agent_id=200",
        ]
        for url in urls:
            response = self.client.get(url, headers=self.h)
            self.assertLess(response.status_code, 500, url)
            self.assert_no_victim(response, url)

    def test_bulk_and_body_id_injection(self):
        attempts = [
            ("/agents/bulk", {"agent_ids": [200], "action": "pause"}),
            ("/comments/bulk", {"comment_ids": [200], "action": "ignore"}),
            ("/engagement/tasks/bulk", {"task_ids": [200], "action": "approve"}),
            ("/evergreen/bulk", {"ids": [200], "evergreen": True}),
            ("/ideas/bulk-action", {"ids": [200], "action": "archive"}),
            ("/jobs/bulk-cancel", {"ids": ["job-2"]}),
            ("/notifications/bulk-read", {"ids": [200]}),
            ("/posts/bulk", {"ids": [200], "action": "delete"}),
            ("/topics/bulk-delete", {"agent_id": 200, "topic_ids": [200]}),
            ("/topics/bulk-delete", {"agent_id": 100, "topic_ids": [200]}),
            ("/posts", {"agent_id": 200, "page_id": 200, "content": "x"}),
            ("/posts", {"agent_id": 100, "page_id": 200, "content": "x"}),
            ("/agents", {"user_id": 2, "name": "x", "page_id": 200}),
            ("/agents", {"user_id": 1, "name": "x", "page_id": 200}),
            ("/influencers", {"user_id": 2, "name": "x", "page_ids": [200]}),
            ("/ideas", {"title": "x", "agent_id": 200}),
            ("/series", {"title": "x", "agent_id": 200, "page_id": 200}),
            ("/series", {"title": "x", "agent_id": 100, "page_id": 200}),
            ("/manual/keywords", {"agent_id": 200, "keyword": "zz",
                                  "reply_text": "x"}),
            ("/manual/typed", {"agent_id": 200, "text": "hello world caption"}),
            ("/browser/capture", {"agent_id": 200, "url": "https://example.test"}),
            ("/templates/styles/duplicate", {"style_id": 200}),
            ("/pages/connect", {"user_id": 2, "page_id": "200",
                                "page_name": "x", "access_token": "t"}),
            ("/workspace/import", {"duplicate_policy": "replace",
                                   "agents": [{"id": 200, "name": "PWNED"}]}),
            ("/operations/alerts/acknowledge-all",
             {"alert_ids": ["post:200:failed:1"]}),
        ]
        for url, body in attempts:
            response = self.client.post(url, headers=self.h, json=body)
            self.assert_no_victim(response, url)
            if response.status_code < 300:
                payload = response.json()
                succeeded = payload.get("succeeded", payload.get("changed", 0))
                self.assertEqual(succeeded, 0, f"{url} {response.text[:200]}")
        self.victim_intact()

    def test_mass_assignment_cannot_escalate_or_move_rows(self):
        self.client.patch("/account", headers=self.h, json={
            "timezone": "America/New_York", "daily_text_limit": 5,
            "daily_image_limit": 5, "plan": "admin", "is_admin": True})
        self.client.patch("/agents/100", headers=self.h, json={"user_id": 2})
        response = self.client.patch("/agents/100", headers=self.h,
                                     json={"page_ids": [200]})
        self.assertGreaterEqual(response.status_code, 400)
        self.client.patch("/posts/100", headers=self.h,
                          json={"page_id": 200, "agent_id": 200})
        with self.sessions() as db:
            self.assertEqual(db.get(User, 1).plan, "free")
            self.assertEqual(db.get(Agent, 100).user_id, 1)
            self.assertEqual(db.get(Agent, 100).page_id, 100)
            self.assertEqual(db.get(Post, 100).page_id, 100)


class RoleMatrixTests(TenantFuzzBase):
    def _hdr(self, uid, workspace=2):
        return {"Authorization": f"Bearer token-{uid}",
                "X-Workspace-Owner-Id": str(workspace)}

    def test_viewer_editor_admin_boundaries(self):
        viewer, editor, admin = self._hdr(3), self._hdr(4), self._hdr(5)
        # Viewer: read workspace content, nothing mutating, no exports,
        # no account, no webhook URLs (Wave 67 fix).
        self.assertEqual(self.client.get("/agents/200", headers=viewer).status_code, 200)
        for method, url, body in [
                ("PATCH", "/agents/200", {"description": "v"}),
                ("POST", "/posts", {"agent_id": 200, "page_id": 200, "content": "v"}),
                ("DELETE", "/pages/200", None),
                ("POST", "/team/invites", {"role": "viewer"}),
                ("PATCH", "/dm-automation/agents/200", {"enabled": True}),
                ("DELETE", "/notifications/webhooks/200", None)]:
            response = self.client.request(method, url, headers=viewer, json=body)
            self.assertEqual(response.status_code, 403, f"viewer {method} {url}")
        for url in ("/workspace/export", "/operations/export.csv", "/account",
                    "/account/api-keys", "/notifications/webhooks",
                    "/notifications/webhooks/deliveries"):
            self.assertEqual(self.client.get(url, headers=viewer).status_code,
                             403, f"viewer GET {url}")
        # Editor: content yes; pages/team/dm/webhooks/account/export no.
        self.assertEqual(self.client.patch(
            "/agents/200", headers=editor,
            json={"description": "by editor"}).status_code, 200)
        for method, url, body in [
                ("POST", "/pages/connect",
                 {"user_id": 2, "page_id": "999", "page_name": "x",
                  "access_token": "t"}),
                ("DELETE", "/pages/200", None),
                ("POST", "/team/invites", {"role": "viewer"}),
                ("PATCH", "/dm-automation/agents/200", {"enabled": True}),
                ("DELETE", "/notifications/webhooks/200", None),
                ("PATCH", "/team/members/4", {"role": "admin"})]:
            response = self.client.request(method, url, headers=editor, json=body)
            self.assertEqual(response.status_code, 403, f"editor {method} {url}")
        for url in ("/workspace/export", "/operations/export.csv", "/account",
                    "/notifications/webhooks",
                    "/notifications/webhooks/deliveries"):
            self.assertEqual(self.client.get(url, headers=editor).status_code,
                             403, f"editor GET {url}")
        # Admin: export/webhooks/team yes; owner's account no; owner
        # cannot be demoted/removed (implicit member).
        self.assertEqual(self.client.get("/workspace/export", headers=admin).status_code, 200)
        self.assertEqual(self.client.get("/notifications/webhooks", headers=admin).status_code, 200)
        self.assertEqual(self.client.get("/account", headers=admin).status_code, 403)
        self.assertEqual(self.client.patch(
            "/team/members/2", headers=admin,
            json={"role": "viewer"}).status_code, 404)
        self.assertEqual(self.client.delete(
            "/team/members/2", headers=admin).status_code, 404)
        # Owner still reads own webhooks without any header.
        self.assertEqual(self.client.get(
            "/notifications/webhooks", headers=self.h2).status_code, 200)

    def test_workspace_header_non_member_and_garbage(self):
        for header in ("2", "999"):
            response = self.client.get(
                "/agents?user_id=2",
                headers={**self.h, "X-Workspace-Owner-Id": header})
            self.assertEqual(response.status_code, 403, header)
        for header in ("abc", "-1", "0", "99999999999999999999"):
            response = self.client.get(
                "/agents?user_id=1",
                headers={**self.h, "X-Workspace-Owner-Id": header})
            self.assertIn(response.status_code, (400, 403), header)
        # Addressed invite cannot be accepted by a different account.
        response = self.client.post("/team/invites/accept", headers=self.h,
                                    json={"token": "invite-token-2"})
        self.assertEqual(response.status_code, 403)


class ApiKeyTests(TenantFuzzBase):
    def test_key_scopes_roles_expiry_revocation(self):
        from backend import external_access as ea

        keys = {}
        with self.sessions() as db:
            for name, scopes, role in [
                    ("read-viewer", ["read"], "viewer"),
                    ("write-editor", ["write"], "editor"),
                    ("rw-editor", ["read", "write"], "editor"),
                    ("write-viewer", ["write"], "viewer")]:
                _row, plain = ea.create_api_key(
                    db, user_id=1, name=name, scopes=scopes, role=role)
                keys[name] = plain
            row, plain = ea.create_api_key(
                db, user_id=1, name="expired", scopes=["read", "write"],
                role="editor", expires_at=self.now + timedelta(days=1))
            row.expires_at = self.now - timedelta(days=1)
            db.commit()
            keys["expired"] = plain
            row, plain = ea.create_api_key(
                db, user_id=1, name="revoked", scopes=["read", "write"],
                role="editor")
            row.revoked_at = self.now
            db.commit()
            keys["revoked"] = plain

        def hdr(name, **extra):
            return {"Authorization": "Bearer " + keys[name], **extra}

        self.assertEqual(self.client.get("/agents/100", headers=hdr("read-viewer")).status_code, 200)
        self.assertEqual(self.client.get("/agents/200", headers=hdr("read-viewer")).status_code, 404)
        self.assertEqual(self.client.patch("/agents/100", headers=hdr("read-viewer"),
                                           json={"description": "x"}).status_code, 403)
        self.assertEqual(self.client.get("/agents/100", headers=hdr("write-editor")).status_code, 403)
        self.assertEqual(self.client.patch("/agents/100", headers=hdr("write-editor"),
                                           json={"description": "x"}).status_code, 200)
        self.assertEqual(self.client.patch("/agents/100", headers=hdr("write-viewer"),
                                           json={"description": "x"}).status_code, 403)
        for name in ("read-viewer", "rw-editor"):
            for url in ("/account", "/workspace/export", "/team",
                        "/notifications/webhooks", "/operations/export.csv"):
                self.assertEqual(
                    self.client.get(url, headers=hdr(name)).status_code, 403,
                    f"{name} GET {url}")
            # A key is bound to its owner's workspace.
            self.assertEqual(self.client.get(
                "/agents/200",
                headers=hdr(name, **{"X-Workspace-Owner-Id": "2"})).status_code,
                403, name)
        for name in ("expired", "revoked"):
            self.assertEqual(self.client.get(
                "/agents/100", headers=hdr(name)).status_code, 401, name)


class SessionAndMediaTests(TenantFuzzBase):
    def test_session_fixation_logout_and_token_transport(self):
        fresh = TestClient(create_app(), raise_server_exceptions=False)
        self.addCleanup(fresh.close)
        self.assertEqual(fresh.get("/auth/me?token=token-1").status_code, 401)
        response = fresh.post(
            "/auth/login",
            json={"email": "u1@example.test", "password": PASSWORD},
            headers={"Cookie": "agentic_session=attacker-fixed-token"})
        self.assertEqual(response.status_code, 200, response.text)
        cookie = response.headers.get("set-cookie", "")
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=lax", cookie)
        self.assertNotIn("attacker-fixed-token", cookie)
        self.assertEqual(fresh.get(
            "/auth/me",
            headers={"Authorization": "Bearer attacker-fixed-token"}
        ).status_code, 401)
        self.assertEqual(fresh.get("/auth/me").status_code, 200)
        self.assertEqual(fresh.post("/auth/logout").status_code, 200)
        self.assertEqual(fresh.get("/auth/me").status_code, 401)

    def test_private_media_and_signed_url_tamper(self):
        for url in ("/media-files/manual_uploads/user_2/MARK2.png",
                    "/media-files/agent_200/quote_image/1.png",
                    "/media-files/manual_uploads/user_1/../user_2/MARK2.png",
                    "/media-files/manual_uploads%2fuser_2%2fMARK2.png"):
            response = self.client.get(url, headers=self.h)
            self.assertIn(response.status_code, (400, 404), url)
        self.assertEqual(self.client.get(
            "/media-files/agent_100/quote_image/1.png",
            headers=self.h).status_code, 200)
        from backend.security.signed_media import signed_media_url
        with patch.object(settings, "public_base_url", "https://example.test"):
            url = signed_media_url("/media-files/manual_uploads/user_1/MARK1.png")
        self.assertIsNotNone(url)
        from urllib.parse import urlparse
        parsed = urlparse(url)
        self.assertEqual(self.client.get(
            parsed.path + "?" + parsed.query).status_code, 200)
        tampered = (parsed.path.replace("user_1/MARK1", "user_2/MARK2")
                    + "?" + parsed.query)
        self.assertIn(self.client.get(tampered).status_code, (401, 404))

    def test_internal_endpoints_fail_closed_without_secret(self):
        for url, body in (("/internal/cron/tick", {}),
                          ("/internal/gateway/claim", {}),
                          ("/internal/gateway/respond",
                           {"id": "gw-2", "text": "x"}),
                          ("/internal/gateway/fail",
                           {"id": "gw-2", "error": "x"})):
            for headers in ({}, self.h):
                response = self.client.post(url, headers=headers, json=body)
                self.assertIn(response.status_code, (401, 403, 503), url)
                self.assert_no_victim(response, url)


if __name__ == "__main__":
    unittest.main()
