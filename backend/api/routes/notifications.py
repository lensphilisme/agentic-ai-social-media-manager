"""Notifications centre API (WAVE 3C). Reads sync from existing events
first (see backend.notifications), so the inbox is never stale and no
background job is required for correctness."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from backend.db.session import get_db
from backend.models.notification import Notification
from backend.notifications import notification_dict, sync_notifications
from backend.security.auth import require_user
from backend.validation import validate_pagination

router = APIRouter()


@router.get("")
def list_notifications(request: Request, unread_only: bool = False,
                       limit: int = 50, offset: int = 0,
                       db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    try:
        validate_pagination(limit, offset)
    except ValueError:
        raise HTTPException(422, "Invalid pagination") from None
    sync_notifications(db, user)
    query = db.query(Notification).filter(Notification.user_id == user.id)
    unread = query.filter(Notification.read_at.is_(None)).count()
    if unread_only:
        query = query.filter(Notification.read_at.is_(None))
    rows = (query.order_by(Notification.event_at.desc(), Notification.id.desc())
            .offset(offset).limit(limit).all())
    return {"items": [notification_dict(r) for r in rows], "unread_count": unread}


@router.get("/unread-count")
def unread_count(request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    sync_notifications(db, user)
    count = (db.query(Notification)
             .filter(Notification.user_id == user.id, Notification.read_at.is_(None))
             .count())
    return {"unread_count": count}


@router.post("/{notification_id}/read")
def mark_read(notification_id: int, request: Request,
              db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    row = (db.query(Notification)
           .filter(Notification.id == notification_id, Notification.user_id == user.id)
           .first())
    if row is None:
        raise HTTPException(404, "Notification not found")
    if row.read_at is None:
        row.read_at = datetime.now(timezone.utc)
        db.commit()
    unread = (db.query(Notification)
             .filter(Notification.user_id == user.id, Notification.read_at.is_(None))
             .count())
    return {"ok": True, "unread_count": unread}


@router.post("/read-all")
def mark_all_read(request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    sync_notifications(db, user)
    changed = (db.query(Notification)
               .filter(Notification.user_id == user.id, Notification.read_at.is_(None))
               .update({Notification.read_at: datetime.now(timezone.utc)},
                       synchronize_session=False))
    db.commit()
    return {"ok": True, "marked_read": changed, "unread_count": 0}
