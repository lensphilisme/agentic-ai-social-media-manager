"""CaptionJob lifecycle: create jobs from a path / URL / upload, transcribe, burn in."""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from urllib.parse import urlparse

from config.settings import settings

from backend.captions.burn import burn_in as _burn_in, validate_media_path
from backend.errors import safe_error_message
from backend.captions.models import CaptionStyle, Transcript
from backend.captions.srt import to_srt
from backend.captions.transcribe import transcribe_file
from backend.db.session import SessionLocal
from backend.models.caption_job import CaptionJob
from backend.security.http import safe_get

MAX_DOWNLOAD_BYTES = 200 * 1024 * 1024  # ~200 MB cap for media_url downloads
AUDIO_SUFFIXES = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".opus"}
VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".avi"}


def captions_dir() -> Path:
    path = Path(settings.media_local_dir) / "captions"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _source_kind(filename: str) -> str:
    return "audio" if Path(filename).suffix.lower() in AUDIO_SUFFIXES else "video"


def _save_bytes(data: bytes, filename: str, *, user_id: int | None = None) -> Path:
    # Upload validation (Wave 5): only real audio/video containers are
    # stored. An .svg/.html/.py upload would otherwise be written under
    # captions/user_<id>/ and fed to ffmpeg/Whisper (and, in a team
    # workspace, planted in the owner's media). The stored name is a
    # uuid, so the client filename never reaches the path — but its
    # suffix did, and suffix drives serving mime + parser choice.
    suffix = Path(filename or "").suffix.lower()
    if suffix not in AUDIO_SUFFIXES | VIDEO_SUFFIXES:
        raise ValueError(
            f"Unsupported caption source type {suffix or '(none)'} — "
            f"upload an audio/video file "
            f"({', '.join(sorted(AUDIO_SUFFIXES | VIDEO_SUFFIXES))})")
    directory = captions_dir()
    if user_id is not None:
        # Per-user dir so a later source_path can be caller-scoped to it
        # (see backend.captions.burn.allowed_roots).
        directory = directory / f"user_{int(user_id)}"
        directory.mkdir(parents=True, exist_ok=True)
    dest = directory / f"{uuid.uuid4().hex}{suffix}"
    dest.write_bytes(data)
    return dest


def download_media_url(media_url: str, *, user_id: int | None = None) -> Path:
    """Download a media URL via the SSRF-safe transport, size-capped.

    safe_get validates every hop (initial URL and each redirect) against
    public destinations and pins DNS, so private/loopback/link-local
    targets and redirect-to-private are rejected.
    """
    parsed = urlparse(media_url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("media_url must be a public http(s) URL")
    try:
        resp = safe_get(media_url, max_bytes=MAX_DOWNLOAD_BYTES, timeout=60)
        resp.raise_for_status()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"media_url download failed: {exc}") from exc
    suffix = Path(urlparse(resp.url or media_url).path).suffix.lower() or ".mp4"
    return _save_bytes(resp.content, f"download{suffix}", user_id=user_id)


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
    agent_ids: list[int] = []
    language_hint: str | None = None
    if agent_id is not None:
        from backend.models.agent import Agent

        with SessionLocal() as db:
            agent = db.get(Agent, agent_id)
            if not agent or agent.user_id != user_id:
                raise ValueError("Agent not found")
            # Caption language: transcribe in the agent's configured
            # language instead of Whisper auto-detect guessing.
            from backend.content_engine.language import resolve_language, whisper_language
            page = None
            try:
                page = agent.page
            except Exception:
                page = None
            language_hint = whisper_language(resolve_language(agent, page))
        agent_ids = [agent_id]
    if source_path:
        path = validate_media_path(
            source_path, user_id=user_id, agent_ids=agent_ids)
        if not path.exists():
            raise FileNotFoundError(f"Media file not found: {path}")
        kind = _source_kind(str(path))
        stored = str(path)
    elif media_url:
        path = download_media_url(media_url, user_id=user_id)
        kind = _source_kind(str(path))
        stored = str(path)
    else:
        path = _save_bytes(file_bytes or b"", filename or "upload.mp4",
                           user_id=user_id)
        kind = _source_kind(filename or "upload.mp4")
        stored = str(path)

    with SessionLocal() as db:
        job = CaptionJob(
            user_id=user_id,
            agent_id=agent_id,
            source_path=stored,
            source_kind=kind,
            status="pending",
            language=language_hint,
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
                job.source_path, model=job.model, transcriber=transcriber,
                language=job.language or None,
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
            job.error = safe_error_message(exc, "Transcription failed. Try again.")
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
            job.error = safe_error_message(exc, "Transcription failed. Try again.")
            db.commit()
            raise
        db.commit()
        db.refresh(job)
        db.expunge(job)
    return job
