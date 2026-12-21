"""Ownership-tracked long-to-shorts jobs.

The Celery task id alone is not an authorization token: anyone who learns
or guesses one could read another user's result. Every enqueue therefore
creates a durable ``jobs`` row (kind=long_to_shorts, user_id=owner) whose
id doubles as the Celery task id, and status reads require that row to
belong to the signed-in user (otherwise 404, same as a missing job).
"""
from __future__ import annotations

import hashlib
import json

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.models.operations import Job
from backend.security.quotas import (
    check_generation_concurrency, reserve_generation,
    reserve_generation_slot)

KIND = "long_to_shorts"


def enqueue_long_to_shorts(db: Session, *, user_id: int, payload: dict) -> Job:
    """Quota + concurrency check, persist the owner row, dispatch Celery.

    The caller's session must have nothing pending: enqueue rolls it
    back inside the slot for a fresh count snapshot (Wave 63).

    ``user_id`` is authoritative: it is forced into the task payload
    (overriding/adding any caller value) so the worker namespaces clips
    under the owner and scopes source_path validation to them, even if
    a caller omits it from ``payload``.
    """
    payload = {**payload, "user_id": user_id}
    # Wave 63: count+reserve+insert serialized per user, or concurrent
    # enqueues overshoot generation_concurrency. Dispatch below stays
    # outside the lock (eager mode runs the task inline).
    with reserve_generation_slot(user_id, "long_to_shorts"):
        db.rollback()  # fresh snapshot for the count; nothing pending
        active = (
            db.query(Job)
            .filter(Job.user_id == user_id, Job.kind == KIND,
                    Job.status.in_(["queued", "running"]))
            .count()
        )
        check_generation_concurrency(active)
        quota_token = reserve_generation(user_id, "image")
        fingerprint = hashlib.sha256(
            json.dumps(payload, sort_keys=True, default=str).encode()
        ).hexdigest()
        job = Job(user_id=user_id, kind=KIND, payload=payload,
                  fingerprint=fingerprint)
        db.add(job)
        try:
            db.commit()
        except Exception:
            # No job row exists — refund instead of leaking the charge
            # (the Wave 59 pattern the other enqueue routes follow).
            db.rollback()
            from backend.security.quotas import refund_generation

            refund_generation(user_id, "image", token=quota_token)
            raise
        db.refresh(job)
    from backend.video_pipeline.tasks import long_to_shorts_task

    long_to_shorts_task.apply_async(kwargs=payload, task_id=job.id)
    # Eager mode: the task already ran; sync the row so status is honest.
    sync_long_to_shorts_status(db, job)
    return job


def owned_long_to_shorts_job(db: Session, *, task_id: str, user_id: int) -> Job:
    job = db.get(Job, task_id)
    if job is None or job.kind != KIND or job.user_id != user_id:
        raise HTTPException(status_code=404, detail="Long-to-shorts job not found")
    return job


def sync_long_to_shorts_status(db: Session, job: Job) -> dict:
    """Read the Celery result, mirror it onto the owner row, return payload."""
    from backend.workers.celery_app import celery_app

    res = celery_app.AsyncResult(job.id)
    payload: dict = {"task_id": job.id, "state": res.state}
    if res.ready():
        result = res.result if isinstance(res.result, dict) else {"value": str(res.result)}
        payload["result"] = result
        job.status = "done" if res.successful() else "failed"
        job.result = result
        job.progress = 100
    elif res.state in {"STARTED", "RETRY"}:
        job.status = "running"
    db.commit()
    return payload


def clip_to_draft_post(db: Session, *, user_id: int, agent, page, clip: dict,
                       caption: str | None = None, topic: str | None = None):
    """Create a draft Post carrying one shorts clip (item 3).

    The clip path from the job result is never trusted: it must resolve
    inside ``<media_local_dir>/video_pipeline/user_<user_id>/`` — the
    owner-namespaced dir the pipeline writes — or it is a 404. The draft
    media URL is the private ``/media-files/...`` form the preview gate
    already owner-checks.
    """
    from pathlib import Path

    from config.settings import settings

    root = Path(settings.media_local_dir).resolve()
    raw = Path(str(clip.get("path") or ""))
    resolved = raw.resolve() if raw.is_absolute() else (root / raw).resolve()
    owner_dir = (root / "video_pipeline" / f"user_{user_id}").resolve()
    if owner_dir not in resolved.parents or resolved.suffix.lower() not in {".mp4", ".mov", ".webm"}:
        raise HTTPException(status_code=404, detail="Clip not found")
    if not resolved.is_file():
        # Ephemeral disk: the clip may be gone after a redeploy.
        # Refuse a draft carrying dead media instead of failing at
        # publish time.
        raise HTTPException(
            status_code=410,
            detail="Clip file is no longer on the server (media does not "
                   "survive redeploys) — re-run the shorts job, then draft it.",
        )
    media_url = "/media-files/" + resolved.relative_to(root).as_posix()
    text = (caption or "").strip() or (topic or "").strip() \
        or (str(clip.get("reason") or "").strip()) or f"Clip {clip.get('index')}"
    from backend.manual.service import create_posts_for_pages

    posts = create_posts_for_pages(
        db, agent=agent, pages=[page], content=text[:2200],
        content_type="video", media_url=media_url, media_urls=[media_url],
    )
    return posts[0]
