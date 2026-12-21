"""Caption engine API (Phase 1). All routes are tenant-scoped to the signed-in user."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Request, Response, UploadFile
from backend.errors import safe_error_message
from pydantic import Field
from backend.validation import StrictBaseModel

from backend.captions.ass_templates import list_templates
from backend.captions.models import CaptionStyle, Transcript
from backend.captions.service import (
    ACTIVE_CAPTION_STATUSES, MAX_DOWNLOAD_BYTES, insert_transcription,
    prepare_transcription, recover_stale_burning)
from backend.db.session import SessionLocal
from backend.models.caption_job import CaptionJob
from backend.security.auth import require_admin, require_user
from backend.security.roles import effective_owner_id
from backend.security.quotas import (
    check_generation_concurrency, quota_snapshot, reserve_generation,
    reserve_generation_slot)
from backend.workers.caption_tasks import burn_in_task, transcribe_task

router = APIRouter()


class TranscribeRequest(StrictBaseModel):
    source_path: str | None = Field(default=None, max_length=2048)
    media_url: str | None = Field(default=None, max_length=2048)
    agent_id: int | None = None
    model: str | None = Field(default=None, max_length=64)


class BurnInRequest(StrictBaseModel):
    style: CaptionStyle | None = None


def _owned_job(job_id: int, user_id: int) -> CaptionJob:
    with SessionLocal() as db:
        job = db.get(CaptionJob, job_id)
        if not job or job.user_id != user_id:
            raise HTTPException(status_code=404, detail="Caption job not found")
        db.expunge(job)
    return job


def _job_payload(job: CaptionJob) -> dict:
    transcript = None
    if job.transcript_json:
        try:
            transcript = json.loads(job.transcript_json)
        except ValueError:
            transcript = None
    srt_text = None
    if job.srt_path and Path(job.srt_path).exists():
        srt_text = Path(job.srt_path).read_text(encoding="utf-8")
    return {
        "job_id": job.id,
        "user_id": job.user_id,
        "agent_id": job.agent_id,
        "source_path": job.source_path,
        "source_kind": job.source_kind,
        "status": job.status,
        # Wave 77 additive honesty flags: old clients ignore them, new
        # ones need not hard-code the active set. "burning" is a real
        # status now (counted against the generation cap), not "done".
        "active": job.status in ACTIVE_CAPTION_STATUSES,
        "burning": job.status == "burning",
        "model": job.model,
        "language": job.language,
        "srt_path": job.srt_path,
        "output_path": job.output_path,
        "error": job.error,
        "transcript": transcript,
        "srt": srt_text,
    }


def _reload(job_id: int) -> CaptionJob:
    with SessionLocal() as db:
        job = db.get(CaptionJob, job_id)
        db.expunge(job)
    return job


MAX_UPLOAD_BYTES = 16 * 1024 * 1024 - 64 * 1024  # 16 MiB request cap incl. multipart overhead


def _active_caption_count(user_id: int) -> int:
    with SessionLocal() as db:
        return db.query(CaptionJob).filter(
            CaptionJob.user_id == user_id,
            CaptionJob.status.in_(ACTIVE_CAPTION_STATUSES),
        ).count()


def _reserve_caption_work(user_id: int) -> str | None:
    """Daily quota + queued-work concurrency for caption jobs.

    Wave 63: callers must hold reserve_generation_slot(owner_id,
    "captions") across this count+reserve AND the job insert (or the
    burn-in done->burning CAS), or concurrent enqueues overshoot the
    cap. Wave 77: "burning" counts as active, and stale burns are
    recovered first so an interrupted burn cannot block the cap
    forever.
    """
    recover_stale_burning(user_id)
    check_generation_concurrency(_active_caption_count(user_id))
    # Wave 61: return the refund token so a failed start refunds
    # exactly this reservation, exactly once.
    return reserve_generation(user_id, "text")


def _peek_daily_quota(user_id: int) -> None:
    """Wave 81: advisory daily-quota check, reserving nothing.

    Same account-local day / limit / message / Retry-After that
    reserve_generation enforces (via quota_snapshot), so a
    quota-exhausted user gets the identical 429 before paying a
    media download instead of after it. Advisory only: concurrent
    enqueues can both pass the peek, and the in-slot
    _reserve_caption_work remains authoritative (its rejection
    discards the downloaded file, as in Wave 77). No reservation,
    no webhook — the authoritative reserve still emits on a raced
    rejection.
    """
    from backend.models.user import User

    with SessionLocal() as db:
        user = db.get(User, user_id)
        if not user:
            raise HTTPException(
                status_code=404, detail="Generation account not found")
        status = quota_snapshot(db, user)["text"]
    if status["remaining"] < 1:
        raise HTTPException(
            status_code=429, detail=status["message"],
            headers={"Retry-After": str(status["retry_after_s"])})


def _has_usable_transcript(job: CaptionJob) -> bool:
    """Wave 81: a retained transcript the burn worker can parse.

    Blank or corrupt transcript_json is not "present" — re-burning
    it would only charge quota for the worker's certain failure.
    """
    if not job.transcript_json or not job.transcript_json.strip():
        return False
    try:
        Transcript.model_validate_json(job.transcript_json)
    except ValueError:
        return False
    return True


def _burn_refusal(job: CaptionJob) -> str | None:
    """Wave 81: why this job cannot start a burn, or None if it can.

    "done" burns as before; "failed" re-burns only with a usable
    retained transcript (a failed burn keeps it — Wave 77), while a
    failed transcription has nothing to burn and must re-transcribe.
    """
    if job.status == "burning":
        return "Caption burn-in is already in progress for this job"
    if job.status == "done":
        return None
    if job.status == "failed":
        if _has_usable_transcript(job):
            return None
        return ("Caption job failed before a usable transcript was "
                "saved, so there is nothing to burn in — "
                "transcribe it again first")
    return f"Caption job is not transcribed yet (status={job.status})"


@router.post("/transcribe")
def transcribe(payload: TranscribeRequest, request: Request) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    if payload.agent_id is not None:
        with SessionLocal() as db:
            from backend.models.agent import Agent

            agent = db.get(Agent, payload.agent_id)
            if not agent or agent.user_id != owner_id:
                raise HTTPException(status_code=404, detail="Agent not found")
    # Wave 77: prepare (validate / download media_url, up to the 60s
    # transport timeout) runs OUTSIDE the generation slot — it used to
    # hold the per-user slot across the whole download, queueing every
    # other caption enqueue behind it. A cheap cap pre-check first so
    # an already-full user does not pay a download for a certain 429;
    # the authoritative count+reserve+insert still happens inside the
    # slot, and a rejection there discards the downloaded file. No
    # quota is reserved before prepare, so an invalid source is never
    # charged (previously reserve-then-refund, net zero either way).
    # Wave 81: the pre-check also peeks the daily quota (advisory,
    # reserves nothing), so a quota-exhausted user does not pay the
    # download for a certain in-slot 429 either.
    recover_stale_burning(owner_id)
    check_generation_concurrency(_active_caption_count(owner_id))
    _peek_daily_quota(owner_id)
    try:
        prepared = prepare_transcription(
            user_id=owner_id,
            agent_id=payload.agent_id,
            source_path=payload.source_path,
            media_url=payload.media_url,
        )
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
    try:
        with reserve_generation_slot(owner_id, "captions"):
            quota_token = _reserve_caption_work(owner_id)
            try:
                job = insert_transcription(
                    user_id=owner_id, agent_id=payload.agent_id,
                    prepared=prepared, model=payload.model)
            except Exception:
                # Wave 59: a failed insert means no job was created —
                # refund exactly this reservation instead of leaking it.
                from backend.security.quotas import refund_generation

                refund_generation(owner_id, "text", token=quota_token)
                raise
    except Exception:
        prepared.discard()
        raise
    transcribe_task.delay(job.id)  # eager in local dev, queued in production
    return {"job_id": job.id, "status": _reload(job.id).status}


def _start_caption_upload(user_id: int, data: bytes, filename: str):
    """Prepare outside the slot; count+reserve+insert inside it.

    Wave 63 serialized count+insert; Wave 77 moves the validate+save
    out of the slot too, discarding the saved file if the enqueue is
    then rejected so a 429 never orphans media.
    """
    prepared = prepare_transcription(
        user_id=user_id, file_bytes=data, filename=filename)
    try:
        with reserve_generation_slot(user_id, "captions"):
            quota_token = _reserve_caption_work(user_id)
            try:
                return insert_transcription(
                    user_id=user_id, agent_id=None, prepared=prepared)
            except Exception:
                from backend.security.quotas import refund_generation

                refund_generation(user_id, "text", token=quota_token)
                raise
    except Exception:
        prepared.discard()
        raise


@router.post("/upload")
async def upload(request: Request, file: UploadFile = File(...)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds the 16 MB cap")
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    # Wave 63: the slot lock can wait on another enqueue; keep that
    # wait (and the sync start) off the event loop.
    from starlette.concurrency import run_in_threadpool

    try:
        job = await run_in_threadpool(
            _start_caption_upload, owner_id, data, file.filename or "upload.mp4")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
    transcribe_task.delay(job.id)
    return {"job_id": job.id, "status": _reload(job.id).status}


@router.get("")
def list_jobs(request: Request) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    recover_stale_burning(owner_id)  # Wave 77: honest status on read
    with SessionLocal() as db:
        jobs = (
            db.query(CaptionJob)
            .filter(CaptionJob.user_id == owner_id)
            .order_by(CaptionJob.id.desc())
            .limit(100)
            .all()
        )
        items = [
            {k: v for k, v in _job_payload(j).items() if k not in {"transcript", "srt"}}
            for j in jobs
        ]
    return {"items": items}


@router.get("/templates")
def list_caption_templates(request: Request) -> dict:
    """List the 10 ASS caption templates (P0 + P5) with their params."""
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    return {"templates": list_templates()}


# ---------------------------------------------------------------------------
# Caption style editor (user, 2026-11-30) — fonts + live preview.
# ---------------------------------------------------------------------------

class AddFontRequest(StrictBaseModel):
    name: str = Field(..., min_length=1, max_length=80, description="Google Font family name, e.g. 'Bebas Neue'")


class StylePreviewRequest(StrictBaseModel):
    caption_template: str | None = Field(default=None, max_length=128)
    video_template: str | None = Field(default=None, max_length=128)
    override: dict | None = None
    text: str | None = Field(default=None, max_length=500)


@router.get("/fonts")
def list_caption_fonts(request: Request) -> dict:
    """List the free Google Fonts registered for caption styles."""
    require_user(request)
    from backend.captions.fonts import list_fonts

    return {"fonts": list_fonts()}


@router.post("/fonts")
def add_caption_font(payload: AddFontRequest, request: Request) -> dict:
    """Add a free Google Font family by name (OFL only).

    Downloads the Regular file from google/fonts, verifies it, and
    registers it in both font dirs + the README record. 400 for an
    unknown family, a non-OFL licence, or a failed download.

    Admin-only: the font lands in shared directories served to every
    tenant, so a regular user must not add files there.
    """
    require_admin(request)
    from backend.captions.fonts import add_google_font

    try:
        entry = add_google_font(payload.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
    return {"font": entry.model_dump()}


@router.post("/styles/preview")
def preview_caption_style(payload: StylePreviewRequest, request: Request) -> Response:
    """Live preview PNG: sample caption text in a template's style + override.

    ``video_template`` (e.g. "zack-d-style") or ``caption_template`` (a P0
    key) picks the base style; ``override`` is a CaptionStyleOverride dict
    (None = the AI default). Rendered with the same Pillow renderer as
    the gradient path — exact for gradients, near-exact for solid styles
    (the real ASS burn differs only in the per-word pop animation, which
    a still cannot show).
    """
    require_user(request)
    from backend.captions.ass_templates import get_template
    from backend.captions.gradient import render_preview
    from backend.captions.style_override import CaptionStyleOverride, apply_override

    try:
        override = (
            CaptionStyleOverride.model_validate(payload.override or {})
            if payload.override
            else None
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
    try:
        if payload.video_template:
            from backend.video_pipeline.video_templates import resolve_video_template

            tpl = resolve_video_template(payload.video_template)
            base = get_template(tpl.pipeline.caption_template)
        elif payload.caption_template:
            base = get_template(payload.caption_template)
        else:
            raise ValueError(
                "Provide video_template (e.g. 'zack-d-style') or caption_template "
                "(e.g. 'hormozi_observed')"
            )
        effective = (
            apply_override(base, override)
            if override is not None and not override.is_empty()
            else base
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
    png = render_preview(
        payload.text or "What if the Moon vanished tonight? $40,000",
        effective, override,
    )
    return Response(content=png, media_type="image/png")



# ---------------------------------------------------------------------------
# Caption style presets (Wave 3D) — named user presets for the editor.
# A preset is the absolute look (font/colours/size/gradients) saved under a
# name, owned by the signed-in user, applicable to any template/influencer.
# ---------------------------------------------------------------------------

MAX_CAPTION_PRESETS = 100


class CaptionPresetRequest(StrictBaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    override: dict


def _preset_payload(preset) -> dict:
    return {
        "id": preset.id,
        "name": preset.name,
        "override": preset.override or {},
        "created_at": preset.created_at.isoformat() if preset.created_at else None,
        "updated_at": preset.updated_at.isoformat() if preset.updated_at else None,
    }


@router.get("/presets")
def list_caption_presets(request: Request) -> dict:
    """The signed-in user's saved caption style presets, newest first."""
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    from backend.models.user_workspace import CaptionStylePreset

    with SessionLocal() as db:
        rows = (
            db.query(CaptionStylePreset)
            .filter(CaptionStylePreset.user_id == owner_id)
            .order_by(CaptionStylePreset.id.desc())
            .limit(MAX_CAPTION_PRESETS)
            .all()
        )
        return {"presets": [_preset_payload(r) for r in rows]}


@router.post("/presets")
def create_caption_preset(payload: CaptionPresetRequest, request: Request) -> dict:
    """Save the editor's current look under a name (409 on a duplicate)."""
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    from backend.captions.style_override import CaptionStyleOverride
    from backend.models.user_workspace import CaptionStylePreset

    name = " ".join(payload.name.split())
    if not name:
        raise HTTPException(status_code=400, detail="Give the preset a name.")
    try:
        override = CaptionStyleOverride.model_validate(payload.override or {})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(
            exc, "That caption style could not be saved. Check the colours and sizes.")) from exc
    if override.is_empty():
        raise HTTPException(
            status_code=400,
            detail="Change at least one style field before saving it as a preset.")
    if override.font_family:
        from backend.captions.fonts import get_font

        try:
            get_font(override.font_family)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=safe_error_message(
                exc, "That font is not available for captions.")) from exc
    stored = override.model_dump(exclude_none=True)
    for key in ("fill_gradient", "stroke_gradient"):
        if isinstance(stored.get(key), dict) and not stored[key].get("enabled"):
            stored.pop(key, None)
    with SessionLocal() as db:
        existing = (
            db.query(CaptionStylePreset)
            .filter(CaptionStylePreset.user_id == owner_id)
            .all()
        )
        if any(p.name.strip().lower() == name.lower() for p in existing):
            raise HTTPException(
                status_code=409,
                detail=f"A preset named “{name}” already exists. Delete it first or pick another name.")
        if len(existing) >= MAX_CAPTION_PRESETS:
            raise HTTPException(
                status_code=400,
                detail=f"You already have {MAX_CAPTION_PRESETS} caption presets. Delete one first.")
        preset = CaptionStylePreset(user_id=owner_id, name=name, override=stored)
        db.add(preset)
        db.commit()
        db.refresh(preset)
        return {"preset": _preset_payload(preset)}


@router.delete("/presets/{preset_id}")
def delete_caption_preset(preset_id: int, request: Request) -> dict:
    """Delete one of the signed-in user's presets (404 for anyone else's)."""
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    from backend.models.user_workspace import CaptionStylePreset

    with SessionLocal() as db:
        preset = (
            db.query(CaptionStylePreset)
            .filter(CaptionStylePreset.id == preset_id,
                    CaptionStylePreset.user_id == owner_id)
            .first()
        )
        if preset is None:
            raise HTTPException(status_code=404, detail="Caption preset not found")
        db.delete(preset)
        db.commit()
    return {"ok": True, "deleted": preset_id}


@router.get("/{job_id}")
def get_job(job_id: int, request: Request) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    recover_stale_burning(owner_id)  # Wave 77: honest status on read
    return _job_payload(_owned_job(job_id, owner_id))


@router.post("/{job_id}/burn-in")
def burn_in(job_id: int, payload: BurnInRequest, request: Request) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    recover_stale_burning(owner_id)
    job = _owned_job(job_id, owner_id)
    refusal = _burn_refusal(job)
    if refusal is not None:
        raise HTTPException(status_code=409, detail=refusal)
    # Wave 77: count+reserve+CAS done->burning under the slot, so the
    # burn counts as active work from enqueue until the worker moves
    # it burning->done/failed. Before, the job stayed "done" through
    # the burn and concurrent burn-ins each saw the same active count
    # and all passed the cap. Re-reading inside the slot makes a
    # concurrent burn of the SAME job an honest 409, not a 429.
    # Wave 81: "failed" with a usable retained transcript re-burns
    # through the identical count+reserve path; the CAS itself also
    # requires the transcript on a failed row, so eligibility cannot
    # be raced away between the re-read and the move. A failed job
    # without one stays refused (409, no charge) — re-transcribe.
    from datetime import datetime, timezone

    from sqlalchemy import and_, func, or_

    with reserve_generation_slot(owner_id, "captions"):
        current = _reload(job_id)
        refusal = _burn_refusal(current)
        if refusal is not None:
            raise HTTPException(status_code=409, detail=refusal)
        origin_status, origin_error = current.status, current.error
        quota_token = _reserve_caption_work(owner_id)
        with SessionLocal() as db:
            moved = db.query(CaptionJob).filter(
                CaptionJob.id == job_id,
                CaptionJob.user_id == owner_id,
                or_(
                    CaptionJob.status == "done",
                    and_(
                        CaptionJob.status == "failed",
                        CaptionJob.transcript_json.is_not(None),
                        func.trim(CaptionJob.transcript_json) != "",
                    ),
                ),
            ).update(
                {CaptionJob.status: "burning",
                 CaptionJob.burn_claim_token: None,
                 CaptionJob.error: None,
                 CaptionJob.updated_at: datetime.now(timezone.utc)},
                synchronize_session=False)
            db.commit()
        if not moved:
            from backend.security.quotas import refund_generation

            refund_generation(owner_id, "text", token=quota_token)
            raise HTTPException(
                status_code=409,
                detail="Caption burn-in is already in progress for this job")
    style = (payload.style or CaptionStyle()).model_dump()
    try:
        burn_in_task.delay(job.id, style)
    except Exception:
        # Dispatch never queued the burn: put the job back where it
        # came from — "done", or Wave 81 "failed" with its original
        # error restored, never a falsified "done" — (only if still
        # unclaimed) and refund, instead of leaving it "burning"
        # until stale recovery.
        with SessionLocal() as db:
            db.query(CaptionJob).filter(
                CaptionJob.id == job_id,
                CaptionJob.status == "burning",
                CaptionJob.burn_claim_token.is_(None),
            ).update(
                {CaptionJob.status: origin_status,
                 CaptionJob.error: origin_error,
                 CaptionJob.updated_at: datetime.now(timezone.utc)},
                synchronize_session=False)
            db.commit()
        from backend.security.quotas import refund_generation

        refund_generation(owner_id, "text", token=quota_token)
        raise
    reloaded = _reload(job.id)
    return {"job_id": reloaded.id, "status": reloaded.status,
            "active": reloaded.status in ACTIVE_CAPTION_STATUSES,
            "burning": reloaded.status == "burning",
            "output_path": reloaded.output_path}
