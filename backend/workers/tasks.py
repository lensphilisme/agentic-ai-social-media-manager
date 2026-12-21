from __future__ import annotations

from datetime import datetime, timezone
import random
import logging
import time

logger = logging.getLogger(__name__)

import anyio
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from backend.agents.workflow import build_agent_cycle_graph
from backend.errors import safe_error_message
from backend.db.session import SessionLocal
from backend.integrations.facebook.service import build_facebook_mcp_client
from backend.models.agent import Agent
from backend.models.page import Page
from backend.models.user import User
from backend.models.post import Post
from backend.scheduler.policy import ScheduleConfig, compute_next_slots, resolve_auto_slots
from backend.content_engine.engine import ContentGenerationEngine
from backend.content_engine.generator import pick_content_category
from backend.content_engine.models import ContentRequest, ViralPostSpec
from backend.media_engine.engine import MediaGenerationEngine
from backend.media_engine.models import MediaGenerateRequest
from backend.security.guardrails import validate_post
from backend.topics.service import claim_next_topic
from backend.engagement.comment_intelligence.pipeline import run_comment_pipeline_for_agent
from backend.engagement.engine import run_engagement_tick
from backend.analytics.collector import run_collector
from celery import group

from backend.workers.celery_app import celery_app


_AGENT_CYCLE_GRAPH = build_agent_cycle_graph()


@celery_app.task(name="agent_engine.run_cycle")
def run_agent_cycle(agent_id: int, max_generation_slots: int | None = None, deadline_monotonic: float | None = None, max_renders: int | None = None) -> dict:
    """
    Run one agent workflow loop iteration:
    generate content (if due) -> publish -> monitor -> reply -> analyze -> adjust.
    """
    # Make sure the agent exists before invoking the graph.
    db: Session = SessionLocal()
    try:
        agent = db.get(Agent, agent_id)
        if not agent:
            return {"ok": False, "error": f"agent {agent_id} not found"}
        if agent.status != "active":
            return {"ok": True, "skipped": True, "reason": f"agent status={agent.status}"}
        page = db.get(Page, agent.page_id)
        if not page or page.platform != 'facebook' or page.user_id != agent.user_id:
            return {'ok': True, 'skipped': True, 'reason': 'Connect a Facebook Page before running this agent'}
    finally:
        db.close()

    try:
        # LangGraph invoke runs synchronously in this worker process.
        invoke_state: dict = {"agent_id": agent_id}
        if max_generation_slots is not None:
            invoke_state["max_generation_slots"] = max(0, int(max_generation_slots))
        if deadline_monotonic is not None:
            invoke_state["deadline_monotonic"] = float(deadline_monotonic)
        if max_renders is not None:
            invoke_state["max_renders"] = max(0, int(max_renders))
        state = _AGENT_CYCLE_GRAPH.invoke(invoke_state)
        return {"ok": True, "state": state}
    except Exception as e:
        return {"ok": False, "error": safe_error_message(e, "That background job failed.")}


@celery_app.task(name="scheduler.tick")
def scheduler_tick(user_id: int | None = None, max_generation_slots: int | None = None, deadline_monotonic: float | None = None, publish_first: bool = True, max_renders: int | None = None) -> dict:
    """
    Module 5 scheduler tick:
    1) publish posts that are already due (never behind generation)
    2) refresh RSS, then ensure upcoming scheduled posts exist
       (bounded by max_generation_slots / deadline_monotonic when the
       cron tick passes them; unbounded for Celery/manual callers)
    3) publish again (slots that became due while generating)
    """
    published_first = publish_due_scheduled_posts(user_id=user_id) if publish_first else None
    # Refresh topic sources (RSS) so agents don't stall when they run out of topics.
    try:
        from backend.db.session import SessionLocal
        from backend.models.topic_source import TopicSource
        from backend.topics.rss import ingest_rss_for_source

        db = SessionLocal()
        try:
            sources_q = db.query(TopicSource).join(Agent, Agent.id == TopicSource.agent_id).filter(Agent.status == 'active')
            if user_id is not None:
                sources_q = sources_q.filter(Agent.user_id == user_id)
            # Least-recently-refreshed first (never-refreshed first of
            # all): when the tick deadline cuts this phase short, the
            # feeds that missed out are at the front next tick instead
            # of the same low-id feeds consuming the budget every time
            # while later agents' topics go stale.
            sources = (
                sources_q
                .filter(TopicSource.kind == "rss")
                .filter(TopicSource.enabled == True)  # noqa: E712
                .order_by(TopicSource.last_success_at.asc().nulls_first(),
                          TopicSource.id)
                .all()
            )
            for s in sources:
                if deadline_monotonic is not None and (
                        deadline_monotonic - time.monotonic() < 20):
                    # A feed fetch can take ~15s; never start one that
                    # would eat the generation budget / overrun the
                    # tick. It stays least-recent, so it goes first
                    # next tick — deferred, not lost.
                    break
                try:
                    ingest_rss_for_source(db=db, source=s, max_items=40)
                except Exception:
                    # One dead feed must not starve every other agent's
                    # topics for this tick.
                    db.rollback()
        finally:
            db.close()
    except Exception:
        pass

    try:
        from backend.dev.heartbeat import mark_start, mark_finish

        mark_start("scheduler.tick")
    except Exception:
        mark_start = None  # type: ignore[assignment]
        mark_finish = None  # type: ignore[assignment]

    try:
        ensured = ensure_scheduled_queue(
            user_id=user_id, max_generation_slots=max_generation_slots,
            deadline_monotonic=deadline_monotonic, max_renders=max_renders)
        # Wave 4 evergreen recycling: due evergreen posts get one
        # variant at the agent's next slot (dedupe/cap/cooldown in
        # backend/evergreen.py). Best-effort — never blocks publishing.
        evergreen = None
        try:
            from backend.evergreen import recycle_due_evergreen

            with SessionLocal() as _db:
                evergreen = recycle_due_evergreen(_db, user_id=user_id)
        except Exception:
            logger.exception("evergreen recycling failed")
        published = publish_due_scheduled_posts(user_id=user_id)
        out = {"ok": True, "published_first": published_first,
               "ensured": ensured, "evergreen": evergreen,
               "published": published}
        try:
            if mark_finish:
                mark_finish("scheduler.tick", ok=True, meta=out)
        except Exception:
            pass
        return out
    except Exception as e:
        try:
            if mark_finish:
                mark_finish("scheduler.tick", ok=False, error=safe_error_message(e, "Scheduler check failed."))
        except Exception:
            pass
        raise


@celery_app.task(name="content_generator_worker.tick")
def content_generator_worker_tick() -> dict:
    """
    Create/queue next posts (generation step only).
    """
    ensured = ensure_scheduled_queue()
    return {"ok": True, "ensured": ensured}


@celery_app.task(name="post_scheduler_worker.tick")
def post_scheduler_worker_tick() -> dict:
    """
    Publish scheduled posts that are due.
    """
    published = publish_due_scheduled_posts()
    from backend.engagement.comment_intelligence.publishing import recover_interrupted_replies
    with SessionLocal() as db:
        uncertain_replies = recover_interrupted_replies(db)
    return {"ok": True, "published": published, "uncertain_replies": uncertain_replies}


def _normalize_schedule(agent: Agent, account_timezone: str | None = None) -> ScheduleConfig:
    cfg = agent.posting_schedule or {}
    if not isinstance(cfg, dict):
        cfg = {}
    typ = str(cfg.get("type") or "frequency")
    inherited = account_timezone if cfg.get('timezone_mode') == 'account' else None
    tz = str(cfg.get("timezone") or inherited or "UTC")
    if typ == "custom":
        times = cfg.get("times") if isinstance(cfg.get("times"), list) else None
        return ScheduleConfig(type="custom", timezone=tz, times=[str(x) for x in (times or [])])
    posts_per_day = int(cfg.get("posts_per_day") or agent.posting_frequency or 1)
    if typ == "auto":
        # Best-time auto-scheduling: slots are resolved per Page in
        # ensure_scheduled_queue (analytics are per Page); everywhere
        # else compute_next_slots treats it as frequency defaults.
        return ScheduleConfig(type="auto", timezone=tz, posts_per_day=posts_per_day)
    return ScheduleConfig(type="frequency", timezone=tz, posts_per_day=posts_per_day)


def ensure_scheduled_queue(*, horizon_hours: int = 36, buffer_posts: int = 5, agent_id: int | None = None, user_id: int | None = None, max_generation_slots: int | None = None, deadline_monotonic: float | None = None, motion_video_renderer=None, max_renders: int | None = None) -> dict:
    """
    Create scheduled posts ahead of time for each active agent.

    ``max_generation_slots`` caps how many slot generations this call
    starts across all agents/pages and ``deadline_monotonic`` (a
    time.monotonic() value) stops starting new ones after it; work
    not started is reported as ``deferred_slots`` for the next tick.
    One in-flight generation (gateway wait up to
    muse_gateway_timeout_s) can overrun the deadline -- callers that
    must not stall publishing run publish-due first/concurrently.

    Motion/video templates selected in the picker execute here too
    (``backend/orchestrator/motion_video.py``): the deterministic
    per-slot rotation decides which slots render, at most
    ``MAX_RENDERS_PER_TICK`` renders start per call, and a render
    never starts inside the deadline window — those slots defer.
    ``motion_video_renderer`` injects a fake renderer in tests.
    """
    now = datetime.now(timezone.utc)
    db: Session = SessionLocal()
    from datetime import timedelta
    created_total = 0
    skipped_no_topics = 0
    blocked_guardrails = 0
    generation_errors = 0
    generation_slots_used = 0
    deferred_slots = 0
    budget_exhausted = False
    renders_used = 0
    deferred_renders = 0
    motion_video_created = 0
    schedule_basis: list[dict] = []
    render_failures = 0
    judge_held = 0
    # Wave 83/85: owners whose daily generation quota is exhausted
    # this tick, by kind. Their remaining slots defer WITHOUT
    # consuming the tick's generation-slot cap -- previously every
    # queued slot retried the doomed reserve, burned the shared cap,
    # and starved other owners' agents for the whole tick (and every
    # tick after). Wave 85 wires the motion/render path (script text
    # quota, render image quota, gateway art, story/quote/carousel
    # media renders) into the same deferral; before, render_slot
    # swallowed the 429 into a plain render_failed outcome. Kind
    # matters: text exhaustion defers every slot (all need text
    # first), image exhaustion defers motion/render slots while the
    # owner's text slots still proceed. Per-tick only -- the next
    # tick after the account-local quota day resets retries normally.
    quota_exhausted_users: dict[int, set[str]] = {}
    quota_deferred_slots = 0

    def _note_quota_exhaustion(user_id: int, exc: BaseException):
        """Mark owner exhausted when ``exc`` is a daily-quota 429.

        Returns the kind ("text"/"image") or None; provider-key
        quota and concurrency-busy 429s return None (Wave 85).
        """
        from backend.security.quotas import daily_quota_exhausted_kind

        kind = daily_quota_exhausted_kind(exc)
        if kind:
            quota_exhausted_users.setdefault(user_id, set()).add(kind)
        return kind
    unsupported_motion_skipped = 0
    try:
        # Retain expired rows for audit and do not reuse their IDs. An old worker
        # can only finalize the exact still-active reservation it originally held.
        stale = db.query(Post).filter(
            Post.post_status == "generating",
            (Post.publish_started_at.is_(None)) | (Post.publish_started_at < now - timedelta(minutes=30)),
        )
        if agent_id is not None:
            stale = stale.filter(Post.agent_id == agent_id)
        if user_id is not None:
            stale = stale.filter(Post.agent_id.in_(db.query(Agent.id).filter(Agent.user_id == user_id)))
        stale.update({
            Post.post_status: "failed", Post.generation_key: None,
            Post.content: "", Post.approved: False,
            Post.error_message: "Generation reservation expired; a later tick will generate upcoming slots",
        }, synchronize_session=False)
        db.commit()
        agents_q = db.query(Agent).join(Page, Page.id == Agent.page_id).filter(
            Agent.status == "active", Page.platform == 'facebook', Page.user_id == Agent.user_id
        )
        if agent_id is not None:
            agents_q = agents_q.filter(Agent.id == agent_id)
        if user_id is not None:
            agents_q = agents_q.filter(Agent.user_id == user_id)
        agents = agents_q.order_by(Agent.id).all()
        if not agents:
            return {'created': 0, 'skipped_no_topics': 0, 'blocked_guardrails': 0, 'generation_errors': 0, 'generation_slots_used': 0, 'deferred_slots': 0, 'quota_deferred_slots': 0, 'renders_used': 0, 'deferred_renders': 0, 'motion_video_created': 0, 'render_failures': 0, 'judge_held': 0, 'unsupported_motion_skipped': 0, 'schedule_basis': []}
        engine = ContentGenerationEngine()
        media_engine = MediaGenerationEngine()
        from backend.page_selection import selected_pages
        from backend.wave5_features import fair_interleave

        # Wave 5 fairness: plan every agent's work first, then generate
        # in round-robin order (see below). Owner/pool lookups are
        # cached per user so 50 agents of one owner cost one query each
        # instead of 50.
        agent_work_groups: list[tuple[int, int, list[tuple]]] = []
        _owner_cache: dict[int, object] = {}
        _pool_cache: dict[int, dict] = {}

        for agent in agents:
            # Every selected Page gets its own scheduled-post buffer, so a
            # multi-page agent feeds all its Pages, not just the primary.
            pages = [
                p for p in selected_pages(db, agent)
                if p.platform == 'facebook' and p.user_id == agent.user_id and not p.credential_issue_at
            ]
            if not pages:
                continue
            # Count future scheduled posts (grouped per page below).
            future = (
                db.query(Post)
                .filter(Post.agent_id == agent.id)
                # Approval-waiting motion/video drafts carry their slot
                # time; they count toward the buffer so an approval-ON
                # agent does not accumulate a new draft every tick.
                .filter(Post.post_status.in_(
                    ["scheduled", "queued", "generating", "draft"]))
                .filter(Post.scheduled_time.isnot(None))
                .filter(Post.scheduled_time > now)
                .order_by(Post.scheduled_time.asc())
                .all()
            )

            if agent.user_id not in _owner_cache:
                _owner_cache[agent.user_id] = db.get(User, agent.user_id)
            owner = _owner_cache[agent.user_id]
            cfg = _normalize_schedule(agent, owner.timezone if owner else None)
            slots = compute_next_slots(cfg, now_utc=now, horizon_hours=horizon_hours)
            # "auto" schedules resolve per Page below: best hours are a
            # per-Page analytics fact, and the basis (best-time vs
            # default + why) is reported back, never silently assumed.
            page_slots: dict[int, list] = {}
            if cfg.type == "auto":
                for page in pages:
                    page_slots[page.id], basis = resolve_auto_slots(
                        cfg, db=db, user_id=agent.user_id, page_id=page.id,
                        now_utc=now, horizon_hours=horizon_hours)
                    schedule_basis.append({"agent_id": agent.id,
                                           "page_id": page.id, **basis})

            # Work list: (page, slot) pairs filling each page's buffer.
            # Existing scheduled minutes are per page, so two Pages can
            # share a slot time without colliding. Each Page's slots are
            # collected separately and interleaved round-robin, so a
            # bounded tick fills every Page's earliest slot before any
            # Page's second slot (no first-Page starvation).
            page_work: list[tuple[int, int, list[tuple[Page, datetime]]]] = []
            for page in pages:
                page_future = [p for p in future if int(p.page_id) == int(page.id)]
                needed = buffer_posts - len(page_future)
                if needed <= 0:
                    continue
                existing_minutes = {
                    (p.scheduled_time.replace(tzinfo=timezone.utc) if p.scheduled_time.tzinfo is None else p.scheduled_time).replace(second=0, microsecond=0)
                    for p in page_future if p.scheduled_time
                }
                this_page: list[tuple[Page, datetime]] = []
                for slot in page_slots.get(page.id, slots):
                    if needed <= 0:
                        break
                    if slot.replace(second=0, microsecond=0) in existing_minutes:
                        continue
                    this_page.append((page, slot))
                    needed -= 1
                page_work.append((len(page_future), int(page.id), this_page))
            # Emptiest Page first, so service rotates across ticks too:
            # a Page served last tick sorts behind Pages still empty.
            page_work.sort(key=lambda entry: (entry[0], entry[1]))
            work = fair_interleave([entry[2] for entry in page_work])

            from backend.orchestrator import motion_video as _mv_count

            # Wave 4: pool templates (product-video / raw footage)
            # join rotation only when the owner's media pool is
            # ready; counts are read once per agent per tick.
            if agent.user_id not in _pool_cache:
                _pool_cache[agent.user_id] = _mv_count.pool_counts_for(
                    db, getattr(agent, "user_id", None))
            _pool_counts = _pool_cache[agent.user_id]
            unsupported_motion_skipped += len(
                _mv_count.unsupported_motion_selected(
                    getattr(agent, "preferred_templates", None),
                    _pool_counts))
            if work:
                agent_work_groups.append((
                    len(future), int(agent.id),
                    [(agent, page, slot, _pool_counts) for page, slot in work]))

        # Generation phase, fair across agents: round-robin over the
        # per-agent work lists, so a tick bounded by the generation
        # slot cap / deadline / render cap serves every agent's
        # earliest slot before any agent's later slots. Previously
        # agents were generated strictly in id order, so with a small
        # per-tick cap the first agents refilled their whole buffers
        # every tick and later agents starved indefinitely. Deferred
        # work is counted exactly and simply re-planned next tick
        # (nothing is reserved or claimed for a deferred slot).
        # Groups sort by existing buffer size first (emptiest agent
        # first): round-robin alone would serve the same first cohort
        # every tick until its buffers filled, while sorting by buffer
        # rotates service to the agents still waiting — after enough
        # ticks every agent has been served, none starves.
        agent_work_groups.sort(key=lambda entry: (entry[0], entry[1]))
        ordered_work = fair_interleave(
            [entry[2] for entry in agent_work_groups])
        for work_index, (agent, page, slot, _pool_counts) in enumerate(ordered_work):
            if "text" in quota_exhausted_users.get(agent.user_id, ()):
                # Every slot needs text first: defer without burning
                # the generation cap or claiming a topic/reservation.
                deferred_slots += 1
                quota_deferred_slots += 1
                continue
            if (max_generation_slots is not None
                    and generation_slots_used >= max(0, int(max_generation_slots))) or (
                    deadline_monotonic is not None
                    and time.monotonic() >= deadline_monotonic):
                # Cap/deadline: defer this and every later slot.
                budget_exhausted = True
                deferred_slots += len(ordered_work) - work_index
                break
            # Motion/video rotation for this slot (picker-selected
            # templates only). A render that may not start now —
            # per-tick render cap reached or tick deadline too
            # close — defers the whole slot BEFORE any reservation
            # or topic claim, so nothing orphans and publish-due
            # is never held behind a long render.
            from backend.orchestrator import motion_video

            mv_choice = motion_video.choose_template_for_slot(
                getattr(agent, "preferred_templates", None),
                agent_id=agent.id, page_id=page.id,
                slot_iso=slot.replace(second=0, microsecond=0).isoformat(),
                pool_counts=_pool_counts,
            )
            if mv_choice and "image" in quota_exhausted_users.get(
                    agent.user_id, ()):
                # Render quota exhausted: defer this motion/render
                # slot (no cap burn, no reservation/topic claim);
                # the owner's text slots above/below still proceed.
                deferred_slots += 1
                deferred_renders += 1
                quota_deferred_slots += 1
                continue
            if mv_choice and motion_video.render_deferred_reason(
                    renders_used=renders_used,
                    deadline_monotonic=deadline_monotonic,
                    max_renders=max_renders):
                deferred_slots += 1
                deferred_renders += 1
                continue
            slot_min = slot.replace(second=0, microsecond=0)

            generation_key = f"{agent.id}:{page.id}:{slot_min.isoformat()}"
            lease_started = datetime.now(timezone.utc)
            reserved = Post(agent_id=agent.id, page_id=page.id, content="[Generating]", post_status="generating", scheduled_time=slot, generation_key=generation_key, publish_started_at=lease_started, approved=False)
            try:
                db.add(reserved)
                db.commit()
            except IntegrityError:
                db.rollback()
                continue
            generation_slots_used += 1
            reservation_id = reserved.id
            used_topic_ids_claimed = []
            completed = False
            failure_reason = None
            mv_outcome = None
            try:
                # Generate a draft (Module 3). Prefer scanning multiple RSS items and merging related headlines.
                used_topic_ids: list[int] = []
                used_topic_ids_claimed: list[int] = []
                topic = ""
                try:
                    from backend.topics.service import claim_and_bundle_latest

                    bundle = claim_and_bundle_latest(db=db, agent_id=agent.id, batch_limit=20, max_selected=4)
                    if bundle and bundle.selected:
                        topic = bundle.bundle_text
                        used_topic_ids = [int(t.id) for t in bundle.selected]
                        used_topic_ids_claimed = [int(x) for x in (bundle.claimed_selected_ids or [])]
                except Exception:
                    bundle = None

                if not used_topic_ids:
                    try:
                        topic_row = claim_next_topic(db=db, agent_id=agent.id)
                    except Exception:
                        generation_errors += 1
                        continue
                    if not topic_row:
                        skipped_no_topics += 1
                        continue
                    topic = topic_row.title
                    used_topic_ids = [int(topic_row.id)]
                    used_topic_ids_claimed = [int(topic_row.id)]

                if mv_choice:
                    # Motion/video slot: render -> self-judge ->
                    # approval gate -> queue (motion_video.py).
                    # A held/failed render creates no draft and no
                    # queue entry: the reservation is marked failed
                    # with the clear reason (notifications surface
                    # it) and the topic is released for a retry.
                    mv_family, mv_key = mv_choice
                    renders_used += 1
                    mv_outcome = motion_video.render_slot(
                        db=db, agent=agent, topic=topic,
                        family=mv_family, template_key=mv_key,
                        renderer=motion_video_renderer,
                    )
                    if mv_outcome.status != "rendered":
                        if mv_outcome.status == "judge_failed":
                            judge_held += 1
                        else:
                            render_failures += 1
                        if getattr(mv_outcome, "quota_kind", None) in (
                                "text", "image"):
                            # Wave 85: daily-quota refusal inside the
                            # render (script/render/gateway-art) marks
                            # the owner exhausted for this tick, same
                            # as the generation path. No render ever
                            # started, so the render cap is refunded --
                            # another owner may still render this
                            # tick. The reservation finalizes failed
                            # with the quota/reset reason and the topic
                            # is released (finally below).
                            quota_exhausted_users.setdefault(
                                agent.user_id, set()).add(
                                    mv_outcome.quota_kind)
                            renders_used = max(0, renders_used - 1)
                        failure_reason = (
                            mv_outcome.error
                            or "Motion/video generation did not complete"
                        )
                        continue
                    llm_type = "video"
                    content = mv_outcome.caption
                    media_url = mv_outcome.video_path
                    media_urls = [mv_outcome.video_path]
                    # Hashtags + guardrails + finalize below are
                    # shared with every other content type; the
                    # text/quote/carousel generation path is skipped.
                    out = {}
                else:
                    # Pick a content type for this slot.
                    mix = agent.content_mix or agent.content_types or {}
                    # Legacy categories: meme/educational/news/community/text
                    cat = pick_content_category(mix if isinstance(mix, dict) else {})
                    # Auto-upgrade: educational/news/community can pick quote/carousel or just text.
                    if cat in ["educational", "news", "community"]:
                        # If agent provided weights for LLM types, respect them.
                        w_text = float(mix.get("text_post") or 0.55) if isinstance(mix, dict) else 0.55
                        w_quote = float(mix.get("quote_image") or 0.2) if isinstance(mix, dict) else 0.2
                        w_car = float(mix.get("carousel_post") or 0.25) if isinstance(mix, dict) else 0.25
                        r = random.random() * max(w_text + w_quote + w_car, 1e-6)
                        if r < w_text:
                            llm_type = "text_post"
                        elif r < w_text + w_quote:
                            llm_type = "quote_image"
                        else:
                            llm_type = "carousel_post"
                    elif cat == "meme":
                        llm_type = "meme_post"
                    elif cat == "story":
                        llm_type = "story_image"
                    else:
                        llm_type = "text_post"

                    topic_id = int(used_topic_ids[0]) if used_topic_ids else 0

                    # Skill alignment: a picker template of this
                    # family governs the copy generation.
                    _fam = {"quote_image": "quote",
                            "carousel_post": "carousel",
                            "story_image": "story"}.get(llm_type)
                    _tpl_id = None
                    if _fam:
                        from backend.skill_injection import (
                            template_families_of as _fams_of,
                        )

                        for _tid in (getattr(agent, "preferred_templates",
                                             None) or []):
                            if _fam in _fams_of(str(_tid)):
                                _tpl_id = str(_tid)
                                break
                    req = ContentRequest(
                        agent_id=agent.id,
                        platform="facebook",
                        content_type=llm_type,  # type: ignore[arg-type]
                        template_id=_tpl_id,
                        spec=ViralPostSpec(
                            topic=f"[{cat}] {topic}",
                            tone=[x for x in [agent.tone or "engaging", agent.writing_style or "", "short"] if x],
                            include_question=(cat == "community"),
                        ),
                        max_chars=240 if cat == "story" else 600,
                    )
                    try:
                        res = engine.generate(agent=agent, req=req)
                        out = res.output or {}
                    except Exception as gen_exc:
                        # Daily-quota 429: defer this owner's other
                        # slots this tick (see quota_exhausted_users).
                        # The reservation below still finalizes as an
                        # honest failure and the topic is released.
                        # Wave 85: strict kind detection -- a provider
                        # key's quota 429 no longer marks the owner.
                        if _note_quota_exhaustion(agent.user_id, gen_exc):
                            failure_reason = safe_error_message(
                                gen_exc, failure_reason or
                                "Content generation did not complete")
                        generation_errors += 1
                        # Unclaim topic so it can be retried later.
                        try:
                            from backend.topics.service import release_topics

                            release_topics(db=db, topic_ids=used_topic_ids_claimed or used_topic_ids, status="new")
                        except Exception:
                            pass
                        continue

                    media_url = None
                    media_urls = []

                    if llm_type == "story_image":
                        # Stories are image-first; we render a vertical snapshot using the draft text.
                        story_text = str(out.get("story_text") or "").strip()
                        if not story_text:
                            story_text = str(out.get("body") or out.get("caption") or "").strip()
                        if not story_text:
                            story_text = str(topic).strip()

                        # Avoid hashtags spam in story snapshots.
                        story_text = story_text.split("\n\n#")[0].strip()

                        try:
                            raw = (agent.name or "agent").strip().lower()
                            handle = "".join([c for c in raw if c.isalnum() or c == "_"])[:15] or "agent"
                            asset = media_engine.generate(
                                MediaGenerateRequest(
                                    agent_id=agent.id,
                                    kind="twitter_style",
                                    text=story_text,
                                    template=str(getattr(agent, "story_template", "twitter_dark") or "twitter_dark"),
                                    display_name=agent.name,
                                    handle=f"@{handle}",
                                    verified=True,
                                    provider="render",
                                    size="1080x1920",
                                    return_b64=False,
                                )
                            )
                            media_url = asset.url
                        except Exception as media_exc:
                            # Wave 85: a daily image-quota refusal
                            # marks the owner exhausted (motion/render
                            # slots defer); reason stays honest.
                            if _note_quota_exhaustion(
                                    agent.user_id, media_exc):
                                failure_reason = safe_error_message(
                                    media_exc,
                                    "Daily image generation quota "
                                    "exhausted; it resets at midnight.")
                            media_url = None

                        # Store minimal content for audit logs; story publishing uses media_url.
                        content = story_text

                    elif llm_type == "meme_post": 
                        caption = str(out.get("caption") or "").strip() 
                        content = caption 
 
                        try: 
                            asset = media_engine.generate( 
                                MediaGenerateRequest( 
                                    agent_id=agent.id,
                                    kind="meme",
                                    top_text=str(out.get("top_text") or "").strip() or None,
                                    bottom_text=str(out.get("bottom_text") or "").strip() or None,
                                    image_prompt=str(out.get("image_prompt") or "").strip() or None,
                                    text=caption or topic,
                                    provider="render",
                                    size="1024x1024",
                                    return_b64=False,
                                )
                            )
                            media_url = asset.url
                        except Exception as media_exc:
                            if _note_quota_exhaustion(
                                    agent.user_id, media_exc):
                                failure_reason = safe_error_message(
                                    media_exc,
                                    "Daily image generation quota "
                                    "exhausted; it resets at midnight.")
                            media_url = None
                    elif llm_type == "quote_image": 
                        caption = str(out.get("caption") or "").strip() 
                        content = caption 
                        try: 
                            asset = media_engine.generate( 
                                MediaGenerateRequest( 
                                    agent_id=agent.id,
                                    kind="quote_image",
                                    text=str(out.get("quote") or "").strip() or topic,
                                    attribution=str(out.get("attribution") or "").strip() or None,
                                    image_prompt=str(out.get("image_prompt") or "").strip() or None,
                                    provider="render",
                                    size="1024x1024",
                                    return_b64=False,
                                )
                            )
                            media_url = asset.url
                        except Exception as media_exc:
                            if _note_quota_exhaustion(
                                    agent.user_id, media_exc):
                                failure_reason = safe_error_message(
                                    media_exc,
                                    "Daily image generation quota "
                                    "exhausted; it resets at midnight.")
                            media_url = None
                    elif llm_type == "carousel_post": 
                        caption = str(out.get("caption") or "").strip() 
                        content = caption
                        slides = out.get("slides") or []
                        try:
                            if not isinstance(slides, list) or not 2 <= len(slides) <= 10:
                                raise ValueError("Carousel requires 2 to 10 slides")
                            for slide in slides:
                                asset = media_engine.generate(MediaGenerateRequest(
                                    agent_id=agent.id, kind="carousel_slide", title=str(out.get("title") or "Carousel"),
                                    text=str(slide).strip(), provider="render", size="1024x1024", return_b64=False,
                                ))
                                if not asset.url:
                                    raise ValueError("Carousel image was not stored")
                                media_urls.append(asset.url)
                            media_url = media_urls[0]
                        except Exception as media_exc:
                            if _note_quota_exhaustion(
                                    agent.user_id, media_exc):
                                failure_reason = safe_error_message(
                                    media_exc,
                                    "Daily image generation quota "
                                    "exhausted; it resets at midnight.")
                            generation_errors += 1
                            from backend.topics.service import release_topics
                            release_topics(db=db, topic_ids=used_topic_ids_claimed, status="new")
                            continue
                    else: 
                        hook = str(out.get("hook") or "").strip() 
                        insight = str(out.get("insight") or "").strip() 
                        body = str(out.get("body") or "").strip() 
                        cta = str(out.get("call_to_action") or "").strip() 
                        try:
                            from backend.content_engine.postprocess import collapse_redundant_segments

                            hook, insight, body, cta = collapse_redundant_segments(hook=hook, insight=insight, body=body, cta=cta)
                        except Exception:
                            pass

                        content = "\n\n".join([x for x in [hook, insight, body, cta] if x]) 
 
                    if llm_type in {"story_image", "meme_post", "quote_image", "carousel_post"} and not media_url:
                        generation_errors += 1
                        continue

                # Occasional LLM hiccup: repeated paragraphs / duplicated blocks.
                try:
                    from backend.content_engine.postprocess import dedupe_repeated_text

                    content = dedupe_repeated_text(content)
                except Exception:
                    pass
 
                # Apply per-agent hashtag rules (permanent + sampled from bank). 
                # Stories are image-first; keep their stored text clean (no hashtag spam). 
                if llm_type != "story_image": 
                    try: 
                        from backend.content_engine.hashtags import apply_hashtag_strategy

                        content = apply_hashtag_strategy(
                            content=content,
                            suggested_hashtags=(out.get("hashtags") or []) if isinstance(out, dict) else [],
                            permanent_hashtags=agent.permanent_hashtags or [],
                            hashtag_bank=agent.hashtag_bank or [],
                            hashtags_per_post=agent.hashtags_per_post,
                            hashtags_strategy=agent.hashtags_strategy,
                            topic=topic,
                        )
                    except Exception:
                        pass

                if not str(content or "").strip():
                    generation_errors += 1
                    # Unclaim topic so it can be retried later.
                    try:
                        from backend.topics.service import release_topics

                        release_topics(db=db, topic_ids=used_topic_ids_claimed or used_topic_ids, status="new")
                    except Exception:
                        pass
                    continue

                # Guardrails: block scheduling if content violates rules.
                issues = validate_post(text=content, guardrails=agent.guardrails or {})
                if issues:
                    blocked_guardrails += 1
                    # Unclaim topic so it can be retried with a different draft.
                    try:
                        from backend.topics.service import release_topics

                        release_topics(db=db, topic_ids=used_topic_ids_claimed or used_topic_ids, status="new")
                    except Exception:
                        pass
                    continue

                # Product rule: feed text posts stay text-only. Image templates are for quote/image posts
                # and story snapshots only (see story_image flow above).

                # Approval gate, ONE rule for every content type
                # (text/quote/carousel/story/motion/video):
                # per-agent override -> admin global toggle,
                # default autonomous OFF. ON -> unapproved draft
                # carrying its slot time, waiting for a human
                # (counts toward the buffer above, so drafts do
                # not pile up); OFF -> scheduled approved,
                # publish-due sends it at its slot. Previously
                # the text path checked only preview_mode and
                # stayed "scheduled" unapproved, so the global
                # toggle never held text posts.
                approved = not motion_video.approval_required(agent)
                final_status = "scheduled" if approved else "draft"
                final_template_key = None
                final_content_json = None
                if mv_outcome is not None:
                    final_template_key = mv_outcome.template_key
                    final_content_json = {
                        "kind": "motion_video",
                        "family": mv_outcome.family,
                        "template_key": mv_outcome.template_key,
                        "topic": topic,
                        "script": mv_outcome.script_text,
                        "judge_score": mv_outcome.judge.get("score"),
                        "judge_passed": mv_outcome.judge.get("passed"),
                    }
                finalized = db.query(Post).filter(
                    Post.id == reservation_id, Post.post_status == "generating",
                    Post.generation_key == generation_key, Post.publish_started_at == lease_started,
                ).update({
                    Post.content: content, Post.media_url: media_url,
                    Post.media_urls: media_urls, Post.content_type: llm_type,
                    Post.post_status: final_status, Post.publish_started_at: None,
                    Post.approved: approved,
                    Post.approved_at: datetime.now(timezone.utc) if approved else None,
                    Post.template_key: final_template_key,
                    Post.content_json: final_content_json,
                }, synchronize_session=False)
                db.commit()
                if not finalized:
                    # A newer tick expired this lease while generation ran.
                    # Do not overwrite the replacement or reuse its topics.
                    continue
                completed = True
                db.expire(reserved)
                post = db.get(Post, reservation_id)

                # Caption A/B auto-apply (wave 8 deferred wiring):
                # opt-in per agent (caption_ab_auto_apply guardrail,
                # default OFF). OFF touches nothing — the finalized
                # post above is byte-identical to before this wiring.
                # ON rewrites this draft/scheduled post's caption to
                # the judge+hook winner, audited once (idempotent);
                # any failure keeps the original caption and never
                # blocks the slot. story_image is excluded: its
                # stored text is already rendered into the image, so
                # rewriting it would diverge from what publishes.
                if llm_type != "story_image":
                    from backend.caption_ab import (
                        maybe_auto_apply_autonomous_caption)

                    caption_ab_result = maybe_auto_apply_autonomous_caption(
                        db, agent=agent, post=post,
                        source="autonomous_scheduler",
                        validate=lambda text: validate_post(
                            text=text,
                            guardrails=agent.guardrails or {}))
                    if caption_ab_result.get("applied"):
                        content = caption_ab_result["caption"]

                # Lightweight activity log for visibility in the dashboard.
                try:
                    from backend.models.agent_action_log import AgentActionLog

                    db.add(AgentActionLog(
                        agent_id=agent.id, action_type="schedule_post",
                        target_id=str(post.id),
                        detail={"actor": f"agent:{agent.id}",
                                "source": "autonomous_scheduler"}))
                    db.commit()
                except Exception:
                    db.rollback()
                    logger.warning("Could not log generation for post %s", reservation_id)

                # Mark the claimed topic as used after a post is created.
                try:
                    from backend.topics.service import mark_topics_used

                    # Mark all used ids (claimed + reused) as "used"; idempotent and refreshes cache used_at.
                    mark_topics_used(db=db, topic_ids=used_topic_ids)
                except Exception:
                    db.rollback()
                    logger.warning("Could not mark topics used for post %s", reservation_id)
                created_total += 1
                if mv_outcome is not None:
                    motion_video_created += 1
                completed = True
            except Exception as slot_exc:
                # Safety net (Wave 85): a daily-quota 429 escaping
                # any other slot stage still marks the owner
                # exhausted for the tick, with the honest reason.
                if _note_quota_exhaustion(agent.user_id, slot_exc) \
                        and not failure_reason:
                    failure_reason = safe_error_message(
                        slot_exc,
                        "Daily generation quota exhausted; "
                        "it resets at midnight.")
                generation_errors += 1
                logger.exception("Generation failed for agent %s slot %s", agent.id, slot)
            finally:
                if not completed:
                    db.rollback()
                    db.query(Post).filter(
                        Post.id == reservation_id, Post.post_status == "generating",
                        Post.generation_key == generation_key, Post.publish_started_at == lease_started,
                    ).update({Post.post_status: "failed", Post.generation_key: None, Post.content: "", Post.error_message: failure_reason or "Content generation did not complete"}, synchronize_session=False)
                    db.commit()
                    if used_topic_ids_claimed:
                        from backend.topics.service import release_topics
                        release_topics(db=db, topic_ids=used_topic_ids_claimed, status="new")

        return {
            "created": created_total,
            "skipped_no_topics": skipped_no_topics,
            "blocked_guardrails": blocked_guardrails,
            "generation_errors": generation_errors,
            "generation_slots_used": generation_slots_used,
            "deferred_slots": deferred_slots,
            "quota_deferred_slots": quota_deferred_slots,
            "renders_used": renders_used,
            "deferred_renders": deferred_renders,
            "motion_video_created": motion_video_created,
            "render_failures": render_failures,
            "judge_held": judge_held,
            "unsupported_motion_skipped": unsupported_motion_skipped,
            "schedule_basis": schedule_basis,
        }
    finally:
        db.close()


def publish_due_scheduled_posts(*, user_id: int | None = None) -> dict:
    from backend.publishing import dispatch_due_posts
    return dispatch_due_posts(user_id=user_id)


@celery_app.task(name="comment_intelligence.tick")
def comment_intelligence_tick() -> dict:
    """
    Module 6 comment intelligence tick:
    fetch comments -> classify -> generate reply -> publish reply.
    """
    db: Session = SessionLocal()
    try:
        agents = db.query(Agent).filter(Agent.status == "active").all()
        results = []
        for agent in agents:
            try:
                r = run_comment_pipeline_for_agent(agent_id=agent.id, max_posts=5)
            except Exception:
                logger.exception("Comment processing failed for agent %s", agent.id)
                continue
            results.append(
                {
                    "agent_id": agent.id,
                    "fetched": r.fetched,
                    "classified": r.classified,
                    "replied": r.replied,
                    "skipped_spam": r.skipped_spam,
                }
            )
        return {"ok": True, "results": results}
    finally:
        db.close()


@celery_app.task(name="comment_monitor_worker.tick")
def comment_monitor_worker_tick() -> dict:
    """
    Alias for comment intelligence tick (monitor + reply pipeline).
    """
    return comment_intelligence_tick()


@celery_app.task(name="engagement.tick")
def engagement_tick(user_id: int | None = None) -> dict:
    """
    Module 7 engagement tick:
    autolike posts/comments, pin top comments (internal).
    """
    r = run_engagement_tick(user_id=user_id)
    return {
        "ok": True,
        "agents_processed": r.agents_processed,
        "posts_liked": r.posts_liked,
        "comments_liked": r.comments_liked,
        "comments_pinned": r.comments_pinned,
    }


@celery_app.task(name="analytics.tick")
def analytics_tick(user_id: int | None = None) -> dict:
    """
    Module 8 analytics collector:
    - followers growth (page fan_count time series)
    - post reach (impressions)
    - engagement rate + points
    """
    r = run_collector(user_id=user_id)
    # Wave 5: the collector just synced measured A/B results; apply
    # any decided winner to agents that opted in (default OFF, see
    # backend/wave5_features.py). Best-effort and idempotent — a
    # failure here never fails analytics collection.
    ab_applied = None
    try:
        from backend.wave5_features import apply_decided_ab_winners

        with SessionLocal() as _db:
            ab_applied = apply_decided_ab_winners(_db, user_id=user_id)
    except Exception:
        logger.exception("A/B winner auto-apply sweep failed")
    return {
        "ok": True,
        "pages_sampled": r.pages_sampled,
        "posts_sampled": r.posts_sampled,
        "analytics_rows_written": r.analytics_rows_written,
        "instagram_posts_sampled": r.instagram_posts_sampled,
        "instagram_rows_written": r.instagram_rows_written,
        "ab_winners": ab_applied,
    }


@celery_app.task(name="analytics_collector_worker.tick")
def analytics_collector_worker_tick() -> dict:
    """
    Alias for analytics tick.
    """
    return analytics_tick()


@celery_app.task(name="agent_engine.tick_all")
def agent_engine_tick_all() -> dict:
    """
    Run the agent workflow loop for all active agents (every 6 hours).
    """
    db: Session = SessionLocal()
    try:
        agent_ids = [a.id for a in db.query(Agent).filter(Agent.status == "active").order_by(Agent.id).all()]
    finally:
        db.close()
    if not agent_ids:
        return {"ok": True, "agent_count": 0}
    g = group(run_agent_cycle.s(aid) for aid in agent_ids)
    res = g.apply_async()
    return {"ok": True, "agent_count": len(agent_ids), "group_id": res.id}


@celery_app.task(name="comment_intelligence.run_for_agent")
def comment_intelligence_run_for_agent(agent_id: int) -> dict:
    try:
        from backend.dev.heartbeat import mark_start, mark_finish

        mark_start("comment_intelligence.run_for_agent", meta={"agent_id": int(agent_id)})
    except Exception:
        mark_start = None  # type: ignore[assignment]
        mark_finish = None  # type: ignore[assignment]

    try:
        r = run_comment_pipeline_for_agent(agent_id=agent_id, max_posts=10)
        out = {"ok": True, "agent_id": agent_id, "fetched": r.fetched, "classified": r.classified, "replied": r.replied, "skipped_spam": r.skipped_spam}
        try:
            if mark_finish:
                mark_finish("comment_intelligence.run_for_agent", ok=True, meta=out)
        except Exception:
            pass
        return out
    except Exception as e:
        try:
            if mark_finish:
                mark_finish("comment_intelligence.run_for_agent", ok=False, error=safe_error_message(e, "Comment check failed."), meta={"agent_id": int(agent_id)})
        except Exception:
            pass
        raise


@celery_app.task(name="engagement.run_for_agent")
def engagement_run_for_agent(agent_id: int) -> dict:
    r = run_engagement_tick(agent_id=agent_id, max_agents=1, max_posts_per_agent=3)
    return {"ok": True, "agent_id": agent_id, "posts_liked": r.posts_liked, "comments_liked": r.comments_liked, "comments_pinned": r.comments_pinned}


@celery_app.task(name="orchestrator.tick")
def orchestrator_tick(user_id: int | None = None) -> dict:
    """
    Module 9 Multi-Agent Orchestrator:
    fan-out per-agent loops so multiple agents can run concurrently.
    """
    db: Session = SessionLocal()
    try:
        agents_q = db.query(Agent).filter(Agent.status == "active")
        if user_id is not None:
            agents_q = agents_q.filter(Agent.user_id == user_id)
        agent_ids = [a.id for a in agents_q.order_by(Agent.id).all()]
    finally:
        db.close()

    jobs = []

    # Scheduler is global (creates posts and enqueues due ones).
    jobs.append(scheduler_tick.s(user_id=user_id))

    # Agent loops and comment management per agent.
    if agent_ids:
        jobs.append(group(run_agent_cycle.s(aid) for aid in agent_ids))
        jobs.append(group(engagement_run_for_agent.s(aid) for aid in agent_ids))

    # Analytics is global.
    jobs.append(analytics_tick.s(user_id=user_id))

    try:
        from backend.dev.heartbeat import mark_start, mark_finish

        mark_start("orchestrator.tick", meta={"agent_count": len(agent_ids)})
    except Exception:
        mark_start = None  # type: ignore[assignment]
        mark_finish = None  # type: ignore[assignment]

    try:
        async_result = group(jobs).apply_async()
        out = {"ok": True, "agent_count": len(agent_ids), "group_id": async_result.id}
        try:
            if mark_finish:
                mark_finish("orchestrator.tick", ok=True, meta=out)
        except Exception:
            pass
        return out
    except Exception as e:
        try:
            if mark_finish:
                mark_finish("orchestrator.tick", ok=False, error=safe_error_message(e, "Agent check failed."), meta={"agent_count": len(agent_ids)})
        except Exception:
            pass
        raise


@celery_app.task(name="post_scheduler_worker.publish_post")
def publish_post(post_id: int) -> dict:
    from backend.publishing import publish_prepared_post
    return publish_prepared_post(post_id)
