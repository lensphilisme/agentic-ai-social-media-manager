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
from sqlalchemy.orm import Session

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
                       db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    try:
        validate_pagination(limit, offset)
    except ValueError:
        raise HTTPException(422, "Invalid pagination") from None
    sync = sync_notifications_cached(db, effective_owner_user(db, request, user), force=refresh)
    query = db.query(Notification).filter(Notification.user_id == owner_id)
    unread = query.filter(Notification.read_at.is_(None)).count()
    if unread_only:
        query = query.filter(Notification.read_at.is_(None))
    rows = (query.order_by(Notification.event_at.desc(), Notification.id.desc())
            .offset(offset).limit(limit).all())
    return {"items": [notification_dict(r) for r in rows],
            "unread_count": unread, "sync": sync}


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


@router.post("/read-all")
def mark_all_read(request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    # Forced: marking everything read must include events that arrived
    # inside the cached-sync window, or they would pop up unread after.
    sync = sync_notifications_cached(db, effective_owner_user(db, request, user), force=True)
    changed = (db.query(Notification)
               .filter(Notification.user_id == owner_id, Notification.read_at.is_(None))
               .update({Notification.read_at: datetime.now(timezone.utc)},
                       synchronize_session=False))
    db.commit()
    return {"ok": True, "marked_read": changed, "unread_count": 0, "sync": sync}
