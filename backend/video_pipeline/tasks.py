"""Celery tasks for the long->short video pipeline.

Queue: "content" (same as captions). Long renders are CPU-bound; they run
in a worker, never in the request path.
"""
from __future__ import annotations

from backend.video_pipeline.service import long_to_shorts
from backend.errors import safe_error_message
from backend.workers.celery_app import celery_app


@celery_app.task(name="video_pipeline.long_to_shorts")
def long_to_shorts_task(
    *,
    source_url: str | None = None,
    source_path: str | None = None,
    own_or_licensed: bool = False,
    topic: str | None = None,
    top_n: int = 3,
    user_id: int | None = None,
    agent_id: int | None = None,
) -> dict:
    try:
        return long_to_shorts(
            source_url=source_url,
            source_path=source_path,
            own_or_licensed=own_or_licensed,
            topic=topic,
            top_n=top_n,
            user_id=user_id,
            agent_id=agent_id,
        )
    except Exception as exc:
        return {"ok": False, "error": safe_error_message(exc, "Making clips failed. Try again.")}
