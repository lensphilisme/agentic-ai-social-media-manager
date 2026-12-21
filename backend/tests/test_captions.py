import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import json
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models
from backend.api.routes.captions import router as captions_router
from backend.captions.models import CaptionStyle, Segment, Transcript, Word
from backend.captions.srt import format_timestamp, group_words, to_srt, to_vtt
from backend.captions.transcribe import transcribe_file
from backend.captions.burn import burn_in
from backend.captions.service import transcribe_job
from backend.models.agent import Agent
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.caption_job import CaptionJob
from backend.models.page import Page
from backend.models.user import User
from backend.security.auth import require_user, token_digest
from config.settings import settings


def _stub_transcript(*, language="en", words=None):
    words = words if words is not None else [
        Word(text="Hello", start=0.0, end=0.5, probability=0.99),
        Word(text="world", start=0.6, end=1.0, probability=0.98),
        Word(text="this", start=1.2, end=1.5, probability=0.97),
        Word(text="is", start=1.6, end=1.8, probability=0.99),
        Word(text="a", start=1.9, end=2.0, probability=0.9),
        Word(text="test", start=2.1, end=2.6, probability=0.99),
    ]
    return Transcript(
        language=language,
        duration=2.6,
        segments=[Segment(id=0, start=0.0, end=2.6, text="Hello world this is a test", words=words)],
        words=words,
        text="Hello world this is a test",
    )


def _stub_transcriber(path, *, model=None, language=None):
    return _stub_transcript()


class CaptionTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        with self.sessions() as db:
            db.add_all([
                User(id=1, email="one@test.local", password="x", plan="admin"),
                User(id=2, email="two@test.local", password="x"),
            ])
            db.flush()
            db.add_all([
                Page(id=1, user_id=1, platform="facebook", page_id="one", access_token="x"),
                Page(id=2, user_id=2, platform="facebook", page_id="two", access_token="x"),
            ])
            db.flush()
            db.add_all([Agent(id=1, user_id=1, page_id=1, name="one"), Agent(id=2, user_id=2, page_id=2, name="two")])
            db.add(AuthSession(token_hash=token_digest("one-token"), user_id=1, expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
            db.add(AuthSession(token_hash=token_digest("two-token"), user_id=2, expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
            db.commit()
        # Patch every SessionLocal binding the captions code can reach.
        self.patches = [
            patch("backend.db.session.SessionLocal", self.sessions),
            patch("backend.captions.service.SessionLocal", self.sessions),
            patch("backend.api.routes.captions.SessionLocal", self.sessions),
            patch("backend.captions.service.captions_dir", lambda: Path(self.tmp.name) / "captions"),
            patch.object(settings, "media_local_dir", self.tmp.name),
        ]
        for p in self.patches:
            p.start()
        (Path(self.tmp.name) / "captions").mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.engine.dispose()
        self.tmp.cleanup()


class SrtTests(unittest.TestCase):
    def test_format_timestamp_edges(self):
        self.assertEqual(format_timestamp(0), "00:00:00,000")
        self.assertEqual(format_timestamp(1.5), "00:00:01,500")
        self.assertEqual(format_timestamp(3661.234), "01:01:01,234")
        self.assertEqual(format_timestamp(59.9995), "00:01:00,000")  # rounds up across a minute
        self.assertEqual(format_timestamp(-3), "00:00:00,000")  # clamped

    def test_word_grouping_respects_chars_and_duration(self):
        words = [
            Word(text="one", start=0.0, end=0.4),
            Word(text="two", start=0.5, end=0.9),
            Word(text="three", start=1.0, end=1.4),
            Word(text="four", start=5.0, end=5.4),  # >2.5s after the first word
        ]
        cues = group_words(words, max_chars=42, max_duration=2.5)
        self.assertEqual(len(cues), 2)
        self.assertEqual(cues[0][2], "one two three")
        self.assertEqual(cues[1][2], "four")

    def test_word_grouping_splits_on_length(self):
        words = [Word(text=f"w{i}", start=i * 0.3, end=i * 0.3 + 0.2) for i in range(20)]
        cues = group_words(words, max_chars=10, max_duration=60)
        self.assertTrue(all(len(c[2]) <= 10 for c in cues))
        self.assertEqual(" ".join(c[2] for c in cues), " ".join(w.text for w in words))

    def test_srt_and_vtt_output(self):
        # Words span 0.0-2.6s, so the 2.5s cue cap splits them into two cues.
        transcript = _stub_transcript()
        srt = to_srt(transcript)
        self.assertTrue(srt.startswith("1\n00:00:00,000 --> 00:00:02,000\nHello world this is a"))
        self.assertIn("2\n00:00:02,100 --> 00:00:02,600\ntest", srt)
        vtt = to_vtt(transcript)
        self.assertTrue(vtt.startswith("WEBVTT\n"))
        self.assertIn("00:00:00.000 --> 00:00:02.000", vtt)
        self.assertNotIn(",", vtt.split("WEBVTT")[1].split("-->")[0])  # VTT uses dots

    def test_empty_transcript_renders_empty(self):
        self.assertEqual(to_srt(Transcript()), "")
        self.assertEqual(to_vtt(Transcript()), "WEBVTT\n")


class TranscribeTests(CaptionTestBase):
    def test_stub_transcriber_returns_transcript(self):
        path = Path(self.tmp.name) / "clip.mp4"
        path.write_bytes(b"fake")
        result = transcribe_file(path, transcriber=_stub_transcriber)
        self.assertIsInstance(result, Transcript)
        self.assertEqual(result.language, "en")
        self.assertEqual(len(result.words), 6)
        self.assertEqual(result.text, "Hello world this is a test")

    def test_transcribe_missing_file_raises(self):
        with self.assertRaises(FileNotFoundError):
            transcribe_file(Path(self.tmp.name) / "nope.mp4", transcriber=_stub_transcriber)

    def test_transcribe_job_persists_transcript_and_srt(self):
        src = Path(self.tmp.name) / "clip.mp4"
        src.write_bytes(b"fake")
        with self.sessions() as db:
            job = CaptionJob(user_id=1, source_path=str(src), source_kind="video", status="pending", model="tiny")
            db.add(job)
            db.commit()
            job_id = job.id
        done = transcribe_job(job_id, transcriber=_stub_transcriber)
        self.assertEqual(done.status, "done")
        self.assertEqual(done.language, "en")
        self.assertTrue(Path(done.srt_path).exists())
        self.assertIn("Hello world", done.transcript_json)
        srt_text = Path(done.srt_path).read_text()
        self.assertIn("00:00:00,000 --> 00:00:02,000", srt_text)
        self.assertIn("Hello world this is a", srt_text)
        self.assertIn("test", srt_text)

    def test_transcribe_job_failure_is_recorded(self):
        src = Path(self.tmp.name) / "clip.mp4"
        src.write_bytes(b"fake")
        with self.sessions() as db:
            job = CaptionJob(user_id=1, source_path=str(src), source_kind="video", status="pending", model="tiny")
            db.add(job)
            db.commit()
            job_id = job.id

        def boom(path, *, model=None, language=None):
            raise RuntimeError("boom")

        with self.assertRaises(RuntimeError):
            transcribe_job(job_id, transcriber=boom)
        with self.sessions() as db:
            job = db.get(CaptionJob, job_id)
            self.assertEqual(job.status, "failed")
            self.assertIn("boom", job.error)


class BurnTests(CaptionTestBase):
    def _make_video(self, name="in.mp4", seconds=2):
        out = Path(self.tmp.name) / name
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", f"testsrc=duration={seconds}:size=320x240:rate=10",
             "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out)],
            check=True, capture_output=True,
        )
        return out

    def test_burn_in_produces_captioned_video(self):
        src = self._make_video()
        out = Path(self.tmp.name) / "captioned.mp4"
        result = burn_in(src, _stub_transcript(), out, style=CaptionStyle())
        self.assertTrue(result.exists())
        self.assertGreater(result.stat().st_size, 0)
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", str(result)],
            capture_output=True, text=True, check=True,
        )
        self.assertAlmostEqual(float(probe.stdout.strip()), 2.0, delta=0.5)

    def test_burn_in_rejects_missing_input(self):
        with self.assertRaises(FileNotFoundError):
            burn_in(Path(self.tmp.name) / "missing.mp4", _stub_transcript(), Path(self.tmp.name) / "out.mp4")

    def test_burn_in_rejects_path_traversal(self):
        from backend.captions.burn import validate_media_path

        with self.assertRaises(ValueError):
            validate_media_path("/etc/passwd")

    def test_burn_in_rejects_empty_transcript(self):
        # An empty transcript (no speech) has no cues; libass cannot init on
        # an empty subtitle file, so burn_in must fail clearly instead.
        src = self._make_video()
        with self.assertRaises(ValueError) as ctx:
            burn_in(src, Transcript(), Path(self.tmp.name) / "out.mp4")
        self.assertIn("no caption cues", str(ctx.exception))


class WhisperSmokeTests(unittest.TestCase):
    """ONE real-model smoke test: tiny model + a 2s tone WAV must not crash.

    A tone is not speech, so empty words are allowed — this only proves the
    model loads and transcription runs end to end.
    """

    def test_tiny_model_transcribes_tone_wav(self):
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "tone.wav"
            subprocess.run(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                 "-c:a", "pcm_s16le", str(wav)],
                check=True, capture_output=True,
            )
            result = transcribe_file(wav, model="tiny")
            self.assertIsInstance(result, Transcript)
            self.assertIsInstance(result.words, list)


class CaptionsApiTests(CaptionTestBase):
    def setUp(self):
        super().setUp()
        # Route-level transcribe dispatch: run the service inline with the stub
        # transcriber so API tests never need the real Whisper model.
        def _fake_delay(job_id, *args, **kwargs):
            transcribe_job(job_id, transcriber=_stub_transcriber)
            return None

        class _FakeTask:
            @staticmethod
            def delay(job_id, *args, **kwargs):
                return _fake_delay(job_id, *args, **kwargs)

        self.task_patch = patch("backend.api.routes.captions.transcribe_task", _FakeTask)
        self.task_patch.start()
        app = FastAPI()
        app.include_router(captions_router, prefix="/captions", dependencies=[Depends(require_user)])
        self.client = TestClient(app)
        self.client.headers["Authorization"] = "Bearer one-token"

    def tearDown(self):
        self.client.close()
        self.task_patch.stop()
        super().tearDown()

    def test_transcribe_by_path_and_get(self):
        # Caller-scoped source_path: the file must live in the user's own
        # manual_uploads dir (WAVE 2A), not arbitrary /tmp.
        src = Path(self.tmp.name) / "manual_uploads" / "user_1" / "clip.mp4"
        src.parent.mkdir(parents=True)
        src.write_bytes(b"fake")
        resp = self.client.post("/captions/transcribe", json={"source_path": str(src)})
        self.assertEqual(resp.status_code, 200, resp.text)
        job_id = resp.json()["job_id"]
        got = self.client.get(f"/captions/{job_id}")
        self.assertEqual(got.status_code, 200, got.text)
        body = got.json()
        self.assertEqual(body["status"], "done")
        self.assertEqual(body["transcript"]["text"], "Hello world this is a test")
        self.assertIn("Hello world", body["srt"])

    def test_upload_transcribes(self):
        resp = self.client.post(
            "/captions/upload",
            files={"file": ("clip.mp4", b"\x00\x00\x00\x18ftypmp42fake", "video/mp4")},
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        got = self.client.get(f"/captions/{resp.json()['job_id']}")
        self.assertEqual(got.json()["status"], "done")

    def test_unauthenticated_is_401(self):
        app = FastAPI()
        app.include_router(captions_router, prefix="/captions", dependencies=[Depends(require_user)])
        client = TestClient(app)
        try:
            self.assertEqual(client.get("/captions").status_code, 401)
        finally:
            client.close()

    def test_cross_tenant_job_is_hidden(self):
        with self.sessions() as db:
            job = CaptionJob(user_id=2, source_path="/tmp/x.mp4", source_kind="video", status="done", model="tiny")
            db.add(job)
            db.commit()
            job_id = job.id
        self.assertEqual(self.client.get(f"/captions/{job_id}").status_code, 404)
        self.assertEqual(self.client.get("/captions").json()["items"], [])

    def test_burn_in_requires_done_job(self):
        src = Path(self.tmp.name) / "clip.mp4"
        src.write_bytes(b"fake")
        with self.sessions() as db:
            job = CaptionJob(user_id=1, source_path=str(src), source_kind="video", status="pending", model="tiny")
            db.add(job)
            db.commit()
            job_id = job.id
        resp = self.client.post(f"/captions/{job_id}/burn-in", json={})
        self.assertEqual(resp.status_code, 409, resp.text)


if __name__ == "__main__":
    unittest.main()
