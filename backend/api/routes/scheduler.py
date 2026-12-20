from __future__ import annotations

from datetime import datetime, timezone

from backend.security.auth import require_user
from backend.security.roles import effective_owner_id
from fastapi import HTTPException, Query, Request, APIRouter, Depends
from sqlalchemy.orm import Session

from backend.db.session import get_db
from backend.models.page import Page
from backend.workers.tasks import scheduler_tick

router = APIRouter()


@router.post("/tick")
def tick(request: Request) -> dict:
    """
    Trigger a scheduler tick immediately (Celery background job).
    """
    job = scheduler_tick.delay(user_id=effective_owner_id(request))
    return {"ok": True, "job_id": job.id}


@router.get("/page-posting-time")
def page_posting_time(request: Request, page_id: int = Query(...),
                      timezone_name: str = Query("UTC", alias="timezone"),
                      db: Session = Depends(get_db)) -> dict:
    """Learned best posting hours for one of the caller's Pages.

    Measured posts on that Page only; insufficient data returns
    ``sufficient: False`` with the reason instead of a guess. This is
    the same learning the "auto" schedule feeds on.
    """
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    page = db.get(Page, page_id)
    if page is None or page.user_id != owner_id:
        raise HTTPException(status_code=404, detail="Page not found")
    from backend.wave5_features import page_posting_time_learning

    return page_posting_time_learning(
        db, user_id=owner_id, page_id=page_id, timezone_name=timezone_name)

