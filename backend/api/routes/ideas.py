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


def _duplicate_of(db: Session, owner_id: int, *, title: str,
                  source_url: str | None) -> int | None:
    """Id of an active idea with the same link (or same title), if any."""
    from backend.models.wave4 import ContentIdea

    q = db.query(ContentIdea).filter(ContentIdea.user_id == owner_id,
                                     ContentIdea.status == "active")
    url = (source_url or "").strip()
    if url:
        hit = q.filter(ContentIdea.source_url == url).first()
        if hit is not None:
            return hit.id
    clean = (title or "").strip()
    if clean:
        hit = q.filter(ContentIdea.title == clean[:300]).first()
        if hit is not None:
            return hit.id
    return None


class BulkIdeasRequest(StrictBaseModel):
    items: list[IdeaRequest] = Field(default_factory=list, max_length=50)


class BulkIdeaActionRequest(StrictBaseModel):
    ids: list[int] = Field(default_factory=list, max_length=100)
    action: str = Field(max_length=16)  # archive|restore|delete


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
    # Wave 33: facets/counts over ALL the owner's ideas, not just this
    # page — a tag on idea #101 used to be unfilterable.
    from backend.models.wave4 import ContentIdea

    all_rows = (db.query(ContentIdea)
                .filter(ContentIdea.user_id == owner_id).limit(2000).all())
    counts: dict[str, int] = {"active": 0, "archived": 0, "converted": 0}
    for r in all_rows:
        if r.status in counts:
            counts[r.status] += 1
    counts["all"] = len(all_rows)
    return {"ideas": ideas, "counts": counts,
            "tags": sorted({t for r in all_rows for t in (r.tags or [])},
                           key=str.lower),
            "niches": sorted({r.niche for r in all_rows if r.niche},
                             key=str.lower)}


@router.post("")
def create_idea(payload: IdeaRequest, request: Request,
                db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    duplicate_of = _duplicate_of(db, owner_id, title=payload.title,
                                 source_url=payload.source_url)
    try:
        row = wave4.create_idea(db, user_id=owner_id, **payload.model_dump())
    except (ValueError, LookupError) as exc:
        raise _error(exc) from exc
    return {"ok": True, "idea": wave4.idea_public(row),
            "duplicate_of": duplicate_of}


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


@router.post("/bulk")
def bulk_create_ideas(payload: BulkIdeasRequest, request: Request,
                      db: Session = Depends(get_db)) -> dict:
    """Import many ideas at once (paste-a-list / save-selected).

    Import semantics: an active idea with the same link or title is a
    reported duplicate, never a second copy; one bad item never blocks
    the rest.
    """
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    results, created, duplicates, errors = [], 0, 0, 0
    for item in payload.items:
        dup = _duplicate_of(db, owner_id, title=item.title,
                            source_url=item.source_url)
        if dup is not None:
            duplicates += 1
            results.append({"title": item.title, "status": "duplicate",
                            "idea_id": dup})
            continue
        try:
            row = wave4.create_idea(db, user_id=owner_id,
                                    **item.model_dump())
        except (ValueError, LookupError) as exc:
            db.rollback()
            errors += 1
            results.append({"title": item.title, "status": "error",
                            "error": str(_error(exc).detail)})
            continue
        created += 1
        results.append({"title": row.title, "status": "created",
                        "idea_id": row.id})
    return {"ok": errors == 0, "created": created,
            "duplicates": duplicates, "errors": errors, "results": results}


@router.post("/bulk-action")
def bulk_idea_action(payload: BulkIdeaActionRequest, request: Request,
                     db: Session = Depends(get_db)) -> dict:
    """Archive/restore/delete many ideas; foreign ids report not-found."""
    if payload.action not in ("archive", "restore", "delete"):
        raise HTTPException(status_code=400,
                            detail="action must be archive, restore, or delete")
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    ids = list(dict.fromkeys(int(i) for i in payload.ids if int(i) > 0))[:100]
    results = []
    for idea_id in ids:
        idea = wave4.owned_idea(db, user_id=owner_id, idea_id=idea_id)
        if idea is None:
            results.append({"idea_id": idea_id, "ok": False,
                            "error": "Idea not found"})
            continue
        if payload.action == "delete":
            db.delete(idea)
            db.commit()
        else:
            wave4.update_idea(
                db, user_id=owner_id, idea=idea,
                fields={"status": "archived" if payload.action == "archive"
                        else "active"})
        results.append({"idea_id": idea_id, "ok": True})
    failed = sum(1 for r in results if not r["ok"])
    return {"ok": failed == 0, "action": payload.action,
            "succeeded": len(results) - failed, "failed": failed,
            "results": results}
