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
- ``shift``     movable posts with a scheduled time move by
                ``shift_minutes`` (calendar bulk move; approval state is
                preserved, unlike ``schedule`` which approves)
- ``delete``    draft/scheduled/canceled/failed posts are removed. Published,
                queued, publishing and uncertain posts are refused per item,
                as are posts with comments/analytics history.
- ``cancel``    draft/scheduled/failed posts are canceled (kept, unapproved)
                instead of deleted, so the record/history survives.

Wave 32: ``dry_run=true`` previews any action without writing — per-item
eligibility, the would-be scheduled time, and scheduling conflicts
(another post for the same Page within 30 minutes, including conflicts
the selection would create among itself; approval-waiting drafts count,
they hold a slot). Applied schedule/shift results carry the same
``conflicts_with`` computed against the queue after the move, in one
extra query for the whole batch (not one per post).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.api.routes.posts import _validate_content
from backend.db.session import get_db
from backend.models.analytics import Analytics
from backend.models.comment import Comment
from backend.models.page import Page
from backend.models.post import Post
from backend.security.auth import require_user
from backend.security.roles import effective_owner_id
from backend.validation import StrictBaseModel, validate_scheduled_time

router = APIRouter()

MAX_BULK_IDS = 100
APPROVABLE = {"draft", "scheduled"}
SCHEDULABLE = {"draft", "scheduled", "failed", "canceled"}
DELETABLE = {"draft", "scheduled", "canceled", "failed"}
CANCELABLE = {"draft", "scheduled", "failed"}
# Posts that hold a queue slot for conflict purposes. Drafts count:
# an approval-waiting draft already carries its slot time.
CONFLICT_STATUSES = ("scheduled", "queued", "publishing", "draft")
CONFLICT_WINDOW = timedelta(minutes=30)


class BulkRequest(StrictBaseModel):
    action: Literal["approve", "schedule", "delete", "shift", "cancel"]
    ids: list[int] = Field(min_length=1, max_length=MAX_BULK_IDS)
    scheduled_time: datetime | None = None
    stagger_minutes: int = Field(default=0, ge=0, le=1440)
    shift_minutes: int = Field(default=0, ge=-86400, le=86400)
    dry_run: bool = False


def _owned_post(db: Session, user_id: int, post_id: int) -> Post | None:
    return (
        db.query(Post)
        .join(Page, Page.id == Post.page_id)
        .filter(Post.id == post_id, Page.user_id == user_id)
        .first()
    )


def _conflicts(db: Session, user_id: int,
               targets: list[tuple[int, int, datetime]],
               exclude_ids: set[int]) -> dict[int, list[int]]:
    """Same-Page posts within CONFLICT_WINDOW of each target time.

    One bounded query for the whole batch plus pairwise checks among
    the targets themselves (a staggered batch can conflict with
    itself). ``exclude_ids`` are the posts being moved — their old
    slots must not flag their own new ones.
    """
    from backend.validation import as_utc

    found: dict[int, set[int]] = {post_id: set() for post_id, _, _ in targets}
    if not targets:
        return {}
    # Clamp at the representable edges (wave 109): a target at
    # 9999-12-31 must not overflow the neighbour window.
    try:
        lo = min(when for _, _, when in targets) - CONFLICT_WINDOW
    except OverflowError:
        lo = datetime.min.replace(tzinfo=timezone.utc)
    try:
        hi = max(when for _, _, when in targets) + CONFLICT_WINDOW
    except OverflowError:
        hi = datetime.max.replace(tzinfo=timezone.utc)
    rows = (
        db.query(Post.id, Post.page_id, Post.scheduled_time)
        .join(Page, Page.id == Post.page_id)
        .filter(Page.user_id == user_id,
                Post.post_status.in_(CONFLICT_STATUSES),
                Post.scheduled_time >= lo, Post.scheduled_time <= hi,
                Post.page_id.in_({page_id for _, page_id, _ in targets}))
        .all()
    )
    neighbours = [(int(r[0]), int(r[1]), as_utc(r[2]))
                  for r in rows if int(r[0]) not in exclude_ids]
    for post_id, page_id, when in targets:
        for other_id, other_page, other_when in neighbours:
            if other_page == page_id and abs(other_when - when) <= CONFLICT_WINDOW:
                found[post_id].add(other_id)
    for index, (post_id, page_id, when) in enumerate(targets):
        for other_id, other_page, other_when in targets[index + 1:]:
            if other_page == page_id and abs(other_when - when) <= CONFLICT_WINDOW:
                found[post_id].add(other_id)
                found[other_id].add(post_id)
    return {post_id: sorted(ids) for post_id, ids in found.items()}


def _preview(db: Session, user_id: int, payload: BulkRequest,
             ids: list[int]) -> dict:
    """Dry-run: same eligibility/target math as _apply, zero writes."""
    from backend.validation import as_utc

    owned = {
        int(post.id): post
        for post in db.query(Post).join(Page, Page.id == Post.page_id)
        .filter(Post.id.in_(ids), Page.user_id == user_id).all()
    }
    results: list[dict] = []
    targets: list[tuple[int, int, datetime]] = []
    for index, post_id in enumerate(ids):
        post = owned.get(post_id)
        if post is None:
            results.append({"id": post_id, "ok": False,
                            "error": "Post not found", "conflicts_with": []})
            continue
        status = post.post_status
        result: dict = {"id": post_id, "ok": True, "conflicts_with": []}
        try:
            if payload.action == "approve":
                if status not in APPROVABLE:
                    raise ValueError(f"Cannot approve a post in status {status}")
                _validate_content(post, db)
                result["post_status"] = (
                    "scheduled" if status == "draft" and post.scheduled_time
                    else status)
                result["approved"] = True
            elif payload.action == "schedule":
                if status not in SCHEDULABLE:
                    raise ValueError(f"Cannot schedule a post in status {status}")
                when = validate_scheduled_time(
                    payload.scheduled_time
                    + timedelta(minutes=payload.stagger_minutes * index))
                _validate_content(post, db)
                result.update(post_status="scheduled", approved=True,
                              scheduled_time=when.isoformat())
                targets.append((post_id, int(post.page_id), when))
            elif payload.action == "shift":
                if status not in SCHEDULABLE:
                    raise ValueError(f"Cannot move a post in status {status}")
                if post.scheduled_time is None:
                    raise ValueError("Post has no scheduled time to move")
                when = validate_scheduled_time(
                    as_utc(post.scheduled_time)
                    + timedelta(minutes=payload.shift_minutes))
                result.update(post_status="scheduled",
                              approved=bool(post.approved),
                              scheduled_time=when.isoformat())
                targets.append((post_id, int(post.page_id), when))
            elif payload.action == "cancel":
                if status not in CANCELABLE:
                    raise ValueError(f"Cannot cancel a post in status {status}")
                result.update(post_status="canceled", approved=False)
            else:  # delete
                if status not in DELETABLE:
                    raise ValueError(
                        f"Cannot delete a post in status {status}; "
                        "cancel or reconcile it first")
                history = (
                    db.query(Comment.id).filter(Comment.post_id == post_id).first()
                    or db.query(Analytics.id)
                    .filter(Analytics.post_id == post_id).first()
                )
                if history:
                    raise ValueError(
                        "Post has comments or analytics history; "
                        "cancel it instead of deleting")
                result["post_status"] = "deleted"
        except HTTPException as exc:
            detail = exc.detail
            if isinstance(detail, dict):
                reasons = detail.get("guardrails_blocked") or []
                detail = ("Blocked by guardrails: " + ", ".join(map(str, reasons))
                          if reasons else "Blocked")
            result = {"id": post_id, "ok": False, "error": str(detail),
                      "conflicts_with": []}
        except (ValueError, OverflowError) as exc:
            # Overflow: stagger/shift arithmetic past 9999-12-31 is a
            # per-item error, not a 500 for the whole preview (wave 109).
            result = {"id": post_id, "ok": False,
                      "error": ("That date is out of range."
                                if isinstance(exc, OverflowError)
                                else str(exc)),
                      "conflicts_with": []}
        results.append(result)
    conflicts = _conflicts(db, user_id, targets, set(ids))
    for result in results:
        result["conflicts_with"] = conflicts.get(result["id"], [])
    succeeded = sum(1 for r in results if r["ok"])
    return {
        "action": payload.action,
        "dry_run": True,
        "results": results,
        "succeeded": succeeded,
        "failed": len(results) - succeeded,
        "conflict_count": sum(1 for r in results if r["conflicts_with"]),
    }


def _apply(db: Session, user_id: int, payload: BulkRequest,
           post_id: int, index: int) -> dict:
    post = _owned_post(db, user_id, post_id)
    if post is None:
        return {"id": post_id, "ok": False, "error": "Post not found"}
    status = post.post_status
    revision = post.revision or 1
    now = datetime.now(timezone.utc)
    values: dict = {}

    if payload.action == "approve":
        if status not in APPROVABLE:
            return {"id": post_id, "ok": False,
                    "error": f"Cannot approve a post in status {status}"}
        _validate_content(post, db)
        values = {"approved": True, "approved_at": now}
        if status == "draft" and post.scheduled_time is not None:
            # Approval-waiting scheduler drafts carry their slot time;
            # approving must move them into the scheduled queue or
            # publish-due (scheduled+approved only) never sends them.
            # (Same transition as single-post approve in posts.py.)
            values["post_status"] = "scheduled"
    elif payload.action == "schedule":
        if status not in SCHEDULABLE:
            return {"id": post_id, "ok": False,
                    "error": f"Cannot schedule a post in status {status}"}
        when = payload.scheduled_time + timedelta(minutes=payload.stagger_minutes * index)
        # Shared past-time policy (same validator as create/update).
        when = validate_scheduled_time(when)
        _validate_content(post, db)
        values = {"scheduled_time": when, "post_status": "scheduled",
                  "approved": True, "approved_at": now, "error_message": None}
    elif payload.action == "shift":
        if status not in SCHEDULABLE:
            return {"id": post_id, "ok": False,
                    "error": f"Cannot move a post in status {status}"}
        if post.scheduled_time is None:
            return {"id": post_id, "ok": False,
                    "error": "Post has no scheduled time to move"}
        from backend.validation import as_utc
        when = validate_scheduled_time(
            as_utc(post.scheduled_time) + timedelta(minutes=payload.shift_minutes))
        # Preserve approval: shifting a calendar selection must not
        # silently approve drafts awaiting review.
        values = {"scheduled_time": when, "post_status": "scheduled",
                  "error_message": None}
        if post.approved:
            values["approved_at"] = post.approved_at or now
    elif payload.action == "cancel":
        if status not in CANCELABLE:
            return {"id": post_id, "ok": False,
                    "error": f"Cannot cancel a post in status {status}"}
        values = {"post_status": "canceled", "approved": False,
                  "approved_at": None}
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
        # CAS delete: only while still in the observed deletable state,
        # so a post claimed for publishing between read and delete is
        # never removed mid-send.
        deleted = (
            db.query(Post)
            .filter(Post.id == post_id, Post.post_status == status,
                    Post.revision == revision)
            .delete(synchronize_session=False)
        )
        if not deleted:
            db.rollback()
            return {"id": post_id, "ok": False,
                    "error": "Post changed while deleting; refresh before retrying"}
        db.commit()
        return {"id": post_id, "ok": True, "post_status": "deleted"}

    # CAS update guarded on the observed status+revision (same pattern
    # as posts._commit_edit): a concurrent publish claim or edit wins,
    # this item reports the conflict instead of overwriting it.
    values["revision"] = revision + 1
    changed = (
        db.query(Post)
        .filter(Post.id == post_id, Post.post_status == status,
                Post.revision == revision)
        .update(values, synchronize_session=False)
    )
    if not changed:
        db.rollback()
        return {"id": post_id, "ok": False,
                "error": "Post changed while updating; refresh before retrying"}
    db.commit()
    db.expire(post)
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
    owner_id = effective_owner_id(request, user.id)
    # Wave 114: ids past int64 overflowed the driver inside the
    # per-item handler and were misreported as a date error.
    if any(not isinstance(i, int) or isinstance(i, bool) or i <= 0
           or i > 2**63 - 1 for i in payload.ids):
        raise HTTPException(422, "Post ids must be positive integers")
    if payload.action == "shift" and payload.shift_minutes == 0:
        raise HTTPException(422, "shift_minutes must not be zero")
    if payload.action == "schedule":
        if payload.scheduled_time is None:
            raise HTTPException(422, "scheduled_time is required to schedule")
        try:
            payload.scheduled_time = validate_scheduled_time(payload.scheduled_time)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    ids = list(dict.fromkeys(payload.ids))  # de-dupe, keep order for stagger
    if payload.dry_run:
        return _preview(db, owner_id, payload, ids)
    results = []
    for index, post_id in enumerate(ids):
        try:
            results.append(_apply(db, owner_id, payload, post_id, index))
        except HTTPException as exc:
            db.rollback()
            detail = exc.detail
            if isinstance(detail, dict):
                reasons = detail.get("guardrails_blocked") or []
                detail = "Blocked by guardrails: " + ", ".join(map(str, reasons)) if reasons else "Blocked"
            results.append({"id": post_id, "ok": False, "error": str(detail)})
        except (ValueError, OverflowError) as exc:  # past-time validator / stagger past 9999-12-31 (wave 109)
            db.rollback()
            results.append({"id": post_id, "ok": False,
                            "error": ("That date is out of range."
                                      if isinstance(exc, OverflowError)
                                      else str(exc))})
        except IntegrityError:
            db.rollback()
            results.append({"id": post_id, "ok": False,
                            "error": "Post is referenced by other records; cancel it instead"})
    # Post-move conflict truth for schedule/shift, one query for the
    # batch: the preview warned before, this confirms after (a post
    # scheduled by someone else in between still shows up).
    for result in results:
        result.setdefault("conflicts_with", [])
    if payload.action in ("schedule", "shift"):
        from backend.validation import as_utc

        moved_ids = [r["id"] for r in results if r["ok"]]
        if moved_ids:
            targets = [
                (int(row[0]), int(row[1]), as_utc(row[2]))
                for row in db.query(Post.id, Post.page_id, Post.scheduled_time)
                .filter(Post.id.in_(moved_ids),
                        Post.scheduled_time.isnot(None)).all()
            ]
            conflicts = _conflicts(db, owner_id, targets, set(ids))
            for result in results:
                result["conflicts_with"] = conflicts.get(result["id"], [])
    succeeded = sum(1 for r in results if r["ok"])
    return {
        "action": payload.action,
        "dry_run": False,
        "results": results,
        "succeeded": succeeded,
        "failed": len(results) - succeeded,
        "conflict_count": sum(1 for r in results if r["conflicts_with"]),
    }
