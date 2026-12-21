"""CaptionJob lifecycle: create jobs from a path / URL / upload, transcribe, burn in."""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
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

# Wave 77: statuses that count against generation_concurrency. Burn-in
# used to leave the job "done" for the whole burn, so concurrent
# burn-ins never counted and could exceed the cap in effect; "burning"
# closes that. Every enqueue count must use this tuple.
ACTIVE_CAPTION_STATUSES = ("pending", "running", "burning")

# A burning job untouched this long is interrupted (worker died /
# deploy / OOM, or the task sat in the queue past any sane wait). The
# burn's ffmpeg passes time out at 600s each (probe 60s, optional trim
# 600s, burn 600s, gradient passes similar), so 45 min of silence is
# beyond a legitimate burn; there is no heartbeat to do better. Stale
# burns recover to "done" (transcript intact, burn retryable) with a
# quota refund — see recover_stale_burning.
BURN_STALE_AFTER_S = 45 * 60
BURN_INTERRUPTED_ERROR = (
    "Caption burn-in was interrupted before it finished — try burn-in again."
)
AUDIO_SUFFIXES = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".opus"}
VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".avi"}


def captions_dir() -> Path:
    path = Path(settings.media_local_dir) / "captions"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _source_kind(filename: str) -> str:
    return "audio" if Path(filename).suffix.lower() in AUDIO_SUFFIXES else "video"



def _container_magic_ok(suffix: str, data: bytes) -> bool:
    """Magic-byte check per container (wave 19).

    Suffix-only validation let a renamed HTML/script/archive be stored
    under captions/user_<id>/ and fed to ffmpeg/Whisper. Each allowed
    suffix must carry its real container signature."""
    if not data:
        return False
    if suffix in {".mp4", ".mov", ".m4a"}:
        return len(data) >= 12 and data[4:8] == b"ftyp"
    if suffix in {".mkv", ".webm"}:
        return data.startswith(b"\x1a\x45\xdf\xa3")
    if suffix == ".avi":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"AVI "
    if suffix == ".wav":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE"
    if suffix in {".ogg", ".opus"}:
        return data.startswith(b"OggS")
    if suffix == ".flac":
        return data.startswith(b"fLaC")
    if suffix == ".mp3":
        return data.startswith(b"ID3") or (
            len(data) >= 2 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0)
    if suffix == ".aac":
        return data.startswith(b"ID3") or (
            len(data) >= 2 and data[0] == 0xFF and data[1] & 0xF0 == 0xF0)
    return False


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
    if not _container_magic_ok(suffix, data):
        raise ValueError(
            "File content does not match its type — upload a real "
            "audio/video file")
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


@dataclass
class PreparedTranscription:
    """A validated, on-disk transcription source, not yet a job row.

    Wave 77 split: prepare_transcription does every slow/validating
    step (agent lookup, path validation, media_url download up to the
    60s transport timeout, upload save) so callers can run it OUTSIDE
    the generation slot; insert_transcription is the fast row insert
    that runs inside the slot with the count+reserve. Before the
    split, a transcribe-by-URL held the per-user slot across the whole
    download and queued every other caption enqueue behind it.
    """

    stored_path: str
    source_kind: str
    language_hint: str | None = None
    # File prepare created (download/upload) — the caller unlinks it if
    # the enqueue is then rejected, so a 429 never orphans media. None
    # for a caller-supplied source_path, which is never ours to delete.
    created_path: Path | None = None

    def discard(self) -> None:
        if self.created_path is not None:
            self.created_path.unlink(missing_ok=True)
            self.created_path = None


def prepare_transcription(
    *,
    user_id: int,
    agent_id: int | None = None,
    source_path: str | None = None,
    media_url: str | None = None,
    file_bytes: bytes | None = None,
    filename: str | None = None,
) -> PreparedTranscription:
    """Validate + materialize exactly one source. Creates no job row."""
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
        return PreparedTranscription(
            stored_path=str(path), source_kind=_source_kind(str(path)),
            language_hint=language_hint)
    if media_url:
        path = download_media_url(media_url, user_id=user_id)
        return PreparedTranscription(
            stored_path=str(path), source_kind=_source_kind(str(path)),
            language_hint=language_hint, created_path=path)
    path = _save_bytes(file_bytes or b"", filename or "upload.mp4",
                       user_id=user_id)
    return PreparedTranscription(
        stored_path=str(path),
        source_kind=_source_kind(filename or "upload.mp4"),
        language_hint=language_hint, created_path=path)


def insert_transcription(
    *,
    user_id: int,
    agent_id: int | None,
    prepared: PreparedTranscription,
    model: str | None = None,
) -> CaptionJob:
    """Insert the pending CaptionJob for a prepared source (detached)."""
    with SessionLocal() as db:
        job = CaptionJob(
            user_id=user_id,
            agent_id=agent_id,
            source_path=prepared.stored_path,
            source_kind=prepared.source_kind,
            status="pending",
            language=prepared.language_hint,
            model=model or settings.whisper_model,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        db.expunge(job)
    return job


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
    """Create a pending CaptionJob from exactly one source. Returns the row (detached).

    Kept for direct callers; the API routes use the prepare/insert
    split so the download never holds the generation slot (Wave 77).
    """
    prepared = prepare_transcription(
        user_id=user_id, agent_id=agent_id, source_path=source_path,
        media_url=media_url, file_bytes=file_bytes, filename=filename)
    try:
        return insert_transcription(
            user_id=user_id, agent_id=agent_id, prepared=prepared,
            model=model)
    except Exception:
        prepared.discard()
        raise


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


def recover_stale_burning(user_id: int, *, now: datetime | None = None) -> int:
    """Recover this user's interrupted burns: burning -> done + refund.

    CAS per row (status still burning AND still stale), so concurrent
    sweeps recover each job once and only the winner refunds. The
    transcript survives, so "done" (retryable) is the honest state —
    not "failed", which would brick re-burn. A worker that finishes
    after recovery finds its claim token gone and cannot clobber the
    recovered row (see burn_in_job).
    """
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(seconds=BURN_STALE_AFTER_S)
    with SessionLocal() as db:
        stale_ids = [
            row_id for (row_id,) in db.query(CaptionJob.id).filter(
                CaptionJob.user_id == user_id,
                CaptionJob.status == "burning",
                CaptionJob.updated_at < cutoff,
            ).all()
        ]
        recovered = 0
        for job_id in stale_ids:
            claimed = db.query(CaptionJob).filter(
                CaptionJob.id == job_id,
                CaptionJob.status == "burning",
                CaptionJob.updated_at < cutoff,
            ).update(
                {CaptionJob.status: "done",
                 CaptionJob.burn_claim_token: None,
                 CaptionJob.error: BURN_INTERRUPTED_ERROR,
                 CaptionJob.updated_at: now},
                synchronize_session=False)
            recovered += 1 if claimed else 0
        if recovered:
            db.commit()
        else:
            db.rollback()
    if recovered:
        # Tokenless refund (the enqueue token is long gone), the
        # ai-video stale-sweep precedent. After commit, on its own
        # session, so no write transaction is held across it.
        from backend.security.quotas import refund_generation

        for _ in range(recovered):
            refund_generation(user_id, "text")
    return recovered


def burn_in_job(job_id: int, *, style: CaptionStyle | None = None) -> CaptionJob:
    """Burn the job's transcript into its source media (Wave 77).

    The route CAS-moves done->burning at enqueue (counted as active);
    this worker CAS-claims the queued burn (burn_claim_token NULL ->
    token) so duplicate deliveries never burn twice, then CAS-moves
    burning->done/failed matching its token. A job that is not an
    unclaimed "burning" row — still transcribing, already claimed,
    stale-recovered, or a pre-Wave-77 queued task whose job stayed
    "done" — is refused honestly and left untouched for re-enqueue.
    """
    token = uuid.uuid4().hex
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        claimed = db.query(CaptionJob).filter(
            CaptionJob.id == job_id,
            CaptionJob.status == "burning",
            CaptionJob.burn_claim_token.is_(None),
        ).update(
            {CaptionJob.burn_claim_token: token,
             CaptionJob.updated_at: now},
            synchronize_session=False)
        db.commit()
        if not claimed:
            job = db.get(CaptionJob, job_id)
            if not job:
                raise ValueError(f"CaptionJob {job_id} not found")
            raise ValueError(
                f"CaptionJob {job_id} is not awaiting burn-in "
                f"(status={job.status})")
        job = db.get(CaptionJob, job_id)
        transcript_json = job.transcript_json
        source_path = job.source_path
    try:
        if not transcript_json:
            raise ValueError(
                f"CaptionJob {job_id} has no transcript yet (status=burning)")
        transcript = Transcript.model_validate_json(transcript_json)
        source = Path(source_path)
        output = captions_dir() / f"{job_id}_captioned{source.suffix or '.mp4'}"
        out = _burn_in(source, transcript, output, style=style or CaptionStyle())
    except Exception as exc:  # noqa: BLE001 - record the failure on the row
        with SessionLocal() as db:
            db.query(CaptionJob).filter(
                CaptionJob.id == job_id,
                CaptionJob.status == "burning",
                CaptionJob.burn_claim_token == token,
            ).update(
                {CaptionJob.status: "failed",
                 CaptionJob.burn_claim_token: None,
                 CaptionJob.error: safe_error_message(
                     exc, "Caption burn-in failed. Try again."),
                 CaptionJob.updated_at: datetime.now(timezone.utc)},
                synchronize_session=False)
            db.commit()
        raise
    with SessionLocal() as db:
        finished = db.query(CaptionJob).filter(
            CaptionJob.id == job_id,
            CaptionJob.status == "burning",
            CaptionJob.burn_claim_token == token,
        ).update(
            {CaptionJob.status: "done",
             CaptionJob.burn_claim_token: None,
             CaptionJob.output_path: str(out),
             CaptionJob.error: None,
             CaptionJob.updated_at: datetime.now(timezone.utc)},
            synchronize_session=False)
        db.commit()
        if not finished:
            # Stale-recovered mid-burn: the row is "done" again with an
            # interrupted note (and possibly a newer burn running).
            # The output file exists but is not recorded — never
            # clobber the recovered/newer state.
            raise RuntimeError(
                f"CaptionJob {job_id} burn-in was interrupted "
                "(recovered as stale) before it finished")
        job = db.get(CaptionJob, job_id)
        db.expunge(job)
    return job
