"""Phase 2 — influencer API.

An influencer IS an Agent (PHASE2.md: extend, don't duplicate). These routes
are the influencer-facing view of the Agent model: create/edit with a niche,
an Eliza-style persona, preferred templates, a schedule policy, and the
user-selected pages it feeds (many-to-many). Every route is scoped to the signed-in user's own influencers
(non-admins manage their own; another user's influencer is a 404).

Also: per-influencer runs/assets, per-influencer RSS ingest, and the
screenshot-post endpoint (first-class viral pattern: snapshot a post or a
comment, add the influencer's own caption, route only to channels that
accept image posts/stories; the caption is judge-scored).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from backend.errors import safe_error_message
from backend.validation import unwrap_query_default
from sqlalchemy.orm import Session, selectinload

from backend.api.schemas.influencer import (
    InfluencerCreateRequest,
    InfluencerResponse,
    InfluencerUpdateRequest,
    PageRef,
    PageSelectionRequest,
    ScheduleRequest,
    ScreenshotRequest,
    TemplatesRequest,
)
from backend.db.session import get_db
from backend.models.agent import Agent
from backend.models.channel_asset import ChannelAsset
from backend.models.orchestrator_run import OrchestratorRun
from backend.models.page import Page
from backend.models.post import Post
from backend.security.auth import require_user
from backend.security.roles import effective_owner_id

from backend.template_catalog import unknown_template_ids

router = APIRouter()


def _to_response(agent: Agent, db: Session) -> InfluencerResponse:
    pages = list(getattr(agent, "pages", None) or [])
    page_ids = [int(p.id) for p in pages] or ([int(agent.page_id)] if agent.page_id else [])
    return InfluencerResponse(
        id=agent.id,
        user_id=agent.user_id,
        page_id=agent.page_id,
        page_ids=page_ids,
        pages=[
            PageRef(id=int(p.id), platform=str(p.platform), page_name=p.page_name, page_id=p.page_id)
            for p in pages
        ],
        name=agent.name,
        description=agent.description or "",
        niche=getattr(agent, "niche", "") or "",
        persona=dict(getattr(agent, "persona", None) or {}),
        preferred_templates=[str(t) for t in (getattr(agent, "preferred_templates", None) or [])],
        template_colors=dict(getattr(agent, "template_colors", None) or {}),
        caption_styles=dict(getattr(agent, "caption_styles", None) or {}),
        watermark_enabled=bool(getattr(agent, "watermark_enabled", True)),
        watermark_text=str(getattr(agent, "watermark_text", None) or ""),
        watermark_position=str(getattr(agent, "watermark_position", None) or "bottom-right"),
        watermark_logo=str(getattr(agent, "watermark_logo", None) or ""),
        personality=agent.personality or "",
        tone=agent.tone or "",
        writing_style=agent.writing_style or "",
        posting_frequency=int(agent.posting_frequency or 1),
        posting_schedule=dict(agent.posting_schedule or {}),
        status=agent.status,
        instagram_crosspost_enabled=getattr(agent, "instagram_crosspost_enabled", None),
    )


def _validate_caption_styles(raw: dict | None) -> dict:
    """Validate a caption_styles payload (400 on bad keys/values).

    Keys must be "default" or a known video-template key; values must be
    valid CaptionStyleOverride dicts. Empty dicts are dropped (that is how
    a template is reset to the AI default — the key is removed).
    """
    from backend.captions.style_override import resolve_caption_styles
    from backend.video_pipeline.video_templates import VIDEO_TEMPLATES

    try:
        styles = resolve_caption_styles(raw or {})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
    unknown = [k for k in styles if k != "default" and k not in VIDEO_TEMPLATES]
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown video templates in caption_styles: {unknown} "
            f"(known: {sorted(VIDEO_TEMPLATES)} or 'default')",
        )
    return {k: v.model_dump(mode="json") for k, v in styles.items()}


def _get_owned(agent_id: int, user_id: int, db: Session) -> Agent:
    agent = db.get(Agent, agent_id)
    if not agent or agent.user_id != user_id:
        raise HTTPException(status_code=404, detail="Influencer not found")
    return agent


def _validate_pages(page_ids: list[int], user_id: int, db: Session) -> list[Page]:
    pages = db.query(Page).filter(Page.id.in_(page_ids)).all()
    found = {int(p.id) for p in pages}
    missing = [pid for pid in page_ids if int(pid) not in found]
    if missing:
        raise HTTPException(status_code=400, detail=safe_error_message(missing, "Pages not found."))
    foreign = [p.id for p in pages if p.user_id != user_id]
    if foreign:
        raise HTTPException(status_code=403, detail=safe_error_message(foreign, "Pages do not belong to user."))
    # Keep the requested order (first selected = primary page).
    by_id = {int(p.id): p for p in pages}
    return [by_id[int(pid)] for pid in page_ids]


@router.post("", response_model=InfluencerResponse)
def create_influencer(payload: InfluencerCreateRequest, request: Request, db: Session = Depends(get_db)) -> InfluencerResponse:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    if payload.user_id != owner_id:
        raise HTTPException(status_code=403, detail="user_id does not match the signed-in user")
    pages = _validate_pages(list(dict.fromkeys(payload.page_ids)), owner_id, db)
    from backend.media_engine.providers.phase2_templates import TEMPLATES

    unknown = unknown_template_ids(list(payload.preferred_templates))
    if unknown:
        raise HTTPException(status_code=400, detail=safe_error_message(unknown, "Unknown templates."))
    # P4 niche bank: the niche is the user's choice, stored verbatim
    # (bank id or custom text, empty = no niche, global defaults).
    # A bank niche gets its pacing row seeded here so get_pacing /
    # CaptionStyle.for_niche return the bank's values for this agent.
    niche = (payload.niche or "").strip()
    if niche:
        from backend.niches.bank import ensure_bank_pacing, get_niche

        if get_niche(niche) is not None:
            ensure_bank_pacing(db)
    agent = Agent(
        user_id=owner_id,
        page_id=int(pages[0].id),
        name=payload.name.strip(),
        description=payload.description or "",
        niche=niche,
        persona=dict(payload.persona or {}),
        preferred_templates=list(payload.preferred_templates or []),
        template_colors=dict(payload.template_colors or {}),
        caption_styles=_validate_caption_styles(payload.caption_styles),
        watermark_enabled=bool(payload.watermark_enabled),
        watermark_text=(payload.watermark_text or "").strip(),
        watermark_position=(payload.watermark_position or "bottom-right").strip(),
        watermark_logo=(payload.watermark_logo or "").strip(),
        personality=payload.personality or "",
        tone=payload.tone or "",
        writing_style=payload.writing_style or "",
        posting_frequency=int(payload.posting_frequency or 1),
        posting_schedule=dict(payload.posting_schedule or {}),
        status="paused",
        instagram_crosspost_enabled=bool(payload.instagram_crosspost_enabled),
    )
    agent.pages = pages
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return _to_response(agent, db)


@router.get("", response_model=list[InfluencerResponse])
def list_influencers(request: Request, db: Session = Depends(get_db)) -> list[InfluencerResponse]:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agents = (db.query(Agent).options(selectinload(Agent.pages))  # Wave 6: was N+1 lazy pages
              .filter(Agent.user_id == owner_id).order_by(Agent.id.asc()).all())
    return [_to_response(a, db) for a in agents]


@router.get("/{agent_id}", response_model=InfluencerResponse)
def get_influencer(agent_id: int, request: Request, db: Session = Depends(get_db)) -> InfluencerResponse:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    return _to_response(_get_owned(agent_id, owner_id, db), db)


@router.get("/{agent_id}/caption-styles")
def get_caption_styles(agent_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    """Effective caption styles per video template for one influencer.

    Each entry carries the AI/template default, the user's override (or
    null), and the effective style (default + override) — so the editor
    never has to re-implement the resolution. ``overridden`` marks the
    templates the user has customised; reset = PATCH the influencer with
    that key removed from ``caption_styles``.
    """
    from backend.captions.ass_templates import get_template
    from backend.captions.style_override import (
        apply_override,
        override_for_template,
        resolve_caption_styles,
    )
    from backend.video_pipeline.video_templates import VIDEO_TEMPLATES

    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = _get_owned(agent_id, owner_id, db)
    styles = resolve_caption_styles(getattr(agent, "caption_styles", None) or {})

    def _shape(tpl) -> dict:
        return {
            "font": tpl.font_name,
            "font_file": tpl.font_file,
            "size_ratio": tpl.size_ratio,
            "fill": tpl.primary,
            "highlight": tpl.accent,
            "stroke": tpl.outline,
            "stroke_width": tpl.outline_width,
            "all_caps": tpl.all_caps,
            "position": tpl.position,
        }

    entries = []
    for key, video_tpl in VIDEO_TEMPLATES.items():
        base = get_template(video_tpl.pipeline.caption_template)
        override = override_for_template(styles, key)
        overridden = bool(override is not None and not override.is_empty())
        effective = (
            apply_override(base, override) if overridden else base
        )
        entries.append({
            "key": key,
            "name": video_tpl.name,
            "caption_template": base.key,
            "default": _shape(base),
            "override": override.model_dump(mode="json") if overridden else None,
            "effective": _shape(effective),
            "overridden": overridden,
        })
    return {"influencer_id": agent.id, "templates": entries}


@router.patch("/{agent_id}", response_model=InfluencerResponse)
def update_influencer(agent_id: int, payload: InfluencerUpdateRequest, request: Request, db: Session = Depends(get_db)) -> InfluencerResponse:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = _get_owned(agent_id, owner_id, db)
    data = payload.model_dump(exclude_unset=True)
    new_pages = None
    if "page_ids" in data and data["page_ids"] is not None:
        new_pages = _validate_pages(list(dict.fromkeys(data["page_ids"])), owner_id, db)
        del data["page_ids"]
    if data.get("status") == "active":
        from backend.models.user import User
        owner = db.get(User, agent.user_id)
        effective_pages = new_pages if new_pages is not None else list(agent.pages or [])
        usable = [p for p in effective_pages if p.platform == "facebook" and not p.credential_issue_at]
        if not owner or owner.daily_text_limit <= 0 or not usable:
            raise HTTPException(400, "Complete Page connection and daily generation limits before starting")
        from backend.user_ai import provider_configured
        if not provider_configured(db, agent.user_id):
            raise HTTPException(409, "Configure a text generation provider before starting the agent (Account -> AI provider)")
    if new_pages is not None:
        agent.pages = new_pages
        agent.page_id = int(new_pages[0].id)
    if "preferred_templates" in data and data["preferred_templates"] is not None:
        from backend.media_engine.providers.phase2_templates import TEMPLATES

        unknown = unknown_template_ids(list(data["preferred_templates"]))
        if unknown:
            raise HTTPException(status_code=400, detail=safe_error_message(unknown, "Unknown templates."))
    if "caption_styles" in data and data["caption_styles"] is not None:
        data["caption_styles"] = _validate_caption_styles(data["caption_styles"])
    if "niche" in data and data["niche"]:
        # P4: a bank niche patched in gets its pacing row seeded, same
        # as at creation. A custom/empty niche needs no row (defaults).
        from backend.niches.bank import ensure_bank_pacing, get_niche

        if get_niche(str(data["niche"]).strip()) is not None:
            ensure_bank_pacing(db)
    if "status" in data and data["status"] not in {"active", "paused", "inactive"}:
        raise HTTPException(status_code=400, detail="status must be active, paused, or inactive")
    if "watermark_position" in data and data["watermark_position"] not in {
        "bottom-right", "bottom-center", "bottom-left", "top-right", "top-left",
    }:
        raise HTTPException(status_code=400, detail="watermark_position must be a corner or bottom-center")
    for key, value in data.items():
        setattr(agent, key, value)
    db.commit()
    db.refresh(agent)
    return _to_response(agent, db)


@router.delete("/{agent_id}")
def delete_influencer(agent_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = _get_owned(agent_id, owner_id, db)
    from backend.models.post import Post as _Post
    from backend.models.topic import Topic as _Topic

    if db.query(_Post).filter(_Post.agent_id == agent_id).count():
        raise HTTPException(status_code=409, detail="Influencer has posts; pause it instead of deleting")
    if db.query(_Topic).filter(_Topic.agent_id == agent_id).count():
        raise HTTPException(status_code=409, detail="Influencer has topics; remove them first or pause it")
    if db.query(OrchestratorRun).filter(OrchestratorRun.agent_id == agent_id).count():
        raise HTTPException(status_code=409, detail="Influencer has orchestrator runs; pause it instead of deleting")
    agent.pages = []
    db.query(ChannelAsset).filter(ChannelAsset.agent_id == agent_id).delete()
    db.delete(agent)
    db.commit()
    return {"ok": True, "deleted": agent_id}


@router.post("/{agent_id}/pages", response_model=InfluencerResponse)
def set_influencer_pages(agent_id: int, payload: PageSelectionRequest, request: Request, db: Session = Depends(get_db)) -> InfluencerResponse:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = _get_owned(agent_id, owner_id, db)
    pages = _validate_pages(list(dict.fromkeys(payload.page_ids)), owner_id, db)
    agent.pages = pages
    agent.page_id = int(pages[0].id)
    db.commit()
    db.refresh(agent)
    return _to_response(agent, db)


@router.post("/{agent_id}/templates", response_model=InfluencerResponse)
def set_influencer_templates(agent_id: int, payload: TemplatesRequest, request: Request, db: Session = Depends(get_db)) -> InfluencerResponse:
    from backend.media_engine.providers.phase2_templates import TEMPLATES

    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = _get_owned(agent_id, owner_id, db)
    unknown = unknown_template_ids(list(payload.preferred_templates))
    if unknown:
        raise HTTPException(status_code=400, detail=safe_error_message(unknown, "Unknown templates."))
    agent.preferred_templates = list(payload.preferred_templates)
    db.commit()
    db.refresh(agent)
    return _to_response(agent, db)


@router.post("/{agent_id}/schedule", response_model=InfluencerResponse)
def set_influencer_schedule(agent_id: int, payload: ScheduleRequest, request: Request, db: Session = Depends(get_db)) -> InfluencerResponse:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = _get_owned(agent_id, owner_id, db)
    if payload.posting_frequency is not None:
        agent.posting_frequency = int(payload.posting_frequency)
    if payload.posting_schedule is not None:
        agent.posting_schedule = dict(payload.posting_schedule)
    db.commit()
    db.refresh(agent)
    return _to_response(agent, db)


@router.get("/{agent_id}/runs")
def influencer_runs(agent_id: int, request: Request, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0, le=100000), db: Session = Depends(get_db)) -> dict:
    limit, offset = unwrap_query_default(limit), unwrap_query_default(offset)
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    _get_owned(agent_id, owner_id, db)
    rows = (
        db.query(OrchestratorRun)
        .filter(OrchestratorRun.agent_id == agent_id)
        .order_by(OrchestratorRun.id.desc())
        .offset(offset).limit(limit)
        .all()
    )
    return {
        "items": [
            {
                "id": r.id, "thread_id": r.thread_id, "status": r.status,
                "judge_score": r.judge_score, "error": r.error,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.get("/{agent_id}/assets")
def influencer_assets(agent_id: int, request: Request, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0, le=100000), db: Session = Depends(get_db)) -> dict:
    limit, offset = unwrap_query_default(limit), unwrap_query_default(offset)
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    _get_owned(agent_id, owner_id, db)
    rows = (
        db.query(ChannelAsset)
        .filter(ChannelAsset.agent_id == agent_id)
        .order_by(ChannelAsset.id.desc())
        .offset(offset).limit(limit)
        .all()
    )
    return {
        "items": [
            {
                "id": a.id, "platform": a.platform, "page_id": a.page_id,
                "form": a.form, "template_id": a.template_id,
                "media_path": a.media_path, "text": a.text,
                "series_id": a.series_id, "series_part": a.series_part,
                "series_total": a.series_total, "source": a.source,
                "source_url": a.source_url, "status": a.status,
                "post_id": a.post_id,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in rows
        ]
    }


@router.post("/{agent_id}/ingest")
def influencer_ingest(agent_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    from backend.topics.service import ingest_for_influencer

    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    _get_owned(agent_id, owner_id, db)
    try:
        return ingest_for_influencer(db=db, agent_id=agent_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc


@router.post("/{agent_id}/screenshot")
def influencer_screenshot(agent_id: int, payload: ScreenshotRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    """Screenshot post: snapshot a user-supplied URL, add the influencer's own
    caption, route only to channels accepting image posts/stories.

    Shared P2 rules (see ``backend/orchestrator/screenshot_repost.py``):
    the caption is 1-2 sentences of the influencer's own words, the credit
    line ("via @handle on X") is derived from the URL or the supplied
    handle, the caption + credit are judge-scored first (a failing caption
    returns 422 and nothing is captured or posted), and the 1-in-5
    frequency guard applies. The screenshot is the evidence, not the
    message. Posts are created approved + scheduled (this endpoint's
    legacy behaviour); the manual route offers draft/schedule/post-now.
    """
    from backend.manual.service import screenshot_repost as screenshot_repost_flow

    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = _get_owned(agent_id, owner_id, db)
    selected = list(getattr(agent, "pages", None) or [])
    if not selected and agent.page_id:
        primary = db.get(Page, agent.page_id)
        selected = [primary] if primary else []
    try:
        result = screenshot_repost_flow(
            db,
            agent=agent,
            pages=selected,
            url=payload.url,
            caption=payload.caption,
            handle=payload.handle,
            default_scheduled=True,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=safe_error_message(exc, "Something went wrong on our side. Try again in a moment.")) from exc
    posts = result.pop("posts")
    assets = result.pop("assets")
    return {
        "ok": True,
        "judge_score": result["judge"]["score"],
        "preview_url": result["preview_url"],
        "media_path": result["preview_url"],
        "caption": result["caption"],
        "credit_line": result["credit_line"],
        "source_url": result["source_url"],
        "capture": result["capture"],
        "assets": [
            {"platform": a.platform, "page_id": int(a.page_id), "form": a.form, "post_id": a.post_id}
            for a in assets
        ],
    }
