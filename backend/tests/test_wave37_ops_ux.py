"""Wave 37: notifications/activity/operations UX backend.

Notification search/severity/facets/bulk/unread, delivery-log
search/filter/retry, job list filters/retry/bulk-cancel, activity
search + opt-in total. Owner isolation on every new surface.
"""
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave37_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401  (register all tables)
from backend.api.routes.external_access import webhooks_router
from backend.api.routes.jobs import router as jobs_router
from backend.api.routes.notifications import router as notifications_router
from backend.api.routes.operations import router as operations_router
from backend.models.agent import Agent
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.external_access import WebhookDelivery, WebhookEndpoint
from backend.models.notification import Notification
from backend.models.operations import Job
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.security.auth import require_user, token_digest


class Wave37OpsUxTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        self.now = datetime.now(timezone.utc)
        with self.sessions() as db:
            for uid in (1, 2):
                db.add(User(id=uid, email=f"w37-{uid}@example.test",
                            password="x", timezone="America/New_York",
                            daily_text_limit=10, daily_image_limit=4))
                db.flush()
                db.add(Page(id=uid, user_id=uid, platform="facebook",
                            page_id=f"pg-{uid}", page_name=f"Page {uid}",
                            access_token="x"))
                db.flush()
                db.add(Agent(id=uid, user_id=uid, page_id=uid,
                             name=f"Agent {uid}", status="active"))
                db.add(AuthSession(
                    user_id=uid, token_hash=token_digest(f"w37-{uid}"),
                    expires_at=self.now + timedelta(hours=1)))
            db.add_all([
                Notification(id=1, user_id=1, kind="publish_failed",
                             severity="error", title="Lisays launch failed",
                             body="Graph rejected the photo",
                             href="/studio?post=9", source_key="a",
                             event_at=self.now),
                Notification(id=2, user_id=1, kind="quota",
                             severity="warning", title="Daily limit near",
                             body="90% used", href="/account",
                             source_key="b", event_at=self.now,
                             read_at=self.now),
                Notification(id=3, user_id=1, kind="publish_success",
                             severity="info", title="Lisays launch is live",
                             body="Published", href="/studio?post=10",
                             source_key="c", event_at=self.now),
                Notification(id=4, user_id=2, kind="publish_failed",
                             severity="error", title="Foreign secret title",
                             body="not yours", href="/studio",
                             source_key="d", event_at=self.now),
                Post(id=9, agent_id=1, page_id=1, content="launch",
                     post_status="failed", approved=True,
                     scheduled_time=self.now - timedelta(hours=1)),
                WebhookEndpoint(id=1, user_id=1,
                                url="https://example.test/hook",
                                secret_encrypted="x",
                                event_types=["post.failed"], enabled=True),
                WebhookEndpoint(id=2, user_id=1,
                                url="https://example.test/off",
                                secret_encrypted="x",
                                event_types=["post.failed"], enabled=False),
                WebhookDelivery(id=1, endpoint_id=1, user_id=1,
                                event_type="post.failed", event_id="evt-1",
                                payload={}, status="failed", attempts=5,
                                last_error="receiver returned HTTP 500"),
                WebhookDelivery(id=2, endpoint_id=1, user_id=1,
                                event_type="post.published", event_id="evt-2",
                                payload={}, status="delivered", attempts=1),
                WebhookDelivery(id=3, endpoint_id=2, user_id=1,
                                event_type="post.failed", event_id="evt-3",
                                payload={}, status="failed", attempts=5),
                WebhookDelivery(id=4, endpoint_id=1, user_id=2,
                                event_type="post.failed", event_id="evt-foreign",
                                payload={}, status="failed", attempts=5),
            ])
            db.commit()
        self.patchers = [
            patch("backend.db.session.SessionLocal", self.sessions),
            patch("backend.api.routes.jobs.dispatch_job", return_value=False),
        ]
        for patcher in self.patchers:
            patcher.start()
            self.addCleanup(patcher.stop)
        app = FastAPI()
        app.include_router(notifications_router, prefix="/notifications",
                           dependencies=[Depends(require_user)])
        app.include_router(webhooks_router, prefix="/notifications/webhooks",
                           dependencies=[Depends(require_user)])
        app.include_router(jobs_router, prefix="/jobs",
                           dependencies=[Depends(require_user)])
        app.include_router(operations_router, prefix="/operations",
                           dependencies=[Depends(require_user)])
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.one = {"Authorization": "Bearer w37-1"}
        self.two = {"Authorization": "Bearer w37-2"}

    def tearDown(self):
        self.engine.dispose()

    # -- notifications -------------------------------------------------
    def test_notification_search_severity_and_facets(self):
        res = self.client.get("/notifications", params={"q": "lisays"},
                              headers=self.one)
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual({i["id"] for i in body["items"]}, {1, 3})
        self.assertEqual(body["total"], 2)
        self.assertEqual(body["kind_counts"]["publish_failed"], 1)
        self.assertEqual(body["severity_counts"], {"error": 1, "info": 1})
        # Severity narrows items but facets keep showing alternatives.
        res = self.client.get("/notifications",
                              params={"q": "lisays", "severity": "error"},
                              headers=self.one)
        body = res.json()
        self.assertEqual([i["id"] for i in body["items"]], [1])
        self.assertEqual(body["severity_counts"], {"error": 1, "info": 1})
        # Wildcards search literally; foreign rows never leak.
        res = self.client.get("/notifications", params={"q": "%"},
                              headers=self.one)
        # Only the row whose body literally contains "%" (90% used).
        self.assertEqual([i["id"] for i in res.json()["items"]], [2])
        res = self.client.get("/notifications", params={"q": "100%"},
                              headers=self.one)
        self.assertEqual(res.json()["items"], [])
        res = self.client.get("/notifications", params={"q": "foreign"},
                              headers=self.one)
        self.assertEqual(res.json()["items"], [])

    def test_notification_bulk_and_unread_undo(self):
        res = self.client.post("/notifications/bulk-read",
                               json={"ids": [1, 3, 4, 999], "read": True},
                               headers=self.one)
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["changed"], 2)
        self.assertEqual(body["not_found"], 2)  # foreign + missing
        self.assertEqual(body["unread_count"], 0)
        # Undo one, then bulk-unread the rest.
        res = self.client.post("/notifications/1/unread", json={},
                               headers=self.one)
        self.assertEqual(res.json()["unread_count"], 1)
        res = self.client.post("/notifications/bulk-read",
                               json={"ids": [2, 3], "read": False},
                               headers=self.one)
        self.assertEqual(res.json()["changed"], 2)
        self.assertEqual(res.json()["unread_count"], 3)
        # Foreign unread is a 404, and oversized batches refuse.
        self.assertEqual(self.client.post(
            "/notifications/4/unread", json={}, headers=self.one).status_code, 404)
        self.assertEqual(self.client.post(
            "/notifications/bulk-read",
            json={"ids": list(range(201)), "read": True},
            headers=self.one).status_code, 422)

    def test_read_all_scoped_to_severity_and_search(self):
        # "Mark matching read" must not touch rows outside the filter.
        res = self.client.post("/notifications/read-all",
                               json={"severity": "error", "q": "lisays"},
                               headers=self.one)
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["marked_read"], 1)  # only id 1
        # id 3 (info, same search) is still unread; the forced sync may
        # also materialise the failed-post notification, so check by id.
        res = self.client.get("/notifications",
                              params={"q": "lisays", "unread_only": "true"},
                              headers=self.one)
        self.assertEqual([i["id"] for i in res.json()["items"]], [3])
        res = self.client.post("/notifications/read-all",
                               json={"severity": "bogus"}, headers=self.one)
        self.assertGreaterEqual(res.json()["marked_read"], 1)  # bogus = unscoped
        self.assertEqual(res.json()["unread_count"], 0)

    # -- delivery log ----------------------------------------------------
    def test_delivery_log_search_filter_counts(self):
        res = self.client.get("/notifications/webhooks/deliveries",
                              params={"q": "500"}, headers=self.one)
        body = res.json()
        self.assertEqual([d["id"] for d in body["items"]], [1])
        self.assertEqual(body["total"], 1)
        res = self.client.get("/notifications/webhooks/deliveries",
                              params={"status": "failed"}, headers=self.one)
        body = res.json()
        self.assertEqual({d["id"] for d in body["items"]}, {1, 3})
        self.assertEqual(body["status_counts"],
                         {"failed": 2, "delivered": 1})
        res = self.client.get("/notifications/webhooks/deliveries",
                              params={"endpoint_id": 2}, headers=self.one)
        self.assertEqual([d["id"] for d in res.json()["items"]], [3])

    def test_delivery_retry_rules(self):
        # Delivered refuses; disabled endpoint refuses; foreign 404s.
        self.assertEqual(self.client.post(
            "/notifications/webhooks/deliveries/2/retry", json={},
            headers=self.one).status_code, 409)
        self.assertEqual(self.client.post(
            "/notifications/webhooks/deliveries/3/retry", json={},
            headers=self.one).status_code, 409)
        self.assertEqual(self.client.post(
            "/notifications/webhooks/deliveries/4/retry", json={},
            headers=self.one).status_code, 404)

        def fake_attempt(db, delivery):
            delivery.status = "delivered"
            delivery.attempts += 1
            db.commit()
            return delivery

        with patch("backend.api.routes.external_access.attempt_delivery",
                   side_effect=fake_attempt):
            res = self.client.post(
                "/notifications/webhooks/deliveries/1/retry", json={},
                headers=self.one)
        self.assertEqual(res.status_code, 200, res.text)
        delivery = res.json()["delivery"]
        self.assertEqual(delivery["status"], "delivered")
        # Fresh budget: reset to 0, then the immediate attempt counts 1
        # (not 6 — the exhausted budget does not carry over).
        self.assertEqual(delivery["attempts"], 1)

    # -- jobs --------------------------------------------------------------
    def _job(self, job_id, status, user_id=1, kind="content", error=None):
        with self.sessions() as db:
            db.add(Job(id=job_id, user_id=user_id, kind=kind,
                       payload={"agent_id": 1, "spec": {"topic": "retry me"}},
                       fingerprint="f" * 64, status=status, error=error,
                       idempotency_key=f"key-{job_id}"))
            db.commit()

    def test_job_list_filters_and_counts(self):
        self._job("job-queued-1", "queued")
        self._job("job-failed-1", "failed", error="provider timeout")
        self._job("job-done-1", "succeeded", kind="image")
        self._job("job-foreign", "failed", user_id=2)
        res = self.client.get("/jobs", params={"status": "failed"},
                              headers=self.one)
        body = res.json()
        self.assertEqual([j["id"] for j in body["items"]], ["job-failed-1"])
        self.assertEqual(body["total"], 1)
        self.assertEqual(body["status_counts"],
                         {"queued": 1, "failed": 1, "succeeded": 1})
        res = self.client.get("/jobs", params={"q": "timeout"},
                              headers=self.one)
        self.assertEqual([j["id"] for j in res.json()["items"]],
                         ["job-failed-1"])
        res = self.client.get("/jobs", params={"kind": "image"},
                              headers=self.one)
        self.assertEqual([j["id"] for j in res.json()["items"]], ["job-done-1"])

    def test_job_retry_creates_new_job_and_refuses_succeeded(self):
        self._job("job-failed-2", "failed", error="boom")
        self._job("job-done-2", "succeeded")
        self._job("job-running-2", "running")
        res = self.client.post("/jobs/job-failed-2/retry", json={},
                               headers=self.one)
        self.assertEqual(res.status_code, 202, res.text)
        body = res.json()
        self.assertNotEqual(body["id"], "job-failed-2")
        self.assertEqual(body["retried_from"], "job-failed-2")
        self.assertEqual(body["status"], "queued")
        with self.sessions() as db:
            original = db.get(Job, "job-failed-2")
            self.assertEqual(original.status, "failed")  # untouched record
            self.assertEqual(db.query(Job).count(), 4)
        self.assertEqual(self.client.post(
            "/jobs/job-done-2/retry", json={}, headers=self.one).status_code, 409)
        self.assertEqual(self.client.post(
            "/jobs/job-running-2/retry", json={}, headers=self.one).status_code, 409)
        self.assertEqual(self.client.post(
            "/jobs/job-failed-2/retry", json={}, headers=self.two).status_code, 404)

    def test_job_bulk_cancel_per_item(self):
        self._job("job-q1", "queued")
        self._job("job-q2", "queued")
        self._job("job-r1", "running")
        res = self.client.post(
            "/jobs/bulk-cancel",
            json={"ids": ["job-q1", "job-q2", "job-r1", "missing"]},
            headers=self.one)
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["canceled"], 2)
        self.assertEqual(body["failed"], 2)
        by_id = {r["id"]: r for r in body["results"]}
        self.assertTrue(by_id["job-q1"]["ok"])
        self.assertFalse(by_id["job-r1"]["ok"])
        self.assertEqual(by_id["job-r1"]["status"], "running")
        # Idempotent: canceling again reports ok, not an error.
        res = self.client.post("/jobs/bulk-cancel", json={"ids": ["job-q1"]},
                               headers=self.one)
        self.assertEqual(res.json()["canceled"], 1)

    # -- activity search ---------------------------------------------------
    def test_activity_search_and_total(self):
        res = self.client.get("/operations/activity",
                              params={"q": "Page 1", "include_total": "true"},
                              headers=self.one)
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertGreaterEqual(body["total"], 1)
        self.assertTrue(all(
            i["page_name"] == "Page 1" or "Page 1" in (i["label"] or "")
            for i in body["items"]))
        res = self.client.get("/operations/activity",
                              params={"q": "no-such-thing-xyz",
                                      "include_total": "true"},
                              headers=self.one)
        self.assertEqual(res.json()["items"], [])
        self.assertEqual(res.json()["total"], 0)
        # Without include_total the count scan is skipped (total null).
        res = self.client.get("/operations/activity", headers=self.one)
        self.assertIsNone(res.json()["total"])
        res = self.client.get(
            "/operations/alerts",
            params={"unacknowledged_only": "true", "include_total": "true"},
            headers=self.one)
        self.assertEqual(res.status_code, 200, res.text)
        self.assertGreaterEqual(res.json()["total"], 1)


if __name__ == "__main__":
    unittest.main()
