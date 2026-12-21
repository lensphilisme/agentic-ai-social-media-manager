"""Content series planner API (Wave 6, prefix ``/series``).

Plan an N-part series, schedule parts staggered by a cadence, track
per-part status (derived from the scheduled posts). Tenant-scoped:
another user's series/agent/page is a 404.
"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field
from backend.validation import StrictBaseModel
from sqlalchemy.orm import Session

from backend import series_planner
from backend.db.session import get_db
from backend.errors import safe_error_message
from backend.security.auth import require_user
from backend.security.roles import effective_owner_id

router = APIRouter()


def _error(exc: Exception) -> HTTPException:
    if isinstance(exc, LookupError):
        return HTTPException(status_code=404, detail=str(exc) or "Not found")
    return HTTPException(status_code=400, detail=safe_error_message(
        exc, "That series could not be saved. Check the details and try again."))


def _owned(db: Session, user_id: int, series_id: int):
    series = series_planner.owned_series(db, user_id=user_id, series_id=series_id)
    if series is None:
        raise HTTPException(status_code=404, detail="Series not found")
    return series


def _audit(db: Session, *, owner_id: int, actor_id: int, event_type: str,
           series_id: int, extra: str = "") -> None:
    """Audit row for destructive/sensitive series actions (Wave 7).

    Added to the caller's session BEFORE the planner call so the
    planner's commit persists action + audit atomically (and its
    rollback on validation failure drops the audit row too). The row
    belongs to the workspace owner (tenant scope); the acting user —
    who may be an editor/admin in that workspace — is in ``detail``,
    so an editor's cancel/delete is never indistinguishable from the
    owner's. No title/body content is recorded.
    """
    from backend.models.operations import SecurityEvent

    db.add(SecurityEvent(
        user_id=owner_id, event_type=event_type,
        detail=f"series={series_id} actor={actor_id}{extra}"[:255]))


class PartSpec(StrictBaseModel):
    title: str = Field(default="", max_length=300)
    body: str = Field(default="", max_length=20000)


class SeriesCreate(StrictBaseModel):
    title: str = Field(max_length=300)
    brief: str = Field(default="", max_length=10000)
    agent_id: int | None = None
    page_id: int | None = None
    part_count: int = Field(default=3, ge=2, le=30)
    # None = preset cadence when template_id is given, else 24h.
    cadence_hours: int | None = Field(default=None, ge=1, le=720)
    start_at: datetime | None = None
    parts: list[PartSpec] = Field(default_factory=list, max_length=30)
    schedule: bool = False
    template_id: str | None = Field(default=None, max_length=64)


class ApplyTemplateRequest(StrictBaseModel):
    template_id: str = Field(max_length=64)


class ScheduleRequest(StrictBaseModel):
    start_at: datetime | None = None
    cadence_hours: int | None = Field(default=None, ge=1, le=720)
    agent_id: int | None = None
    page_id: int | None = None


class PartPatch(StrictBaseModel):
    title: str | None = Field(default=None, max_length=300)
    body: str | None = Field(default=None, max_length=20000)


@router.get("/templates")
def list_series_templates(request: Request) -> dict:
    """Preset part structures (wave 7). Templates set titles/prompts
    only — part bodies stay empty until written, so a templated
    series can never schedule placeholder text."""
    require_user(request)
    return {"templates": series_planner.series_templates_public()}


@router.get("")
def list_series(request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    return {"series": series_planner.list_series(db, user_id=owner_id)}


@router.post("")
def create_series(payload: SeriesCreate, request: Request,
                  db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    try:
        series = series_planner.create_series(
            db, user_id=owner_id, title=payload.title, brief=payload.brief,
            agent_id=payload.agent_id, page_id=payload.page_id,
            part_count=payload.part_count, cadence_hours=payload.cadence_hours,
            start_at=payload.start_at,
            parts=[p.model_dump() for p in payload.parts],
            schedule=payload.schedule, template_id=payload.template_id)
    except (ValueError, LookupError) as exc:
        db.rollback()
        raise _error(exc) from exc
    if payload.schedule:
        # Creating already-scheduled (approved) posts is the sensitive
        # step; an unscheduled plan is ordinary content editing.
        _audit(db, owner_id=owner_id, actor_id=user.id,
               event_type="series_scheduled", series_id=series.id)
        db.commit()
    return {"ok": True, "series": series_planner.series_public(db, series)}


@router.get("/{series_id}")
def get_series(series_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    return {"series": series_planner.series_public(db, _owned(db, owner_id, series_id))}


@router.post("/{series_id}/apply-template")
def apply_template(series_id: int, payload: ApplyTemplateRequest,
                   request: Request, db: Session = Depends(get_db)) -> dict:
    """Apply a preset structure to a planned (unscheduled) series;
    written bodies are preserved by part number."""
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    series = _owned(db, owner_id, series_id)
    _audit(db, owner_id=owner_id, actor_id=user.id,
           event_type="series_template_applied", series_id=series.id,
           extra=f" template={payload.template_id}")
    try:
        result = series_planner.apply_series_template(
            db, series=series, template_id=payload.template_id)
    except (ValueError, LookupError) as exc:
        db.rollback()
        raise _error(exc) from exc
    return {"ok": True, **result}


@router.post("/{series_id}/schedule")
def schedule_series(series_id: int, payload: ScheduleRequest, request: Request,
                    db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    series = _owned(db, owner_id, series_id)
    if payload.agent_id is not None:
        series.agent_id = payload.agent_id
    if payload.page_id is not None:
        series.page_id = payload.page_id
    _audit(db, owner_id=owner_id, actor_id=user.id,
           event_type="series_scheduled", series_id=series.id)
    try:
        result = series_planner.schedule_series(
            db, user_id=owner_id, series=series,
            start_at=payload.start_at, cadence_hours=payload.cadence_hours)
    except (ValueError, LookupError) as exc:
        db.rollback()
        raise _error(exc) from exc
    return {"ok": True, **result}


@router.post("/{series_id}/schedule-preview")
def schedule_preview(series_id: int, payload: ScheduleRequest,
                     request: Request,
                     db: Session = Depends(get_db)) -> dict:
    """Dry-run scheduling (wave 32): planned part times + queue
    conflicts, zero writes. Same planner math as /schedule, so the
    preview is what applying would do. No audit row: nothing changed.
    """
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    series = _owned(db, owner_id, series_id)
    # Preview with the would-be agent/Page without persisting them.
    agent_id, page_id = series.agent_id, series.page_id
    if payload.agent_id is not None:
        series.agent_id = payload.agent_id
    if payload.page_id is not None:
        series.page_id = payload.page_id
    try:
        result = series_planner.preview_schedule_series(
            db, user_id=owner_id, series=series,
            start_at=payload.start_at, cadence_hours=payload.cadence_hours)
    except (ValueError, LookupError) as exc:
        db.rollback()
        raise _error(exc) from exc
    finally:
        series.agent_id, series.page_id = agent_id, page_id
        db.expunge(series)
    return {"ok": True, **result}


@router.patch("/{series_id}/parts/{part_number}")
def patch_part(series_id: int, part_number: int, payload: PartPatch,
               request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    series = _owned(db, owner_id, series_id)
    try:
        public = series_planner.update_part(
            db, user_id=owner_id, series=series, part_number=part_number,
            title=payload.title, body=payload.body)
    except (ValueError, LookupError) as exc:
        db.rollback()
        raise _error(exc) from exc
    return {"ok": True, "series": public}


@router.post("/{series_id}/cancel")
def cancel_series(series_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    series = _owned(db, owner_id, series_id)
    _audit(db, owner_id=owner_id, actor_id=user.id,
           event_type="series_canceled", series_id=series.id)
    return {"ok": True, **series_planner.cancel_series(db, series=series)}


@router.delete("/{series_id}")
def delete_series(series_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    series = _owned(db, owner_id, series_id)
    _audit(db, owner_id=owner_id, actor_id=user.id,
           event_type="series_deleted", series_id=series.id)
    return series_planner.delete_series(db, series=series)
