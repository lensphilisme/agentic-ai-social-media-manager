"""CaptionJob lifecycle: create jobs from a path / URL / upload, transcribe, burn in."""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from urllib.parse import urlparse

from config.settings import settings

from backend.captions.burn import burn_in as _burn_in, validate_media_path
from backend.captions.models import CaptionStyle, Transcript
from backend.captions.srt import to_srt
from backend.captions.transcribe import transcribe_file
from backend.db.session import SessionLocal
from backend.models.caption_job import CaptionJob

MAX_DOWNLOAD_BYTES = 200 * 1024 * 1024  # ~200 MB cap for media_url downloads
AUDIO_SUFFIXES = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".opus"}
VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".avi"}


def captions_dir() -> Path:
    path = Path(settings.media_local_dir) / "captions"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _source_kind(filename: str) -> str:
    return "audio" if Path(filename).suffix.lower() in AUDIO_SUFFIXES else "video"


def _save_bytes(data: bytes, filename: str) -> Path:
    suffix = Path(filename).suffix.lower() or ".bin"
    dest = captions_dir() / f"{uuid.uuid4().hex}{suffix}"
    dest.write_bytes(data)
    return dest


def download_media_url(media_url: str) -> Path:
    """Download a media URL — public http/https only, size-capped."""
    parsed = urlparse(media_url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("media_url must be a public http(s) URL")
    import requests

    with requests.get(media_url, stream=True, timeout=60) as resp:
        resp.raise_for_status()
        length = resp.headers.get("Content-Length")
        if length is not None and int(length) > MAX_DOWNLOAD_BYTES:
            raise ValueError(f"media_url exceeds the {MAX_DOWNLOAD_BYTES // (1024 * 1024)} MB cap")
        chunks: list[bytes] = []
        total = 0
        for chunk in resp.iter_content(chunk_size=1 << 20):
            total += len(chunk)
            if total > MAX_DOWNLOAD_BYTES:
                raise ValueError(f"media_url exceeds the {MAX_DOWNLOAD_BYTES // (1024 * 1024)} MB cap")
            chunks.append(chunk)
    suffix = Path(parsed.path).suffix.lower() or ".mp4"
    return _save_bytes(b"".join(chunks), f"download{suffix}")


def start_transcription(
    *,
    user_id: int,
    agent_id: int | None = None,
    source_path: str | None = None,
    media_url: str | None = None,
    file_bytes: bytes | None = None,
    filename: str | None = None,
    model: str | None = None,
) -> CaptionJob:
    """Create a pending CaptionJob from exactly one source. Returns the row (detached)."""
    sources = [bool(source_path), bool(media_url), file_bytes is not None]
    if sum(sources) != 1:
        raise ValueError("Provide exactly one of source_path, media_url, or an uploaded file")
    if source_path:
        path = validate_media_path(source_path)
        if not path.exists():
            raise FileNotFoundError(f"Media file not found: {path}")
        kind = _source_kind(str(path))
        stored = str(path)
    elif media_url:
        path = download_media_url(media_url)
        kind = _source_kind(str(path))
        stored = str(path)
    else:
        path = _save_bytes(file_bytes or b"", filename or "upload.mp4")
        kind = _source_kind(filename or "upload.mp4")
        stored = str(path)

    with SessionLocal() as db:
        job = CaptionJob(
            user_id=user_id,
            agent_id=agent_id,
            source_path=stored,
            source_kind=kind,
            status="pending",
            model=model or settings.whisper_model,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        db.expunge(job)
    return job


def _load_job(job_id: int) -> CaptionJob:
    with SessionLocal() as db:
        job = db.get(CaptionJob, job_id)
        if not job:
            raise ValueError(f"CaptionJob {job_id} not found")
        db.expunge(job)
    return job


def transcribe_job(job_id: int, *, transcriber=None) -> CaptionJob:
    """Run transcription for a job, storing transcript JSON + SRT. Returns the updated row."""
    with SessionLocal() as db:
        job = db.get(CaptionJob, job_id)
        if not job:
            raise ValueError(f"CaptionJob {job_id} not found")
        job.status = "running"
        db.commit()
        try:
            transcript = transcribe_file(
                job.source_path, model=job.model, transcriber=transcriber
            )
            srt_path = captions_dir() / f"{job.id}.srt"
            srt_path.write_text(to_srt(transcript), encoding="utf-8")
            job.transcript_json = transcript.model_dump_json()
            job.language = transcript.language
            job.srt_path = str(srt_path)
            job.status = "done"
            job.error = None
        except Exception as exc:  # noqa: BLE001 - record the failure on the row
            job.status = "failed"
            job.error = str(exc)[:2000]
            raise
        finally:
            db.commit()
            db.refresh(job)
            db.expunge(job)
    return job


def burn_in_job(job_id: int, *, style: CaptionStyle | None = None) -> CaptionJob:
    """Burn the job's transcript into its source media. Requires a done transcription."""
    with SessionLocal() as db:
        job = db.get(CaptionJob, job_id)
        if not job:
            raise ValueError(f"CaptionJob {job_id} not found")
        if job.status != "done" or not job.transcript_json:
            raise ValueError(f"CaptionJob {job_id} has no transcript yet (status={job.status})")
        transcript = Transcript.model_validate_json(job.transcript_json)
        source = Path(job.source_path)
        output = captions_dir() / f"{job.id}_captioned{source.suffix or '.mp4'}"
        try:
            out = _burn_in(source, transcript, output, style=style or CaptionStyle())
            job.output_path = str(out)
            job.error = None
        except Exception as exc:  # noqa: BLE001 - record the failure on the row
            job.status = "failed"
            job.error = str(exc)[:2000]
            db.commit()
            raise
        db.commit()
        db.refresh(job)
        db.expunge(job)
    return job
