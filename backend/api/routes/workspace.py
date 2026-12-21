"""Wave 3D workspace API: hashtag/SEO suggestions, viral-bank browsing,
onboarding progress, and export/import.

Prefix ``/workspace`` is added in ``backend/api/router.py``. Every handler
is tenant-scoped: the signed-in user comes from the session, agents must
belong to that user (404 otherwise), and exports never contain tokens.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import Field
from sqlalchemy.orm import Session

from backend.db.session import get_db
from backend.errors import safe_error_message
from backend.models.agent import Agent
from backend.security.auth import require_user
from backend.security.roles import effective_owner_id, effective_owner_user
from backend.validation import StrictBaseModel, unwrap_query_default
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


class HashtagSuggestRequest(StrictBaseModel):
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
    owner_id = effective_owner_id(request, user.id)
    agent = _owned_agent(db, payload.agent_id, owner_id) \
        if payload.agent_id is not None else None
    try:
        return features.suggest_hashtags(
            agent=agent, caption=payload.caption, platform=payload.platform,
            niche_id=payload.niche, use_ai=payload.use_ai)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(
            exc, "That request could not be completed. Check the details and try again.")) from exc


class CaptionABRequest(StrictBaseModel):
    caption: str = Field(default="", max_length=10000)
    topic: str | None = Field(default=None, max_length=300)
    agent_id: int | None = None
    language: str | None = Field(default=None, max_length=16)


@router.post("/caption-ab")
def caption_ab(payload: CaptionABRequest, request: Request,
               db: Session = Depends(get_db)) -> dict:
    """Caption A/B (wave 6): structural variants of the draft caption
    (author's words only, no AI call), each scored by the self-judge
    and ranked. With ``agent_id`` the agent must belong to the caller
    and its guardrails apply to every variant."""
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = _owned_agent(db, payload.agent_id, owner_id) \
        if payload.agent_id is not None else None
    from backend.caption_ab import compare_caption_variants

    try:
        return compare_caption_variants(
            payload.caption, topic=payload.topic,
            guardrails=dict(agent.guardrails or {}) if agent else {},
            language=payload.language, agent=agent)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(
            exc, "That caption could not be compared.")) from exc


class CaptionABAutoApplyRequest(StrictBaseModel):
    agent_id: int
    caption: str | None = Field(default=None, max_length=10000)
    post_id: int | None = None
    topic: str | None = Field(default=None, max_length=300)


@router.post("/caption-ab/auto-apply")
def caption_ab_auto_apply(payload: CaptionABAutoApplyRequest, request: Request,
                          db: Session = Depends(get_db)) -> dict:
    """Caption A/B auto-apply (wave 7): opt-in per agent via the
    ``caption_ab_auto_apply`` guardrail, default OFF. When on, the
    judge+hook winner replaces the Studio caption text (or a
    draft/scheduled post's content) and the decision is audited in
    the agent action log; repeat calls are idempotent."""
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = _owned_agent(db, payload.agent_id, owner_id)
    post = None
    if payload.post_id is not None:
        from backend.models.post import Post

        post = (db.query(Post).join(Agent, Post.agent_id == Agent.id)
                .filter(Post.id == payload.post_id, Agent.user_id == owner_id)
                .first())
        if post is None:
            raise HTTPException(status_code=404, detail="Post not found")
    from backend.caption_ab import auto_apply_caption_ab

    try:
        return auto_apply_caption_ab(
            db, agent=agent,
            caption=None if post is not None else payload.caption,
            post=post, topic=payload.topic, actor=user.id)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=safe_error_message(
            exc, "That caption could not be auto-applied.")) from exc


class CaptionABOptInRequest(StrictBaseModel):
    agent_id: int
    enabled: bool


@router.patch("/caption-ab/auto-apply/opt-in")
def caption_ab_opt_in(payload: CaptionABOptInRequest, request: Request,
                      db: Session = Depends(get_db)) -> dict:
    """Turn caption A/B auto-apply on/off for one owned agent."""
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = _owned_agent(db, payload.agent_id, owner_id)
    from backend.caption_ab import set_caption_ab_auto_apply

    return set_caption_ab_auto_apply(db, agent=agent, enabled=payload.enabled,
                                     actor=user.id)


@router.get("/hooks")
def list_hooks(request: Request,
               q: str = Query(default="", max_length=200),
               pattern: str = Query(default="", max_length=64),
               category: str = Query(default="", max_length=64),
               format: str = Query(default="", max_length=64),
               platform: str = Query(default="", max_length=32),
               limit: int = Query(default=24, ge=1, le=60),
               offset: int = Query(default=0, ge=0, le=100000)) -> dict:
    """Hook library (wave 7): viral-bank opening lines as patterns.

    Each item carries the creator credit/source for study plus an
    editable fill-in template — insert uses the template, never the
    creator's line verbatim."""
    require_user(request)
    q, pattern, category, format, platform = (
        unwrap_query_default(v) for v in (q, pattern, category, format, platform))
    limit, offset = unwrap_query_default(limit), unwrap_query_default(offset)
    from backend.hook_library import search_hooks

    try:
        return search_hooks(q=q or "", pattern=pattern or "",
                            category=category or "", format=format or "",
                            platform=platform or "", limit=limit, offset=offset)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=safe_error_message(
            exc, "The hook library is unavailable right now.")) from exc


class HookInsertRequest(StrictBaseModel):
    entry_id: str = Field(min_length=8, max_length=64)
    current_text: str = Field(default="", max_length=20000)
    target: str = Field(default="caption", max_length=16)


@router.post("/hooks/insert")
def insert_hook(payload: HookInsertRequest, request: Request) -> dict:
    """Insert a hook pattern template into a caption, reel script, or
    agent instructions (wizard). Returns the new text plus the
    creator credit; inserting twice does not duplicate."""
    require_user(request)
    from backend.hook_library import find_hook, insert_hook as apply_insert

    try:
        hook = find_hook(payload.entry_id)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=safe_error_message(
            exc, "The hook library is unavailable right now.")) from exc
    if hook is None:
        raise HTTPException(status_code=404, detail="Hook not found")
    try:
        result = apply_insert(payload.current_text, hook, target=payload.target)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(
            exc, "That hook could not be inserted.")) from exc
    return {"ok": True, "hook": hook, **result}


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


class InspireRequest(StrictBaseModel):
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
    owner_id = effective_owner_id(request, user.id)
    agent = _owned_agent(db, payload.agent_id, owner_id)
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
    owner_id = effective_owner_id(request, user.id)
    return features.onboarding_payload(db, effective_owner_user(db, request, user))


class OnboardingPatch(StrictBaseModel):
    dismissed: bool


@router.patch("/onboarding")
def patch_onboarding(payload: OnboardingPatch, request: Request,
                     db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    return features.set_onboarding_dismissed(db, effective_owner_user(db, request, user), payload.dismissed)


@router.get("/export")
def export_data(request: Request, db: Session = Depends(get_db),
                media_offset: int | None = Query(default=None, ge=0,
                                                 le=100000)) -> dict:
    """Downloadable JSON backup: agents, pages (no tokens), posts,
    comments, capped media bytes + manifest, settings.

    Wave 10: ``?media_offset=N`` returns one chunked part (media
    packed from entry N up to the same byte cap, with
    ``media_chunk.next_offset`` for the following part) so a library
    over the cap can be downloaded and imported part by part."""
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    media_offset = unwrap_query_default(media_offset)
    return features.export_workspace(
        db, effective_owner_user(db, request, user),
        media_offset=media_offset)


class ImportRequest(StrictBaseModel):
    # The whole export object (or {"data": export}); validated in the
    # service so per-agent problems are reported, not a bare 422.
    data: dict | None = None
    schema_version: int | None = None
    agents: list | None = None
    settings: dict | None = None
    # Wave 9: these export sections must survive the request model —
    # the Backup panel spreads the whole export object into the body,
    # and pydantic would otherwise silently drop media/posts/comments.
    pages: list | None = None
    posts: list | None = None
    comments: list | None = None
    media: list | None = None
    manifest: dict | None = None
    # Wave 68: keyword_actions/topic_sources were exported (wave 18)
    # but missing here, so the Backup panel's spread-the-export import
    # silently dropped them — the wave 9 bug, two sections later.
    keyword_actions: list | None = None
    topic_sources: list | None = None
    # Wave 88: series/ideas/template prefs+styles/topics/media
    # metadata sections — same silent-drop guard as above.
    content_series: list | None = None
    content_ideas: list | None = None
    template_preferences: list | None = None
    user_template_styles: list | None = None
    topics: list | None = None
    media_pool_items: list | None = None
    media_assets: list | None = None
    restore_posts: bool = False
    duplicate_policy: str = Field(default="skip", max_length=16)


@router.post("/import")
def import_data(payload: ImportRequest, request: Request,
                db: Session = Depends(get_db)) -> dict:
    """Import agents/settings from an export file, with validation."""
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    body = payload.model_dump(exclude_none=True)
    duplicate_policy = body.pop("duplicate_policy", "skip")
    restore_posts = bool(body.pop("restore_posts", False))
    # {"data": export} wrapper: restore_posts may also ride inside it.
    if isinstance(body.get("data"), dict):
        restore_posts = restore_posts or bool(body["data"].pop("restore_posts", False))
    try:
        return features.import_workspace(
            db, effective_owner_user(db, request, user), body,
            duplicate_policy=duplicate_policy, restore_posts=restore_posts)
    except (ValueError, TypeError, RecursionError) as exc:
        # A malformed import file is a 400 with a plain message, never
        # a 500 (wave 68 fuzz: wrong-typed sections raised TypeError).
        db.rollback()
        raise HTTPException(status_code=400, detail=safe_error_message(
            exc, "That import file could not be read. Export a fresh backup and try again.")) from exc
