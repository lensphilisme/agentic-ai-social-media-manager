"""Wave 7 reliability chaos: cron tick partial failures, DB deadlock
retry, gateway timeout mid-tick, slow/cold DB, overlapping ticks, and
publish idempotency (FB / IG / story-adjacent / retry / manual /
scheduled). Duplicate tick/retry must never double-post.
"""
from __future__ import annotations

import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy import event
from sqlalchemy.pool import NullPool, StaticPool

import backend.models  # noqa: F401
from backend import publishing
from backend.models.agent import Agent
from backend.models.base import Base
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User


def _factory():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, expire_on_commit=False)


class _Crash(BaseException):
    """Simulates process death mid-send (not caught by except Exception)."""


# ---------------------------------------------------------------- cron tick

class CronChaosTests(unittest.TestCase):
    def _run_work(self, **over):
        from backend.api.routes import cron
        from config.settings import settings

        order = []
        defaults = dict(
            publish=lambda: order.append("publish") or {"enqueued": 1},
            scheduler=lambda **kw: order.append("scheduler") or {"ok": True},
            cycle=lambda aid, **kw: order.append(f"cycle:{aid}") or {"ok": True},
            engage=lambda aid: order.append(f"engage:{aid}") or {"ok": True},
            analytics=lambda: order.append("analytics") or {"ok": True},
            recover=lambda: order.append("recover") or {"ok": True},
            agents=lambda: [11, 12],
        )
        defaults.update(over)
        patches = [
            patch.object(cron, "_publish_due_phase", side_effect=defaults["publish"]),
            patch.object(cron, "_active_agent_ids", side_effect=defaults["agents"]),
            patch("backend.workers.tasks.scheduler_tick", side_effect=defaults["scheduler"]),
            patch("backend.workers.tasks.run_agent_cycle", side_effect=defaults["cycle"]),
            patch("backend.workers.tasks.engagement_run_for_agent", side_effect=defaults["engage"]),
            patch("backend.workers.tasks.analytics_tick", side_effect=defaults["analytics"]),
            patch("backend.workers.jobs.recover", side_effect=defaults["recover"]),
            patch("backend.manual.carousel_cleanup.cleanup_orphan_carousel_drafts_tick",
                  side_effect=lambda: order.append("cleanup") or {"ok": True}),
            patch.object(settings, "cron_tick_budget_s", 240),
            patch.object(settings, "cron_tick_max_generation_slots", 2),
            patch.object(settings, "orchestrator_enabled", True),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        return cron._run_tick_work(), order

    def test_partial_step_failures_do_not_kill_tick(self):
        def boom(name):
            def fn(*a, **kw):
                raise RuntimeError(f"{name} exploded")
            return fn

        results, order = self._run_work(
            recover=boom("recover"),
            scheduler=boom("gateway timeout"),  # gateway timeout mid-tick
            cycle=lambda aid, **kw: (_ for _ in ()).throw(RuntimeError("cycle"))
            if aid == 11 else {"ok": True},
            engage=boom("engage"),
        )
        # Publish ran first, after scheduler, and after agents despite failures.
        self.assertEqual(order.count("publish"), 3)
        self.assertIn("analytics", order)  # later steps still ran
        self.assertFalse(results["jobs_recover"]["ok"])
        self.assertFalse(results["scheduler"]["ok"])
        self.assertFalse(results["agent_cycles"]["agent_11"]["ok"])
        self.assertEqual(results["agent_cycles"]["agent_12"], {"ok": True})
        self.assertEqual(results["analytics"], {"ok": True})

    def test_slow_deadlocked_agent_lookup_does_not_kill_tick(self):
        def agents():
            raise RuntimeError("DeadlockDetected: slow cold DB")

        results, order = self._run_work(agents=agents)
        self.assertFalse(results["active_agents"]["ok"])
        self.assertEqual(results["agent_count"], 0)
        self.assertIn("analytics", order)
        self.assertEqual(order.count("publish"), 2)  # head + post-scheduler

    def test_tick_work_exception_is_reported_not_500(self):
        from backend.api.routes import cron
        from config.settings import settings

        req = SimpleNamespace(headers={"x-cron-secret": "s3cret"})
        with patch.object(settings, "cron_secret", "s3cret"), \
                patch.object(cron, "_run_tick_work", side_effect=RuntimeError("db gone")):
            body = cron.cron_tick(req)
        self.assertTrue(body["ok"])
        self.assertFalse(body["results"]["ok"])
        self.assertFalse(cron._tick_lock.locked())  # lock released for next tick

    def test_overlapping_tick_publishes_but_does_not_stack_generation(self):
        from backend.api.routes import cron
        from config.settings import settings

        req = SimpleNamespace(headers={"x-cron-secret": "s3cret"})
        started, release = threading.Event(), threading.Event()

        def slow_work():
            started.set()
            release.wait(timeout=10)
            return {"ok": True}

        with patch.object(settings, "cron_secret", "s3cret"), \
                patch.object(cron, "_run_tick_work", slow_work), \
                patch.object(cron, "_publish_due_phase",
                             return_value={"enqueued": 1}) as publish:
            first = threading.Thread(target=lambda: cron.cron_tick(req))
            first.start()
            try:
                self.assertTrue(started.wait(timeout=5))
                body = cron.cron_tick(req)
                self.assertEqual(body["skipped"], "already_running")
                self.assertEqual(body["publish_due"], {"enqueued": 1})
                publish.assert_called_once_with()
            finally:
                release.set()
                first.join(timeout=5)

    def test_publish_deadline_and_lock_contention(self):
        from backend.api.routes import cron
        from config.settings import settings

        gate = threading.Event()
        calls = {"n": 0}

        def slow_publish():
            calls["n"] += 1
            gate.wait(timeout=10)
            return {"enqueued": 1}

        with patch.object(settings, "cron_publish_deadline_s", 1), \
                patch("backend.workers.tasks.post_scheduler_worker_tick",
                      side_effect=slow_publish):
            out = cron._publish_due_phase()
            self.assertEqual(out["error"], "publish_deadline_exceeded")
            self.assertTrue(out["still_running"])
            # Overlapping phase does not stack a second publisher.
            self.assertEqual(cron._publish_due_phase(),
                             {"skipped": "publish_already_running"})
            gate.set()
            deadline = time.monotonic() + 5
            while cron._publish_lock.locked() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertFalse(cron._publish_lock.locked())
            self.assertEqual(calls["n"], 1)

    def test_publish_thread_start_failure_releases_locks(self):
        from backend.api.routes import cron

        real_thread = threading.Thread

        class BadThread(real_thread):
            def start(self):
                raise RuntimeError("can't start new thread")

        with patch.object(cron.threading, "Thread", BadThread):
            out = cron._publish_due_phase()
        self.assertFalse(out["ok"])
        self.assertFalse(cron._publish_lock.locked())


# ------------------------------------------------------------- gateway wait

class _FakeGatewayDB:
    def __init__(self, statuses):
        self.statuses = list(statuses)
        self.rollbacks = 0
        self.updates = []

    def expire_all(self):
        pass

    def get(self, _model, _id):
        status = self.statuses.pop(0) if self.statuses else "pending"
        if status == "DB_ERROR":
            raise RuntimeError("connection reset (cold start)")
        return SimpleNamespace(status=status, error=None,
                               response_text="{}", media_url=None)

    def rollback(self):
        self.rollbacks += 1

    def query(self, _model):
        outer = self

        class Q:
            def filter(self, *a):
                return self

            def update(self, values, synchronize_session=False):
                outer.updates.append(values)
                return 1

        return Q()

    def commit(self):
        pass


class GatewayChaosTests(unittest.TestCase):
    def test_transient_db_errors_mid_wait_still_complete(self):
        from backend.gateway import service

        db = _FakeGatewayDB(["pending", "DB_ERROR", "DB_ERROR", "done"])
        row = service.wait_for_result(db, request_id="r1", timeout_s=5, poll_s=0.01)
        self.assertEqual(row.status, "done")
        self.assertGreaterEqual(db.rollbacks, 2)  # connection freed between polls

    def test_timeout_expires_unclaimed_but_not_processing(self):
        from backend.gateway import service

        db = _FakeGatewayDB(["pending"] * 50)
        with self.assertRaises(service.GatewayError) as ctx:
            service.wait_for_result(db, request_id="r2", timeout_s=0.05, poll_s=0.01)
        self.assertIn("timeout", str(ctx.exception))
        self.assertEqual(len(db.updates), 1)  # pending slot freed

        db = _FakeGatewayDB(["processing"] * 50)
        with self.assertRaises(service.GatewayError):
            service.wait_for_result(db, request_id="r3", timeout_s=0.05, poll_s=0.01)
        # CAS only matches status='pending', so a processing row is untouched
        # by construction; the update is still issued as that guarded CAS.
        self.assertEqual(len(db.updates), 1)

    def test_db_down_past_deadline_is_timeout_class(self):
        from backend.gateway import service

        db = _FakeGatewayDB(["DB_ERROR"] * 50)
        with self.assertRaises(service.GatewayError) as ctx:
            service.wait_for_result(db, request_id="r4", timeout_s=0.05, poll_s=0.01)
        self.assertIn("timeout", str(ctx.exception))


# --------------------------------------------------------------- publishing

class PublishingChaosTests(unittest.TestCase):
    def setUp(self):
        # File DB + NullPool: each thread gets its own connection, like
        # production Postgres. StaticPool's single shared connection is
        # not thread-safe (sqlite InterfaceError: API misuse) and made
        # the concurrent-publish test flaky under suite load.
        import os
        import tempfile
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.engine = create_engine(
            f"sqlite:///{path}",
            connect_args={"check_same_thread": False, "timeout": 30},
            poolclass=NullPool)

        @event.listens_for(self.engine, "connect")
        def _pragmas(conn, _rec):
            cur = conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA busy_timeout=30000")
            cur.close()

        Base.metadata.create_all(self.engine)
        self.factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.addCleanup(lambda: [os.path.exists(path + sfx) and os.unlink(path + sfx)
                                 for sfx in ("", "-wal", "-shm")])
        self.db = self.factory()
        user = User(email="chaos@local", password="x" * 12)
        self.db.add(user)
        self.db.flush()
        self.user = user
        self.page = Page(user_id=user.id, platform="facebook", page_id="pg-1",
                         page_name="Chaos", access_token="tok")
        self.db.add(self.page)
        self.db.flush()
        self.agent = Agent(user_id=user.id, page_id=self.page.id, name="Chaos",
                           status="active", guardrails={})
        self.db.add(self.agent)
        self.db.commit()
        self.client = MagicMock()
        self.client.post_to_facebook = AsyncMock(return_value={"id": "fb-1"})
        self.client.post_image_to_facebook = AsyncMock(return_value={"id": "fb-img"})
        self.client.post_photo_story_to_facebook = AsyncMock(return_value={"id": "fb-story"})
        for p in (patch.object(publishing, "SessionLocal", self.factory),
                  patch.object(publishing, "build_facebook_mcp_client",
                               return_value=self.client)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.db.close)

    def _post(self, **over):
        values = dict(agent_id=self.agent.id, page_id=self.page.id,
                      content="Chaos content", approved=True, post_status="queued")
        values.update(over)
        post = Post(**values)
        self.db.add(post)
        self.db.commit()
        return post

    def _stored(self, post):
        self.db.expire_all()
        return self.db.get(Post, post.id)

    def test_concurrent_duplicate_publish_sends_fb_once(self):
        post = self._post()
        results, errors = [], []
        def run():
            try:
                results.append(publishing.publish_prepared_post(post.id))
            except Exception as exc:  # surface thread failures in the assert
                errors.append(repr(exc))
        threads = [threading.Thread(target=run) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        self.assertFalse(any(t.is_alive() for t in threads), 'publish threads did not finish')
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 4)
        self.assertEqual(self.client.post_to_facebook.await_count, 1, f'results={results}')
        self.assertEqual(sum(1 for r in results if r.get("ok") and not r.get("skipped")), 1)
        self.assertEqual(self._stored(post).post_status, "published")

    def test_duplicate_dispatch_ticks_still_publish_once(self):
        post = self._post(post_status="scheduled",
                          scheduled_time=datetime.now(timezone.utc) - timedelta(minutes=1))
        dispatched = []
        with patch.object(publishing, "dispatch_post",
                          side_effect=lambda pid: dispatched.append(pid) or True):
            publishing.dispatch_due_posts()
            publishing.dispatch_due_posts()  # duplicate tick re-dispatches queued row
        self.assertEqual(dispatched, [post.id, post.id])
        for _ in dispatched:  # both workers run; CAS admits one sender
            publishing.publish_prepared_post(post.id)
        self.assertEqual(self.client.post_to_facebook.await_count, 1)

    def test_dispatch_one_post_failure_does_not_starve_queue(self):
        posts = [self._post(post_status="scheduled",
                            scheduled_time=datetime.now(timezone.utc) - timedelta(minutes=1))
                 for _ in range(3)]

        def dispatch(pid):
            if pid == posts[1].id:
                raise RuntimeError("deadlock detected")
            return True

        with patch.object(publishing, "dispatch_post", side_effect=dispatch):
            out = publishing.dispatch_due_posts()
        self.assertEqual(out, {"enqueued": 2, "failed": 1})

    def test_cas_deadlock_retry_and_non_transient_no_retry(self):
        attempts = {"n": 0}

        class FakeQuery:
            def update(self, values, synchronize_session=False):
                attempts["n"] += 1
                if attempts["n"] < 3:
                    raise RuntimeError("DeadlockDetected")
                return 1

        db = MagicMock()
        self.assertEqual(publishing._cas_update(db, lambda: FakeQuery(), {}), 1)
        self.assertEqual(attempts["n"], 3)

        attempts["n"] = 0

        class BadQuery:
            def update(self, values, synchronize_session=False):
                attempts["n"] += 1
                raise ValueError("not transient")

        with self.assertRaises(ValueError):
            publishing._cas_update(db, lambda: BadQuery(), {})
        self.assertEqual(attempts["n"], 1)
        self.assertTrue(publishing._is_transient_db_error(
            SimpleNamespace(orig=SimpleNamespace(pgcode="40P01"))))

    def test_ig_crash_leaves_retryable_claim_fb_never_resent(self):
        self.page.instagram_id = "ig-1"
        self.agent.instagram_crosspost_enabled = True
        self.db.commit()
        post = self._post(media_url="https://example.invalid/a.png",
                          media_urls=["https://example.invalid/a.png"])
        with patch.object(publishing, "crosspost_instagram_feed",
                          side_effect=_Crash()):
            with self.assertRaises(_Crash):
                publishing.publish_prepared_post(post.id)
        stored = self._stored(post)
        self.assertEqual(stored.post_status, "published")       # FB committed first
        self.assertEqual(stored.instagram_status, "retrying")   # claim, not NULL
        self.assertEqual(self.client.post_image_to_facebook.await_count, 1)
        # Fresh claim: concurrent manual retry is a 409, no double IG send.
        with self.assertRaises(publishing.InstagramRetryConflict):
            publishing.retry_instagram_crosspost(
                self.factory(), post_id=post.id, user_id=self.user.id)
        # Age the claim past 30 min (crashed worker): retry reclaims, IG only.
        stored.publish_started_at = datetime.now(timezone.utc) - timedelta(minutes=31)
        self.db.commit()
        ig = MagicMock()
        ig.publish_feed.return_value = {"id": "ig-media-1"}
        with patch("backend.integrations.instagram.InstagramClient", return_value=ig):
            out = publishing.retry_instagram_crosspost(
                self.factory(), post_id=post.id, user_id=self.user.id)
        self.assertTrue(out["ok"])
        self.assertEqual(ig.publish_feed.call_count, 1)
        self.assertEqual(self.client.post_image_to_facebook.await_count, 1)  # FB once
        # Repeat retry after success: 409 no-op.
        with self.assertRaises(publishing.InstagramRetryConflict):
            publishing.retry_instagram_crosspost(
                self.factory(), post_id=post.id, user_id=self.user.id)

    def test_story_share_sent_once_on_duplicate_publish(self):
        self.agent.story_enabled = True
        self.agent.story_share_all_posts = True
        self.db.commit()
        post = self._post(media_url="https://example.invalid/a.png",
                          media_urls=["https://example.invalid/a.png"])
        publishing.publish_prepared_post(post.id)
        publishing.publish_prepared_post(post.id)  # duplicate tick/worker
        self.assertEqual(self.client.post_image_to_facebook.await_count, 1)
        self.assertEqual(self.client.post_photo_story_to_facebook.await_count, 1)

    def test_manual_create_idempotency_key(self):
        from fastapi import HTTPException

        from backend.manual import service as manual

        page2 = Page(user_id=self.user.id, platform="facebook", page_id="pg-2",
                     access_token="tok")
        self.db.add(page2)
        self.db.commit()
        dispatched = []
        with patch.object(manual, "dispatch_post",
                          side_effect=lambda pid: dispatched.append(pid) or True):
            kw = dict(agent=self.agent, pages=[self.page, page2],
                      content="Manual chaos", publish_now=True,
                      idempotency_key="submit-12345678")
            first = manual.create_posts_for_pages(self.db, **kw)
            second = manual.create_posts_for_pages(self.db, **kw)  # double-click/retry
            self.assertEqual([p.id for p in first], [p.id for p in second])
            self.assertEqual(len(dispatched), 2)  # dispatched once per page only
            with self.assertRaises(HTTPException) as ctx:
                manual.create_posts_for_pages(
                    self.db, **{**kw, "content": "Different content"})
            self.assertEqual(ctx.exception.status_code, 409)
            # No key: intentional identical repost still allowed.
            a = manual.create_posts_for_pages(
                self.db, agent=self.agent, pages=[self.page], content="Manual chaos")
            b = manual.create_posts_for_pages(
                self.db, agent=self.agent, pages=[self.page], content="Manual chaos")
            self.assertNotEqual(a[0].id, b[0].id)


if __name__ == "__main__":
    unittest.main()
