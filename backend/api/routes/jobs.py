from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field
from backend.validation import StrictBaseModel
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, defer

from backend.db.session import get_db
from backend.jobs import create_job, dispatch_job, serialize_job
from backend.models.operations import Job
from backend.security.auth import require_user
from backend.security.roles import effective_owner_id, effective_owner_user

router = APIRouter()


class JobCreateRequest(StrictBaseModel):
    kind: str = Field(min_length=1, max_length=48)
    payload: dict[str, Any]
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=128)


@router.post("", status_code=202)
def submit(payload: JobCreateRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    job = create_job(db, effective_owner_user(db, request, user), payload.kind, payload.payload, payload.idempotency_key)
    if job.status == "queued":
        dispatch_job(job.id)
        db.refresh(job)
    return serialize_job(job)


@router.get("")
def list_jobs(request: Request, limit: int = 50, offset: int = 0,
              status: str = "", kind: str = "", q: str = "",
              db: Session = Depends(get_db)) -> dict:
    if not 1 <= limit <= 200 or not 0 <= offset <= 100000:
        raise HTTPException(422, "Invalid pagination")
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    base = db.query(Job).filter(Job.user_id == owner_id)
    # Wave 37 job management: status facets for the filter chips
    # (respecting search/kind, not the status selection itself).
    kinds = [k.strip()[:48] for k in kind.split(",") if k.strip()][:16]
    if kinds:
        base = base.filter(Job.kind.in_(kinds))
    term = " ".join((q or "").split())[:120]
    if term:
        pattern = "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        base = base.filter(or_(
            Job.kind.ilike(pattern, escape="\\"),
            Job.id.ilike(pattern, escape="\\"),
            Job.error.ilike(pattern, escape="\\")))
    status_counts = {value: count for value, count in base.with_entities(
        Job.status, func.count(Job.id)).group_by(Job.status).all()}
    query = base
    statuses = [v.strip()[:24] for v in status.split(",") if v.strip()][:8]
    if statuses:
        query = query.filter(Job.status.in_(statuses))
    total = query.count()
    rows = (query.options(defer(Job.payload), defer(Job.result))
            .order_by(Job.created_at.desc(), Job.id.desc())
            .offset(offset).limit(limit).all())
    return {"items": [serialize_job(row, include_result=False) for row in rows],
            "offset": offset, "limit": limit, "total": total,
            "status_counts": status_counts}


@router.get("/{job_id}")
def get_job(job_id: str, request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    job = db.query(Job).filter(Job.id == job_id, Job.user_id == owner_id).one_or_none()
    if job is None:
        raise HTTPException(404, "Job not found")
    return serialize_job(job)


@router.post("/{job_id}/cancel")
def cancel(job_id: str, request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    job = db.query(Job).filter(Job.id == job_id, Job.user_id == owner_id).one_or_none()
    if job is None:
        raise HTTPException(404, "Job not found")
    if job.status == "canceled":
        return serialize_job(job)
    if job.status != "queued":
        raise HTTPException(409, "The provider request has already started or finished; it cannot be canceled")
    changed = db.query(Job).filter(Job.id == job_id, Job.user_id == owner_id, Job.status == "queued").update(
        {Job.status: "canceled", Job.finished_at: datetime.now(timezone.utc)}, synchronize_session=False)
    if not changed:
        db.rollback()
        raise HTTPException(409, "The provider request started while canceling; refresh its status")
    db.commit()
    db.refresh(job)
    return serialize_job(job)


class BulkCancelRequest(StrictBaseModel):
    ids: list[str] = Field(min_length=1, max_length=50)


@router.post("/bulk-cancel")
def bulk_cancel(payload: BulkCancelRequest, request: Request,
                db: Session = Depends(get_db)) -> dict:
    """Wave 37: cancel many queued jobs; per-item results.

    Only queued jobs cancel (the provider request has not started);
    running/finished/foreign ids are reported, never forced.
    """
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    ids = list(dict.fromkeys(i.strip()[:36] for i in payload.ids if i.strip()))
    results = []
    for job_id in ids:
        changed = db.query(Job).filter(
            Job.id == job_id, Job.user_id == owner_id, Job.status == "queued",
        ).update({Job.status: "canceled",
                  Job.finished_at: datetime.now(timezone.utc)},
                 synchronize_session=False)
        if changed:
            results.append({"id": job_id, "ok": True, "status": "canceled"})
            continue
        db.rollback()
        row = (db.query(Job.status)
               .filter(Job.id == job_id, Job.user_id == owner_id).first())
        if row is None:
            results.append({"id": job_id, "ok": False, "error": "Job not found"})
        elif row[0] == "canceled":
            results.append({"id": job_id, "ok": True, "status": "canceled"})
        else:
            results.append({"id": job_id, "ok": False, "status": row[0],
                            "error": "Already started or finished; it cannot be canceled"})
    db.commit()
    ok = sum(1 for r in results if r["ok"])
    return {"ok": ok == len(results), "canceled": ok,
            "failed": len(results) - ok, "results": results}


@router.post("/{job_id}/retry", status_code=202)
def retry(job_id: str, request: Request, db: Session = Depends(get_db)) -> dict:
    """Wave 37: re-run a failed/canceled job as a NEW job.

    The original row is kept untouched (its error/result stay as the
    record of that attempt); the retry re-validates the payload
    against current ownership, so a deleted agent fails honestly
    instead of replaying stale references. Succeeded jobs refuse —
    re-running one would silently spend another generation.
    """
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    original = (db.query(Job)
                .filter(Job.id == job_id, Job.user_id == owner_id).one_or_none())
    if original is None:
        raise HTTPException(404, "Job not found")
    if original.status not in ("failed", "canceled"):
        raise HTTPException(
            409, "Only a failed or canceled job can be retried; "
                 "this one is " + original.status)
    kind, payload = original.kind, dict(original.payload or {})
    job = create_job(db, effective_owner_user(db, request, user), kind, payload,
                     f"retry:{original.id}:{uuid4().hex[:16]}")
    if job.status == "queued":
        dispatch_job(job.id)
        db.refresh(job)
    return {**serialize_job(job), "retried_from": original.id}
