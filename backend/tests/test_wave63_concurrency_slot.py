"""Wave 63: generation_concurrency count-then-insert race.

Wave 59/61 residual (c): captions / gateway-media / ai-video counted
active jobs, checked the per-user cap, then inserted — with no lock
held across count+insert, N concurrent enqueues could all observe
``active < cap`` and overshoot ``generation_concurrency`` (the daily
quota charge itself was already locked). The same shape existed in
ai-video resume and long-to-shorts enqueue.

Fix: ``reserve_generation_slot(user_id, kind)`` (quotas.py) serializes
count+check+reserve+insert per (user, kind) — in-process lock first,
then a Postgres session advisory lock for cross-process (prod);
SQLite is single-process dev here, where a held write transaction
would block the insert on its own connection, so the in-process lock
is the mechanism. Dispatch stays outside the lock.

These tests run the real routes threaded against a WAL file DB (one
connection per thread, like production), cap K=2, N=6 concurrent
enqueues: exactly K admitted, the rest get the existing honest 429,
and daily quota usage equals K (rejections never reserve).
"""
from __future__ import annotations

import os
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///./wave63-unused.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

import backend.models  # noqa: E402,F401  (register all models)
from backend.api.routes.captions import router as captions_router  # noqa: E402
from backend.api.routes.gateway import app_router as gateway_router  # noqa: E402
from backend.api.routes.manual import router as manual_router  # noqa: E402
from backend.db.session import get_db  # noqa: E402
from backend.models.agent import Agent  # noqa: E402
from backend.models.ai_video_job import AiVideoJob  # noqa: E402
from backend.models.auth_session import AuthSession  # noqa: E402
from backend.models.base import Base  # noqa: E402
from backend.models.caption_job import CaptionJob  # noqa: E402
from backend.models.gateway_request import GatewayRequest  # noqa: E402
from backend.models.operations import GenerationUsage, Job  # noqa: E402
from backend.models.page import Page  # noqa: E402
from backend.models.user import User  # noqa: E402
from backend.security.auth import token_digest  # noqa: E402
from config.settings import settings  # noqa: E402

CAP = 2
N = 6
AUTH = {"Authorization": "Bearer one-token"}


class _NoopTask:
    @staticmethod
    def delay(*args, **kwargs):
        return None


class Wave63Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        db_path = Path(self.tmp.name) / "wave63.db"
        self.engine = create_engine(
            f"sqlite:///{db_path}",
            connect_args={"check_same_thread": False, "timeout": 30},
        )

        @event.listens_for(self.engine, "connect")
        def _pragmas(conn, _rec):
            cur = conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA busy_timeout=30000")
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(
            self.engine, autoflush=False, expire_on_commit=False)
        self.addCleanup(self.engine.dispose)
        with self.sessions() as db:
            db.add(User(id=1, email="one@test.local", password="x",
                        plan="admin", daily_text_limit=100,
                        daily_image_limit=100))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook",
                        page_id="one", access_token="x"))
            db.flush()
            db.add(Agent(id=1, user_id=1, page_id=1, name="one"))
            db.add(AuthSession(
                token_hash=token_digest("one-token"), user_id=1,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
            db.commit()

        patches = [
            patch("backend.db.session.SessionLocal", self.sessions),
            patch("backend.api.routes.captions.SessionLocal", self.sessions),
            patch("backend.captions.service.SessionLocal", self.sessions),
            patch("backend.api.routes.gateway.SessionLocal", self.sessions),
            patch("backend.api.routes.captions.transcribe_task", _NoopTask),
            patch("backend.api.routes.manual._dispatch_ai_video_job",
                  lambda job_id: None),
            patch.object(settings, "generation_concurrency", CAP),
            patch.object(settings, "media_local_dir", self.tmp.name),
            patch.object(settings, "muse_gateway_max_pending", 100),
            patch.object(settings, "muse_gateway_max_pending_per_user", 100),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        app = FastAPI()
        app.include_router(captions_router, prefix="/captions")
        app.include_router(gateway_router, prefix="/gateway")
        app.include_router(manual_router, prefix="/manual")

        def _get_db():
            db = self.sessions()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = _get_db
        self.app = app

    def _run_concurrent(self, fn, n=N):
        """Run fn(i) in n threads released together; return results."""
        barrier = threading.Barrier(n)
        results: list = [None] * n
        errors: list = [None] * n

        def worker(i):
            try:
                barrier.wait(timeout=30)
                results[i] = fn(i)
            except Exception as exc:  # noqa: BLE001 - asserted below
                errors[i] = exc

        threads = [threading.Thread(target=worker, args=(i,))
                   for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        self.assertFalse(any(t.is_alive() for t in threads),
                         "worker thread hung (deadlock?)")
        self.assertEqual(errors, [None] * n)
        return results

    def _post_concurrent(self, make_request, n=N):
        def fn(i):
            with TestClient(self.app, raise_server_exceptions=False) as c:
                return make_request(c, i)
        return self._run_concurrent(fn, n)

    def _usage(self, kind):
        with self.sessions() as db:
            return sum(r.count for r in db.query(GenerationUsage)
                       .filter_by(user_id=1, kind=kind))

    def _assert_cap_outcome(self, responses, admitted_status):
        codes = sorted(r.status_code for r in responses)
        self.assertEqual(
            codes, [admitted_status] * CAP + [429] * (N - CAP),
            [r.text for r in responses])
        for r in responses:
            if r.status_code == 429:
                self.assertIn("Generation is busy", r.text)


class RouteConcurrencyTests(Wave63Base):
    def test_captions_upload_concurrent_cap_exact(self):
        responses = self._post_concurrent(lambda c, i: c.post(
            "/captions/upload", headers=AUTH,
            files={"file": (f"clip{i}.mp4",
                            b"\x00\x00\x00\x18ftypmp42fake", "video/mp4")}))
        self._assert_cap_outcome(responses, 200)
        with self.sessions() as db:
            active = db.query(CaptionJob).filter(
                CaptionJob.user_id == 1,
                CaptionJob.status.in_(["pending", "running"])).count()
        self.assertEqual(active, CAP)
        self.assertEqual(self._usage("text"), CAP)  # no leak on 429

    def test_gateway_media_concurrent_cap_exact(self):
        responses = self._post_concurrent(lambda c, i: c.post(
            "/gateway/media", headers=AUTH,
            json={"kind": "image", "prompt": f"wave63 prompt {i}"}))
        self._assert_cap_outcome(responses, 200)
        with self.sessions() as db:
            active = db.query(GatewayRequest).filter(
                GatewayRequest.user_id == 1,
                GatewayRequest.status.in_(["pending", "processing"])).count()
        self.assertEqual(active, CAP)
        self.assertEqual(self._usage("image"), CAP)

    def test_ai_video_create_and_resume_share_cap(self):
        with self.sessions() as db:
            for jid in (11, 12, 13):
                db.add(AiVideoJob(id=jid, user_id=1, agent_id=1,
                                  status="failed", error="boom"))
            db.commit()

        def make(c, i):
            if i < 3:  # creates
                return c.post("/manual/ai-video/jobs", headers=AUTH, json={
                    "agent_id": 1, "prompt": f"wave63 video {i}",
                    "provider": "fake"})
            return c.post(f"/manual/ai-video/jobs/{11 + i - 3}/resume",
                          headers=AUTH, json={})

        with patch("backend.video_pipeline.ai_video.get_provider",
                   lambda name: object()), \
                patch("backend.video_pipeline.ai_video.list_providers",
                      lambda: ["fal", "fake"]):
            responses = self._post_concurrent(make)
        self._assert_cap_outcome(responses, 202)
        with self.sessions() as db:
            active = db.query(AiVideoJob).filter(
                AiVideoJob.user_id == 1,
                AiVideoJob.status.in_(["pending", "running"])).count()
        self.assertEqual(active, CAP)
        self.assertEqual(self._usage("image"), CAP)

    def test_long_to_shorts_concurrent_cap_exact(self):
        from backend.video_pipeline.job_tracking import (
            enqueue_long_to_shorts)

        def fn(i):
            db = self.sessions()
            try:
                enqueue_long_to_shorts(db, user_id=1, payload={
                    "source_url": f"https://example.com/{i}.mp4",
                    "topic": f"wave63 {i}"})
                return 202
            except Exception as exc:  # HTTPException carries the code
                return getattr(exc, "status_code", 500)
            finally:
                db.close()

        with patch("backend.video_pipeline.job_tracking."
                   "sync_long_to_shorts_status", lambda db, job: {}), \
                patch("backend.video_pipeline.tasks.long_to_shorts_task") \
                as task:
            task.apply_async = lambda **kwargs: None
            codes = sorted(self._run_concurrent(fn))
        self.assertEqual(codes, [202] * CAP + [429] * (N - CAP))
        with self.sessions() as db:
            active = db.query(Job).filter(
                Job.user_id == 1, Job.kind == "long_to_shorts",
                Job.status.in_(["queued", "running"])).count()
        self.assertEqual(active, CAP)
        self.assertEqual(self._usage("image"), CAP)

    def test_upload_start_failure_refunds_token(self):
        # Wave 61 regression: upload discarded the refund token, so a
        # failed start raised NameError and leaked the reservation.
        # Wave 77 split prepare/insert; the insert is the in-slot step
        # whose failure must refund the reservation.
        with patch("backend.api.routes.captions.insert_transcription",
                   side_effect=RuntimeError("disk gone")):
            with TestClient(self.app, raise_server_exceptions=False) as c:
                res = c.post("/captions/upload", headers=AUTH, files={
                    "file": ("clip.mp4", b"\x00\x00\x00\x18ftypmp42fake",
                             "video/mp4")})
        self.assertEqual(res.status_code, 500)
        self.assertEqual(self._usage("text"), 0)


class SlotHelperTests(Wave63Base):
    def test_same_user_kind_serializes_distinct_keys_parallel(self):
        from backend.security.quotas import reserve_generation_slot

        inside = 0
        peak = 0
        guard = threading.Lock()

        def fn(_i):
            nonlocal inside, peak
            with reserve_generation_slot(1, "captions"):
                with guard:
                    inside += 1
                    peak = max(peak, inside)
                threading.Event().wait(0.05)
                with guard:
                    inside -= 1
            return True

        self._run_concurrent(fn)
        self.assertEqual(peak, 1)

        # A different kind for the same user is not blocked.
        entered = threading.Event()
        release = threading.Event()

        def hold():
            with reserve_generation_slot(1, "captions"):
                entered.set()
                release.wait(timeout=10)

        t = threading.Thread(target=hold)
        t.start()
        try:
            self.assertTrue(entered.wait(timeout=10))
            with reserve_generation_slot(1, "ai_video"):
                pass  # would hang if kinds shared one lock
            with reserve_generation_slot(2, "captions"):
                pass  # ... or if users shared one lock
        finally:
            release.set()
            t.join(timeout=10)

    def test_exception_releases_slot(self):
        from backend.security.quotas import reserve_generation_slot

        with self.assertRaises(RuntimeError):
            with reserve_generation_slot(1, "captions"):
                raise RuntimeError("boom")
        with reserve_generation_slot(1, "captions"):
            pass

    def test_postgres_advisory_lock_taken_and_released(self):
        from backend.security import quotas

        conn = MagicMock()
        bind = MagicMock()
        bind.dialect.name = "postgresql"
        bind.connect.return_value = conn
        fake_session = MagicMock()
        fake_session.get_bind.return_value = bind
        fake_session.__enter__ = lambda s: s
        fake_session.__exit__ = lambda s, *a: False
        with patch("backend.db.session.SessionLocal",
                   lambda: fake_session):
            with quotas.reserve_generation_slot(7, "gateway_media"):
                pass
        sql = [str(call.args[0]) for call in conn.execute.call_args_list]
        self.assertEqual(len(sql), 2)
        self.assertIn("pg_advisory_lock", sql[0])
        self.assertIn("pg_advisory_unlock", sql[1])
        lock_key = conn.execute.call_args_list[0].args[1]
        unlock_key = conn.execute.call_args_list[1].args[1]
        self.assertEqual(lock_key, unlock_key)
        conn.close.assert_called()
        conn.invalidate.assert_not_called()

    def test_advisory_key_stable_and_scoped(self):
        from backend.security.quotas import _generation_slot_key

        self.assertEqual(_generation_slot_key(1, "captions"),
                         _generation_slot_key(1, "captions"))
        self.assertNotEqual(_generation_slot_key(1, "captions"),
                            _generation_slot_key(1, "ai_video"))
        self.assertNotEqual(_generation_slot_key(1, "captions"),
                            _generation_slot_key(2, "captions"))
        ns, key = _generation_slot_key(1, "captions")
        self.assertTrue(-2**31 <= key < 2**31)


if __name__ == "__main__":
    unittest.main()
