"""Wave 4 — evergreen recycling.

A *published* post can be marked evergreen (default OFF everywhere).
After its cooldown, the scheduler tick creates one fresh variant post
(same agent/Page/media) scheduled at the agent's next posting slot,
up to a per-post recycle cap. Rules that keep this safe:

- Only published source posts recycle; variants themselves are not
  evergreen (no chains) and point back via ``evergreen_source_id``.
- Dedupe: at most one pending (draft/scheduled/queued) variant per
  source, and each variant carries a unique ``generation_key``
  (``evergreen:<source_id>:<n>``) so overlapping ticks cannot create
  the same recycle twice.
- Cap: ``evergreen_recycle_count >= evergreen_max_recycles`` stops
  recycling (the post stays marked; status reports ``exhausted``).
- Paused/inactive agents and Pages needing reconnect are skipped —
  recycling never resurrects a stopped agent or a dead token.
- Approval gate (per-agent override -> admin global toggle, default
  autonomous) variants land as unapproved drafts instead of
  auto-scheduled posts, same rule as the scheduler.
- Caption variation is opt-in per post. When it is on, the variant
  is guaranteed NOT to be an identical duplicate: an AI rewrite is
  used only if it actually differs from the original and from every
  previous variant, otherwise a deterministic formula remix
  (``backend.wave5_features.remix_evergreen_content``) is used. AI
  failure therefore never blocks recycling and never silently
  re-posts the identical caption the user asked to vary. When
  variation is off, the original caption is reused verbatim, as
  before.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.models.agent import Agent
from backend.models.page import Page
from backend.models.post import Post
from backend.scheduler.policy import ScheduleConfig, compute_next_slots

logger = logging.getLogger(__name__)

PENDING_STATUSES = ("draft", "scheduled", "queued")
DEFAULT_COOLDOWN_DAYS = 30
DEFAULT_MAX_RECYCLES = 6


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def next_eligible_at(post: Post) -> datetime | None:
    """When this evergreen post may next recycle (None = not applicable)."""
    if not post.evergreen or post.post_status != "published":
        return None
    base = _aware(post.evergreen_last_recycled_at) or _aware(post.published_time)
    if base is None:
        return None
    return base + timedelta(days=max(1, int(post.evergreen_cooldown_days or DEFAULT_COOLDOWN_DAYS)))


def evergreen_status(post: Post, *, now: datetime | None = None) -> str:
    """Plain status: off | cooling_down | due | exhausted | not_published."""
    if not post.evergreen:
        return "off"
    if post.post_status != "published":
        return "not_published"
    if int(post.evergreen_recycle_count or 0) >= max(0, int(post.evergreen_max_recycles or 0)):
        return "exhausted"
    eligible = next_eligible_at(post)
    now = now or datetime.now(timezone.utc)
    if eligible is not None and eligible > now:
        return "cooling_down"
    return "due"


def _next_slot(agent: Agent, now: datetime) -> datetime:
    cfg = agent.posting_schedule if isinstance(agent.posting_schedule, dict) else {}
    typ = str(cfg.get("type") or "frequency")
    tz = str(cfg.get("timezone") or "UTC")
    if typ == "custom" and isinstance(cfg.get("times"), list) and cfg["times"]:
        schedule = ScheduleConfig(type="custom", timezone=tz,
                                  times=[str(x) for x in cfg["times"]])
    else:
        schedule = ScheduleConfig(
            type="frequency", timezone=tz,
            posts_per_day=int(cfg.get("posts_per_day") or agent.posting_frequency or 1))
    try:
        slots = compute_next_slots(schedule, now_utc=now, horizon_hours=72)
    except Exception:  # bad tz/schedule data must not break recycling
        slots = []
    return slots[0] if slots else now + timedelta(days=1)


def _varied_caption(agent: Agent, post: Post, page=None) -> str:
    """Optional AI caption variation; original text on any failure."""
    try:
        from backend.content_engine.engine import ContentGenerationEngine

        output = ContentGenerationEngine(user_id=agent.user_id).generate_json(
            agent=agent,
            system_prompt=(
                "Rewrite a social media caption so it reads fresh for a "
                "repeat audience. Keep the same meaning, facts, links and "
                "hashtags. Do not invent claims. Return JSON only: "
                '{"caption": "..."}'
            ),
            user_prompt=post.content[:4000],
            purpose="caption_rewrite",
        )
        caption = str((output or {}).get("caption") or "").strip()
        if caption and len(caption) <= 63206:
            from backend.security.guardrails import validate_post

            if not validate_post(text=caption, guardrails=agent.guardrails or {}):
                # Wave 82: a confidently wrong-language rewrite is
                # rejected like any other unusable rewrite — the
                # caller falls back to the original / formula remix.
                from backend.content_engine.language import (
                    resolve_expected_language)
                from backend.content_qa import check_language_match

                lang = check_language_match(
                    caption,
                    resolve_expected_language(None, agent, page))
                if lang["passed"]:
                    return caption
                logger.info(
                    "evergreen rewrite rejected: %s", lang["reasons"])
    except Exception:
        logger.info("evergreen caption variation unavailable; reusing original",
                    exc_info=True)
    return post.content


def recycle_due_evergreen(
    db: Session,
    *,
    user_id: int | None = None,
    now: datetime | None = None,
    limit: int = 25,
) -> dict:
    """Create variants for due evergreen posts. Caller owns the session;
    this commits per variant so one bad row cannot roll back the rest."""
    now = now or datetime.now(timezone.utc)
    query = (
        db.query(Post)
        .join(Agent, Agent.id == Post.agent_id)
        .filter(Post.evergreen.is_(True), Post.post_status == "published")
    )
    if user_id is not None:
        query = query.filter(Agent.user_id == user_id)
    sources = query.order_by(Post.id).limit(max(1, limit) * 4).all()

    created: list[int] = []
    skipped: dict[str, int] = {}

    def skip(reason: str) -> None:
        skipped[reason] = skipped.get(reason, 0) + 1

    for source in sources:
        if len(created) >= limit:
            break
        status = evergreen_status(source, now=now)
        if status != "due":
            skip(status)
            continue
        agent = db.get(Agent, source.agent_id)
        if agent is None or agent.status != "active":
            skip("agent_not_active")
            continue
        page = db.get(Page, source.page_id)
        if page is None or page.user_id != agent.user_id or page.credential_issue_at:
            skip("page_unusable")
            continue
        pending = (
            db.query(Post.id)
            .filter(Post.evergreen_source_id == source.id,
                    Post.post_status.in_(PENDING_STATUSES))
            .first()
        )
        if pending:
            skip("variant_already_pending")
            continue

        existing_variants = db.query(Post.id).filter(Post.evergreen_source_id == source.id).count()
        recycle_number = int(source.evergreen_recycle_count or 0) + existing_variants + 1
        if source.evergreen_vary_caption:
            # Dedupe against the original AND every previous variant:
            # an AI rewrite that comes back identical (or repeats an
            # earlier remix) is replaced by a formula variation.
            previous = [row[0] for row in db.query(Post.content).filter(
                Post.evergreen_source_id == source.id).all()]
            from backend.wave5_features import remix_evergreen_content

            candidate = _varied_caption(agent, source, page=page)
            normalised = " ".join((candidate or "").split()).lower()
            banned = {" ".join((source.content or "").split()).lower()}
            banned |= {" ".join((p or "").split()).lower() for p in previous}
            content = candidate if normalised and normalised not in banned else (
                remix_evergreen_content(
                    source.content, recycle_number=recycle_number,
                    avoid=previous))
        else:
            content = source.content
        from backend.orchestrator.approval import effective_require_human_approval

        preview = effective_require_human_approval(dict(agent.guardrails or {}))
        variant = Post(
            agent_id=source.agent_id,
            page_id=source.page_id,
            content=content,
            media_url=source.media_url,
            media_urls=list(source.media_urls or []),
            content_type=source.content_type,
            content_json=dict(source.content_json) if isinstance(source.content_json, dict) else None,
            template_key=source.template_key,
            story_share=source.story_share,
            generation_key=f"evergreen:{source.id}:{recycle_number}",
            evergreen=False,
            evergreen_source_id=source.id,
            post_status="draft" if preview else "scheduled",
            scheduled_time=None if preview else _next_slot(agent, now),
            approved=not preview,
            approved_at=None if preview else now,
        )
        # Cap/cooldown are consumed when the variant actually publishes
        # (see publishing.py), not when it is created — a deleted or
        # failed variant must not burn the recycle budget.
        db.add(variant)
        try:
            db.commit()
        except IntegrityError:
            # Another tick created this exact recycle first (unique
            # generation_key) — dedupe, not an error.
            db.rollback()
            skip("duplicate_recycle")
            continue
        created.append(int(variant.id))
    return {"ok": True, "created_post_ids": created, "skipped": skipped}
