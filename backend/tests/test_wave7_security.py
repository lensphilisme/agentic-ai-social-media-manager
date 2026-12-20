"""Wave 7 security audit: series / caption-ab / pages-health /
data-deletion endpoints.

Fuzz matrix proved here, over real HTTP (TestClient + tenant-scoped
sessions + workspace role guard + rate-limit middleware):

- Tenant isolation: a second account attacking the first account's
  series (get/patch/schedule/cancel/delete, foreign agent/page on
  create and on schedule-swap), caption-ab (foreign agent), AB tests
  (get/decide/apply-winner/list/performance/create with foreign
  agent, decision on a foreign-only niche) and pages/health
  (list with foreign user_id, single health, get, language,
  disconnect) gets 404 — never the other tenant's data — and nothing
  mutates. Anonymous is 401; a non-member workspace header is 403;
  a malformed/non-positive workspace header is 400 (no silent
  fall-back to the actor's own workspace).
- Role matrix in owner 1's workspace: viewer reads series + page
  health and may run the read-only caption-ab compare, but every
  mutation (series patch/cancel/delete/schedule, AB decide/apply,
  page language/disconnect) is 403. Editor edits/schedules/cancels/
  deletes series and decides/applies AB winners, but cannot touch
  Pages (language/disconnect 403). Admin can do all of those.
- Audit completeness: series schedule/cancel/delete/apply-template, AB decide
  (on transition) and AB apply-winner (on real application) and
  page disconnect write SecurityEvent rows naming the actor (an
  editor/admin action is distinguishable from the owner's); the
  pre-existing AgentActionLog row for apply-winner still lands.
  Failed/foreign/no-op actions write no audit row. Data deletion
  writes one event per affected owner with that owner's page count
  only (no cross-owner total leak).
- Rate limits: writes (caption-ab, series create) draw the strict
  per-account write bucket; page-health reads draw the larger read
  bucket; the data-deletion callback/status have their own buckets
  (30/min and 60/min) separate from the cron tick's.
"""
import base64
import hashlib
import hmac
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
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
from backend.models.ab_test import ABTest, ABTestResult
from backend.models.agent import Agent
from backend.models.agent_action_log import AgentActionLog
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.content_series import ContentSeries, ContentSeriesPart
from backend.models.data_deletion import DataDeletionRequest
from backend.models.feature_stack import TeamMember
from backend.models.operations import SecurityEvent
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.security.auth import token_digest
from backend.security.crypto import encrypt_token
from config.settings import settings

OWNER, OTHER, VIEWER, EDITOR, ADMIN, OUTSIDER = 1, 2, 3, 4, 5, 6
CAPTION = "This is a long enough caption for testing purposes today."


class Wave7SecurityBase(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        for target, value in (
            ("token_encryption_key", Fernet.generate_key().decode()),
            ("proxy_shared_secret", ""),
        ):
            patcher = patch.object(settings, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        patcher = patch("backend.db.session.SessionLocal", self.sessions)
        patcher.start()
        self.addCleanup(patcher.stop)
        with self.sessions() as db:
            for uid in range(1, 7):
                db.add(User(id=uid, email=f"w7-{uid}@example.test",
                            password="x" * 30, timezone="America/New_York"))
            db.flush()
            for uid in (OWNER, OTHER):
                db.add(Page(id=uid, user_id=uid, platform="facebook",
                            page_id=f"pg-{uid}", page_name=f"Page {uid} secret",
                            access_token=encrypt_token("page-token")))
                db.flush()
                db.add(Agent(id=uid, user_id=uid, page_id=uid,
                             name=f"Agent {uid}", status="active",
                             guardrails={}))
                series = ContentSeries(
                    id=uid, user_id=uid, agent_id=uid, page_id=uid,
                    title=f"Series {uid} secret", status="planned",
                    part_count=2, cadence_hours=24)
                series.parts = [
                    ContentSeriesPart(part_number=1, title="One",
                                      body=f"body one {uid} secret"),
                    ContentSeriesPart(part_number=2, title="Two",
                                      body=f"body two {uid}"),
                ]
                db.add(series)
                db.add(ABTest(
                    id=uid, agent_id=uid, niche=f"niche-{uid}",
                    kind="caption_template", template_a="hormozi_classic",
                    template_b="bold_pop", status="awaiting_metrics"))
            # Measured rows so owner 1's test can really decide/apply:
            # 3 samples each, A clearly ahead.
            for rate in (0.10, 0.11, 0.09):
                db.add(ABTestResult(ab_test_id=1, template_key="hormozi_classic",
                                    impressions=1000, engagement_rate=rate,
                                    engagement_points=100))
            for rate in (0.01, 0.02, 0.01):
                db.add(ABTestResult(ab_test_id=1, template_key="bold_pop",
                                    impressions=1000, engagement_rate=rate,
                                    engagement_points=10))
            for uid, role in ((VIEWER, "viewer"), (EDITOR, "editor"),
                              (ADMIN, "admin")):
                db.add(TeamMember(owner_id=OWNER, member_id=uid, role=role))
            for uid in range(1, 7):
                db.add(AuthSession(
                    user_id=uid, token_hash=token_digest(f"w7-tok-{uid}"),
                    expires_at=self.now + timedelta(hours=2)))
            db.commit()
        self.client = TestClient(create_app(), raise_server_exceptions=False)
        self.addCleanup(self.client.close)

    def headers(self, uid, workspace=None):
        headers = {"Authorization": f"Bearer w7-tok-{uid}"}
        if workspace is not None:
            headers["X-Workspace-Owner-Id"] = str(workspace)
        return headers

    def events(self, event_type=None):
        with self.sessions() as db:
            q = db.query(SecurityEvent)
            if event_type:
                q = q.filter(SecurityEvent.event_type == event_type)
            return [(e.user_id, e.event_type, e.detail)
                    for e in q.order_by(SecurityEvent.id).all()]


class TenantIsolationTests(Wave7SecurityBase):
    def test_cross_user_series_404_and_no_mutation(self):
        h = self.headers(OTHER)
        start = (self.now + timedelta(days=1)).isoformat()
        cases = [
            ("get", "/series/1", {}),
            ("patch", "/series/1/parts/1", {"json": {"body": "hacked"}}),
            ("post", "/series/1/schedule", {"json": {"start_at": start}}),
            ("post", "/series/1/cancel", {"json": {}}),
            ("delete", "/series/1", {}),
            ("post", "/series", {"json": {
                "title": "x", "agent_id": OWNER, "part_count": 2,
                "parts": [{"body": "a"}, {"body": "b"}]}}),
            ("post", "/series", {"json": {
                "title": "x", "agent_id": OTHER, "page_id": OWNER,
                "part_count": 2, "parts": [{"body": "a"}, {"body": "b"}]}}),
        ]
        for method, url, kwargs in cases:
            r = getattr(self.client, method)(url, headers=h, **kwargs)
            self.assertEqual(r.status_code, 404, (method, url, r.text))
            self.assertNotIn("secret", r.text)
        # Schedule-swap onto the foreign agent/page: 404 and the
        # attacker's own series keeps its original agent/page
        # (the route mutates before validating; rollback must undo).
        r = self.client.post(
            "/series/2/schedule", headers=h,
            json={"agent_id": OWNER, "page_id": OWNER, "start_at": start})
        self.assertEqual(r.status_code, 404, r.text)
        with self.sessions() as db:
            mine = db.get(ContentSeries, 1)
            self.assertEqual(mine.status, "planned")
            self.assertEqual(mine.parts[0].body, "body one 1 secret")
            theirs = db.get(ContentSeries, 2)
            self.assertEqual((theirs.agent_id, theirs.page_id), (OTHER, OTHER))
            self.assertEqual(db.query(Post).count(), 0)
        self.assertEqual(self.events(), [])

    def test_cross_user_caption_ab_and_ab_tests_404(self):
        h = self.headers(OTHER)
        r = self.client.post("/workspace/caption-ab", headers=h, json={
            "caption": CAPTION, "agent_id": OWNER})
        self.assertEqual(r.status_code, 404, r.text)
        cases = [
            ("get", "/ab/tests/1", {}),
            ("post", "/ab/tests/1/decide", {"json": {}}),
            ("post", "/ab/tests/1/apply-winner", {"json": {}}),
            ("get", "/ab/tests?agent_id=1", {}),
            ("get", "/ab/performance?agent_id=1", {}),
            ("post", "/ab/tests", {"json": {
                "agent_id": OWNER, "niche": "n", "kind": "caption_template",
                "template_a": "a", "template_b": "b"}}),
        ]
        for method, url, kwargs in cases:
            r = getattr(self.client, method)(url, headers=h, **kwargs)
            self.assertEqual(r.status_code, 404, (method, url, r.text))
        # Decision on a niche only the other tenant measured: no
        # evidence leaks — the caller's default wins with 0 samples.
        r = self.client.get("/ab/decision", headers=h, params={
            "niche": "niche-1", "candidates": "hormozi_classic,bold_pop",
            "default": "bold_pop"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["evidence"]["samples_a"], 0)
        self.assertIsNone(r.json()["evidence"]["ab_test_id"])
        with self.sessions() as db:
            test = db.get(ABTest, 1)
            self.assertEqual(test.status, "awaiting_metrics")
            self.assertIsNone(test.winner)
            self.assertEqual(db.get(Agent, 1).guardrails, {})
            self.assertEqual(db.query(AgentActionLog).count(), 0)
        self.assertEqual(self.events(), [])

    def test_cross_user_pages_health_404(self):
        h = self.headers(OTHER)
        for url in ("/pages/health?user_id=1", "/pages/1/health", "/pages/1"):
            r = self.client.get(url, headers=h)
            self.assertEqual(r.status_code, 404, (url, r.text))
            self.assertNotIn("secret", r.text)
        r = self.client.patch("/pages/1/language", headers=h,
                              json={"caption_language": "es"})
        self.assertEqual(r.status_code, 404, r.text)
        r = self.client.delete("/pages/1", headers=h)
        self.assertEqual(r.status_code, 404, r.text)
        with self.sessions() as db:
            page = db.get(Page, 1)
            self.assertTrue(page.access_token)
            self.assertIsNone(page.caption_language)
        self.assertEqual(self.events(), [])
        # Own health still works.
        r = self.client.get("/pages/health?user_id=2", headers=h)
        self.assertEqual([p["page_id"] for p in r.json()["pages"]], [2])
        r = self.client.get("/pages/2/health", headers=h)
        self.assertEqual(r.status_code, 200, r.text)

    def test_anonymous_nonmember_and_bad_workspace_header(self):
        self.assertEqual(self.client.get("/series/1").status_code, 401)
        self.assertEqual(
            self.client.get("/pages/1/health").status_code, 401)
        self.assertEqual(self.client.post(
            "/workspace/caption-ab", json={"caption": CAPTION}).status_code,
            401)
        r = self.client.get("/series/1",
                            headers=self.headers(OUTSIDER, workspace=OWNER))
        self.assertEqual(r.status_code, 403, r.text)
        self.assertNotIn("secret", r.text)
        for bad in ("abc", "0", "-5", "1.5"):
            headers = {**self.headers(OWNER), "X-Workspace-Owner-Id": bad}
            r = self.client.get("/series", headers=headers)
            self.assertEqual(r.status_code, 400, (bad, r.text))


class RoleMatrixTests(Wave7SecurityBase):
    def test_viewer_reads_and_caption_ab_but_never_mutates(self):
        h = self.headers(VIEWER, workspace=OWNER)
        self.assertEqual(self.client.get("/series/1", headers=h).status_code, 200)
        r = self.client.get("/pages/health?user_id=1", headers=h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual([p["page_id"] for p in r.json()["pages"]], [1])
        # Health list keyed by the viewer's own id is another tenant.
        self.assertEqual(self.client.get(
            f"/pages/health?user_id={VIEWER}", headers=h).status_code, 404)
        # Caption A/B compare is read-only compute: allowed, and it
        # mutates/audits nothing.
        r = self.client.post("/workspace/caption-ab", headers=h, json={
            "caption": CAPTION, "agent_id": OWNER})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["variants"])
        start = (self.now + timedelta(days=1)).isoformat()
        cases = [
            ("post", "/series", {"json": {"title": "x", "part_count": 2}}),
            ("patch", "/series/1/parts/1", {"json": {"body": "hacked"}}),
            ("post", "/series/1/schedule", {"json": {"start_at": start}}),
            ("post", "/series/1/cancel", {"json": {}}),
            ("delete", "/series/1", {}),
            ("post", "/ab/tests/1/decide", {"json": {}}),
            ("post", "/ab/tests/1/apply-winner", {"json": {}}),
            ("patch", "/pages/1/language", {"json": {"caption_language": "es"}}),
            ("delete", "/pages/1", {}),
        ]
        for method, url, kwargs in cases:
            r = getattr(self.client, method)(url, headers=h, **kwargs)
            self.assertEqual(r.status_code, 403, (method, url, r.text))
        with self.sessions() as db:
            self.assertEqual(db.get(ContentSeries, 1).status, "planned")
            self.assertEqual(db.get(ABTest, 1).status, "awaiting_metrics")
            self.assertTrue(db.get(Page, 1).access_token)
        self.assertEqual(self.events(), [])

    def test_editor_content_yes_pages_no(self):
        h = self.headers(EDITOR, workspace=OWNER)
        self.assertEqual(self.client.get(
            "/pages/health?user_id=1", headers=h).status_code, 200)
        r = self.client.post("/workspace/caption-ab", headers=h, json={
            "caption": CAPTION, "agent_id": OWNER})
        self.assertEqual(r.status_code, 200, r.text)
        for method, url, kwargs in (
            ("patch", "/pages/1/language", {"json": {"caption_language": "es"}}),
            ("delete", "/pages/1", {}),
        ):
            r = getattr(self.client, method)(url, headers=h, **kwargs)
            self.assertEqual(r.status_code, 403, (method, url, r.text))
        with self.sessions() as db:
            self.assertTrue(db.get(Page, 1).access_token)

    def test_admin_pages_yes(self):
        h = self.headers(ADMIN, workspace=OWNER)
        r = self.client.patch("/pages/1/language", headers=h,
                              json={"caption_language": "en"})
        self.assertEqual(r.status_code, 200, r.text)


class AuditCompletenessTests(Wave7SecurityBase):
    def _create_scheduled(self, headers):
        r = self.client.post("/series", headers=headers, json={
            "title": "Audit series", "agent_id": OWNER, "part_count": 2,
            "start_at": (self.now + timedelta(days=1)).isoformat(),
            "parts": [{"body": "Part one body"}, {"body": "Part two body"}],
            "schedule": True})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["series"]["id"]

    def test_editor_schedule_cancel_delete_all_audited_with_actor(self):
        h = self.headers(EDITOR, workspace=OWNER)
        sid = self._create_scheduled(h)
        r = self.client.post(f"/series/{sid}/cancel", headers=h, json={})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["canceled_posts"], 2)
        sid2 = self._create_scheduled(h)
        r = self.client.delete(f"/series/{sid2}", headers=h)
        self.assertEqual(r.status_code, 200, r.text)
        events = self.events()
        self.assertEqual(
            [(uid, kind) for uid, kind, _ in events],
            [(OWNER, "series_scheduled"), (OWNER, "series_canceled"),
             (OWNER, "series_scheduled"), (OWNER, "series_deleted")])
        for _, _, detail in events:
            self.assertIn(f"actor={EDITOR}", detail)
            self.assertNotIn("Part one", detail)  # no content in audit

    def test_editor_apply_template_audited_with_actor(self):
        h = self.headers(EDITOR, workspace=OWNER)
        r = self.client.post("/series/1/apply-template", headers=h,
                             json={"template_id": "before_after_3"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["template_id"], "before_after_3")
        events = self.events("series_template_applied")
        self.assertEqual(len(events), 1, events)
        uid, _, detail = events[0]
        self.assertEqual(uid, OWNER)
        self.assertIn("series=1", detail)
        self.assertIn(f"actor={EDITOR}", detail)
        self.assertIn("template=before_after_3", detail)
        self.assertNotIn("body one", detail)  # no content in audit
        # Bodies preserved by part number; structure is the preset's.
        parts = r.json()["series"]["parts"]
        self.assertEqual([p["title"] for p in parts],
                         ["Before", "The change", "After + lesson"])
        self.assertIn("body one", parts[0]["body"])
        # Unknown template: 400 and no second audit row (rolled back).
        r = self.client.post("/series/1/apply-template", headers=h,
                             json={"template_id": "no_such_template"})
        self.assertEqual(r.status_code, 400, r.text)
        self.assertEqual(len(self.events("series_template_applied")), 1)
        # Foreign series: 404 and no audit row.
        r = self.client.post("/series/1/apply-template",
                             headers=self.headers(OTHER),
                             json={"template_id": "story_arc_4"})
        self.assertEqual(r.status_code, 404, r.text)
        self.assertEqual(len(self.events("series_template_applied")), 1)

    def test_failed_schedule_writes_no_audit(self):
        h = self.headers(EDITOR, workspace=OWNER)
        # Series 1 has bodies; scheduling into the past fails.
        r = self.client.post("/series/1/schedule", headers=h, json={
            "start_at": (self.now - timedelta(days=1)).isoformat()})
        self.assertEqual(r.status_code, 400, r.text)
        self.assertEqual(self.events("series_scheduled"), [])
        with self.sessions() as db:
            self.assertEqual(db.query(Post).count(), 0)

    def test_editor_ab_decide_and_apply_audited_with_actor(self):
        h = self.headers(EDITOR, workspace=OWNER)
        r = self.client.post("/ab/tests/1/decide", headers=h, json={})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["test"]["status"], "decided")
        r = self.client.post("/ab/tests/1/apply-winner", headers=h, json={})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["applied"], r.text)
        # Applying again is a no-op and writes no second audit row.
        r = self.client.post("/ab/tests/1/apply-winner", headers=h, json={})
        self.assertFalse(r.json()["applied"], r.text)
        decided = self.events("ab_test_decided")
        applied = self.events("ab_winner_applied")
        self.assertEqual(len(decided), 1, decided)
        self.assertEqual(len(applied), 1, applied)
        for uid, _, detail in decided + applied:
            self.assertEqual(uid, OWNER)
            self.assertIn(f"actor={EDITOR}", detail)
            self.assertIn("test=1", detail)
        with self.sessions() as db:
            logs = db.query(AgentActionLog).filter_by(
                action_type="ab_winner_applied").all()
            self.assertEqual(len(logs), 1)
            self.assertEqual(
                db.get(Agent, 1).guardrails["caption_template_key"],
                "hormozi_classic")

    def test_admin_page_disconnect_audited_with_actor(self):
        h = self.headers(ADMIN, workspace=OWNER)
        r = self.client.delete("/pages/1", headers=h)
        self.assertEqual(r.status_code, 200, r.text)
        events = self.events("page_disconnected")
        self.assertEqual(len(events), 1, events)
        self.assertEqual(events[0][0], OWNER)
        self.assertIn(f"actor={ADMIN}", events[0][2])
        self.assertIn("page=1", events[0][2])


class DataDeletionAuditTests(Wave7SecurityBase):
    def test_per_owner_audit_count_and_status(self):
        secret = "wave7-app-secret"
        fb_user = "102030405060708"
        with self.sessions() as db:
            # Owner 1 has two Pages from this Facebook person, owner 2
            # has one: each audit row must show only its own count.
            db.add(Page(id=3, user_id=OWNER, platform="facebook",
                        page_id="pg-3", page_name="Page 3",
                        access_token=encrypt_token("tok"),
                        facebook_user_id=fb_user))
            for page_id in (1, 2):
                db.get(Page, page_id).facebook_user_id = fb_user
            db.commit()
        payload = base64.urlsafe_b64encode(json.dumps(
            {"algorithm": "HMAC-SHA256",
             "issued_at": int(self.now.timestamp()),  # fresh: 7-day window
             "user_id": fb_user}, separators=(",", ":")).encode()
        ).rstrip(b"=").decode()
        signature = base64.urlsafe_b64encode(hmac.new(
            secret.encode(), payload.encode(), hashlib.sha256).digest()
        ).rstrip(b"=").decode()
        with patch.object(settings, "meta_app_secret", secret):
            r = self.client.post(
                "/facebook/data-deletion-callback",
                data={"signed_request": f"{signature}.{payload}"})
            self.assertEqual(r.status_code, 200, r.text)
            code = r.json()["confirmation_code"]
            status = self.client.get(
                f"/facebook/data-deletion-status/{code}")
            self.assertEqual(status.status_code, 200, status.text)
            self.assertEqual(status.json()["pages_disconnected"], 3)
            self.assertNotIn(fb_user, status.text)
            # Unknown codes 404; a forged callback deletes nothing.
            self.assertEqual(self.client.get(
                "/facebook/data-deletion-status/nope").status_code, 404)
            forged = self.client.post(
                "/facebook/data-deletion-callback",
                data={"signed_request": f"{signature}.{payload}x"})
            self.assertEqual(forged.status_code, 400, forged.text)
        events = {uid: detail for uid, _, detail
                  in self.events("facebook_data_deleted")}
        self.assertEqual(events, {
            OWNER: "pages=2 actor=meta_data_deletion",
            OTHER: "pages=1 actor=meta_data_deletion"})
        with self.sessions() as db:
            self.assertEqual(db.query(DataDeletionRequest).count(), 1)


class RateLimitTests(Wave7SecurityBase):
    def _client_with_write_limit(self, limit):
        patcher = patch.object(settings, "rate_limit_per_minute", limit)
        patcher.start()
        self.addCleanup(patcher.stop)
        client = TestClient(create_app(), raise_server_exceptions=False)
        self.addCleanup(client.close)
        return client

    def test_caption_ab_and_series_writes_share_strict_bucket_reads_dont(self):
        client = self._client_with_write_limit(3)
        h = self.headers(OWNER)
        statuses = [
            client.post("/workspace/caption-ab", headers=h,
                        json={"caption": CAPTION}).status_code
            for _ in range(8)]
        self.assertNotIn(429, statuses[:3], statuses)
        self.assertIn(429, statuses, statuses)
        # Series create draws the same (now exhausted) write bucket.
        r = client.post("/series", headers=h,
                        json={"title": "x", "part_count": 2})
        self.assertEqual(r.status_code, 429, r.text)
        # Page-health reads use the larger read bucket, not the write one.
        for _ in range(5):
            r = client.get("/pages/health?user_id=1", headers=h)
            self.assertEqual(r.status_code, 200, r.text)

    def test_data_deletion_own_buckets(self):
        with patch.object(settings, "meta_app_secret", "wave7-app-secret"):
            statuses = [
                self.client.post(
                    "/facebook/data-deletion-callback",
                    data={"signed_request": "bad.bad"}).status_code
                for _ in range(62)]
        self.assertNotIn(429, statuses[:30], statuses)
        self.assertIn(429, statuses, statuses)
        # The callback burst must not consume the status bucket.
        statuses = [
            self.client.get(
                "/facebook/data-deletion-status/nope").status_code
            for _ in range(122)]
        self.assertNotIn(429, statuses[:60], statuses)
        self.assertIn(429, statuses, statuses)


if __name__ == "__main__":
    unittest.main()
