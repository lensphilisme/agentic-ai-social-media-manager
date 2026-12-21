"""Long-video -> captioned shorts API (Phase 2 video pipeline).

Enqueues the pipeline as a Celery task; the task result carries clip paths
+ scoring method. Ingest from a URL requires own_or_licensed=True — only the
influencer's own uploads, licensed, or public-domain material. Nothing here
publishes; clips land in the media dir for review / the judge gate.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field
from backend.validation import StrictBaseModel
from sqlalchemy.orm import Session

from backend.db.session import get_db
from backend.security.auth import require_user
from backend.security.roles import effective_owner_id

router = APIRouter()


class LongToShortsRequest(StrictBaseModel):
    source_url: str | None = Field(default=None, max_length=2048)
    source_path: str | None = Field(default=None, max_length=2048)
    own_or_licensed: bool = False
    topic: str | None = Field(default=None, max_length=2000)
    top_n: int = Field(default=3, ge=1, le=10)


@router.post("/long-to-shorts", status_code=202)
def long_to_shorts(payload: LongToShortsRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    if bool(payload.source_url) == bool(payload.source_path):
        raise HTTPException(
            status_code=422, detail="Provide exactly one of source_url or source_path"
        )
    if payload.source_url and not payload.own_or_licensed:
        raise HTTPException(
            status_code=422,
            detail="Refusing URL ingest without own_or_licensed=True — only the "
            "influencer's own uploads, licensed, or public-domain material.",
        )
    from backend.video_pipeline.job_tracking import enqueue_long_to_shorts

    job = enqueue_long_to_shorts(db, user_id=owner_id, payload={
        "source_url": payload.source_url,
        "source_path": payload.source_path,
        "own_or_licensed": payload.own_or_licensed,
        "topic": payload.topic,
        "top_n": payload.top_n,
        # Caller scope for source_path validation in the worker.
        "user_id": owner_id,
    })
    return {"ok": True, "task_id": job.id}


@router.get("/long-to-shorts/{task_id}")
def long_to_shorts_status(task_id: str, request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    from backend.video_pipeline.job_tracking import (
        owned_long_to_shorts_job,
        sync_long_to_shorts_status,
    )

    job = owned_long_to_shorts_job(db, task_id=task_id, user_id=owner_id)
    return sync_long_to_shorts_status(db, job)
