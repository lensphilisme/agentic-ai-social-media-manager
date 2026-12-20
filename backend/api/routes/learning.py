"""Learning-loop API (P3) — prefix ``/learning`` (added by the coordinator
in ``backend/api/router.py``; this module only defines the router).

Read-only access to persisted Opus-style virality sub-scores. Every
response carries the label ``"ranking signal, not a prediction"``:
sub-scores rank drafts/clips for review, they never predict virality
and never gate publishing — the judge threshold (60) stays the ONLY
publish gate. See ``backend/orchestrator/subscores.py`` for the mapping
and the Opus accuracy limits.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from backend.db.session import get_db
from backend.models.agent import Agent
from backend.models.sub_score import SubScore, subscore_to_dict
from backend.orchestrator.subscores import SUBSCORE_LABEL
from backend.security.auth import require_user
from backend.security.roles import effective_owner_id

router = APIRouter()


def _owned_agent_ids(db: Session, user_id: int) -> list[int]:
    return [row[0] for row in db.query(Agent.id).filter(Agent.user_id == user_id).all()]


@router.get("/subscores")
def list_subscores(
    request: Request,
    subject_type: str = Query("draft"),
    subject_id: int = Query(...),
    db: Session = Depends(get_db),
) -> dict:
    """Stored sub-score rows for one subject (draft or clip).

    Rows are scoped to the caller's own agents: a persisted row always
    carries the agent that produced it, so other users' rows are never
    returned.
    """
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    rows = (
        db.query(SubScore)
        .filter(SubScore.subject_type == subject_type)
        .filter(SubScore.subject_id == subject_id)
        .filter(SubScore.agent_id.in_(_owned_agent_ids(db, owner_id)))
        .order_by(SubScore.created_at.desc(), SubScore.id.desc())
        .all()
    )
    return {
        "label": SUBSCORE_LABEL,
        "subject_type": subject_type,
        "subject_id": subject_id,
        "subscores": [subscore_to_dict(r) for r in rows],
    }


@router.get("/subscores/latest")
def latest_subscores(
    request: Request,
    agent_id: int = Query(...),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict:
    """Most recent sub-score rows for one of the caller's agents."""
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = db.get(Agent, agent_id)
    if agent is None or agent.user_id != owner_id:
        raise HTTPException(status_code=404, detail="Agent not found")
    rows = (
        db.query(SubScore)
        .filter(SubScore.agent_id == agent_id)
        .order_by(SubScore.created_at.desc(), SubScore.id.desc())
        .limit(limit)
        .all()
    )
    return {
        "label": SUBSCORE_LABEL,
        "agent_id": agent_id,
        "subscores": [subscore_to_dict(r) for r in rows],
    }
