"""Wave 14 backend reliability/perf: error consistency, pagination,
N+1 batching, gateway read-path, audit completeness, job CAS,
media caps, indexes, cron summary bounds, health probe cache."""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave14_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.models.base import Base

NOW = datetime.now(timezone.utc)


def _engine_sessions():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False},
        poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return engine, sessionmaker(engine, autoflush=False)


def _seed_user(db, user_id=1, plan="admin"):
    from backend.models.agent import Agent
    from backend.models.page import Page
    from backend.models.user import User
    from backend.security.auth import hash_password

    db.add(User(id=user_id, email=f"u{user_id}@test.local",
                password=hash_password("test-password-1234"), plan=plan))
    db.flush()
    db.add(Page(id=user_id, user_id=user_id, platform="facebook",
                page_id=str(100 + user_id), access_token="x",
                page_name=f"P{user_id}"))
    db.flush()
    db.add(Agent(id=user_id, user_id=user_id, page_id=user_id,
                 name=f"A{user_id}"))
    db.commit()


class QueryCounter:
    def __init__(self, engine):
        self.engine = engine
        self.count = 0

    def __enter__(self):
        event.listen(self.engine, "before_cursor_execute", self._inc)
        return self

    def __exit__(self, *exc):
        event.remove(self.engine, "before_cursor_execute", self._inc)

    def _inc(self, *args):
        self.count += 1


class AgentHealthBatchTests(unittest.TestCase):
    def test_query_count_flat_and_values_correct(self):
        from backend.agent_health import agent_health
        from backend.models.agent import Agent
        from backend.models.page import Page
        from backend.models.post import Post
        from backend.models.user import User

        engine, sessions = _engine_sessions()
        with sessions() as db:
            db.add(User(id=1, email="o@test.local", password="x"))
            db.flush()
            for i in range(1, 21):
                db.add(Page(id=i, user_id=1, platform="facebook",
                            page_id=str(i), access_token="x", page_name=f"P{i}"))
            db.flush()
            for i in range(1, 21):
                db.add(Agent(id=i, user_id=1, page_id=i, name=f"A{i:02d}"))
                db.add(Post(agent_id=i, page_id=i, content="x",
                            post_status="scheduled",
                            scheduled_time=NOW - timedelta(hours=1)))
                db.add(Post(agent_id=i, page_id=i, content="x",
                            post_status="failed", error_message="boom"))
            db.commit()
            with QueryCounter(engine) as qc:
                data = agent_health(db, user_id=1, now=NOW)
        self.assertLessEqual(qc.count, 15, f"{qc.count} SQL for 20 agents")
        self.assertEqual(data["summary"]["agents"], 20)
        item = data["agents"][0]
        self.assertEqual(item["queue"]["overdue"], 1)
        self.assertEqual(item["failures"]["failed_posts"], 1)
        self.assertEqual(item["failures"]["last_error"], "boom")
        engine.dispose()


class CompetitorBatchTests(unittest.TestCase):
    def test_batch_matches_single_and_is_flat(self):
        from backend.analytics.competitors import (
            competitor_to_dict, competitors_to_dicts)
        from backend.models.feature_stack import (
            CompetitorPage, CompetitorSnapshot)
        from backend.models.user import User

        engine, sessions = _engine_sessions()
        with sessions() as db:
            db.add(User(id=1, email="o@test.local", password="x"))
            db.flush()
            for i in range(1, 16):
                db.add(CompetitorPage(id=i, user_id=1,
                                      platform_page_id=str(i), label=f"C{i}"))
            db.flush()
            for i in range(1, 16):
                for j in range(35):
                    db.add(CompetitorSnapshot(
                        competitor_id=i, status="ok", fan_count=j))
                db.add(CompetitorSnapshot(
                    competitor_id=i, status="blocked", detail="no"))
            db.commit()
            rows = db.query(CompetitorPage).order_by(CompetitorPage.id).all()
            with QueryCounter(engine) as qc:
                batch = competitors_to_dicts(db, rows)
            single = competitor_to_dict(db, rows[0])
        self.assertLessEqual(qc.count, 3)
        self.assertEqual(batch[0], single)
        self.assertEqual(len(batch[0]["history"]), 30)
        self.assertEqual(batch[0]["latest"]["status"], "blocked")
        engine.dispose()


class GatewayReadPathTests(unittest.TestCase):
    def test_pending_and_health_exclude_expired_without_mutating(self):
        from backend.gateway import service
        from backend.models.gateway_request import GatewayRequest

        # Wave 25: pending_count reads the real clock, so anchor to
        # test-execution time, not module-import NOW — in a whole-suite
        # run import precedes execution by >5 min and "live1" had
        # already expired (pending 0 != 1), while alone it passed.
        now = datetime.now(timezone.utc)
        engine, sessions = _engine_sessions()
        with sessions() as db:
            db.add(GatewayRequest(
                id="expired1", kind="text", status="pending", user_id=1,
                prompt_json={}, params_json={},
                expires_at=now - timedelta(minutes=5),
                created_at=now - timedelta(hours=2)))
            db.add(GatewayRequest(
                id="live1", kind="text", status="pending", user_id=1,
                prompt_json={}, params_json={},
                expires_at=now + timedelta(minutes=5), created_at=now))
            db.commit()
            with QueryCounter(engine) as qc:
                self.assertEqual(service.pending_count(db), 1)
            self.assertEqual(qc.count, 1)
            health = service.hook_health(db, now=now)
            self.assertEqual(health["pending"], 1)
            # Read paths must not write: the expired row is untouched
            # until a write path (enqueue/claim) sweeps it.
            row = db.get(GatewayRequest, "expired1")
            self.assertEqual(row.status, "pending")
        engine.dispose()


class AbAggregateTests(unittest.TestCase):
    def test_variant_stats_match_row_math(self):
        from backend.api.routes.ab import _summarize_rows, _variant_stats
        from backend.models.ab_test import ABTest, ABTestResult

        engine, sessions = _engine_sessions()
        with sessions() as db:
            test = ABTest(id=1, agent_id=1, niche="n", kind="template",
                          template_a="a", template_b="b")
            db.add(test)
            db.flush()
            for rate, points, impressions in ((0.1, 10, 100), (0.3, 30, 300)):
                db.add(ABTestResult(ab_test_id=1, template_key="a",
                                    engagement_rate=rate,
                                    engagement_points=points,
                                    impressions=impressions))
            db.add(ABTestResult(ab_test_id=1, template_key="a",
                                engagement_rate=9.9, engagement_points=5,
                                impressions=0))
            db.commit()
            stats = _variant_stats(db, [1])[1]
            summary = _summarize_rows(test, stats)
        self.assertEqual(summary["a"]["samples"], 3)
        self.assertAlmostEqual(summary["a"]["mean_engagement_rate"], 0.2)
        self.assertAlmostEqual(summary["a"]["mean_engagement_points"], 15.0)
        self.assertEqual(summary["a"]["total_impressions"], 400)
        self.assertEqual(summary["b"]["samples"], 0)
        self.assertIsNone(summary["b"]["mean_engagement_rate"])
        engine.dispose()


class StorageCapTests(unittest.TestCase):
    def test_local_cap_empty_key_and_atomic_write(self):
        from backend.media_engine.storage.base import (
            MAX_MEDIA_FILE_BYTES, MediaTooLargeError)
        from backend.media_engine.storage.local import LocalMediaStorage
        from config.settings import settings

        with tempfile.TemporaryDirectory() as tmp:
            old = settings.media_local_dir
            settings.media_local_dir = tmp
            try:
                store = LocalMediaStorage()
                url = store.put_bytes(key="a/b.png", data=b"123",
                                      content_type="image/png")
                self.assertEqual(url, "/media-files/a/b.png")
                self.assertEqual((Path(tmp) / "a/b.png").read_bytes(), b"123")
                self.assertEqual(list(Path(tmp).rglob("*.tmp-*")), [])
                with self.assertRaises(MediaTooLargeError):
                    store.put_bytes(key="", data=b"x", content_type="x")
                with self.assertRaises(MediaTooLargeError):
                    store.put_bytes(
                        key="big.bin",
                        data=b"x" * (MAX_MEDIA_FILE_BYTES + 1),
                        content_type="application/octet-stream")
            finally:
                settings.media_local_dir = old


class AiVideoCasTests(unittest.TestCase):
    def test_duplicate_delivery_skips_and_done_row_untouched(self):
        from backend.models.ai_video_job import AiVideoJob
        from backend.workers import ai_video_tasks

        engine, sessions = _engine_sessions()
        with sessions() as db:
            _seed_user(db)
            db.add(AiVideoJob(id=1, user_id=1, agent_id=1, status="done",
                              progress=100, prompt="p", video_path="keep"))
            db.add(AiVideoJob(id=2, user_id=1, agent_id=1, status="pending",
                              progress=0, prompt="p"))
            db.commit()
        with patch("backend.db.session.SessionLocal", sessions), \
                patch("backend.manual.video_service.generate_ai_video",
                      return_value={"media_url": "/media-files/x.mp4"}) as gen:
            done = ai_video_tasks.run_ai_video_job(1)
            first = ai_video_tasks.run_ai_video_job(2)
            second = ai_video_tasks.run_ai_video_job(2)
        self.assertTrue(done["skipped"])
        self.assertEqual(first["status"], "done")
        self.assertTrue(second["skipped"])
        self.assertEqual(gen.call_count, 1)
        with sessions() as db:
            self.assertEqual(db.get(AiVideoJob, 1).video_path, "keep")
        engine.dispose()


class IndexParityTests(unittest.TestCase):
    def test_wave14_perf_indexes_in_models_and_migrate(self):
        from backend.db.migrate import PERF_INDEXES

        migrate_names = {stmt.split()[5] for stmt in PERF_INDEXES}
        model_names = set()
        for table in Base.metadata.tables.values():
            for index in table.indexes:
                model_names.add(index.name)
        wave14 = {n for n in migrate_names if n.startswith((
            "idx_gateway_", "idx_jobs_", "idx_security_events_",
            "idx_team_", "idx_competitor_", "idx_dm_attempts_",
            "idx_orchestrator_runs_", "idx_agent_action_logs_agent_"))}
        self.assertGreaterEqual(len(wave14), 18)
        self.assertTrue(wave14 <= model_names,
                        f"missing in models: {wave14 - model_names}")


class CronSummarizeTests(unittest.TestCase):
    def test_bounds(self):
        from backend.api.routes.cron import _summarize

        out = _summarize({"items": list(range(200)), "s": "x" * 5000,
                          "deep": {"a": {"b": {"c": {"d": {"e": {"f": {"g": 1}}}}}}}})
        self.assertLessEqual(len(out["items"]), 51)
        self.assertLessEqual(len(out["s"]), 512)
        self.assertIn("truncated", str(out["deep"]))


class HealthCacheTests(unittest.TestCase):
    def test_probe_cached_within_ttl(self):
        from backend.api.routes import health as health_route
        from fastapi import Response

        fake_engine = MagicMock()
        fake_engine.connect.return_value.__enter__.return_value = MagicMock()
        with patch.object(health_route, "engine", fake_engine):
            health_route._probe_cache.clear()
            health_route.health(Response())
            health_route.health(Response())
        self.assertEqual(fake_engine.connect.call_count, 1)


class ApiSurfaceTests(unittest.TestCase):
    """TestClient: error shape, Retry-After, pagination validation,
    audit rows, invite single-use."""

    @classmethod
    def setUpClass(cls):
        from config.settings import settings

        cls._rate = settings.rate_limit_per_minute
        settings.rate_limit_per_minute = 1000000
        cls.engine, cls.sessions = _engine_sessions()
        with cls.sessions() as db:
            _seed_user(db, 1)
            _seed_user(db, 2)
        cls.patches = [patch("backend.db.session.SessionLocal", cls.sessions)]
        for mod in ("auth", "orchestrator", "captions", "gateway"):
            cls.patches.append(
                patch(f"backend.api.routes.{mod}.SessionLocal", cls.sessions))
        for p in cls.patches:
            p.start()
        from backend.api.main import create_app
        from fastapi.testclient import TestClient

        app = create_app()

        @app.get("/__wave14_boom")
        def _boom():
            raise RuntimeError("secret path /home/x token=abc")

        cls.client = TestClient(app, raise_server_exceptions=False)
        resp = cls.client.post("/auth/login", json={
            "email": "u1@test.local", "password": "test-password-1234"})
        assert resp.status_code == 200, resp.text

    @classmethod
    def tearDownClass(cls):
        from config.settings import settings

        cls.client.close()
        for p in cls.patches:
            p.stop()
        settings.rate_limit_per_minute = cls._rate
        cls.engine.dispose()

    def _events(self, event_type):
        from backend.models.operations import SecurityEvent

        with self.sessions() as db:
            return [(e.user_id, e.detail) for e in db.query(SecurityEvent)
                    .filter(SecurityEvent.event_type == event_type).all()]

    def test_unhandled_error_is_json_detail_without_leak(self):
        resp = self.client.get("/__wave14_boom")
        self.assertEqual(resp.status_code, 500)
        self.assertIn("detail", resp.json())
        self.assertNotIn("secret", resp.text)
        self.assertEqual(resp.headers.get("x-content-type-options"), "nosniff")

    def test_rate_limit_429_has_retry_after(self):
        statuses = []
        retry_after = None
        for _ in range(40):
            resp = self.client.post("/internal/cron/tick")
            statuses.append(resp.status_code)
            if resp.status_code == 429:
                retry_after = resp.headers.get("retry-after")
                break
        self.assertIn(429, statuses)
        self.assertTrue(retry_after and 1 <= int(retry_after) <= 60)

    def test_new_pagination_params_validated(self):
        for url in ("/ab/tests?limit=0", "/ab/tests?limit=99999",
                    "/competitors?offset=-1", "/team?limit=0",
                    "/account/api-keys?limit=99999",
                    "/notifications/webhooks?offset=-2",
                    "/topics/sources?agent_id=1&limit=0",
                    "/pages?user_id=1&limit=99999"):
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 422, f"{url}: {resp.text[:160]}")

    def test_api_key_and_webhook_audit(self):
        resp = self.client.post("/account/api-keys", json={
            "name": "w14", "scopes": ["read"], "role": "viewer"})
        self.assertEqual(resp.status_code, 201, resp.text)
        key_id = resp.json()["id"]
        self.assertTrue(self._events("api_key_created"))
        resp = self.client.delete(f"/account/api-keys/{key_id}")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(self._events("api_key_revoked"))

    def test_invite_single_use_and_audit(self):
        resp = self.client.post("/team/invites", json={"role": "viewer"})
        self.assertEqual(resp.status_code, 200, resp.text)
        token = resp.json()["invite_path"].split("invite=")[1]
        self.assertTrue(self._events("team_invite_created"))
        # Owner cannot accept own invite; second user accepts once.
        from fastapi.testclient import TestClient

        other = TestClient(self.client.app, raise_server_exceptions=False)
        resp = other.post("/auth/login", json={
            "email": "u2@test.local", "password": "test-password-1234"})
        self.assertEqual(resp.status_code, 200, resp.text)
        resp = other.post("/team/invites/accept", json={"token": token})
        self.assertEqual(resp.status_code, 200, resp.text)
        resp = other.post("/team/invites/accept", json={"token": token})
        self.assertIn(resp.status_code, (409, 404))
        self.assertTrue(self._events("team_invite_accepted"))
        other.close()

    def test_competitor_and_dm_audit_and_caps_shape(self):
        resp = self.client.post("/competitors", json={
            "platform_page_id": "123456", "label": "rival"})
        self.assertIn(resp.status_code, (200, 201), resp.text)
        self.assertTrue(self._events("competitor_added"))
        resp = self.client.get("/competitors?limit=1&offset=0")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("total", resp.json())
        resp = self.client.patch("/dm-automation/agents/1",
                                 json={"enabled": True})
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertTrue(self._events("dm_automation_toggled"))


if __name__ == "__main__":
    unittest.main()
