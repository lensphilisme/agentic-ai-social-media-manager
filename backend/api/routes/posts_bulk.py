"""Bulk actions on posts/drafts (WAVE 3C).

``POST /posts/bulk`` applies one action to many posts and reports a result
per item: each item commits (or fails) independently, so one published or
foreign post in the selection never rolls back the rest. Ownership is the
tenant-scoped session plus an explicit Page owner join; a post that is not
the caller's is reported exactly like a missing one.

Actions:
- ``approve``   draft/scheduled posts become approved (guardrails re-checked)
- ``schedule``  draft/scheduled/failed/canceled posts are approved and set to
                ``scheduled_time`` (+ ``stagger_minutes`` per position, so a
                batch can be spread across queue slots). Also serves as
                reschedule for already-scheduled posts.
- ``delete``    draft/scheduled/canceled/failed posts are removed. Published,
                queued, publishing and uncertain posts are refused per item,
                as are posts with comments/analytics history.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.api.routes.posts import _validate_content
from backend.db.session import get_db
from backend.models.analytics import Analytics
from backend.models.comment import Comment
from backend.models.page import Page
from backend.models.post import Post
from backend.security.auth import require_user
from backend.validation import validate_scheduled_time

router = APIRouter()

MAX_BULK_IDS = 100
APPROVABLE = {"draft", "scheduled"}
SCHEDULABLE = {"draft", "scheduled", "failed", "canceled"}
DELETABLE = {"draft", "scheduled", "canceled", "failed"}


class BulkRequest(BaseModel):
    action: Literal["approve", "schedule", "delete"]
    ids: list[int] = Field(min_length=1, max_length=MAX_BULK_IDS)
    scheduled_time: datetime | None = None
    stagger_minutes: int = Field(default=0, ge=0, le=1440)


def _owned_post(db: Session, user_id: int, post_id: int) -> Post | None:
    return (
        db.query(Post)
        .join(Page, Page.id == Post.page_id)
        .filter(Post.id == post_id, Page.user_id == user_id)
        .first()
    )


def _apply(db: Session, user_id: int, payload: BulkRequest,
           post_id: int, index: int) -> dict:
    post = _owned_post(db, user_id, post_id)
    if post is None:
        return {"id": post_id, "ok": False, "error": "Post not found"}
    status = post.post_status
    now = datetime.now(timezone.utc)

    if payload.action == "approve":
        if status not in APPROVABLE:
            return {"id": post_id, "ok": False,
                    "error": f"Cannot approve a post in status {status}"}
        _validate_content(post, db)
        post.approved = True
        post.approved_at = now
    elif payload.action == "schedule":
        if status not in SCHEDULABLE:
            return {"id": post_id, "ok": False,
                    "error": f"Cannot schedule a post in status {status}"}
        when = payload.scheduled_time + timedelta(minutes=payload.stagger_minutes * index)
        # Shared past-time policy (same validator as create/update).
        when = validate_scheduled_time(when)
        _validate_content(post, db)
        post.scheduled_time = when
        post.post_status = "scheduled"
        post.approved = True
        post.approved_at = now
        post.error_message = None
    else:  # delete
        if status not in DELETABLE:
            return {"id": post_id, "ok": False,
                    "error": f"Cannot delete a post in status {status}; cancel or reconcile it first"}
        history = (
            db.query(Comment.id).filter(Comment.post_id == post_id).first()
            or db.query(Analytics.id).filter(Analytics.post_id == post_id).first()
        )
        if history:
            return {"id": post_id, "ok": False,
                    "error": "Post has comments or analytics history; cancel it instead of deleting"}
        db.delete(post)
        db.commit()
        return {"id": post_id, "ok": True, "post_status": "deleted"}

    post.revision = (post.revision or 1) + 1
    db.commit()
    db.refresh(post)
    return {
        "id": post_id, "ok": True, "post_status": post.post_status,
        "approved": post.approved, "revision": post.revision,
        "scheduled_time": post.scheduled_time.isoformat() if post.scheduled_time else None,
    }


@router.post("/bulk")
def bulk_posts(payload: BulkRequest, request: Request,
               db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    if any(not isinstance(i, int) or isinstance(i, bool) or i <= 0 for i in payload.ids):
        raise HTTPException(422, "Post ids must be positive integers")
    if payload.action == "schedule":
        if payload.scheduled_time is None:
            raise HTTPException(422, "scheduled_time is required to schedule")
        try:
            payload.scheduled_time = validate_scheduled_time(payload.scheduled_time)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    ids = list(dict.fromkeys(payload.ids))  # de-dupe, keep order for stagger
    results = []
    for index, post_id in enumerate(ids):
        try:
            results.append(_apply(db, user.id, payload, post_id, index))
        except HTTPException as exc:
            db.rollback()
            detail = exc.detail
            if isinstance(detail, dict):
                reasons = detail.get("guardrails_blocked") or []
                detail = "Blocked by guardrails: " + ", ".join(map(str, reasons)) if reasons else "Blocked"
            results.append({"id": post_id, "ok": False, "error": str(detail)})
        except ValueError as exc:  # shared past-time validator
            db.rollback()
            results.append({"id": post_id, "ok": False, "error": str(exc)})
        except IntegrityError:
            db.rollback()
            results.append({"id": post_id, "ok": False,
                            "error": "Post is referenced by other records; cancel it instead"})
    succeeded = sum(1 for r in results if r["ok"])
    return {
        "action": payload.action,
        "results": results,
        "succeeded": succeeded,
        "failed": len(results) - succeeded,
    }
