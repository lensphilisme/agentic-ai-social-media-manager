"""Free-cron tick endpoint: secret auth, gateway exemption, overlap guard.

Production has no Celery worker/beat, so an external free cron POSTs
/internal/cron/tick with X-Cron-Secret. The endpoint must never be open
(unset secret -> 503), must reject wrong secrets (401), must bypass the
gateway HMAC (external cron cannot sign), and must skip overlapping
ticks instead of stacking them.
"""
from __future__ import annotations

import threading
import unittest
from unittest.mock import patch

SECRET = "test-cron-secret-value-for-unit-tests-only"


class CronTickTests(unittest.TestCase):
    def _client(self, *, cron_secret=SECRET, proxy_secret="gateway-secret"):
        from fastapi.testclient import TestClient

        from backend.api.main import app
        from config.settings import settings

        for attr, value in (
            ("cron_secret", cron_secret),
            ("proxy_shared_secret", proxy_secret),
        ):
            patcher = patch.object(settings, attr, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        return TestClient(app, raise_server_exceptions=False)

    def test_unset_secret_is_503_never_open(self) -> None:
        client = self._client(cron_secret=None)
        res = client.post(
            "/internal/cron/tick", headers={"x-cron-secret": "anything"}
        )
        self.assertEqual(res.status_code, 503)

    def test_wrong_or_missing_secret_is_401(self) -> None:
        client = self._client()
        self.assertEqual(client.post("/internal/cron/tick").status_code, 401)
        res = client.post(
            "/internal/cron/tick", headers={"x-cron-secret": "wrong"}
        )
        self.assertEqual(res.status_code, 401)

    def test_correct_secret_runs_tick_without_gateway_signature(self) -> None:
        # proxy_shared_secret is set (production-like): an unsigned
        # request to any other route 403s, but the cron tick must pass
        # the gate on its own secret alone.
        client = self._client()
        self.assertEqual(client.get("/niches").status_code, 403)
        with patch(
            "backend.api.routes.cron._run_tick_work",
            return_value={"scheduler": {"ok": True}},
        ) as work:
            res = client.post(
                "/internal/cron/tick", headers={"x-cron-secret": SECRET}
            )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["results"]["scheduler"], {"ok": True})
        self.assertIn("duration_s", body)
        work.assert_called_once_with()

    def test_overlapping_tick_skips(self) -> None:
        client = self._client()
        started = threading.Event()
        release = threading.Event()

        def slow_work():
            started.set()
            release.wait(timeout=10)
            return {"scheduler": {"ok": True}}

        with patch("backend.api.routes.cron._run_tick_work", slow_work), patch(
            "backend.api.routes.cron._publish_due_phase",
            return_value={"published": {"enqueued": 1}},
        ) as publish:
            first = {}

            def call_first():
                first["res"] = client.post(
                    "/internal/cron/tick", headers={"x-cron-secret": SECRET}
                )

            thread = threading.Thread(target=call_first)
            thread.start()
            try:
                self.assertTrue(started.wait(timeout=10))
                res = client.post(
                    "/internal/cron/tick", headers={"x-cron-secret": SECRET}
                )
                self.assertEqual(res.status_code, 200)
                self.assertEqual(res.json().get("skipped"), "already_running")
                # Due posts publish even while the first tick is stuck
                # in (simulated slow gateway) generation.
                self.assertEqual(
                    res.json().get("publish_due"), {"published": {"enqueued": 1}}
                )
                publish.assert_called_once_with()
            finally:
                release.set()
                thread.join(timeout=10)
        self.assertEqual(first["res"].status_code, 200)


class CronTickBudgetTests(unittest.TestCase):
    """Publish-first ordering, per-tick budget, generation slot cap."""

    def _run_work(self, *, scheduler_side_effect=None, budget_s=240, slot_cap=2,
                  orchestrator=True):
        from backend.api.routes import cron
        from config.settings import settings

        order: list[str] = []

        def publish():
            order.append("publish")
            return {"published": {"enqueued": 1}}

        def scheduler(**kwargs):
            order.append("scheduler")
            self.scheduler_kwargs = kwargs
            if scheduler_side_effect:
                scheduler_side_effect()
            return {"ok": True, "ensured": {"created": 1, "generation_slots_used": 2}}

        def cycle(agent_id, **kwargs):
            order.append(f"cycle:{agent_id}")
            self.cycle_kwargs = kwargs
            return {"ok": True, "state": {"generation": {"generation_slots_used": 0}}}

        patches = [
            patch.object(cron, "_publish_due_phase", side_effect=publish),
            patch.object(cron, "_active_agent_ids", return_value=[11, 12]),
            patch("backend.workers.tasks.scheduler_tick", side_effect=scheduler),
            patch("backend.workers.tasks.run_agent_cycle", side_effect=cycle),
            patch("backend.workers.tasks.engagement_run_for_agent",
                  side_effect=lambda aid: order.append(f"engage:{aid}") or {"ok": True}),
            patch("backend.workers.tasks.analytics_tick",
                  side_effect=lambda: order.append("analytics") or {"ok": True}),
            patch("backend.workers.jobs.recover",
                  side_effect=lambda: order.append("recover") or {"ok": True}),
            patch.object(settings, "cron_tick_budget_s", budget_s),
            patch.object(settings, "cron_tick_max_generation_slots", slot_cap),
            patch.object(settings, "orchestrator_enabled", orchestrator),
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        return cron._run_tick_work(), order

    def test_publish_due_first_and_after_generation_slow_gateway(self) -> None:
        import time

        # Scheduler generation is slow (gateway wait); due posts were
        # already published before it started, and again right after.
        results, order = self._run_work(
            scheduler_side_effect=lambda: time.sleep(0.2))
        self.assertEqual(order[0], "publish")
        self.assertLess(order.index("publish"), order.index("scheduler"))
        self.assertEqual(order.count("publish"), 3)  # head, post-scheduler, post-agents
        self.assertEqual(results["publish_due"], {"published": {"enqueued": 1}})
        # Slot cap is shared: scheduler used both, cycles get none left.
        self.assertEqual(self.scheduler_kwargs["max_generation_slots"], 2)
        self.assertFalse(self.scheduler_kwargs["publish_first"])
        self.assertIn("deadline_monotonic", self.scheduler_kwargs)
        self.assertEqual(self.cycle_kwargs["max_generation_slots"], 0)
        self.assertEqual(results["generation_slots_used"], 2)
        self.assertEqual(results["generation_slots_cap"], 2)

    def test_budget_exhausted_skips_optional_but_still_publishes(self) -> None:
        import time

        results, order = self._run_work(
            scheduler_side_effect=lambda: time.sleep(1.2), budget_s=1)
        # Agent cycles/engagement/analytics never started...
        self.assertNotIn("cycle:11", order)
        self.assertEqual(
            results["agent_cycles"]["agent_11"], {"skipped": "budget_exhausted"})
        self.assertEqual(results["analytics"], {"skipped": "budget_exhausted"})
        # ...but every publish phase still ran.
        self.assertEqual(order.count("publish"), 3)


class EnsureQueueCapTests(unittest.TestCase):
    """ensure_scheduled_queue honours the per-tick generation cap."""

    def test_generation_slot_cap_defers_rest(self) -> None:
        from datetime import datetime, timedelta, timezone
        from types import SimpleNamespace
        from unittest.mock import MagicMock

        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        import backend.models  # noqa: F401
        from backend.models.agent import Agent
        from backend.models.base import Base
        from backend.models.page import Page
        from backend.models.topic import Topic
        from backend.models.user import User
        from backend.workers import tasks

        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        factory = sessionmaker(bind=engine, expire_on_commit=False)
        db = factory()
        user = User(email="cap@local", password="x" * 12)
        db.add(user)
        db.flush()
        page = Page(user_id=user.id, platform="facebook", page_id="fb-cap",
                    page_name="Cap", access_token="t")
        db.add(page)
        db.flush()
        agent = Agent(user_id=user.id, page_id=page.id, name="Cap",
                      status="active", content_mix={"text": 100})
        db.add(agent)
        db.flush()
        topics = [Topic(agent_id=agent.id, title=f"T{i}", status="new")
                  for i in range(4)]
        db.add_all(topics)
        db.commit()
        agent_id = agent.id
        db.close()

        slots = [datetime.now(timezone.utc) + timedelta(hours=h)
                 for h in (1, 2, 3, 4)]
        calls = {"n": 0}

        def fake_bundle(db, agent_id, batch_limit=20, max_selected=4):
            topic = topics[calls["n"]]
            calls["n"] += 1
            return SimpleNamespace(selected=[topic], bundle_text=topic.title,
                                   claimed_selected_ids=[topic.id])

        gen = MagicMock()
        gen.generate.return_value = SimpleNamespace(
            output={"hook": "H", "body": "B", "hashtags": []})
        with patch.object(tasks, "SessionLocal", factory), \
             patch.object(tasks, "ContentGenerationEngine", return_value=gen), \
             patch.object(tasks, "MediaGenerationEngine"), \
             patch.object(tasks, "compute_next_slots", return_value=slots), \
             patch("backend.topics.service.claim_and_bundle_latest",
                   side_effect=fake_bundle), \
             patch("backend.topics.service.mark_topics_used", return_value=1), \
             patch("backend.topics.service.release_topics", return_value=0):
            result = tasks.ensure_scheduled_queue(
                agent_id=agent_id, buffer_posts=3, max_generation_slots=1)
            self.assertEqual(result["created"], 1, result)
            self.assertEqual(result["generation_slots_used"], 1)
            self.assertEqual(result["deferred_slots"], 2)
            self.assertEqual(gen.generate.call_count, 1)
            # Deadline already passed: nothing starts, all deferred.
            result = tasks.ensure_scheduled_queue(
                agent_id=agent_id, buffer_posts=3,
                deadline_monotonic=0.0)
            self.assertEqual(result["created"], 0, result)
            self.assertEqual(result["generation_slots_used"], 0)
            self.assertGreaterEqual(result["deferred_slots"], 1)
            self.assertEqual(gen.generate.call_count, 1)
        engine.dispose()


if __name__ == "__main__":
    unittest.main()
