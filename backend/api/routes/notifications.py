"""Notifications centre API (WAVE 3C, perf wave 7).

Reads use the bounded cached sync (see backend.notifications): the full
multi-source materialisation runs at most once per SYNC_TTL_SECONDS per
user in this process instead of on every poll, and every response carries
a ``sync`` block (``synced_at``, ``cached``, ``max_staleness_seconds``) so
the staleness bound is explicit, never hidden. ``?refresh=true`` forces a
sync; read-all always forces one so it cannot mark-read past an event
that had not materialised yet.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from backend.validation import StrictBaseModel

from backend.db.session import get_db
from backend.models.notification import Notification
from backend.notifications import notification_dict, sync_notifications_cached
from backend.security.auth import require_user
from backend.security.roles import effective_owner_id, effective_owner_user
from backend.validation import validate_pagination

router = APIRouter()


@router.get("")
def list_notifications(request: Request, unread_only: bool = False,
                       limit: int = 50, offset: int = 0, refresh: bool = False,
                       kind: str = "", severity: str = "", q: str = "",
                       db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    try:
        validate_pagination(limit, offset)
    except ValueError:
        raise HTTPException(422, "Invalid pagination") from None
    sync = sync_notifications_cached(db, effective_owner_user(db, request, user), force=refresh)
    base = db.query(Notification).filter(Notification.user_id == owner_id)
    unread = base.filter(Notification.read_at.is_(None)).count()
    if unread_only:
        base = base.filter(Notification.read_at.is_(None))
    # Wave 37: text search across what the user actually sees. LIKE
    # wildcards in the query are escaped so "%" searches literally.
    term = " ".join((q or "").split())[:120]
    if term:
        pattern = "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        base = base.filter(or_(
            Notification.title.ilike(pattern, escape="\\"),
            Notification.body.ilike(pattern, escape="\\"),
            Notification.kind.ilike(pattern, escape="\\")))
    # Facets respect unread/search but not kind/severity selection, so
    # the filter chips always show the counts of the alternatives.
    facet_rows = (base.with_entities(Notification.kind, Notification.severity,
                                     func.count(Notification.id))
                  .group_by(Notification.kind, Notification.severity).all())
    kind_counts: dict[str, int] = {}
    severity_counts: dict[str, int] = {}
    for kind_value, severity_value, count in facet_rows:
        kind_counts[kind_value] = kind_counts.get(kind_value, 0) + count
        severity_counts[severity_value] = severity_counts.get(severity_value, 0) + count
    query = base
    # Wave 13B: kind filter (comma-separated) so triage can work one
    # problem type at a time; unknown kinds simply match nothing.
    kinds = [k.strip()[:64] for k in kind.split(",") if k.strip()][:16]
    if kinds:
        query = query.filter(Notification.kind.in_(kinds))
    severities = [v.strip()[:16] for v in severity.split(",")
                  if v.strip() in ("info", "warning", "error")][:3]
    if severities:
        query = query.filter(Notification.severity.in_(severities))
    total = query.count()
    rows = (query.order_by(Notification.event_at.desc(), Notification.id.desc())
            .offset(offset).limit(limit).all())
    return {"items": [notification_dict(r) for r in rows],
            "unread_count": unread, "total": total, "sync": sync,
            "kind_counts": kind_counts, "severity_counts": severity_counts}


@router.get("/unread-count")
def unread_count(request: Request, refresh: bool = False,
                 db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    sync = sync_notifications_cached(db, effective_owner_user(db, request, user), force=refresh)
    count = (db.query(Notification)
             .filter(Notification.user_id == owner_id, Notification.read_at.is_(None))
             .count())
    return {"unread_count": count, "sync": sync}


class BulkReadRequest(StrictBaseModel):
    ids: list[int] = Field(min_length=1, max_length=200)
    read: bool = True


@router.post("/bulk-read")
def bulk_read(payload: BulkReadRequest, request: Request,
              db: Session = Depends(get_db)) -> dict:
    """Wave 37: mark a selected set read/unread in one call.

    Owner-scoped; foreign/missing ids are counted, never touched, and
    never block the rest of the selection.
    """
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    ids = list(dict.fromkeys(int(i) for i in payload.ids))
    owned = {row[0] for row in db.query(Notification.id).filter(
        Notification.user_id == owner_id, Notification.id.in_(ids)).all()}
    changed = 0
    if owned:
        query = db.query(Notification).filter(
            Notification.user_id == owner_id, Notification.id.in_(owned))
        query = (query.filter(Notification.read_at.is_(None)) if payload.read
                 else query.filter(Notification.read_at.is_not(None)))
        changed = query.update(
            {Notification.read_at: datetime.now(timezone.utc) if payload.read else None},
            synchronize_session=False)
        db.commit()
    unread = (db.query(Notification)
              .filter(Notification.user_id == owner_id,
                      Notification.read_at.is_(None)).count())
    return {"ok": True, "changed": changed, "read": payload.read,
            "not_found": len(ids) - len(owned), "unread_count": unread}


@router.post("/{notification_id}/read")
def mark_read(notification_id: int, request: Request,
              db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    row = (db.query(Notification)
           .filter(Notification.id == notification_id, Notification.user_id == owner_id)
           .first())
    if row is None:
        raise HTTPException(404, "Notification not found")
    if row.read_at is None:
        row.read_at = datetime.now(timezone.utc)
        db.commit()
    unread = (db.query(Notification)
             .filter(Notification.user_id == owner_id, Notification.read_at.is_(None))
             .count())
    return {"ok": True, "unread_count": unread}


@router.post("/{notification_id}/unread")
def mark_unread(notification_id: int, request: Request,
                db: Session = Depends(get_db)) -> dict:
    """Wave 37: undo a mark-read (accidental tap / swipe)."""
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    row = (db.query(Notification)
           .filter(Notification.id == notification_id, Notification.user_id == owner_id)
           .first())
    if row is None:
        raise HTTPException(404, "Notification not found")
    if row.read_at is not None:
        row.read_at = None
        db.commit()
    unread = (db.query(Notification)
              .filter(Notification.user_id == owner_id, Notification.read_at.is_(None))
              .count())
    return {"ok": True, "unread_count": unread}


@router.post("/read-all")
def mark_all_read(request: Request, payload: dict | None = None,
                  db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    # Forced: marking everything read must include events that arrived
    # inside the cached-sync window, or they would pop up unread after.
    sync = sync_notifications_cached(db, effective_owner_user(db, request, user), force=True)
    query = db.query(Notification).filter(
        Notification.user_id == owner_id, Notification.read_at.is_(None))
    # Optional {"kind": "..."} marks only that kind read (filtered triage).
    kind = str((payload or {}).get("kind") or "").strip()[:64]
    if kind:
        query = query.filter(Notification.kind == kind)
    # Wave 37: severity/search scope too, so "mark matching read" in a
    # filtered centre never marks notifications outside the filter.
    severity = str((payload or {}).get("severity") or "").strip()
    if severity in ("info", "warning", "error"):
        query = query.filter(Notification.severity == severity)
    term = " ".join(str((payload or {}).get("q") or "").split())[:120]
    if term:
        pattern = "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.filter(or_(
            Notification.title.ilike(pattern, escape="\\"),
            Notification.body.ilike(pattern, escape="\\"),
            Notification.kind.ilike(pattern, escape="\\")))
    changed = query.update({Notification.read_at: datetime.now(timezone.utc)},
                           synchronize_session=False)
    db.commit()
    unread = (db.query(Notification)
              .filter(Notification.user_id == owner_id,
                      Notification.read_at.is_(None)).count())
    return {"ok": True, "marked_read": changed, "unread_count": unread, "sync": sync}
