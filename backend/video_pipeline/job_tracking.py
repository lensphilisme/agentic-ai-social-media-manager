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
from backend.security.quotas import check_generation_concurrency, reserve_generation

KIND = "long_to_shorts"


def enqueue_long_to_shorts(db: Session, *, user_id: int, payload: dict) -> Job:
    """Quota + concurrency check, persist the owner row, dispatch Celery.

    ``user_id`` is authoritative: it is forced into the task payload
    (overriding/adding any caller value) so the worker namespaces clips
    under the owner and scopes source_path validation to them, even if
    a caller omits it from ``payload``.
    """
    payload = {**payload, "user_id": user_id}
    active = (
        db.query(Job)
        .filter(Job.user_id == user_id, Job.kind == KIND,
                Job.status.in_(["queued", "running"]))
        .count()
    )
    check_generation_concurrency(active)
    reserve_generation(user_id, "image")
    fingerprint = hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode()
    ).hexdigest()
    job = Job(user_id=user_id, kind=KIND, payload=payload, fingerprint=fingerprint)
    db.add(job)
    db.commit()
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
