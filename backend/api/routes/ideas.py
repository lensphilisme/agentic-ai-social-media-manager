"""Wave 4 content ideas board API (prefix ``/ideas``).

Capture text/link/voice-note-transcript ideas (RSS and viral-bank saves
land here too via source_type), tag/niche them, convert to a draft post,
carousel draft, or topic, and archive. Tenant-scoped: another user's
idea/agent is a 404.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import Field
from sqlalchemy.orm import Session

from backend import wave4
from backend.db.session import get_db
from backend.errors import safe_error_message
from backend.security.auth import require_user
from backend.security.roles import effective_owner_id
from backend.validation import StrictBaseModel, unwrap_query_default

router = APIRouter()


def _error(exc: Exception) -> HTTPException:
    if isinstance(exc, LookupError):
        return HTTPException(status_code=404, detail=str(exc) or "Not found")
    return HTTPException(status_code=400, detail=safe_error_message(
        exc, "That idea could not be saved. Check the details and try again."))


def _owned(db: Session, user_id: int, idea_id: int):
    idea = wave4.owned_idea(db, user_id=user_id, idea_id=idea_id)
    if idea is None:
        raise HTTPException(status_code=404, detail="Idea not found")
    return idea


class IdeaRequest(StrictBaseModel):
    title: str = Field(default="", max_length=300)
    body: str = Field(default="", max_length=10000)
    source_type: str = Field(default="text", max_length=32)
    source_url: str | None = Field(default=None, max_length=2000)
    transcript: str = Field(default="", max_length=20000)
    tags: list[str] = Field(default_factory=list, max_length=20)
    niche: str = Field(default="", max_length=128)
    agent_id: int | None = None


class IdeaPatch(StrictBaseModel):
    title: str | None = Field(default=None, max_length=300)
    body: str | None = Field(default=None, max_length=10000)
    transcript: str | None = Field(default=None, max_length=20000)
    tags: list[str] | None = Field(default=None, max_length=20)
    niche: str | None = Field(default=None, max_length=128)
    source_url: str | None = Field(default=None, max_length=2000)
    agent_id: int | None = None
    status: str | None = Field(default=None, max_length=32)


class ConvertRequest(StrictBaseModel):
    kind: str = Field(max_length=32)  # draft_post | carousel | topic
    agent_id: int | None = None


@router.get("")
def list_ideas(request: Request,
               status: str = Query(default="active", max_length=32),
               tag: str = Query(default="", max_length=64),
               niche: str = Query(default="", max_length=128),
               q: str = Query(default="", max_length=200),
               limit: int = Query(default=100, ge=1, le=200),
               db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    status, tag, niche, q, limit = (unwrap_query_default(v) for v in (status, tag, niche, q, limit))
    try:
        rows = wave4.list_ideas(db, user_id=owner_id, status=status or "active",
                                tag=tag or "", niche=niche or "", q=q or "", limit=limit)
    except ValueError as exc:
        raise _error(exc) from exc
    ideas = [wave4.idea_public(r) for r in rows]
    return {"ideas": ideas,
            "tags": sorted({t for i in ideas for t in i["tags"]}, key=str.lower),
            "niches": sorted({i["niche"] for i in ideas if i["niche"]}, key=str.lower)}


@router.post("")
def create_idea(payload: IdeaRequest, request: Request,
                db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    try:
        row = wave4.create_idea(db, user_id=owner_id, **payload.model_dump())
    except (ValueError, LookupError) as exc:
        raise _error(exc) from exc
    return {"ok": True, "idea": wave4.idea_public(row)}


@router.patch("/{idea_id}")
def patch_idea(idea_id: int, payload: IdeaPatch, request: Request,
               db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    idea = _owned(db, owner_id, idea_id)
    try:
        row = wave4.update_idea(db, user_id=owner_id, idea=idea,
                                fields=payload.model_dump(exclude_unset=True))
    except (ValueError, LookupError) as exc:
        db.rollback()
        raise _error(exc) from exc
    return {"ok": True, "idea": wave4.idea_public(row)}


@router.delete("/{idea_id}")
def delete_idea(idea_id: int, request: Request,
                db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    idea = _owned(db, owner_id, idea_id)
    db.delete(idea)
    db.commit()
    return {"ok": True}


@router.post("/{idea_id}/archive")
def archive_idea(idea_id: int, request: Request,
                 db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    idea = _owned(db, owner_id, idea_id)
    row = wave4.update_idea(db, user_id=owner_id, idea=idea, fields={"status": "archived"})
    return {"ok": True, "idea": wave4.idea_public(row)}


@router.post("/{idea_id}/convert")
def convert_idea(idea_id: int, payload: ConvertRequest, request: Request,
                 db: Session = Depends(get_db)) -> dict:
    """Convert to draft post / carousel draft / topic for an owned agent."""
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    idea = _owned(db, owner_id, idea_id)
    try:
        return wave4.convert_idea(db, user_id=owner_id, idea=idea,
                                  kind=payload.kind, agent_id=payload.agent_id)
    except (ValueError, LookupError) as exc:
        db.rollback()
        raise _error(exc) from exc
