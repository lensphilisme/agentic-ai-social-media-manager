"""Wave 81: re-burn from failed-with-transcript + quota peek pre-check.

Wave 77 residuals closed here:
- A burn failure lands "failed" with the transcript retained, but
  re-burn required "done", bricking the job. Now failed+usable
  transcript CAS-moves failed->burning through the identical
  count+reserve accounting; failed without a usable transcript
  stays an honest, uncharged 409 (re-transcribe first). Dispatch
  failure reverts to the origin status with its error restored.
- The pre-download pre-check only peeked the concurrency cap, so a
  daily-quota-exhausted user still paid a media download before the
  in-slot 429. The pre-check now also peeks the daily quota
  (advisory, reserves nothing, same message/Retry-After); the
  in-slot reserve remains authoritative under races.
"""
from __future__ import annotations

import os
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///./wave81-unused.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from backend.captions.service import burn_in_job  # noqa: E402
from backend.models.caption_job import CaptionJob  # noqa: E402
from backend.models.operations import (  # noqa: E402
    GenerationReservation, GenerationUsage)
from backend.models.user import User  # noqa: E402
from backend.tests.test_wave77_burn_accounting import (  # noqa: E402
    AUTH, CAP, Wave77Base)
from config.settings import settings  # noqa: E402


class Wave81Base(Wave77Base):
    def _seed_failed(self, *, transcript=True, error="ffmpeg exploded"):
        job_id = self._seed("failed", transcript=transcript)
        with self.sessions() as db:
            db.query(CaptionJob).filter(CaptionJob.id == job_id).update(
                {CaptionJob.error: error}, synchronize_session=False)
            db.commit()
        return job_id

    def _set_transcript(self, job_id, value):
        with self.sessions() as db:
            db.query(CaptionJob).filter(CaptionJob.id == job_id).update(
                {CaptionJob.transcript_json: value},
                synchronize_session=False)
            db.commit()

    def _exhaust_quota(self, limit=1):
        """Daily text quota fully used today (UTC account day)."""
        with self.sessions() as db:
            db.query(User).filter(User.id == 1).update(
                {User.daily_text_limit: limit, User.timezone: "UTC"},
                synchronize_session=False)
            db.add(GenerationUsage(
                user_id=1, kind="text", count=limit,
                day=datetime.now(timezone.utc).date().isoformat()))
            db.commit()

    def _reservations(self):
        with self.sessions() as db:
            return db.query(GenerationReservation).count()

    def _burn(self, job_id):
        return self.client.post(
            f"/captions/{job_id}/burn-in", headers=AUTH, json={})


class ReburnTests(Wave81Base):
    def test_failed_with_transcript_reburns(self):
        job_id = self._seed_failed()
        res = self._burn(job_id)
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["status"], "burning")
        self.assertTrue(res.json()["active"])
        row = self._row(job_id)
        self.assertEqual(row.status, "burning")
        self.assertIsNone(row.error)  # stale failure cleared on enqueue
        self.assertIsNotNone(row.transcript_json)  # transcript retained
        self.assertEqual(self._usage(), 1)  # charged like any burn

    def test_failed_without_transcript_refused_uncharged(self):
        job_id = self._seed_failed(transcript=False)
        res = self._burn(job_id)
        self.assertEqual(res.status_code, 409, res.text)
        self.assertIn("transcribe it again", res.text)
        row = self._row(job_id)
        self.assertEqual(row.status, "failed")
        self.assertEqual(row.error, "ffmpeg exploded")  # untouched
        self.assertEqual(self._usage(), 0)

    def test_failed_with_blank_or_corrupt_transcript_refused(self):
        for value in ("", "   ", "not-json", '{"segments": "nope"}'):
            job_id = self._seed_failed()
            self._set_transcript(job_id, value)
            res = self._burn(job_id)
            self.assertEqual(res.status_code, 409, (value, res.text))
            self.assertEqual(self._row(job_id).status, "failed")
        self.assertEqual(self._usage(), 0)

    def test_pending_and_running_still_refused(self):
        for status in ("pending", "running"):
            job_id = self._seed(status)
            res = self._burn(job_id)
            self.assertEqual(res.status_code, 409, res.text)
            self.assertIn("not transcribed yet", res.text)
            self.assertEqual(self._row(job_id).status, status)
        self.assertEqual(self._usage(), 0)

    def test_concurrent_reburn_same_failed_job_one_wins(self):
        job_id = self._seed_failed()
        responses = self._post_concurrent(
            lambda c, i: c.post(f"/captions/{job_id}/burn-in",
                                headers=AUTH, json={}))
        codes = sorted(r.status_code for r in responses)
        self.assertEqual(codes, [200] + [409] * 5,
                         [r.text for r in responses])
        self.assertEqual(self._row(job_id).status, "burning")
        self.assertEqual(self._usage(), 1)  # losers never reserve

    def test_concurrent_reburns_cap_exact(self):
        job_ids = [self._seed_failed() for _ in range(6)]
        responses = self._post_concurrent(
            lambda c, i: c.post(f"/captions/{job_ids[i]}/burn-in",
                                headers=AUTH, json={}))
        codes = sorted(r.status_code for r in responses)
        self.assertEqual(codes, [200] * CAP + [429] * (6 - CAP),
                         [r.text for r in responses])
        with self.sessions() as db:
            burning = db.query(CaptionJob).filter_by(
                user_id=1, status="burning").count()
            still_failed = db.query(CaptionJob).filter_by(
                user_id=1, status="failed").count()
        self.assertEqual(burning, CAP)
        self.assertEqual(still_failed, 6 - CAP)
        self.assertEqual(self._usage(), CAP)

    def test_reburn_blocked_by_full_cap_uncharged(self):
        self._seed("pending")
        self._seed("running")
        job_id = self._seed_failed()
        res = self._burn(job_id)
        self.assertEqual(res.status_code, 429, res.text)
        self.assertEqual(self._row(job_id).status, "failed")
        self.assertEqual(self._usage(), 0)

    def test_reburn_blocked_by_exhausted_quota_uncharged(self):
        self._exhaust_quota(limit=1)
        job_id = self._seed_failed()
        res = self._burn(job_id)
        self.assertEqual(res.status_code, 429, res.text)
        self.assertIn("quota exhausted", res.text)
        self.assertEqual(self._row(job_id).status, "failed")
        self.assertEqual(self._usage(), 1)  # only the seeded usage

    def test_dispatch_failure_reverts_to_failed_with_error(self):
        job_id = self._seed_failed(error="ffmpeg exploded")

        class _BoomTask:
            @staticmethod
            def delay(*args, **kwargs):
                raise RuntimeError("broker down")

        with patch("backend.api.routes.captions.burn_in_task", _BoomTask):
            res = self._burn(job_id)
        self.assertEqual(res.status_code, 500, res.text)
        row = self._row(job_id)
        self.assertEqual(row.status, "failed")  # not falsified to done
        self.assertEqual(row.error, "ffmpeg exploded")  # restored
        self.assertEqual(self._usage(), 0)  # refunded

    def test_reburn_worker_failure_then_reburn_again_then_success(self):
        job_id = self._seed_failed()
        self.assertEqual(self._burn(job_id).status_code, 200)
        with patch("backend.captions.service._burn_in",
                   side_effect=RuntimeError("ffmpeg again")):
            with self.assertRaises(RuntimeError):
                burn_in_job(job_id)
        row = self._row(job_id)
        self.assertEqual(row.status, "failed")
        self.assertIsNotNone(row.transcript_json)
        # The loop Wave 77 bricked: failed again, re-burn again.
        res = self._burn(job_id)
        self.assertEqual(res.status_code, 200, res.text)
        out = Path(self.tmp.name) / "reburned.mp4"
        with patch("backend.captions.service._burn_in", return_value=out):
            job = burn_in_job(job_id)
        self.assertEqual(job.status, "done")
        self.assertEqual(job.output_path, str(out))
        self.assertEqual(self._usage(), 2)  # each burn attempt charged


class QuotaPeekTests(Wave81Base):
    def _transcribe_url(self):
        return self.client.post(
            "/captions/transcribe", headers=AUTH,
            json={"media_url": "https://example.com/clip.mp4"})

    def test_exhausted_quota_skips_download(self):
        self._exhaust_quota(limit=1)
        with patch("backend.captions.service.download_media_url") as dl:
            res = self._transcribe_url()
        self.assertEqual(res.status_code, 429, res.text)
        self.assertIn("quota exhausted", res.text)
        self.assertIn("retry-after", res.headers)
        dl.assert_not_called()  # the Wave 81 point: no download paid
        self.assertEqual(self._usage(), 1)  # peek reserved nothing
        self.assertEqual(self._reservations(), 0)
        with self.sessions() as db:
            self.assertEqual(db.query(CaptionJob).count(), 0)

    def test_exhausted_quota_precedes_url_validation(self):
        # Same ordering as the Wave 77 cap pre-check: certain-429
        # first, so even an invalid URL never reaches the downloader.
        self._exhaust_quota(limit=1)
        with patch("backend.captions.service.download_media_url") as dl:
            res = self.client.post(
                "/captions/transcribe", headers=AUTH,
                json={"media_url": "http://127.0.0.1/clip.mp4"})
        self.assertEqual(res.status_code, 429, res.text)
        dl.assert_not_called()

    def test_available_quota_peek_does_not_double_charge(self):
        with self.sessions() as db:
            db.query(User).filter(User.id == 1).update(
                {User.daily_text_limit: 1, User.timezone: "UTC"},
                synchronize_session=False)
            db.commit()
        downloaded = Path(self.tmp.name) / "peek-ok.mp4"
        downloaded.write_bytes(b"\x00\x00\x00\x18ftypmp42fake")
        with patch("backend.captions.service.download_media_url",
                   return_value=downloaded) as dl:
            res = self._transcribe_url()
        self.assertEqual(res.status_code, 200, res.text)
        dl.assert_called_once()
        self.assertEqual(self._usage(), 1)  # peek + reserve = one charge

    def test_quota_filling_during_download_rejects_and_discards(self):
        # Peek passes, another enqueue spends the last unit while we
        # download: the in-slot reserve stays authoritative.
        with self.sessions() as db:
            db.query(User).filter(User.id == 1).update(
                {User.daily_text_limit: 1, User.timezone: "UTC"},
                synchronize_session=False)
            db.commit()
        downloaded = Path(self.tmp.name) / "peek-race.mp4"
        downloaded.write_bytes(b"\x00\x00\x00\x18ftypmp42fake")

        def download_then_exhaust(url, *, user_id=None):
            with self.sessions() as db:
                db.add(GenerationUsage(
                    user_id=1, kind="text", count=1,
                    day=datetime.now(timezone.utc).date().isoformat()))
                db.commit()
            return downloaded

        with patch("backend.captions.service.download_media_url",
                   side_effect=download_then_exhaust):
            res = self._transcribe_url()
        self.assertEqual(res.status_code, 429, res.text)
        self.assertIn("quota exhausted", res.text)
        self.assertFalse(downloaded.exists())  # no orphaned media
        self.assertEqual(self._usage(), 1)  # only the racing charge

    def test_exhausted_quota_source_path_also_prechecked(self):
        self._exhaust_quota(limit=1)
        src = Path(self.tmp.name) / "local.mp4"
        src.write_bytes(b"\x00\x00\x00\x18ftypmp42fake")
        res = self.client.post(
            "/captions/transcribe", headers=AUTH,
            json={"source_path": str(src)})
        self.assertEqual(res.status_code, 429, res.text)
        self.assertTrue(src.exists())  # user's file untouched
        with self.sessions() as db:
            self.assertEqual(db.query(CaptionJob).count(), 0)

    def test_cap_and_quota_both_exhausted_still_skips_download(self):
        self._exhaust_quota(limit=1)
        self._seed("pending")
        self._seed("burning")
        with patch("backend.captions.service.download_media_url") as dl:
            res = self._transcribe_url()
        self.assertEqual(res.status_code, 429, res.text)
        dl.assert_not_called()
        self.assertEqual(self._usage(), 1)

    def test_zero_limit_user_peeked_before_download(self):
        with self.sessions() as db:
            db.query(User).filter(User.id == 1).update(
                {User.daily_text_limit: 0, User.timezone: "UTC"},
                synchronize_session=False)
            db.commit()
        with patch("backend.captions.service.download_media_url") as dl:
            res = self._transcribe_url()
        self.assertEqual(res.status_code, 429, res.text)
        self.assertIn("quota exhausted", res.text)
        dl.assert_not_called()
        self.assertEqual(self._usage(), 0)
        self.assertEqual(settings.generation_concurrency, CAP)


if __name__ == "__main__":
    unittest.main()
