"""Celery tasks for the Phase 1 caption engine (routed to the "content" queue)."""
from __future__ import annotations

from backend.captions.models import CaptionStyle
from backend.errors import safe_error_message
from backend.captions.service import burn_in_job, transcribe_job
from backend.workers.celery_app import celery_app


@celery_app.task(name="captions.transcribe")
def transcribe_task(job_id: int) -> dict:
    try:
        job = transcribe_job(job_id)
        return {"ok": True, "job_id": job.id, "status": job.status, "language": job.language}
    except Exception as exc:  # noqa: BLE001 - task result carries the failure
        return {"ok": False, "job_id": job_id, "error": safe_error_message(exc, "Caption job failed. Try again.")}


@celery_app.task(name="captions.burn_in")
def burn_in_task(job_id: int, style: dict | None = None) -> dict:
    try:
        job = burn_in_job(job_id, style=CaptionStyle.model_validate(style or {}))
        return {"ok": True, "job_id": job.id, "status": job.status, "output_path": job.output_path}
    except Exception as exc:  # noqa: BLE001 - task result carries the failure
        return {"ok": False, "job_id": job_id, "error": safe_error_message(exc, "Caption job failed. Try again.")}
