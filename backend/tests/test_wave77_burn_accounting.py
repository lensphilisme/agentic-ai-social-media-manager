"""Wave 77: burn-in accounting + transcribe-by-URL slot split.

Wave 63 residual: burn-in never counted as active work (the job stayed
"done" through the burn), so concurrent burn-ins could exceed
generation_concurrency in effect; and transcribe-by-URL held the
per-user generation slot across the media download (<=60s), queueing
every other caption enqueue behind it.

Fixes proven here:
- "burning" status (additive; old rows/clients unaffected), counted as
  active, CAS done->burning at enqueue under the slot, worker
  CAS-claim + burning->done/failed matching its claim token, stale
  burning recovery to "done" (transcript intact) with quota refund,
  dispatch-failure revert+refund, honest status/active/burning payload.
- prepare/insert split: download/validate/save outside the slot,
  count+reserve+insert inside; a rejection discards the downloaded
  file and never charges quota for an invalid source.
"""
from __future__ import annotations

import os
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///./wave77-unused.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event, inspect, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

import backend.models  # noqa: E402,F401  (register all models)
from backend.api.routes.captions import router as captions_router  # noqa: E402
from backend.captions.models import Transcript  # noqa: E402
from backend.captions.service import burn_in_job, recover_stale_burning  # noqa: E402
from backend.db.session import get_db  # noqa: E402
from backend.models.auth_session import AuthSession  # noqa: E402
from backend.models.base import Base  # noqa: E402
from backend.models.caption_job import CaptionJob  # noqa: E402
from backend.models.operations import GenerationUsage  # noqa: E402
from backend.models.user import User  # noqa: E402
from backend.security.auth import token_digest  # noqa: E402
from config.settings import settings  # noqa: E402

CAP = 2
AUTH = {"Authorization": "Bearer one-token"}


class _NoopTask:
    @staticmethod
    def delay(*args, **kwargs):
        return None


class Wave77Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        db_path = Path(self.tmp.name) / "wave77.db"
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
            db.add(AuthSession(
                token_hash=token_digest("one-token"), user_id=1,
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
            db.commit()

        patches = [
            patch("backend.db.session.SessionLocal", self.sessions),
            patch("backend.api.routes.captions.SessionLocal", self.sessions),
            patch("backend.captions.service.SessionLocal", self.sessions),
            patch("backend.api.routes.captions.transcribe_task", _NoopTask),
            patch("backend.api.routes.captions.burn_in_task", _NoopTask),
            patch.object(settings, "generation_concurrency", CAP),
            patch.object(settings, "media_local_dir", self.tmp.name),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        app = FastAPI()
        app.include_router(captions_router, prefix="/captions")

        def _get_db():
            db = self.sessions()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = _get_db
        self.app = app
        self.client = TestClient(app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)

    def _seed(self, status="done", *, updated_at=None, token=None,
              transcript=True):
        src = Path(self.tmp.name) / f"src-{status}-{time.time_ns()}.mp4"
        src.write_bytes(b"\x00\x00\x00\x18ftypmp42fake")
        with self.sessions() as db:
            job = CaptionJob(
                user_id=1, source_path=str(src), source_kind="video",
                status=status, model="tiny",
                transcript_json=Transcript().model_dump_json()
                if transcript else None,
                burn_claim_token=token)
            db.add(job)
            db.commit()
            job_id = job.id
            if updated_at is not None:
                db.query(CaptionJob).filter(CaptionJob.id == job_id).update(
                    {CaptionJob.updated_at: updated_at},
                    synchronize_session=False)
                db.commit()
        return job_id

    def _row(self, job_id):
        with self.sessions() as db:
            job = db.get(CaptionJob, job_id)
            db.expunge(job)
            return job

    def _usage(self):
        with self.sessions() as db:
            return sum(r.count for r in db.query(GenerationUsage)
                       .filter_by(user_id=1, kind="text"))

    def _run_concurrent(self, fn, n=6):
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

    def _post_concurrent(self, make_request, n=6):
        def fn(i):
            with TestClient(self.app, raise_server_exceptions=False) as c:
                return make_request(c, i)
        return self._run_concurrent(fn, n)


class BurnCapTests(Wave77Base):
    def test_concurrent_burn_ins_cap_exact(self):
        job_ids = [self._seed("done") for _ in range(6)]
        responses = self._post_concurrent(
            lambda c, i: c.post(f"/captions/{job_ids[i]}/burn-in",
                                headers=AUTH, json={}))
        codes = sorted(r.status_code for r in responses)
        self.assertEqual(codes, [200] * CAP + [429] * (6 - CAP),
                         [r.text for r in responses])
        for r in responses:
            if r.status_code == 200:
                self.assertEqual(r.json()["status"], "burning")
                self.assertTrue(r.json()["active"])
                self.assertTrue(r.json()["burning"])
            else:
                self.assertIn("Generation is busy", r.text)
        with self.sessions() as db:
            burning = db.query(CaptionJob).filter_by(
                user_id=1, status="burning").count()
        self.assertEqual(burning, CAP)
        self.assertEqual(self._usage(), CAP)  # rejections never reserve

    def test_concurrent_burn_same_job_one_wins_rest_409(self):
        job_id = self._seed("done")
        responses = self._post_concurrent(
            lambda c, i: c.post(f"/captions/{job_id}/burn-in",
                                headers=AUTH, json={}))
        codes = sorted(r.status_code for r in responses)
        self.assertEqual(codes, [200] + [409] * 5,
                         [r.text for r in responses])
        self.assertEqual(self._row(job_id).status, "burning")
        self.assertEqual(self._usage(), 1)

    def test_burning_counts_against_transcribe_enqueue(self):
        self._seed("burning")
        self._seed("burning")
        res = self.client.post(
            "/captions/upload", headers=AUTH,
            files={"file": ("clip.mp4", b"\x00\x00\x00\x18ftypmp42fake",
                            "video/mp4")})
        self.assertEqual(res.status_code, 429, res.text)
        self.assertEqual(self._usage(), 0)

    def test_pending_counts_against_burn_in(self):
        self._seed("pending")
        self._seed("running")
        job_id = self._seed("done")
        res = self.client.post(f"/captions/{job_id}/burn-in",
                               headers=AUTH, json={})
        self.assertEqual(res.status_code, 429, res.text)
        self.assertEqual(self._row(job_id).status, "done")
        self.assertEqual(self._usage(), 0)

    def test_burn_in_already_burning_is_409_not_429(self):
        job_id = self._seed("burning")
        res = self.client.post(f"/captions/{job_id}/burn-in",
                               headers=AUTH, json={})
        self.assertEqual(res.status_code, 409, res.text)
        self.assertIn("already in progress", res.text)
        self.assertEqual(self._usage(), 0)

    def test_dispatch_failure_reverts_to_done_and_refunds(self):
        job_id = self._seed("done")

        class _BoomTask:
            @staticmethod
            def delay(*args, **kwargs):
                raise RuntimeError("broker down")

        with patch("backend.api.routes.captions.burn_in_task", _BoomTask):
            res = self.client.post(f"/captions/{job_id}/burn-in",
                                   headers=AUTH, json={})
        self.assertEqual(res.status_code, 500, res.text)
        self.assertEqual(self._row(job_id).status, "done")
        self.assertEqual(self._usage(), 0)


class BurnWorkerTests(Wave77Base):
    def test_worker_success_burning_to_done(self):
        job_id = self._seed("burning")
        out = Path(self.tmp.name) / "out.mp4"
        with patch("backend.captions.service._burn_in",
                   return_value=out) as burn:
            job = burn_in_job(job_id)
        burn.assert_called_once()
        self.assertEqual(job.status, "done")
        self.assertEqual(job.output_path, str(out))
        self.assertIsNone(job.burn_claim_token)
        self.assertIsNone(job.error)

    def test_worker_failure_burning_to_failed(self):
        job_id = self._seed("burning")
        with patch("backend.captions.service._burn_in",
                   side_effect=RuntimeError("ffmpeg exploded")):
            with self.assertRaises(RuntimeError):
                burn_in_job(job_id)
        row = self._row(job_id)
        self.assertEqual(row.status, "failed")
        self.assertIsNone(row.burn_claim_token)
        self.assertIn("ffmpeg exploded", row.error)

    def test_worker_refuses_claimed_and_legacy_done(self):
        claimed = self._seed("burning", token="someone-elses-claim")
        legacy = self._seed("done")  # pre-Wave-77 queued task shape
        with patch("backend.captions.service._burn_in") as burn:
            with self.assertRaises(ValueError):
                burn_in_job(claimed)
            with self.assertRaises(ValueError):
                burn_in_job(legacy)
        burn.assert_not_called()
        self.assertEqual(self._row(claimed).status, "burning")
        self.assertEqual(self._row(legacy).status, "done")

    def test_stale_burning_recovers_to_done_with_refund(self):
        from backend.security.quotas import reserve_generation

        reserve_generation(1, "text")  # the enqueue charge
        stale_at = datetime.now(timezone.utc) - timedelta(minutes=46)
        job_id = self._seed("burning", updated_at=stale_at)
        res = self.client.get(f"/captions/{job_id}", headers=AUTH)
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertEqual(body["status"], "done")
        self.assertFalse(body["active"])
        self.assertIn("interrupted", body["error"])
        self.assertEqual(self._usage(), 0)  # refunded exactly once
        # Recovered job is retryable, and a second sweep is a no-op.
        self.assertEqual(recover_stale_burning(1), 0)
        res = self.client.post(f"/captions/{job_id}/burn-in",
                               headers=AUTH, json={})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["status"], "burning")

    def test_fresh_burning_is_not_recovered(self):
        job_id = self._seed("burning")
        res = self.client.get(f"/captions/{job_id}", headers=AUTH)
        body = res.json()
        self.assertEqual(body["status"], "burning")
        self.assertTrue(body["active"])
        self.assertTrue(body["burning"])

    def test_late_worker_after_stale_recovery_cannot_clobber(self):
        job_id = self._seed("burning")
        out = Path(self.tmp.name) / "late.mp4"

        def burn_then_recover(*args, **kwargs):
            # Simulate the burn outliving the stale threshold: backdate
            # and let a sweep recover it mid-burn.
            with self.sessions() as db:
                db.query(CaptionJob).filter(
                    CaptionJob.id == job_id).update(
                    {CaptionJob.updated_at: datetime.now(timezone.utc)
                     - timedelta(minutes=46)},
                    synchronize_session=False)
                db.commit()
            self.assertEqual(recover_stale_burning(1), 1)
            return out

        with patch("backend.captions.service._burn_in",
                   side_effect=burn_then_recover):
            with self.assertRaises(RuntimeError):
                burn_in_job(job_id)
        row = self._row(job_id)
        self.assertEqual(row.status, "done")
        self.assertIsNone(row.output_path)  # late output not recorded
        self.assertIn("interrupted", row.error)


class TranscribeSplitTests(Wave77Base):
    def test_download_does_not_hold_the_slot(self):
        entered = threading.Event()
        release = threading.Event()
        downloaded = Path(self.tmp.name) / "downloaded.mp4"
        downloaded.write_bytes(b"\x00\x00\x00\x18ftypmp42fake")

        def slow_download(url, *, user_id=None):
            entered.set()
            release.wait(timeout=30)
            return downloaded

        results = {}

        def transcribe_by_url():
            with TestClient(self.app, raise_server_exceptions=False) as c:
                results["url"] = c.post(
                    "/captions/transcribe", headers=AUTH,
                    json={"media_url": "https://example.com/clip.mp4"})

        with patch("backend.captions.service.download_media_url",
                   side_effect=slow_download):
            t = threading.Thread(target=transcribe_by_url)
            t.start()
            try:
                self.assertTrue(entered.wait(timeout=10),
                                "download never started")
                # While the download is blocked, another caption
                # enqueue for the same user completes — before Wave 77
                # it queued behind the slot for the whole download.
                started = time.monotonic()
                res = self.client.post(
                    "/captions/upload", headers=AUTH,
                    files={"file": ("clip.mp4",
                                    b"\x00\x00\x00\x18ftypmp42fake",
                                    "video/mp4")})
                elapsed = time.monotonic() - started
                self.assertEqual(res.status_code, 200, res.text)
                self.assertLess(elapsed, 10)
            finally:
                release.set()
                t.join(timeout=30)
        self.assertFalse(t.is_alive())
        self.assertEqual(results["url"].status_code, 200,
                         results["url"].text)
        self.assertEqual(self._usage(), 2)

    def test_cap_rejection_after_download_discards_file(self):
        downloaded = Path(self.tmp.name) / "downloaded2.mp4"
        downloaded.write_bytes(b"\x00\x00\x00\x18ftypmp42fake")

        def download_then_fill(url, *, user_id=None):
            # Another enqueue lands while we download; cap is 1 here.
            self._seed("pending")
            return downloaded

        with patch.object(settings, "generation_concurrency", 1), \
                patch("backend.captions.service.download_media_url",
                      side_effect=download_then_fill):
            res = self.client.post(
                "/captions/transcribe", headers=AUTH,
                json={"media_url": "https://example.com/clip.mp4"})
        self.assertEqual(res.status_code, 429, res.text)
        self.assertFalse(downloaded.exists())  # no orphaned media
        self.assertEqual(self._usage(), 0)  # never reserved

    def test_full_cap_precheck_skips_download(self):
        self._seed("pending")
        self._seed("burning")
        with patch("backend.captions.service.download_media_url") as dl:
            res = self.client.post(
                "/captions/transcribe", headers=AUTH,
                json={"media_url": "https://example.com/clip.mp4"})
        self.assertEqual(res.status_code, 429, res.text)
        dl.assert_not_called()
        self.assertEqual(self._usage(), 0)

    def test_invalid_media_url_is_400_and_never_charged(self):
        with patch("backend.captions.service.download_media_url",
                   side_effect=ValueError("media_url must be public")):
            res = self.client.post(
                "/captions/transcribe", headers=AUTH,
                json={"media_url": "http://127.0.0.1/clip.mp4"})
        self.assertEqual(res.status_code, 400, res.text)
        self.assertEqual(self._usage(), 0)

    def test_invalid_upload_is_400_and_never_charged(self):
        res = self.client.post(
            "/captions/upload", headers=AUTH,
            files={"file": ("clip.mp4", b"not a real mp4", "video/mp4")})
        self.assertEqual(res.status_code, 400, res.text)
        self.assertEqual(self._usage(), 0)


class MigrationTests(unittest.TestCase):
    def test_burn_claim_token_converges_onto_old_table(self):
        from backend.db.migrate import converge_missing_columns

        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        with engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE caption_jobs (id INTEGER PRIMARY KEY, "
                "user_id INTEGER NOT NULL, source_path TEXT NOT NULL, "
                "status VARCHAR(20) NOT NULL)"))
            conn.execute(text(
                "INSERT INTO caption_jobs VALUES (1, 1, '/tmp/x.mp4', "
                "'done')"))
            added = converge_missing_columns(conn)
        self.assertIn("caption_jobs.burn_claim_token", added)
        columns = {c["name"] for c in inspect(engine).get_columns(
            "caption_jobs")}
        self.assertIn("burn_claim_token", columns)
        with engine.connect() as conn:
            row = conn.execute(text(
                "SELECT status, burn_claim_token FROM caption_jobs"
            )).one()
        self.assertEqual(row.status, "done")  # old row untouched
        self.assertIsNone(row.burn_claim_token)


if __name__ == "__main__":
    unittest.main()
