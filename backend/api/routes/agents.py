from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session, load_only, selectinload

from backend.api.schemas.agent import (
    AgentCreateRequest, AgentResponse, AgentSummaryResponse,
    AgentUpdateRequest,
)
from backend.validation import unwrap_query_default
from backend.api.schemas.activity import AgentActivityItem
from backend.db.session import get_db
from backend.models.agent import Agent
from backend.models.agent_action_log import AgentActionLog
from backend.models.page import Page
from backend.page_selection import selected_pages, set_agent_pages, validate_agent_pages
from backend.workers.tasks import run_agent_cycle
from config.settings import settings

router = APIRouter()


def _validated_preferred(selected) -> list[str]:
    """Picker selections must exist in some registry (all families)."""
    from backend.template_catalog import unknown_template_ids

    chosen = [str(t) for t in (selected or [])]
    unknown = unknown_template_ids(chosen)
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown templates: {', '.join(unknown)}")
    return chosen



def _to_response(db: Session, agent: Agent) -> AgentResponse:
    return AgentResponse(
        id=agent.id, user_id=agent.user_id, page_id=agent.page_id,
        page_ids=[int(p.id) for p in selected_pages(db, agent)],
        name=agent.name, description=agent.description,
        niche=getattr(agent, "niche", "") or "",
        personality=agent.personality, tone=agent.tone,
        writing_style=agent.writing_style,
        instructions=getattr(agent, "instructions", "") or "",
        posting_frequency=agent.posting_frequency,
        content_mix=agent.content_mix, posting_schedule=agent.posting_schedule,
        hashtags_strategy=agent.hashtags_strategy,
        permanent_hashtags=[str(x) for x in (agent.permanent_hashtags or []) if str(x).strip()],
        hashtag_bank=[str(x) for x in (agent.hashtag_bank or []) if str(x).strip()],
        hashtags_per_post=int(agent.hashtags_per_post or 0),
        engagement_style=agent.engagement_style,
        auto_reply_enabled=bool(agent.auto_reply_enabled),
        caption_language=getattr(agent, "caption_language", "en") or "en",
        dm_automation_enabled=bool(getattr(agent, "dm_automation_enabled", False)),
        max_replies_per_hour=int(agent.max_replies_per_hour),
        autolike_enabled=bool(agent.autolike_enabled),
        like_comments_enabled=bool(agent.like_comments_enabled),
        max_likes_per_hour=int(agent.max_likes_per_hour),
        pin_enabled=bool(agent.pin_enabled),
        pin_min_like_count=int(agent.pin_min_like_count),
        pin_top_n=int(agent.pin_top_n), guardrails=agent.guardrails or {},
        preferred_templates=[str(t) for t in (getattr(agent, "preferred_templates", None) or [])],
        template_mix=agent.template_mix or {},
        quote_template_mix=getattr(agent, "quote_template_mix", None) or {},
        story_enabled=bool(getattr(agent, "story_enabled", False)),
        instagram_crosspost_enabled=getattr(agent, "instagram_crosspost_enabled", None),
        story_share_all_posts=bool(getattr(agent, "story_share_all_posts", False)),
        story_delay_seconds=int(getattr(agent, "story_delay_seconds", 20) if getattr(agent, "story_delay_seconds", None) is not None else 20),
        story_template=str(getattr(agent, "story_template", "twitter_dark") or "twitter_dark"),
        recent_headlines_days=int(getattr(agent, "recent_headlines_days", 10) or 10),
        content_types=agent.content_types, status=agent.status,
    )


@router.post("/{agent_id}/clone", response_model=AgentResponse)
def clone_agent_route(agent_id: int, request: Request, db: Session = Depends(get_db)) -> AgentResponse:
    """One-click clone (wave 13B): full config copy, starts paused.

    Owner-scoped like the influencer routes: another user's agent is a
    404, never a copy of their setup.
    """
    from backend.agent_clone import clone_agent
    from backend.security.auth import require_user
    from backend.security.roles import effective_owner_id

    owner_id = effective_owner_id(request, require_user(request).id)
    source = db.get(Agent, agent_id)
    if not source or source.user_id != owner_id:
        raise HTTPException(status_code=404, detail="Agent not found")
    return _to_response(db, clone_agent(db, source))


@router.post("", response_model=AgentResponse)
def create_agent(payload: AgentCreateRequest, db: Session = Depends(get_db)) -> AgentResponse:
    pages = validate_agent_pages(db, payload.selected_page_ids(), payload.user_id)
    preferred = _validated_preferred(getattr(payload, "preferred_templates", None))
    quote_mix = getattr(payload, "quote_template_mix", None) or {}
    story_template = str(getattr(payload, "story_template", "twitter_dark") or "twitter_dark")
    if preferred:
        from backend.template_catalog import derive_compat

        derived_mix, derived_story = derive_compat(preferred)
        if not quote_mix:
            quote_mix = derived_mix
        if derived_story and story_template == "twitter_dark":
            story_template = derived_story
    schedule = dict(payload.posting_schedule)
    if 'timezone' not in schedule:
        schedule['timezone_mode'] = 'account'

    agent = Agent(
        user_id=payload.user_id,
        page_id=int(pages[0].id),
        name=payload.name,
        description=payload.description,
        niche=(payload.niche or "").strip(),
        personality=payload.personality,
        tone=payload.tone,
        writing_style=payload.writing_style,
        instructions=getattr(payload, "instructions", "") or "",
        posting_frequency=payload.posting_frequency,
        content_mix=payload.content_mix or payload.content_types,
        content_types=payload.content_types,
        posting_schedule=schedule,
        hashtags_strategy=payload.hashtags_strategy,
        permanent_hashtags=payload.permanent_hashtags,
        hashtag_bank=payload.hashtag_bank,
        hashtags_per_post=payload.hashtags_per_post,
        engagement_style=payload.engagement_style,
        auto_reply_enabled=payload.auto_reply_enabled,
        caption_language=getattr(payload, "caption_language", "en") or "en",
        dm_automation_enabled=bool(getattr(payload, "dm_automation_enabled", False)),
        max_replies_per_hour=payload.max_replies_per_hour,
        autolike_enabled=payload.autolike_enabled,
        like_comments_enabled=payload.like_comments_enabled,
        max_likes_per_hour=payload.max_likes_per_hour,
        pin_enabled=payload.pin_enabled,
        pin_min_like_count=payload.pin_min_like_count,
        pin_top_n=payload.pin_top_n,
        guardrails={"preview_mode": False, **payload.guardrails},  # one default: autonomous
        template_mix=payload.template_mix,
        preferred_templates=preferred,
        quote_template_mix=quote_mix,
        story_enabled=bool(getattr(payload, "story_enabled", False)),
        instagram_crosspost_enabled=bool(getattr(payload, "instagram_crosspost_enabled", True)),
        story_share_all_posts=bool(getattr(payload, "story_share_all_posts", False)),
        story_delay_seconds=int(payload.story_delay_seconds if getattr(payload, "story_delay_seconds", None) is not None else 20),
        story_template=story_template,
        recent_headlines_days=int(getattr(payload, "recent_headlines_days", 10) or 10),
        status="paused",
    )
    if (payload.niche or "").strip():
        from backend.niches.bank import ensure_bank_pacing, get_niche

        if get_niche((payload.niche or "").strip()) is not None:
            ensure_bank_pacing(db)
    set_agent_pages(agent, pages)
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return AgentResponse(
        id=agent.id,
        user_id=agent.user_id,
        page_id=agent.page_id,
        page_ids=[int(p.id) for p in selected_pages(db, agent)],
        name=agent.name,
        description=agent.description,
        niche=getattr(agent, "niche", "") or "",
        personality=agent.personality,
        tone=agent.tone,
        writing_style=agent.writing_style,
        instructions=getattr(agent, "instructions", "") or "",
        posting_frequency=agent.posting_frequency,
        content_mix=agent.content_mix,
        posting_schedule=agent.posting_schedule,
        hashtags_strategy=agent.hashtags_strategy,
        permanent_hashtags=[str(x) for x in (agent.permanent_hashtags or []) if str(x).strip()],
        hashtag_bank=[str(x) for x in (agent.hashtag_bank or []) if str(x).strip()],
        hashtags_per_post=int(agent.hashtags_per_post or 0),
        engagement_style=agent.engagement_style,
        auto_reply_enabled=bool(agent.auto_reply_enabled), caption_language=getattr(agent, 'caption_language', 'en') or 'en', dm_automation_enabled=bool(getattr(agent, 'dm_automation_enabled', False)),
        max_replies_per_hour=int(agent.max_replies_per_hour),
        autolike_enabled=bool(agent.autolike_enabled),
        like_comments_enabled=bool(agent.like_comments_enabled),
        max_likes_per_hour=int(agent.max_likes_per_hour),
        pin_enabled=bool(agent.pin_enabled),
        pin_min_like_count=int(agent.pin_min_like_count),
        pin_top_n=int(agent.pin_top_n),
        guardrails=agent.guardrails or {},
        preferred_templates=[str(t) for t in (getattr(agent, "preferred_templates", None) or [])],
        template_mix=agent.template_mix or {},
        quote_template_mix=getattr(agent, "quote_template_mix", None) or {},
        story_enabled=bool(getattr(agent, "story_enabled", False)),
        instagram_crosspost_enabled=getattr(agent, "instagram_crosspost_enabled", None),
        story_share_all_posts=bool(getattr(agent, "story_share_all_posts", False)),
        story_delay_seconds=int(getattr(agent, "story_delay_seconds", 20) if getattr(agent, "story_delay_seconds", None) is not None else 20),
        story_template=str(getattr(agent, "story_template", "twitter_dark") or "twitter_dark"),
        recent_headlines_days=int(getattr(agent, "recent_headlines_days", 10) or 10),
        content_types=agent.content_types,
        status=agent.status,
    )


# Wave 46: columns a summary row reads. Everything else on the Agent
# row (persona, instructions, mixes, hashtag bank, caption styles,
# template picks) is editor/config data list surfaces never render —
# profiled at ~3.8KB of the ~3.8KB per agent on the wire (114KB/30).
_SUMMARY_COLUMNS = (
    Agent.id, Agent.user_id, Agent.page_id, Agent.name,
    Agent.description, Agent.niche, Agent.personality, Agent.tone,
    Agent.posting_frequency, Agent.posting_schedule,
    Agent.auto_reply_enabled, Agent.dm_automation_enabled,
    Agent.guardrails, Agent.story_enabled,
    Agent.story_share_all_posts, Agent.status,
)


def _summary_response(db: Session, agent: Agent, primary_map) -> AgentSummaryResponse:
    schedule = agent.posting_schedule or {}
    return AgentSummaryResponse(
        id=agent.id, user_id=agent.user_id, page_id=agent.page_id,
        page_ids=[int(p.id) for p in selected_pages(db, agent, primary_map=primary_map)],
        name=agent.name, description=agent.description,
        niche=getattr(agent, "niche", "") or "",
        personality=agent.personality, tone=agent.tone,
        posting_frequency=agent.posting_frequency,
        # Only the timezone keys: workspace/scheduler read the zone,
        # nobody renders slot times from a list row.
        posting_schedule={k: schedule[k] for k in
                          ("timezone", "timezone_mode") if k in schedule},
        auto_reply_enabled=bool(agent.auto_reply_enabled),
        dm_automation_enabled=bool(getattr(agent, "dm_automation_enabled", False)),
        guardrails={"preview_mode": bool((agent.guardrails or {}).get("preview_mode"))},
        story_enabled=bool(getattr(agent, "story_enabled", False)),
        story_share_all_posts=bool(getattr(agent, "story_share_all_posts", False)),
        status=agent.status,
    )


@router.get("", response_model=list[AgentResponse] | list[AgentSummaryResponse])
def list_agents(user_id: int, summary: bool = False,
                db: Session = Depends(get_db)) -> list:
    """Agent list. ``summary=true`` (wave 46) returns picker/list rows
    only (see AgentSummaryResponse) with a column-only query; the
    default response is byte-for-byte the pre-wave shape. Editors must
    use the default list or ``GET /agents/{id}``, never a summary row.
    """
    # Wave 6 perf: eager-load the pages M2M (was 1 lazy query per agent
    # in selected_pages, plus a db.get per legacy agent with empty M2M).
    query = db.query(Agent).options(selectinload(Agent.pages))
    if summary:
        query = query.options(load_only(*_SUMMARY_COLUMNS))
    agents = query.filter(Agent.user_id == user_id).all()
    _primary_ids = {int(a.page_id) for a in agents
                    if a.page_id and int(a.page_id) not in {int(p.id) for p in (a.pages or [])}}
    _primaries = ({int(p.id): p for p in db.query(Page).filter(Page.id.in_(_primary_ids)).all()}
                  if _primary_ids else {})
    if summary:
        return [_summary_response(db, a, _primaries) for a in agents]
    return [
        AgentResponse(
            id=a.id,
            user_id=a.user_id,
            page_id=a.page_id,
            page_ids=[int(p.id) for p in selected_pages(db, a, primary_map=_primaries)],
            name=a.name,
            description=a.description,
            niche=getattr(a, "niche", "") or "",
            personality=a.personality,
            tone=a.tone,
            writing_style=a.writing_style,
            instructions=getattr(a, "instructions", "") or "",
            posting_frequency=a.posting_frequency,
            content_mix=a.content_mix,
            posting_schedule=a.posting_schedule,
            hashtags_strategy=a.hashtags_strategy,
            permanent_hashtags=[str(x) for x in (a.permanent_hashtags or []) if str(x).strip()],
            hashtag_bank=[str(x) for x in (a.hashtag_bank or []) if str(x).strip()],
            hashtags_per_post=int(a.hashtags_per_post or 0),
            engagement_style=a.engagement_style,
            auto_reply_enabled=bool(a.auto_reply_enabled), caption_language=getattr(a, 'caption_language', 'en') or 'en', dm_automation_enabled=bool(getattr(a, 'dm_automation_enabled', False)),
            max_replies_per_hour=int(a.max_replies_per_hour),
            autolike_enabled=bool(a.autolike_enabled),
            like_comments_enabled=bool(a.like_comments_enabled),
            max_likes_per_hour=int(a.max_likes_per_hour),
            pin_enabled=bool(a.pin_enabled),
            pin_min_like_count=int(a.pin_min_like_count),
            pin_top_n=int(a.pin_top_n),
            guardrails=a.guardrails or {},
            preferred_templates=[str(t) for t in (getattr(a, "preferred_templates", None) or [])],
            template_mix=a.template_mix or {},
            quote_template_mix=getattr(a, "quote_template_mix", None) or {},
            story_enabled=bool(getattr(a, "story_enabled", False)),
            instagram_crosspost_enabled=getattr(a, "instagram_crosspost_enabled", None),
            story_share_all_posts=bool(getattr(a, "story_share_all_posts", False)),
            story_delay_seconds=int(getattr(a, "story_delay_seconds", 20) if getattr(a, "story_delay_seconds", None) is not None else 20),
            story_template=str(getattr(a, "story_template", "twitter_dark") or "twitter_dark"),
            recent_headlines_days=int(getattr(a, "recent_headlines_days", 10) or 10),
            content_types=a.content_types,
            status=a.status,
        )
        for a in agents
    ]


@router.get("/{agent_id}", response_model=AgentResponse)
def get_agent(agent_id: int, request: Request,
              db: Session = Depends(get_db)) -> AgentResponse:
    """One agent's full config (wave 46).

    The edit page used to download every agent's full config and find
    one client-side; this returns just that agent. Owner-scoped like
    clone: another user's agent is a 404, never their setup.
    """
    from backend.security.auth import require_user
    from backend.security.roles import effective_owner_id

    owner_id = effective_owner_id(request, require_user(request).id)
    agent = db.get(Agent, agent_id)
    if not agent or agent.user_id != owner_id:
        raise HTTPException(status_code=404, detail="Agent not found")
    return _to_response(db, agent)


@router.get("/{agent_id}/activity", response_model=list[AgentActivityItem])
def agent_activity(agent_id: int, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0, le=100000), db: Session = Depends(get_db)) -> list[AgentActivityItem]:
    limit, offset = unwrap_query_default(limit), unwrap_query_default(offset)
    rows = (
        db.query(AgentActionLog)
        .filter(AgentActionLog.agent_id == agent_id)
        .order_by(AgentActionLog.id.desc())
        .offset(offset).limit(limit)
        .all()
    )
    return [
        AgentActivityItem(
            id=r.id,
            agent_id=r.agent_id,
            action_type=r.action_type,
            target_id=r.target_id,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.patch("/{agent_id}", response_model=AgentResponse)
def update_agent(agent_id: int, payload: AgentUpdateRequest, db: Session = Depends(get_db)) -> AgentResponse:
    agent = db.get(Agent, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    data = payload.model_dump(exclude_unset=True)
    new_pages = None
    if "page_ids" in data:
        # Replace the selected Pages (first = primary). Validated before
        # any mutation so a bad selection changes nothing.
        new_pages = validate_agent_pages(db, data.pop("page_ids") or [], agent.user_id)
    if payload.status == "active":
        from backend.models.user import User
        owner = db.get(User, agent.user_id)
        effective_pages = new_pages if new_pages is not None else selected_pages(db, agent)
        usable = [p for p in effective_pages if p.platform == 'facebook' and not p.credential_issue_at]
        if not owner or owner.daily_text_limit <= 0 or not usable:
            raise HTTPException(400, "Complete Page connection and daily generation limits before starting")
        from backend.user_ai import provider_configured
        if not provider_configured(db, agent.user_id):
            raise HTTPException(409, 'Configure a text generation provider before starting the agent (Account -> AI provider)')
    if "preferred_templates" in data:
        data["preferred_templates"] = _validated_preferred(data["preferred_templates"])
        if "quote_template_mix" not in data or "story_template" not in data:
            from backend.template_catalog import derive_compat

            derived_mix, derived_story = derive_compat(data["preferred_templates"])
            data.setdefault("quote_template_mix", derived_mix)
            if derived_story:
                data.setdefault("story_template", derived_story)
    if 'posting_schedule' in data and 'timezone' not in data['posting_schedule']:
        data['posting_schedule']['timezone_mode'] = 'account'
    for k, v in data.items():
        setattr(agent, k, v)
    if new_pages is not None:
        set_agent_pages(agent, new_pages)

    if data.get("niche"):
        # P4: a bank niche patched in gets its pacing row seeded.
        from backend.niches.bank import ensure_bank_pacing, get_niche

        if get_niche(str(data["niche"]).strip()) is not None:
            ensure_bank_pacing(db)
    db.commit()
    db.refresh(agent)
    return AgentResponse(
        id=agent.id,
        user_id=agent.user_id,
        page_id=agent.page_id,
        page_ids=[int(p.id) for p in selected_pages(db, agent)],
        name=agent.name,
        description=agent.description,
        niche=getattr(agent, "niche", "") or "",
        personality=agent.personality,
        tone=agent.tone,
        writing_style=agent.writing_style,
        instructions=getattr(agent, "instructions", "") or "",
        posting_frequency=agent.posting_frequency,
        content_mix=agent.content_mix,
        posting_schedule=agent.posting_schedule,
        hashtags_strategy=agent.hashtags_strategy,
        permanent_hashtags=[str(x) for x in (agent.permanent_hashtags or []) if str(x).strip()],
        hashtag_bank=[str(x) for x in (agent.hashtag_bank or []) if str(x).strip()],
        hashtags_per_post=int(agent.hashtags_per_post or 0),
        engagement_style=agent.engagement_style,
        auto_reply_enabled=bool(agent.auto_reply_enabled), caption_language=getattr(agent, 'caption_language', 'en') or 'en', dm_automation_enabled=bool(getattr(agent, 'dm_automation_enabled', False)),
        max_replies_per_hour=int(agent.max_replies_per_hour),
        autolike_enabled=bool(agent.autolike_enabled),
        like_comments_enabled=bool(agent.like_comments_enabled),
        max_likes_per_hour=int(agent.max_likes_per_hour),
        pin_enabled=bool(agent.pin_enabled),
        pin_min_like_count=int(agent.pin_min_like_count),
        pin_top_n=int(agent.pin_top_n),
        guardrails=agent.guardrails or {},
        preferred_templates=[str(t) for t in (getattr(agent, "preferred_templates", None) or [])],
        template_mix=agent.template_mix or {},
        quote_template_mix=getattr(agent, "quote_template_mix", None) or {},
        story_enabled=bool(getattr(agent, "story_enabled", False)),
        instagram_crosspost_enabled=getattr(agent, "instagram_crosspost_enabled", None),
        story_share_all_posts=bool(getattr(agent, "story_share_all_posts", False)),
        story_delay_seconds=int(getattr(agent, "story_delay_seconds", 20) if getattr(agent, "story_delay_seconds", None) is not None else 20),
        story_template=str(getattr(agent, "story_template", "twitter_dark") or "twitter_dark"),
        recent_headlines_days=int(getattr(agent, "recent_headlines_days", 10) or 10),
        content_types=agent.content_types,
        status=agent.status,
    )


@router.post("/{agent_id}/run-cycle")
def run_cycle(agent_id: int, db: Session = Depends(get_db)) -> dict:
    """
    Trigger a single agent workflow loop iteration (Celery background job).
    """
    if not db.get(Agent, agent_id):
        raise HTTPException(status_code=404, detail="Agent not found")
    in_memory_broker = str(settings.redis_url or "").lower().startswith("memory://")
    if settings.celery_always_eager or in_memory_broker:
        # No broker required: run inline for dev ergonomics.
        res = run_agent_cycle.apply(args=[agent_id])
        return {"ok": True, "eager": True, "result": res.get()}

    job = run_agent_cycle.delay(agent_id)
    return {"ok": True, "eager": False, "job_id": job.id}
