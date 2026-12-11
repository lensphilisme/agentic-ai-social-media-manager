"""Long-video -> captioned shorts API (Phase 2 video pipeline).

Enqueues the pipeline as a Celery task; the task result carries clip paths
+ scoring method. Ingest from a URL requires own_or_licensed=True — only the
influencer's own uploads, licensed, or public-domain material. Nothing here
publishes; clips land in the media dir for review / the judge gate.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend.security.auth import require_user

router = APIRouter()


class LongToShortsRequest(BaseModel):
    source_url: str | None = None
    source_path: str | None = None
    own_or_licensed: bool = False
    topic: str | None = None
    top_n: int = Field(default=3, ge=1, le=10)


@router.post("/long-to-shorts", status_code=202)
def long_to_shorts(payload: LongToShortsRequest, request: Request) -> dict:
    require_user(request)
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
    from backend.video_pipeline.tasks import long_to_shorts_task

    job = long_to_shorts_task.delay(
        source_url=payload.source_url,
        source_path=payload.source_path,
        own_or_licensed=payload.own_or_licensed,
        topic=payload.topic,
        top_n=payload.top_n,
    )
    return {"ok": True, "task_id": job.id}
