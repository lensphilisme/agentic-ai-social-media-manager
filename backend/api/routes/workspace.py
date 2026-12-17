"""Wave 3D workspace API: hashtag/SEO suggestions, viral-bank browsing,
onboarding progress, and export/import.

Prefix ``/workspace`` is added in ``backend/api/router.py``. Every handler
is tenant-scoped: the signed-in user comes from the session, agents must
belong to that user (404 otherwise), and exports never contain tokens.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.db.session import get_db
from backend.errors import safe_error_message
from backend.models.agent import Agent
from backend.security.auth import require_user
from backend.validation import unwrap_query_default
from backend import workspace_features as features

router = APIRouter()


def _owned_agent(db: Session, agent_id: int, user_id: int) -> Agent:
    agent = (
        db.query(Agent)
        .filter(Agent.id == agent_id, Agent.user_id == user_id)
        .first()
    )
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent


class HashtagSuggestRequest(BaseModel):
    caption: str = Field(default="", max_length=10000)
    platform: str = Field(default="facebook", max_length=32)
    agent_id: int | None = None
    niche: str | None = Field(default=None, max_length=128)
    use_ai: bool = True


@router.post("/hashtags/suggest")
def suggest_hashtags(payload: HashtagSuggestRequest, request: Request,
                     db: Session = Depends(get_db)) -> dict:
    """AI + niche-bank hashtag/SEO suggestions for a Studio caption."""
    user = require_user(request)
    agent = _owned_agent(db, payload.agent_id, user.id) \
        if payload.agent_id is not None else None
    try:
        return features.suggest_hashtags(
            agent=agent, caption=payload.caption, platform=payload.platform,
            niche_id=payload.niche, use_ai=payload.use_ai)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(
            exc, "That request could not be completed. Check the details and try again.")) from exc


@router.get("/viral-bank")
def list_viral_bank(request: Request,
                    q: str = Query(default="", max_length=200),
                    platform: str = Query(default="", max_length=32),
                    category: str = Query(default="", max_length=64),
                    format: str = Query(default="", max_length=64),
                    limit: int = Query(default=24, ge=1, le=60),
                    offset: int = Query(default=0, ge=0, le=100000)) -> dict:
    """Browse/search the existing viral/competitor bank (read-only)."""
    require_user(request)
    q, platform, category, format = (
        unwrap_query_default(v) for v in (q, platform, category, format))
    limit, offset = unwrap_query_default(limit), unwrap_query_default(offset)
    try:
        return features.search_viral_bank(
            q=q or "", platform=platform or "", category=category or "",
            format=format or "", limit=limit, offset=offset)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=safe_error_message(
            exc, "The viral bank is unavailable right now.")) from exc


class InspireRequest(BaseModel):
    entry_id: str = Field(min_length=8, max_length=64)
    agent_id: int


@router.post("/viral-bank/inspire")
def inspire_from_viral(payload: InspireRequest, request: Request,
                       db: Session = Depends(get_db)) -> dict:
    """Use a bank entry as inspiration: creates a draft topic for the agent.

    The topic brief keeps the creator credit + source URL and explicitly
    forbids copying; the original title/hook never carry over.
    """
    user = require_user(request)
    agent = _owned_agent(db, payload.agent_id, user.id)
    try:
        row = features.find_viral_entry(payload.entry_id)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=safe_error_message(
            exc, "The viral bank is unavailable right now.")) from exc
    if row is None:
        raise HTTPException(status_code=404, detail="Viral bank entry not found")
    topic, created = features.create_inspiration_topic(db, agent=agent, row=row)
    return {
        "ok": True, "created": created,
        "topic": {"id": topic.id, "agent_id": topic.agent_id,
                  "title": topic.title, "url": topic.url,
                  "status": topic.status},
        "credit": features.viral_entry_public(row)["credit"],
        "note": ("Draft topic created in Topics. Write your own version — "
                 "the credit line stays in the brief."),
    }


@router.get("/onboarding")
def get_onboarding(request: Request, db: Session = Depends(get_db)) -> dict:
    """Checklist progress computed from live data, snapshot persisted."""
    user = require_user(request)
    return features.onboarding_payload(db, user)


class OnboardingPatch(BaseModel):
    dismissed: bool


@router.patch("/onboarding")
def patch_onboarding(payload: OnboardingPatch, request: Request,
                     db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    return features.set_onboarding_dismissed(db, user, payload.dismissed)


@router.get("/export")
def export_data(request: Request, db: Session = Depends(get_db)) -> dict:
    """Downloadable JSON backup: agents, pages (no tokens), posts, settings."""
    user = require_user(request)
    return features.export_workspace(db, user)


class ImportRequest(BaseModel):
    # The whole export object (or {"data": export}); validated in the
    # service so per-agent problems are reported, not a bare 422.
    data: dict | None = None
    schema_version: int | None = None
    agents: list | None = None
    settings: dict | None = None
    duplicate_policy: str = Field(default="skip", max_length=16)


@router.post("/import")
def import_data(payload: ImportRequest, request: Request,
                db: Session = Depends(get_db)) -> dict:
    """Import agents/settings from an export file, with validation."""
    user = require_user(request)
    body = payload.model_dump(exclude_none=True)
    duplicate_policy = body.pop("duplicate_policy", "skip")
    try:
        return features.import_workspace(
            db, user, body, duplicate_policy=duplicate_policy)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=safe_error_message(
            exc, "That import file could not be read. Export a fresh backup and try again.")) from exc
