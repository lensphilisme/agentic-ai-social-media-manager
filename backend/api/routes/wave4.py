"""Wave 4 routes: global search, agent health, evergreen recycling.

All owner-scoped to the signed-in user (explicit filters in the
service layer + tenant session scoping). Pause/resume/run-now reuse
the existing agent endpoints (PATCH /agents/{id}, POST
/agents/{id}/run-cycle) — no duplicate controls here.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import Field
from backend.validation import StrictBaseModel
from sqlalchemy.orm import Session

from backend.agent_health import agent_health
from backend.db.session import get_db
from backend.evergreen import evergreen_status, next_eligible_at, recycle_due_evergreen
from backend.global_search import global_search
from backend.models.agent import Agent
from backend.models.post import Post
from backend.security.auth import require_user
from backend.security.roles import effective_owner_id

search_router = APIRouter()
health_router = APIRouter()
evergreen_router = APIRouter()


@search_router.get("")
def search(request: Request, q: str = Query("", max_length=120),
           limit_per_group: int = Query(6, ge=1, le=20),
           db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    return global_search(db, user_id=owner_id, query=q,
                         limit_per_group=limit_per_group)


@health_router.get("")
def health(request: Request, summary: bool = False,
           quota_only: bool = False,
           db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    return agent_health(db, user_id=owner_id, summary=summary,
                        quota_only=quota_only)


class EvergreenUpdateRequest(StrictBaseModel):
    evergreen: bool
    cooldown_days: int = Field(default=30, ge=1, le=365)
    max_recycles: int = Field(default=6, ge=0, le=100)
    vary_caption: bool = False


def _evergreen_item(post: Post, agent_name: str, now: datetime) -> dict:
    eligible = next_eligible_at(post)
    # Wave 32 remix preview: the deterministic formula variation the
    # next recycle falls back to when AI variation is on but returns
    # an identical/failed caption. Previewing it is free (no AI call)
    # and honest: labelled as the fallback, not the AI rewrite.
    remix_preview = None
    if post.evergreen and post.evergreen_vary_caption:
        from backend.wave5_features import remix_evergreen_content

        remix_preview = remix_evergreen_content(
            post.content or "",
            recycle_number=int(post.evergreen_recycle_count or 0) + 1)[:500]
    return {
        "post_id": int(post.id),
        "agent_id": int(post.agent_id),
        "agent_name": agent_name,
        "page_id": int(post.page_id),
        # Bounded preview: the panel clamps to a few lines, a list of
        # 150 full captions is megabytes for nothing.
        "content": (post.content or "")[:500],
        "content_truncated": len(post.content or "") > 500,
        "remix_preview": remix_preview,
        "post_status": post.post_status,
        "published_time": (post.published_time.isoformat()
                           if post.published_time else None),
        "evergreen": bool(post.evergreen),
        "cooldown_days": int(post.evergreen_cooldown_days or 30),
        "max_recycles": int(post.evergreen_max_recycles or 0),
        "recycle_count": int(post.evergreen_recycle_count or 0),
        "vary_caption": bool(post.evergreen_vary_caption),
        "last_recycled_at": (post.evergreen_last_recycled_at.isoformat()
                             if post.evergreen_last_recycled_at else None),
        "next_eligible_at": eligible.isoformat() if eligible else None,
        "status": evergreen_status(post, now=now),
        "href": f"/studio?post={post.id}",
    }


@evergreen_router.get("")
def list_evergreen(request: Request, db: Session = Depends(get_db)) -> dict:
    """Evergreen posts + recent published candidates to mark."""
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    now = datetime.now(timezone.utc)
    base = (
        db.query(Post, Agent.name)
        .join(Agent, Agent.id == Post.agent_id)
        .filter(Agent.user_id == owner_id, Post.post_status == "published")
    )
    marked = (base.filter(Post.evergreen.is_(True))
              .order_by(Post.id.desc()).limit(100).all())
    candidates = (base.filter(Post.evergreen.is_(False))
                  .order_by(Post.id.desc()).limit(50).all())
    pending_variants = {}
    if marked:
        rows = (
            db.query(Post)
            .filter(Post.evergreen_source_id.in_([p.id for p, _ in marked]),
                    Post.post_status.in_(("draft", "scheduled", "queued")))
            .order_by(Post.id.desc()).all()
        )
        for row in rows:
            pending_variants.setdefault(int(row.evergreen_source_id), row)
    items = []
    for post, agent_name in marked:
        item = _evergreen_item(post, agent_name, now)
        variant = pending_variants.get(int(post.id))
        item["pending_variant"] = (
            {"post_id": int(variant.id), "post_status": variant.post_status,
             "scheduled_time": (variant.scheduled_time.isoformat()
                                if variant.scheduled_time else None)}
            if variant else None
        )
        items.append(item)
    return {
        "items": items,
        "candidates": [_evergreen_item(p, name, now) for p, name in candidates],
    }


@evergreen_router.patch("/posts/{post_id}")
def update_evergreen(post_id: int, payload: EvergreenUpdateRequest,
                     request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    row = (
        db.query(Post, Agent.name)
        .join(Agent, Agent.id == Post.agent_id)
        .filter(Post.id == post_id, Agent.user_id == owner_id)
        .first()
    )
    if row is None:
        raise HTTPException(404, "Post not found")
    post, agent_name = row
    if payload.evergreen and post.post_status != "published":
        raise HTTPException(
            400, "Only a published post can be marked evergreen.")
    # Direct field update: the generic post editor refuses published
    # posts (platform_post_id guard), and evergreen flags must not
    # touch content/status — so they get their own narrow write.
    post.evergreen = bool(payload.evergreen)
    post.evergreen_cooldown_days = int(payload.cooldown_days)
    post.evergreen_max_recycles = int(payload.max_recycles)
    post.evergreen_vary_caption = bool(payload.vary_caption)
    db.commit()
    db.refresh(post)
    return _evergreen_item(post, agent_name, datetime.now(timezone.utc))


class EvergreenBulkRequest(StrictBaseModel):
    ids: list[int] = Field(min_length=1, max_length=50)
    evergreen: bool
    cooldown_days: int = Field(default=30, ge=1, le=365)
    max_recycles: int = Field(default=6, ge=0, le=100)
    vary_caption: bool = False


@evergreen_router.post("/bulk")
def bulk_evergreen(payload: EvergreenBulkRequest, request: Request,
                   db: Session = Depends(get_db)) -> dict:
    """Mark/unmark many posts evergreen in one request (wave 32).

    Per-item results like /posts/bulk: a foreign or unpublished post
    in the selection never blocks the rest, and is reported exactly
    like a missing one. Settings apply to every marked post.
    """
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    if any(not isinstance(i, int) or isinstance(i, bool) or i <= 0
           for i in payload.ids):
        raise HTTPException(422, "Post ids must be positive integers")
    ids = list(dict.fromkeys(payload.ids))
    owned = {
        int(post.id): post
        for post in db.query(Post).join(Agent, Agent.id == Post.agent_id)
        .filter(Post.id.in_(ids), Agent.user_id == owner_id).all()
    }
    results = []
    for post_id in ids:
        post = owned.get(post_id)
        if post is None:
            results.append({"id": post_id, "ok": False,
                            "error": "Post not found"})
            continue
        if payload.evergreen and post.post_status != "published":
            results.append({"id": post_id, "ok": False,
                            "error": "Only a published post can be marked evergreen."})
            continue
        post.evergreen = bool(payload.evergreen)
        post.evergreen_cooldown_days = int(payload.cooldown_days)
        post.evergreen_max_recycles = int(payload.max_recycles)
        post.evergreen_vary_caption = bool(payload.vary_caption)
        results.append({"id": post_id, "ok": True,
                        "evergreen": bool(payload.evergreen)})
    db.commit()
    succeeded = sum(1 for r in results if r["ok"])
    return {"results": results, "succeeded": succeeded,
            "failed": len(results) - succeeded}


@evergreen_router.post("/run")
def run_evergreen(request: Request, db: Session = Depends(get_db)) -> dict:
    """Recycle due evergreen posts for the signed-in user now.

    The scheduler tick does this automatically; this is the manual
    one-click equivalent (same dedupe/cap/cooldown rules)."""
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    return recycle_due_evergreen(db, user_id=owner_id)
