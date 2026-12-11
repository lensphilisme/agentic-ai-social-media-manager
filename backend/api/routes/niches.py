"""Niche bank API (P4).

Router prefix (``/niches``) is added in ``backend/api/router.py``.

- GET ``/niches`` — all bank niches (+ global defaults), optional
  ``?q=`` search over id/name/description.
- GET ``/niches/{niche_id}`` — one niche, with its effective pacing
  (``get_pacing``: the stored row, or the global defaults when the
  niche has no pacing row). 404 for an unknown id.

Auth: ``require_user`` on every handler, same pattern as the pacing
routes. These endpoints only read the bank and seed missing pacing
rows from it — they never publish and never touch the approval
setting. A niche is a choice the user makes at creation; nothing
here auto-assigns one.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from backend.db.session import get_db
from backend.niches.bank import (
    ensure_bank_pacing,
    get_niche,
    load_bank,
    search_bank,
)
from backend.orchestrator.pacing import GLOBAL_DEFAULTS, get_pacing, seed_pacing_table
from backend.security.auth import require_user

router = APIRouter()


@router.get("")
def list_niches(
    request: Request,
    q: str | None = Query(default=None, max_length=100),
    db: Session = Depends(get_db),
) -> dict:
    require_user(request)
    # The pacing table is what get_pacing reads: make sure the 9 P3
    # seeds and any non-default bank niche have a row, so the pacing
    # a creation form shows is the pacing the agent actually gets.
    seed_pacing_table(db)
    ensure_bank_pacing(db)
    return {
        "defaults": dict(GLOBAL_DEFAULTS),
        "count": len(search_bank(q)),
        "niches": search_bank(q),
    }


@router.get("/{niche_id}")
def get_one_niche(
    niche_id: str, request: Request, db: Session = Depends(get_db)
) -> dict:
    require_user(request)
    row = get_niche(niche_id)
    if row is None:
        raise HTTPException(404, f"Unknown niche {niche_id!r}")
    seed_pacing_table(db)
    ensure_bank_pacing(db)
    return {**row, "pacing": get_pacing(db, row["id"])}
