"""Per-niche pacing API (P3 learning loop).

Router prefix (``/pacing``) is added by the coordinator in
``backend/api/router.py`` — this module defines only the paths.

- GET ``/pacing`` — all niches + global defaults.
- GET ``/pacing/{niche}`` — one niche (defaults when no row exists).
- PUT ``/pacing/{niche}`` — manual edit; every changed field writes
  a PacingLog row with source "manual".
- GET ``/pacing/{niche}/log`` — the change log for a niche.

Auth: ``require_user`` on reads; PUT is admin-only because
NichePacing rows are global (shared across tenants). Pacing is rank/tune only: these endpoints
never publish and never touch the approval setting.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from pydantic import Field
from backend.validation import StrictBaseModel
from sqlalchemy.orm import Session

from backend.captions.ass_templates import TEMPLATES
from backend.db.session import get_db
from backend.models.niche_pacing import NichePacing
from backend.models.pacing_log import PacingLog
from backend.orchestrator.carousel_hooks import HOOK_FORMULAS
from backend.orchestrator.pacing import (
    BOUNDS,
    GLOBAL_DEFAULTS,
    get_pacing,
    seed_pacing_table,
)
from backend.security.auth import require_admin, require_user

router = APIRouter()


class PacingUpdateRequest(StrictBaseModel):
    payoff_interval_s: float | None = Field(
        default=None, ge=BOUNDS["payoff_interval_s"][0], le=BOUNDS["payoff_interval_s"][1]
    )
    chapter_rhythm_s: float | None = Field(
        default=None, ge=BOUNDS["chapter_rhythm_s"][0], le=BOUNDS["chapter_rhythm_s"][1]
    )
    caption_template_key: str | None = Field(default=None, max_length=64)
    hook_style: str | None = Field(default=None, max_length=64)


def _log_change(db: Session, niche: str, field: str, old, new, reason: str) -> None:
    db.add(PacingLog(
        niche=niche, field=field,
        old_value=str(old), new_value=str(new), reason=reason,
    ))


@router.get("")
def list_pacing(request: Request, db: Session = Depends(get_db)) -> dict:
    require_user(request)
    seed_pacing_table(db)
    rows = db.query(NichePacing).order_by(NichePacing.niche).all()
    return {
        "defaults": {**GLOBAL_DEFAULTS, "niche": "general", "source": "default"},
        "niches": [get_pacing(db, row.niche) for row in rows],
    }


@router.get("/{niche}")
def get_one_pacing(niche: str, request: Request, db: Session = Depends(get_db)) -> dict:
    require_user(request)
    return get_pacing(db, niche)


@router.put("/{niche}")
def update_pacing(
    niche: str, payload: PacingUpdateRequest,
    request: Request, db: Session = Depends(get_db),
) -> dict:
    # NichePacing rows are global (one per niche, shared by every
    # tenant), so writes are admin-only; reads stay member-visible.
    require_admin(request)
    key = (niche or "").strip().lower() or "general"
    if payload.caption_template_key is not None and payload.caption_template_key not in TEMPLATES:
        from fastapi import HTTPException

        raise HTTPException(
            422,
            f"Unknown caption template {payload.caption_template_key!r}. "
            f"Available: {', '.join(sorted(TEMPLATES))}",
        )
    if payload.hook_style is not None and payload.hook_style not in HOOK_FORMULAS:
        from fastapi import HTTPException

        raise HTTPException(
            422,
            f"Unknown hook style {payload.hook_style!r}. "
            f"Available: {', '.join(sorted(HOOK_FORMULAS))}",
        )
    row = db.query(NichePacing).filter(NichePacing.niche == key).one_or_none()
    if row is None:
        seed_pacing_table(db)
        row = db.query(NichePacing).filter(NichePacing.niche == key).one_or_none()
    if row is None:
        row = NichePacing(niche=key, **GLOBAL_DEFAULTS, source="manual")
        db.add(row)
        db.flush()
    changes: dict[str, dict] = {}
    for field in ("payoff_interval_s", "chapter_rhythm_s", "caption_template_key", "hook_style"):
        new = getattr(payload, field)
        if new is None:
            continue
        old = getattr(row, field)
        if old == new:
            continue
        _log_change(db, key, field, old, new, "manual edit via PUT /pacing/{niche}")
        setattr(row, field, new)
        changes[field] = {"old_value": old, "new_value": new}
    if changes:
        from datetime import datetime, timezone

        row.source = "manual"
        row.updated_at = datetime.now(timezone.utc)
        db.commit()
    return {**get_pacing(db, key), "changed": changes}


@router.get("/{niche}/log")
def pacing_log(
    niche: str, request: Request,
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> dict:
    require_user(request)
    key = (niche or "").strip().lower() or "general"
    rows = (
        db.query(PacingLog)
        .filter(PacingLog.niche == key)
        .order_by(PacingLog.id.desc())
        .limit(limit)
        .all()
    )
    return {
        "niche": key,
        "log": [
            {
                "id": r.id, "field": r.field,
                "old_value": r.old_value, "new_value": r.new_value,
                "reason": r.reason,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }
