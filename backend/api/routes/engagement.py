from __future__ import annotations

from datetime import datetime, timezone, timedelta

from backend.security.auth import require_user
from backend.security.roles import effective_owner_id
from backend.validation import unwrap_query_default
from fastapi import Request, APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from backend.workers.tasks import engagement_tick
from backend.api.schemas.engagement_task import (
    EngagementBulkActionRequest,
    EngagementBulkActionResponse,
    EngagementBulkResult,
    EngagementSuggestTextRequest,
    EngagementTaskApproveRequest,
    EngagementTaskCompleteRequest,
    EngagementTaskCreateRequest,
    EngagementTaskFailRequest,
    EngagementTaskResponse,
    EngagementTaskRetryRequest,
    EngagementTaskUpdateRequest,
    EngagementBulkScheduleRequest,
    EngagementBulkSuggestRequest,
    EngagementBulkSuggestResponse,
    EngagementBulkSuggestResult,
)
from backend.content_engine.engine import ContentGenerationEngine
from backend.content_engine.models import ContentRequest, ViralPostSpec
from backend.db.session import get_db
from backend.models.agent import Agent
from backend.models.engagement_task import EngagementTask

router = APIRouter()

STATUSES = ("proposed", "approved", "done", "skipped", "failed")
OPEN_STATUSES = ("proposed", "approved", "failed")
SORTS = ("priority", "due", "newest", "oldest")


def _to_resp(t: EngagementTask) -> EngagementTaskResponse:
    return EngagementTaskResponse(
        id=t.id,
        user_id=t.user_id,
        agent_id=t.agent_id,
        platform=t.platform,
        action_type=t.action_type,
        target_url=t.target_url,
        target_label=t.target_label,
        status=t.status,
        priority=int(getattr(t, "priority", 1) or 0),
        suggested_text=t.suggested_text,
        approved_text=t.approved_text,
        scheduled_at=t.scheduled_at,
        approved_at=t.approved_at,
        completed_at=t.completed_at,
        attempt_count=int(getattr(t, "attempt_count", 0) or 0),
        last_error=getattr(t, "last_error", None),
        last_attempt_at=getattr(t, "last_attempt_at", None),
        next_retry_at=getattr(t, "next_retry_at", None),
        created_at=t.created_at,
    )


def _owner_id(db: Session, fallback: int | None = None) -> int | None:
    """Session tenant wins over any client-supplied user_id."""
    uid = db.info.get("tenant_id")
    return int(uid) if uid is not None else fallback


def _owned_task(db: Session, task_id: int) -> EngagementTask | None:
    q = db.query(EngagementTask).filter(EngagementTask.id == task_id)
    uid = _owner_id(db)
    if uid is not None:
        q = q.filter(EngagementTask.user_id == uid)
    return q.first()


def _owned_agent(db: Session, agent_id: int, user_id: int) -> Agent:
    agent = db.get(Agent, agent_id)
    if not agent or agent.user_id != user_id:
        # Same 404 whether missing or someone else's: no ownership oracle.
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent


@router.post("/tick")
def tick(request: Request) -> dict:
    job = engagement_tick.delay(user_id=effective_owner_id(request))
    return {"ok": True, "job_id": job.id}


@router.post("/tasks", response_model=EngagementTaskResponse)
def create_task(payload: EngagementTaskCreateRequest, db: Session = Depends(get_db)) -> EngagementTaskResponse:
    user_id = _owner_id(db, payload.user_id)
    _owned_agent(db, payload.agent_id, user_id)

    t = EngagementTask(
        user_id=user_id,
        agent_id=payload.agent_id,
        platform=payload.platform,
        action_type=payload.action_type,
        target_url=payload.target_url,
        target_label=payload.target_label,
        status="proposed",
        priority=payload.priority,
        scheduled_at=payload.scheduled_at,
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    return _to_resp(t)


def _normalize_target_url(url: str) -> str:
    """Dedupe key: scheme/host case + trailing slash are not a new target."""
    from urllib.parse import urlsplit, urlunsplit

    parts = urlsplit((url or "").strip())
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(),
                       path, parts.query, ""))


@router.post("/tasks/bulk-schedule")
def bulk_schedule(payload: EngagementBulkScheduleRequest, db: Session = Depends(get_db)) -> dict:
    """Schedule imported targets, skipping duplicates (Wave 30).

    Re-importing the same list (the common retry after a partial
    failure) used to queue every target again. Duplicates within the
    request and targets already open (proposed/approved/failed) for
    the same agent+action are now skipped and reported, and spacing
    counts created tasks only so skips leave no schedule gaps.
    """
    user_id = _owner_id(db, payload.user_id)
    _owned_agent(db, payload.agent_id, user_id)

    labels = payload.target_labels or []
    entries = [(u.strip(), (labels[i].strip()[:255] if i < len(labels)
                             and labels[i] and labels[i].strip() else None))
               for i, u in enumerate(payload.target_urls or [])
               if u and u.strip()]
    if not entries:
        raise HTTPException(status_code=400, detail="target_urls is empty")

    open_urls = {
        _normalize_target_url(u)
        for (u,) in db.query(EngagementTask.target_url).filter(
            EngagementTask.user_id == user_id,
            EngagementTask.agent_id == payload.agent_id,
            EngagementTask.action_type == payload.action_type,
            EngagementTask.status.in_(OPEN_STATUSES),
        ).all()
    }
    start = payload.start_at or datetime.now(timezone.utc)
    interval = int(payload.interval_minutes or 60)
    created = 0
    skipped: list[str] = []
    seen: set[str] = set()
    for url, label in entries[:100]:  # batch cap (schema max_length=100)
        key = _normalize_target_url(url)
        if key in seen or key in open_urls:
            skipped.append(url)
            continue
        seen.add(key)
        t = EngagementTask(
            user_id=user_id,
            agent_id=payload.agent_id,
            platform=payload.platform,
            action_type=payload.action_type,
            target_url=url,
            target_label=label,
            status="approved",  # scheduling implies user intent to execute
            priority=payload.priority,
            scheduled_at=start + timedelta(minutes=created * interval),
        )
        t.approved_at = datetime.now(timezone.utc)
        db.add(t)
        created += 1

    db.commit()
    return {"ok": True, "created": created,
            "skipped_duplicates": len(skipped),
            "duplicate_urls": skipped[:20],
            "start_at": start.isoformat(), "interval_minutes": interval}


@router.get("/tasks", response_model=list[EngagementTaskResponse])
def list_tasks(
    user_id: int,
    agent_id: int | None = None,
    status: str | None = None,
    sort: str = "priority",
    priority: int | None = None,
    q: str | None = None,
    limit: int = Query(200, ge=1, le=200),
    offset: int = Query(0, ge=0, le=100000),
    db: Session = Depends(get_db),
) -> list[EngagementTaskResponse]:
    limit, offset = unwrap_query_default(limit), unwrap_query_default(offset)
    if sort not in SORTS:
        raise HTTPException(422, f"sort must be one of {list(SORTS)}")
    owner = _owner_id(db, user_id)
    query = db.query(EngagementTask).filter(EngagementTask.user_id == owner)
    if agent_id is not None:
        query = query.filter(EngagementTask.agent_id == agent_id)
    if status:
        wanted = [s.strip() for s in status.split(",") if s.strip()]
        if any(s not in STATUSES for s in wanted):
            raise HTTPException(422, f"status must be drawn from {list(STATUSES)}")
        query = query.filter(EngagementTask.status.in_(wanted))
    if priority is not None:
        if priority not in (0, 1, 2, 3):
            raise HTTPException(422, "priority must be 0, 1, 2 or 3")
        query = query.filter(EngagementTask.priority == priority)
    if q:
        like = '%' + q[:200].replace('%', '\\%').replace('_', '\\_') + '%'
        query = query.filter(
            EngagementTask.target_url.ilike(like, escape='\\')
            | EngagementTask.target_label.ilike(like, escape='\\'))
    if sort == "priority":
        # Open work first (failed needs attention, then approved, then
        # proposed), highest priority first, soonest due first.
        status_rank = case(
            (EngagementTask.status == "failed", 0),
            (EngagementTask.status == "approved", 1),
            (EngagementTask.status == "proposed", 2),
            else_=3,
        )
        query = query.order_by(
            status_rank, EngagementTask.priority.desc(),
            EngagementTask.scheduled_at.asc().nullslast(), EngagementTask.id.asc())
    elif sort == "due":
        query = query.order_by(
            EngagementTask.scheduled_at.asc().nullslast(),
            EngagementTask.priority.desc(), EngagementTask.id.asc())
    elif sort == "oldest":
        query = query.order_by(EngagementTask.id.asc())
    else:
        query = query.order_by(EngagementTask.id.desc())
    rows = query.offset(offset).limit(limit).all()
    return [_to_resp(r) for r in rows]


@router.get("/tasks/next-due", response_model=EngagementTaskResponse | None)
def next_due_task(
    user_id: int,
    agent_id: int | None = None,
    db: Session = Depends(get_db),
) -> EngagementTaskResponse | None:
    """
    Next approved (or retry-due failed) task due now, highest priority
    first — the "what do I do next" answer.
    """
    now = datetime.now(timezone.utc)
    owner = _owner_id(db, user_id)
    q = (
        db.query(EngagementTask)
        .filter(EngagementTask.user_id == owner)
        .filter(
            ((EngagementTask.status == "approved")
             & (EngagementTask.scheduled_at.isnot(None))
             & (EngagementTask.scheduled_at <= now))
            | ((EngagementTask.status == "failed")
               & (EngagementTask.next_retry_at.isnot(None))
               & (EngagementTask.next_retry_at <= now))
        )
    )
    if agent_id is not None:
        q = q.filter(EngagementTask.agent_id == agent_id)
    t = q.order_by(EngagementTask.priority.desc(),
                   EngagementTask.scheduled_at.asc().nullslast(),
                   EngagementTask.id.asc()).first()
    return _to_resp(t) if t else None


@router.post("/tasks/bulk", response_model=EngagementBulkActionResponse)
def bulk_action(payload: EngagementBulkActionRequest,
                db: Session = Depends(get_db)) -> EngagementBulkActionResponse:
    if payload.action == "priority" and payload.priority is None:
        raise HTTPException(422, "priority is required for the priority action")
    results: list[EngagementBulkResult] = []
    changed = failed = 0
    now = datetime.now(timezone.utc)
    for task_id in dict.fromkeys(payload.task_ids):
        t = _owned_task(db, task_id)
        if not t:
            results.append(EngagementBulkResult(task_id=task_id, ok=False, detail="Task not found"))
            failed += 1
            continue
        try:
            detail = _apply_action(t, payload.action, now, priority=payload.priority)
            db.commit()
            changed += 1
            results.append(EngagementBulkResult(task_id=task_id, ok=True, detail=detail))
        except HTTPException as exc:
            db.rollback()
            failed += 1
            results.append(EngagementBulkResult(task_id=task_id, ok=False, detail=str(exc.detail)))
    return EngagementBulkActionResponse(results=results, changed=changed, failed=failed)


def _apply_action(t: EngagementTask, action: str, now: datetime,
                  priority: int | None = None) -> str:
    """State transitions shared by single + bulk actions. Raises 409 for
    transitions that would resurrect finished work."""
    if action == "priority":
        if t.status in {"done", "skipped"}:
            raise HTTPException(409, f"Task is {t.status}; priority no longer applies")
        t.priority = int(priority)  # type: ignore[arg-type]
        return f"priority set to {priority}"
    if action == "approve":
        if t.status not in {"proposed", "failed"}:
            raise HTTPException(409, f"Task is {t.status}, not awaiting approval")
        t.status = "approved"
        t.approved_at = now
        t.last_error = None
        t.next_retry_at = None
        return "approved"
    if action == "retry":
        if t.status != "failed":
            raise HTTPException(409, f"Only failed tasks can retry (this one is {t.status})")
        t.status = "approved"
        t.approved_at = now
        t.scheduled_at = now
        t.next_retry_at = None
        return f"queued for retry (attempt {int(t.attempt_count or 0) + 1})"
    if action in {"done", "skipped"}:
        if t.status in {"done", "skipped"}:
            raise HTTPException(409, f"Task is already {t.status}")
        t.status = action
        t.completed_at = now
        t.next_retry_at = None
        if action == "done":
            t.last_error = None
        return action
    raise HTTPException(422, f"Unknown action {action}")


@router.patch("/tasks/{task_id}", response_model=EngagementTaskResponse)
def update_task(task_id: int, payload: EngagementTaskUpdateRequest,
                db: Session = Depends(get_db)) -> EngagementTaskResponse:
    t = _owned_task(db, task_id)
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    if t.status in {"done", "skipped"}:
        raise HTTPException(409, f"Task is {t.status} and can no longer be edited")
    if payload.priority is not None:
        t.priority = payload.priority
    if payload.approved_text is not None:
        t.approved_text = payload.approved_text.strip() or None
    if payload.scheduled_at is not None:
        t.scheduled_at = payload.scheduled_at
    if payload.target_label is not None:
        t.target_label = payload.target_label.strip() or None
    db.commit()
    db.refresh(t)
    return _to_resp(t)


@router.post("/tasks/{task_id}/fail", response_model=EngagementTaskResponse)
def fail_task(task_id: int, payload: EngagementTaskFailRequest,
              db: Session = Depends(get_db)) -> EngagementTaskResponse:
    """Record a failed manual attempt so the queue shows the error and a
    retry time instead of the task silently staying 'approved'."""
    t = _owned_task(db, task_id)
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    if t.status in {"done", "skipped"}:
        raise HTTPException(409, f"Task is {t.status}; it cannot fail now")
    now = datetime.now(timezone.utc)
    t.status = "failed"
    t.attempt_count = int(t.attempt_count or 0) + 1
    t.last_error = payload.error.strip()
    t.last_attempt_at = now
    # Default backoff grows with attempts (15m, 30m, 60m … capped at a day).
    minutes = payload.retry_in_minutes or min(15 * (2 ** (t.attempt_count - 1)), 24 * 60)
    t.next_retry_at = now + timedelta(minutes=minutes)
    db.commit()
    db.refresh(t)
    return _to_resp(t)


@router.post("/tasks/{task_id}/retry", response_model=EngagementTaskResponse)
def retry_task(task_id: int, payload: EngagementTaskRetryRequest | None = None,
               db: Session = Depends(get_db)) -> EngagementTaskResponse:
    t = _owned_task(db, task_id)
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    _apply_action(t, "retry", datetime.now(timezone.utc))
    if payload and payload.scheduled_at is not None:
        t.scheduled_at = payload.scheduled_at
    db.commit()
    db.refresh(t)
    return _to_resp(t)


@router.get("/tasks/summary")
def tasks_summary(user_id: int, agent_id: int | None = None,
                  db: Session = Depends(get_db)) -> dict:
    """True queue counts for triage chips (Wave 30): the list endpoint
    caps at 200 filtered rows, so page-derived counts understate the
    queue exactly when it is longest."""
    owner = _owner_id(db, user_id)
    base = db.query(EngagementTask).filter(EngagementTask.user_id == owner)
    if agent_id is not None:
        base = base.filter(EngagementTask.agent_id == agent_id)
    by_status = {str(k): int(v) for k, v in base.with_entities(
        EngagementTask.status, func.count(EngagementTask.id))
        .group_by(EngagementTask.status).all() if k is not None}
    now = datetime.now(timezone.utc)
    due_now = base.filter(
        ((EngagementTask.status == "approved")
         & (EngagementTask.scheduled_at.isnot(None))
         & (EngagementTask.scheduled_at <= now))
        | ((EngagementTask.status == "failed")
           & (EngagementTask.next_retry_at.isnot(None))
           & (EngagementTask.next_retry_at <= now))).count()
    needs_draft = base.filter(
        EngagementTask.status.in_(OPEN_STATUSES),
        EngagementTask.suggested_text.is_(None),
        EngagementTask.approved_text.is_(None)).count()
    return {"by_status": by_status, "due_now": int(due_now),
            "needs_draft": int(needs_draft),
            "open": int(sum(by_status.get(s, 0) for s in OPEN_STATUSES))}


@router.post("/tasks/bulk-suggest", response_model=EngagementBulkSuggestResponse)
def bulk_suggest(payload: EngagementBulkSuggestRequest,
                 db: Session = Depends(get_db)) -> EngagementBulkSuggestResponse:
    """Draft comment text for many tasks at once (Wave 30), per-item
    outcomes: finished tasks and provider failures are reported, never
    abort the batch; existing drafts are kept unless regenerate."""
    results: list[EngagementBulkSuggestResult] = []
    generated = failed = 0
    for task_id in dict.fromkeys(payload.task_ids):
        t = _owned_task(db, task_id)
        if not t:
            results.append(EngagementBulkSuggestResult(
                task_id=task_id, ok=False, detail="Task not found"))
            failed += 1
            continue
        if t.status in {"done", "skipped"}:
            results.append(EngagementBulkSuggestResult(
                task_id=task_id, ok=False,
                detail=f"Task is {t.status}; no draft needed"))
            failed += 1
            continue
        if (t.suggested_text or t.approved_text) and not payload.regenerate:
            results.append(EngagementBulkSuggestResult(
                task_id=task_id, ok=True, detail="draft already exists",
                suggested_text=t.approved_text or t.suggested_text))
            continue
        try:
            out = suggest_text(task_id=task_id,
                               payload=EngagementSuggestTextRequest(
                                   regenerate=payload.regenerate),
                               db=db)
            generated += 1
            results.append(EngagementBulkSuggestResult(
                task_id=task_id, ok=True, detail="draft generated",
                suggested_text=out.suggested_text))
        except HTTPException as exc:
            db.rollback()
            failed += 1
            results.append(EngagementBulkSuggestResult(
                task_id=task_id, ok=False, detail=str(exc.detail)))
    return EngagementBulkSuggestResponse(
        results=results, generated=generated, failed=failed)


@router.post("/tasks/{task_id}/suggest-text", response_model=EngagementTaskResponse)
def suggest_text(task_id: int, payload: EngagementSuggestTextRequest, db: Session = Depends(get_db)) -> EngagementTaskResponse:
    t = _owned_task(db, task_id)
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")

    if t.suggested_text and not payload.regenerate:
        return _to_resp(t)

    agent = db.get(Agent, t.agent_id)
    if not agent:
        raise HTTPException(status_code=400, detail="Agent not found")

    # Per-user provider: agent owner's saved provider wins over env.
    engine = ContentGenerationEngine(user_id=agent.user_id)
    spec = ViralPostSpec(
        topic=(
            f"Engagement task: {t.action_type}\n"
            f"Target: {t.target_label or t.target_url}\n"
            "Write a natural, non-spammy short comment that adds value."
        ),
        tone=[x for x in [agent.tone or "engaging", agent.writing_style or "", "short"] if x],
        include_question=(t.action_type == "comment"),
    )
    req = ContentRequest(
        agent_id=agent.id,
        platform=t.platform,
        content_type="outreach_comment",
        spec=spec,
        max_chars=280,
    )
    try:
        res = engine.generate(agent=agent, req=req)
    except RuntimeError as exc:
        # No AI provider configured: clean 400, not a bare 500
        # (same mapping as /content/generate).
        from backend.errors import safe_error_message
        raise HTTPException(status_code=400, detail=safe_error_message(
            exc, "That request could not be completed. Check the details and try again.")) from exc
    out = res.output or {}
    text = str(out.get("comment") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Failed to generate text")

    t.suggested_text = text
    db.commit()
    db.refresh(t)
    return _to_resp(t)


@router.post("/tasks/{task_id}/approve", response_model=EngagementTaskResponse)
def approve_task(task_id: int, payload: EngagementTaskApproveRequest, db: Session = Depends(get_db)) -> EngagementTaskResponse:
    t = _owned_task(db, task_id)
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    if t.status in {"done", "skipped"}:
        raise HTTPException(409, f"Task is {t.status} and cannot be approved")

    t.status = "approved"
    t.approved_at = datetime.now(timezone.utc)
    t.last_error = None
    t.next_retry_at = None
    if payload.approved_text is not None:
        t.approved_text = payload.approved_text.strip() or None
    if payload.scheduled_at is not None:
        t.scheduled_at = payload.scheduled_at
    if payload.priority is not None:
        t.priority = payload.priority

    db.commit()
    db.refresh(t)
    return _to_resp(t)


@router.post("/tasks/{task_id}/complete", response_model=EngagementTaskResponse)
def complete_task(task_id: int, payload: EngagementTaskCompleteRequest, db: Session = Depends(get_db)) -> EngagementTaskResponse:
    t = _owned_task(db, task_id)
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")

    st = (payload.status or "").strip().lower()
    if st not in {"done", "skipped"}:
        raise HTTPException(status_code=400, detail="status must be done or skipped")
    _apply_action(t, st, datetime.now(timezone.utc))

    db.commit()
    db.refresh(t)
    return _to_resp(t)
