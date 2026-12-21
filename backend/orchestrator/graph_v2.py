"""Orchestrator v2 — LangGraph cycle for the autonomous influencer (Phase 1).

Pipeline: research -> draft -> judge -> human_gate -> publish -> adapt -> engage -> analyze.

- The JUDGE gate always applies: a failing draft is held and never publishes.
- The HUMAN gate is admin-toggleable (see ``backend/orchestrator/approval.py``)
  and defaults to AUTONOMOUS: the gate is skipped, the run proceeds, and a
  human only monitors. When approval is ON, the graph pauses with
  ``interrupt()`` and resumes only on an explicit approve/reject.
- Phase 1 publishes NOTHING to a platform: a passing, approved draft creates
  a Post row with ``approved=True`` and ``post_status='scheduled'``. Calling
  Facebook (or any other platform) is Phase 2.
- Phase 2 adds the ``adapt`` node after publish: one approved draft becomes
  one asset per selected page, each in that channel's own form (text /
  quote_image / story), rendered from the template library. Long drafts are
  split into a numbered series first. See ``backend/orchestrator/adapt.py``.
- P2 screenshot-repost mode (``run_cycle_v2(..., screenshot_url=...)``): the
  run captures a public post, judges the caption + credit line, respects the
  approval gate, enforces the 1-in-5 frequency guard, and adapts the repost
  to image/story forms ONLY (never text). See
  ``backend/orchestrator/screenshot_repost.py``.
- Importing this module needs no DB or LLM: engines are imported lazily
  inside the nodes, and the graph is compiled with a MemorySaver checkpointer.
  Every run is also persisted to the ``orchestrator_runs`` table.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from backend.orchestrator.judge import derive_topic_noun, score_draft
from backend.errors import safe_error_message

_CHECKPOINTER = MemorySaver()


class OrchestratorState(TypedDict, total=False):
    agent_id: int
    user_id: int
    topic: str | None
    draft_text: str | None
    media_kind: str | None
    caption_job_id: int | None
    # P2 carousel: slide dicts (see backend/orchestrator/carousel.py) when
    # media_kind == "carousel"; the draft_text is the post caption.
    carousel_slides: list[dict]
    carousel_keyword: str | None
    judge_score: float | None
    judge_reasons: list[str]
    judge_passed: bool
    # P3 sub-scores (rank-only): hook/flow/value/trend + composite, each
    # 0-100 or None, with label "ranking signal, not a prediction".
    # They NEVER gate publishing — the judge threshold (60) is the only
    # publish gate; sub-scores rank drafts for review only.
    subscores: dict | None
    human_decision: str | None  # approved | rejected | None
    publish_decision: str | None
    post_id: int | None
    # Phase 2 — per-channel adapted assets produced by the adapt node.
    adapted_assets: list[dict]
    series_id: str | None
    steps: list[str]
    errors: list[str]
    insights: list[str]
    # P2 screenshot-repost mode: the public post URL to capture, the
    # credit line derived from it ("via @handle on X"), and the raw
    # caption (without credit) the draft node produced. draft_text holds
    # the combined caption + credit line once the judge has scored it.
    screenshot_url: str | None
    screenshot_handle: str | None
    screenshot_credit: str | None
    screenshot_caption: str | None
    # P3 pacing: the agent's niche (e.g. "finance", "history"). When set,
    # the judge uses the niche's payoff interval instead of the 5.0s
    # global default; when absent, judge_node falls back to the agent's
    # stored niche, then to the global default. A per-run ``niche=``
    # argument to run_cycle_v2 overrides both (it is written here by
    # run_cycle_v2, never by callers directly).
    niche: str | None
    # Template whose skill governed the draft copy (picker selection),
    # so adapt renders the same template the copy was written for.
    draft_template_id: str | None
    # P3 fix (b): the payoff threshold the judge actually used for this
    # run (resolved from the run niche / agent niche / 5.0s default),
    # and the word timings the payoff check ran on, when supplied.
    # ``word_timings`` is an optional run input (dry-run / testing) —
    # the graph never invents timings.
    word_timings: list | None
    payoff_threshold_s: float | None
    # P3 fix (c): the trend sub-score input for this run (0-100 from the
    # pytrends helper, or None when the fragile Trends call returned
    # nothing). Set by judge_node; never a fallback number.
    trend_score: float | None
    # Gate resolution for this run (set by run_cycle_v2, not by callers directly).
    require_approval: bool
    auto_approve: bool
    # Wave 8 caption A/B auto-apply result for this run. Set ONLY when
    # the agent opted in (default OFF leaves state byte-identical).
    caption_ab: dict | None


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _steps(state: OrchestratorState, step: str) -> OrchestratorState:
    state["steps"] = [*state.get("steps", []), step]
    return state


def _errors(state: OrchestratorState, msg: str) -> OrchestratorState:
    state["errors"] = [*state.get("errors", []), msg]
    return state


# ---------------------------------------------------------------- nodes

def research_node(state: OrchestratorState) -> OrchestratorState:
    from backend.db.session import SessionLocal
    from backend.models.agent import Agent
    from backend.topics.service import claim_next_topic

    db = SessionLocal()
    try:
        agent = db.get(Agent, state["agent_id"])
        try:
            topic = claim_next_topic(db=db, agent_id=state["agent_id"])
        except Exception as exc:  # topic claim must never kill the run
            state = _errors(state, f"research: topic claim failed: {exc}")
            topic = None
        if topic is not None:
            state["topic"] = topic.title
            state = _steps(state, f"research: claimed topic {topic.id} ({topic.title!r})")
        else:
            fallback = (agent.description or "").strip() if agent else ""
            state["topic"] = fallback or "general"
            # Never invent a topic silently: record that we fell back.
            state = _steps(
                state,
                "research: no new topic claimed; using agent description as topic "
                f"({state['topic']!r})",
            )
        return state
    finally:
        db.close()


def _draft_text_from_output(output: dict) -> str:
    parts: list[str] = []
    body = (output.get("body") or "").strip()
    if body:
        parts.append(body)
    else:
        for key in ("hook", "insight", "call_to_action"):
            value = (output.get(key) or "").strip()
            if value:
                parts.append(value)
    hashtags = output.get("hashtags") or []
    if hashtags:
        parts.append(" ".join(str(h) for h in hashtags))
    return "\n\n".join(parts).strip()


def draft_node(state: OrchestratorState) -> OrchestratorState:
    # A draft_text input override exists ONLY for dry-run / testing.
    if state.get("draft_text"):
        return _steps(state, "draft: using supplied draft_text override (dry-run/test only)")
    from backend.content_engine.engine import ContentGenerationEngine
    from backend.content_engine.models import ContentRequest, ViralPostSpec
    from backend.db.session import SessionLocal
    from backend.models.agent import Agent

    db = SessionLocal()
    try:
        agent = db.get(Agent, state["agent_id"])
        if not agent:
            return _errors(state, f"draft: agent {state['agent_id']} not found")
        # Skill alignment: the picker-selected quote/carousel/story
        # template governs the draft copy, not just the render.
        # Video/motion templates have their own script paths.
        draft_template_id = None
        try:
            from backend.skill_injection import template_families_of

            for tid in (getattr(agent, "preferred_templates", None) or []):
                fams = template_families_of(str(tid))
                if fams and fams[0] in ("quote", "carousel", "story"):
                    draft_template_id = str(tid)
                    break
        except Exception:
            draft_template_id = None
        state["draft_template_id"] = draft_template_id
        try:
            engine = ContentGenerationEngine()
            response = engine.generate(
                agent=agent,
                req=ContentRequest(
                    agent_id=agent.id,
                    spec=ViralPostSpec(topic=state.get("topic") or "general"),
                    template_id=draft_template_id,
                ),
            )
            text = _draft_text_from_output(response.output or {})
        except Exception as exc:
            # No LLM / no provider keys in this environment: record the error
            # and stop. Never publish fabricated content.
            return _errors(state, f"draft: content generation failed: {exc}")
        if not text:
            return _errors(state, "draft: content engine returned empty text")
        state["draft_text"] = text
        return _steps(state, "draft: generated via ContentGenerationEngine")
    finally:
        db.close()


def judge_node(state: OrchestratorState) -> OrchestratorState:
    from backend.db.session import SessionLocal
    from backend.models.agent import Agent

    guardrails: dict = {}
    judge_language: str | None = None
    payoff_threshold_s = 5.0
    recent_posts: list[dict] = []
    db = SessionLocal()
    try:
        agent = db.get(Agent, state["agent_id"])
        guardrails = dict(agent.guardrails or {}) if agent else {}
        # Wave 74: judge verifies the copy is in the agent's caption
        # language (generation was directed; the result was unchecked).
        if agent is not None:
            from backend.content_engine.language import resolve_language

            judge_language = resolve_language(agent)
        # Wave 5 duplicate gate: the agent's own recent posts (same
        # page/agent scope) so a near-repost is held by the judge.
        # Guarded: a lookup failure never fails the run, it only skips
        # the duplicate check (recorded as skipped by the judge).
        try:
            from backend.models.post import Post

            rows = (
                db.query(Post)
                .filter(Post.agent_id == state["agent_id"])
                .order_by(Post.created_at.desc(), Post.id.desc())
                .limit(20)
                .all()
            )
            recent_posts = [{"id": r.id, "text": r.content or ""}
                            for r in rows if (r.content or "").strip()]
        except Exception:
            recent_posts = []
        # P3: per-niche payoff interval — state niche first, else the
        # agent's stored niche, else the global default (5.0s). The
        # pacing table is rank/tune only; it never affects approval.
        niche = state.get("niche") or (getattr(agent, "niche", "") or "")
        if niche:
            from backend.orchestrator.pacing import get_pacing

            payoff_threshold_s = float(
                get_pacing(db, niche).get("payoff_interval_s", 5.0)
            )
        # Wave 8 caption A/B auto-apply (deferred wiring): opt-in per
        # agent (caption_ab_auto_apply guardrail, default OFF). Runs
        # BEFORE the judge so the judge scores the text that will
        # actually publish. OFF is a strict no-op (no state/step/
        # audit change — byte-identical run). ON applies the
        # judge+hook winner once, audited in agent_action_logs;
        # any failure keeps the original draft. Carousel captions
        # (slide-derived) and screenshot reposts (caption + credit
        # line is the judged unit) are excluded.
        if (agent is not None and (state.get("draft_text") or "").strip()
                and state.get("media_kind") != "carousel"
                and not state.get("screenshot_url")):
            from backend.caption_ab import (
                caption_ab_auto_apply_enabled,
                maybe_auto_apply_autonomous_caption,
            )

            if caption_ab_auto_apply_enabled(guardrails):
                caption_ab_result = maybe_auto_apply_autonomous_caption(
                    db, agent=agent, caption=state.get("draft_text"),
                    topic=state.get("topic"),
                    source="autonomous_orchestrator")
                state["caption_ab"] = {
                    key: caption_ab_result.get(key)
                    for key in ("applied", "already_applied", "opt_in",
                                "failed", "winner_id",
                                "winner_strategy", "reason")
                }
                if caption_ab_result.get("applied"):
                    state["draft_text"] = caption_ab_result["caption"]
                    state = _steps(
                        state,
                        "caption_ab: auto-applied judge+hook winner "
                        f"({caption_ab_result.get('winner_strategy')}); "
                        "audited in agent action log")
                elif caption_ab_result.get("failed"):
                    state = _steps(
                        state,
                        "caption_ab: auto-apply failed — original "
                        "caption kept")
    finally:
        db.close()
    # P3 fix (b): record the threshold the judge is about to use, so a
    # run's result shows which niche interval decided the payoff check.
    state["payoff_threshold_s"] = payoff_threshold_s
    # P0: pass the topic noun for the swap-the-noun test (derived from the
    # state topic). Word timings are NOT in graph_v2 state by default —
    # they are not invented here; the payoff check is skipped when none
    # are supplied. A run may supply them via run_cycle_v2(word_timings=)
    # (dry-run / testing), in which case the payoff check runs for real.
    # P2: a carousel draft is judged slide-by-slide (cover 5-10 words,
    # one idea per slide, no repeated ideas, exactly one end CTA).
    # P2 screenshot-repost mode: the caption is judged TOGETHER with its
    # credit line (the published text), with require_credit=True — a
    # caption without credit hard-fails. The combined text becomes the
    # draft_text from here on; the raw caption is kept separately.
    if state.get("media_kind") == "carousel" and state.get("carousel_slides"):
        from backend.orchestrator.judge import score_carousel

        result = score_carousel(
            state["carousel_slides"], topic=state.get("topic"),
            guardrails=guardrails, language=judge_language,
        )
    else:
        draft_text = state.get("draft_text") or ""
        require_credit = False
        if state.get("screenshot_url"):
            require_credit = True
            state["screenshot_caption"] = draft_text
            credit = state.get("screenshot_credit") or ""
            if credit:
                draft_text = f"{draft_text}\n\n{credit}".strip()
                state["draft_text"] = draft_text
        result = score_draft(
            draft_text,
            guardrails=guardrails,
            topic=state.get("topic"),
            topic_noun=derive_topic_noun(state.get("topic")),
            require_credit=require_credit,
            payoff_threshold_s=payoff_threshold_s,
            word_timings=state.get("word_timings"),
            recent_posts=recent_posts or None,
            language=judge_language,
        )
    state["judge_score"] = float(result["score"])
    state["judge_reasons"] = list(result["reasons"])
    state["judge_passed"] = bool(result["passed"])
    state = _steps(state, f"judge: score={result['score']} passed={result['passed']}")
    if not result["passed"]:
        state = _steps(state, "judge: draft FAILED rubric — held, will not publish")
    # P3 sub-scores (rank-only): computed from the judge result and stored
    # on state AND persisted as a SubScore row. They NEVER gate publishing
    # — the judge threshold (60) is the only publish gate. The graph has
    # no draft id in state, so the row is stored with subject_id=0 (noted
    # here, never an invented id); the manual endpoints attach sub-scores
    # to their response instead of persisting.
    # P3 fix (c) — trend wiring (judge_node is the call point: trend is a
    # sub-score input, so it is fetched where sub-scores are computed,
    # for the run's topic as one keyword phrase). The pytrends helper is
    # ONE fragile signal and returns None on any failure / no data; a
    # failure is guarded here and can never fail the run.
    try:
        from backend.orchestrator.subscores import compute_subscores

        trend_score = None
        topic = state.get("topic")
        if topic:
            try:
                from backend.integrations.trends import trend_score_for_keywords

                trend_score = trend_score_for_keywords([str(topic)])
            except Exception as exc:  # Trends failure never fails the run
                state = _steps(state, f"judge: trend signal unavailable (guarded): {exc}")
        state["trend_score"] = trend_score
        subscores = compute_subscores(
            state.get("draft_text") or "",
            result, topic=state.get("topic"), trend_score=trend_score,
        )
        state["subscores"] = subscores
        from backend.models.sub_score import SubScore

        with SessionLocal() as persist_db:
            persist_db.add(SubScore(
                subject_type="draft", subject_id=0,
                agent_id=state.get("agent_id"),
                niche=(niche or "").strip() or None,
                hook=subscores["hook"], flow=subscores["flow"],
                value=subscores["value"], trend=subscores["trend"],
                composite=subscores["composite"], source="judge",
            ))
            persist_db.commit()
        state = _steps(
            state,
            "judge: sub-scores computed (ranking signal, not a prediction) — "
            "persisted with subject_id=0 (no draft id in graph state); "
            f"trend={trend_score}",
        )
    except Exception as exc:  # sub-score persistence must never fail the run
        state["subscores"] = state.get("subscores")
        state = _steps(state, f"judge: sub-scores skipped (guarded): {exc}")
    return state


def human_gate_node(state: OrchestratorState) -> OrchestratorState:
    # auto_approve is a test/dev-only escape hatch for a single run.
    if state.get("auto_approve"):
        state["human_decision"] = "approved"
        return _steps(state, "human_gate: auto_approve=True (test/dev only) — approved")
    if not state.get("require_approval", False):
        state["human_decision"] = "approved"
        return _steps(state, "human_gate: skipped (autonomous mode)")
    # Approval required: pause the graph until a human resumes it with a decision.
    decision = interrupt(
        {
            "draft_text": state.get("draft_text"),
            "judge_score": state.get("judge_score"),
            "judge_reasons": state.get("judge_reasons", []),
            "topic": state.get("topic"),
        }
    )
    state["human_decision"] = "approved" if decision == "approved" else "rejected"
    return _steps(state, f"human_gate: human decision={state['human_decision']}")


def publish_node(state: OrchestratorState) -> OrchestratorState:
    if not state.get("judge_passed"):
        state["publish_decision"] = "held: judge did not pass"
        return _steps(state, "publish: skipped — judge did not pass")
    if state.get("human_decision") != "approved":
        state["publish_decision"] = "held: human rejected"
        return _steps(state, "publish: skipped — human rejected")
    from backend.db.session import SessionLocal
    from backend.models.agent import Agent
    from backend.models.post import Post

    db = SessionLocal()
    try:
        agent = db.get(Agent, state["agent_id"])
        if not agent:
            return _errors(state, f"publish: agent {state['agent_id']} not found")
        # P2 screenshot-repost mode: the 1-in-5 frequency guard runs here
        # (after the judge + approval gate, before anything is created).
        # A blocked repost is held, never published.
        if state.get("media_kind") == "carousel" and state.get("carousel_slides"):
            state["publish_decision"] = "queued by carousel adapt (one post per selected Page)"
            return _steps(state, "publish: carousel — adapt creates the Page posts")
        content_type = "text"
        if state.get("screenshot_url"):
            from backend.orchestrator.screenshot_repost import (
                SCREENSHOT_CONTENT_TYPE,
                ScreenshotFrequencyBlocked,
                check_frequency_guard,
            )

            try:
                check_frequency_guard(db, agent.id)
            except ScreenshotFrequencyBlocked as exc:
                state["publish_decision"] = f"held: {exc}"
                return _steps(state, f"publish: skipped — {exc}")
            content_type = SCREENSHOT_CONTENT_TYPE
        post = Post(
            agent_id=agent.id,
            page_id=agent.page_id,
            content=state.get("draft_text") or "",
            content_type=content_type,
            post_status="queued",
            approved=True,
            approved_at=_utcnow(),
        )
        db.add(post)
        db.commit()
        db.refresh(post)
        state["post_id"] = post.id
        state["publish_decision"] = "queued for the next publishing tick"
        return _steps(state, f"publish: Post {post.id} created (queued, approved)")
    finally:
        db.close()


def _screenshot_adapt_node(state: OrchestratorState, db, agent, pages: list[dict]) -> OrchestratorState:
    """P2 screenshot-repost adapt: capture -> image/story assets only.

    The judge + approval gate already ran upstream, and the publish node
    already enforced the 1-in-5 frequency guard; the guard is checked
    again here (defense in depth — a resumed run re-checks). The captured
    screenshot is attached to the publish node's Post for the primary
    page; every other channel gets its own Post + ChannelAsset with
    source="screenshot". If the capture fails, the publish Post is held
    as an unapproved draft — a caption without its screenshot is not a
    repost. Failures are per-asset and never fail the run.
    """
    import os

    from backend.models.channel_asset import ChannelAsset
    from backend.models.post import Post
    from backend.orchestrator.adapt import adapt_screenshot_repost
    from backend.orchestrator.screenshot_repost import (
        SCREENSHOT_CONTENT_TYPE,
        ScreenshotFrequencyBlocked,
        check_frequency_guard,
    )
    from backend.orchestrator.screenshots import capture_post_screenshot
    from config.settings import settings

    url = state.get("screenshot_url") or ""
    try:
        # Exclude the Post this run's publish node just created, so the
        # run never counts its own repost against the guard.
        check_frequency_guard(
            db, agent.id,
            exclude_post_ids={state["post_id"]} if state.get("post_id") else None,
        )
    except ScreenshotFrequencyBlocked as exc:
        return _steps(state, f"adapt: screenshot repost skipped — {exc}")
    shot_dir = f"{settings.media_local_dir}/screenshots"
    os.makedirs(shot_dir, exist_ok=True)
    shot_name = f"{agent.id}-{uuid.uuid4().hex[:8]}.png"
    shot_path = f"{shot_dir}/{shot_name}"
    preview_url = f"/media-files/screenshots/{shot_name}"
    try:
        _, report = capture_post_screenshot(url=url, output_path=shot_path)
    except (ValueError, RuntimeError) as exc:
        if state.get("post_id"):
            post = db.get(Post, state["post_id"])
            if post is not None:
                post.post_status = "draft"
                post.approved = False
                post.approved_at = None
                post.error_message = safe_error_message(exc, "The screenshot could not be captured. The post was held as a draft.")
                db.commit()
        state = _errors(state, "adapt: screenshot capture failed")
        return _steps(state, "adapt: screenshot capture failed — publish post held as draft")
    specs = adapt_screenshot_repost(
        caption=state.get("screenshot_caption") or state.get("draft_text") or "",
        credit_line=state.get("screenshot_credit") or "",
        pages=pages,
        source_url=url,
    )
    if not specs:
        return _steps(state, "adapt: screenshot — no selected channel accepts image posts or stories")
    created: list[dict] = []
    feed_posts: dict[int, object] = {}
    for spec in specs:
        try:
            if spec.form == "story":
                # Story rides on the feed post (story_share), never a
                # second post with the same content.
                post = feed_posts.get(spec.page_id)
                if post is not None and getattr(agent, "story_enabled", False):
                    post.story_share = True
                    db.commit()
                continue
            if spec.form == "quote_image" and spec.page_id == agent.page_id and state.get("post_id"):
                post = db.get(Post, state["post_id"])
                post.media_url = preview_url
                post.media_urls = [preview_url]
            else:
                post = Post(
                    agent_id=agent.id,
                    page_id=spec.page_id,
                    content=spec.text,
                    content_type=SCREENSHOT_CONTENT_TYPE,
                    media_url=preview_url,
                    media_urls=[preview_url],
                    post_status="queued",
                    approved=True,
                    approved_at=_utcnow(),
                )
                db.add(post)
                db.flush()
            feed_posts[spec.page_id] = post
            asset = ChannelAsset(
                user_id=agent.user_id,
                agent_id=agent.id,
                post_id=post.id if post else None,
                platform=spec.platform,
                page_id=spec.page_id,
                form=spec.form,
                template_id=None,
                media_path=shot_path,
                text=spec.text,
                source="screenshot",
                source_url=url,
                status="queued",
            )
            db.add(asset)
            db.commit()
            created.append(
                {
                    "platform": spec.platform, "page_id": spec.page_id,
                    "form": spec.form, "template_id": "",
                    "post_id": post.id if post else None,
                    "media_path": shot_path, "preview_url": preview_url,
                    "source": "screenshot", "source_url": url,
                }
            )
        except Exception as exc:  # one bad asset must not fail the run
            db.rollback()
            state = _errors(state, f"adapt: screenshot {spec.platform}/{spec.form} failed: {exc}")
    state["adapted_assets"] = created
    return _steps(
        state,
        f"adapt: screenshot repost — {len(created)} asset(s), "
        f"capture={report.get('method')} ({report.get('selector') or 'viewport'})",
    )


def adapt_node(state: OrchestratorState) -> OrchestratorState:
    """Phase 2 — one approved draft -> one asset per selected channel.

    Runs after publish (only when the judge passed and a human approved or
    autonomous mode is on). For each page the influencer selected, build the
    forms that channel accepts (see backend/orchestrator/adapt.py), render
    template PNGs for image/story forms, and create a ChannelAsset + Post
    row per asset (scheduled, approved). Long drafts are split into a
    numbered series first (part n of m). A channel never receives a form it
    does not accept. Failures are per-asset and never fail the run.
    """
    if not state.get("judge_passed") or state.get("human_decision") != "approved":
        return _steps(state, "adapt: skipped — draft was held or rejected")
    from backend.db.session import SessionLocal
    from backend.models.agent import Agent
    from backend.models.channel_asset import ChannelAsset
    from backend.models.page import Page
    from backend.models.post import Post
    from backend.orchestrator.adapt import adapt_draft, adapt_series_parts
    from backend.orchestrator.splitter import is_long_form, split_long_form
    from config.settings import settings

    db = SessionLocal()
    try:
        agent = db.get(Agent, state["agent_id"])
        if not agent:
            return _errors(state, f"adapt: agent {state['agent_id']} not found")
        # Selected pages (M2M); fall back to the legacy primary page.
        selected = list(getattr(agent, "pages", None) or [])
        if not selected and agent.page_id:
            primary = db.get(Page, agent.page_id)
            selected = [primary] if primary else []
        if not selected:
            return _steps(state, "adapt: no pages selected for this influencer — no assets produced")
        pages = [{"id": int(p.id), "platform": str(p.platform or "")} for p in selected]
        preferred = list(getattr(agent, "preferred_templates", None) or [])
        # P2 screenshot-repost: capture the public post and adapt it to
        # image/story forms ONLY (never text), instead of the normal
        # draft adapt below. The judge + approval gate already ran.
        if state.get("screenshot_url"):
            return _screenshot_adapt_node(state, db, agent, pages)
        # P2 carousel: a multi-image quote_image asset, never a text post.
        # One Post per page (caption + all slide PNGs) and one
        # ChannelAsset per slide. The approval gate already ran upstream;
        # this branch only runs when the judge passed and the run was
        # approved (or autonomous mode is on) — see the guard above.
        if state.get("media_kind") == "carousel" and state.get("carousel_slides"):
            from backend.orchestrator.adapt import adapt_carousel

            specs = adapt_carousel(
                carousel=type("C", (), {
                    "slides": state["carousel_slides"],
                    "keyword": state.get("carousel_keyword"),
                })(),
                pages=pages, preferred_templates=preferred,
            )
            if not specs:
                return _steps(state, "adapt: carousel — no selected channel accepts quote_image")
            from backend.media_engine.providers.phase2_templates import render_template, style_kwargs_for_agent

            run_dir = f"{settings.media_local_dir}/channel_assets/{state['agent_id']}-{uuid.uuid4().hex[:8]}"
            import os

            os.makedirs(run_dir, exist_ok=True)
            style_kwargs = style_kwargs_for_agent(agent)
            created: list[dict] = []
            by_page: dict[int, list] = {}
            for spec in specs:
                by_page.setdefault(spec.page_id, []).append(spec)
            for page_id, page_specs in by_page.items():
                page_specs.sort(key=lambda s: s.carousel_index or 0)
                media_paths: list[str] = []
                try:
                    for idx, spec in enumerate(page_specs):
                        render_kwargs = dict(style_kwargs)
                        render_kwargs["slide_number"] = spec.carousel_index or (idx + 1)
                        render_kwargs["total_slides"] = spec.carousel_total or len(page_specs)
                        if spec.carousel_role == "end":
                            # Exactly one ask: no "Follow for more." second line.
                            render_kwargs["subtext"] = ""
                        result = render_template(
                            spec.template_id or "carousel_body",
                            text=spec.text,
                            display_name=agent.name,
                            handle=(getattr(agent, "persona", None) or {}).get("username") or f"@{agent.name}",
                            **render_kwargs,
                        )
                        media_path = (
                            f"{run_dir}/{spec.platform}-{page_id}-carousel-"
                            f"{spec.carousel_index or idx + 1}.png"
                        )
                        with open(media_path, "wb") as fh:
                            fh.write(result.png_bytes)
                        media_paths.append(media_path)
                    post = Post(
                        agent_id=agent.id, page_id=page_id,
                        content=state.get("draft_text") or "",
                        content_type="carousel",
                        media_urls=media_paths,
                        post_status="queued", approved=True,
                        approved_at=_utcnow(),
                    )
                    db.add(post)
                    db.flush()
                    for spec, media_path in zip(page_specs, media_paths):
                        asset = ChannelAsset(
                            user_id=agent.user_id, agent_id=agent.id,
                            post_id=post.id, platform=spec.platform,
                            page_id=page_id, form="quote_image",
                            template_id=spec.template_id or None,
                            media_path=media_path, text=spec.text,
                            source="carousel", status="queued",
                        )
                        db.add(asset)
                    db.commit()
                    created.append({
                        "platform": page_specs[0].platform, "page_id": page_id,
                        "form": "quote_image", "template_id": "carousel",
                        "post_id": post.id, "media_paths": media_paths,
                        "carousel_keyword": state.get("carousel_keyword"),
                        "slides": len(page_specs),
                    })
                except Exception as exc:  # one bad page must not fail the run
                    db.rollback()
                    state = _errors(state, f"adapt: carousel page {page_id} failed: {exc}")
            state["adapted_assets"] = created
            return _steps(state, f"adapt: carousel — {len(created)} page(s), "
                                 f"{sum(c['slides'] for c in created)} slide asset(s)")
        draft_text = state.get("draft_text") or ""
        if is_long_form(draft_text):
            split = split_long_form(draft_text)
            specs = adapt_series_parts(
                parts=split["parts"], series_id=split["series_id"],
                pages=pages, preferred_templates=preferred,
            )
            series_id = split["series_id"]
            state = _steps(state, f"adapt: long-form split into {len(split['parts'])} parts (series {series_id[:8]}…)")

        else:
            specs = adapt_draft(draft_text=draft_text, pages=pages, preferred_templates=preferred)
            series_id = None
        state["series_id"] = series_id
        if not specs:
            return _steps(state, "adapt: no forms accepted by the selected channels")

        from backend.media_engine.providers.phase2_templates import render_template, style_kwargs_for_agent

        run_dir = f"{settings.media_local_dir}/channel_assets/{state['agent_id']}-{uuid.uuid4().hex[:8]}"
        import os

        os.makedirs(run_dir, exist_ok=True)
        # Per-influencer palette + watermark (template bank): the agent's
        # template_colors override the template palette; watermark is ON by
        # default and falls back to the persona handle.
        style_kwargs = style_kwargs_for_agent(agent)
        created: list[dict] = []
        # One primary feed post per Page (per series part). Quote/story
        # forms are variants of that post, not extra posts with the same
        # text: a preferred quote template becomes the feed image and a
        # story form becomes story_share on the same row.
        from datetime import timedelta

        from backend.orchestrator.adapt import TEMPLATE_FORMS

        wants_quote = any(TEMPLATE_FORMS.get(str(t).split(":")[-1]) == "quote_image" for t in preferred)
        # Render the template whose skill governed the draft copy.
        _draft_tpl = state.get("draft_template_id")
        if _draft_tpl:
            for _spec in specs:
                if TEMPLATE_FORMS.get(str(_draft_tpl).split(":")[-1]) == _spec.form:
                    _spec.template_id = str(_draft_tpl)
        groups: dict[tuple[int, int | None], list] = {}
        for spec in specs:
            groups.setdefault((spec.page_id, spec.series_part), []).append(spec)
        for (page_id, series_part), group in groups.items():
            primary = next((x for x in group if x.form == "quote_image"), None) if wants_quote else None
            if primary is None:
                primary = next((x for x in group if x.form == "text"), group[0])
            story_spec = next((x for x in group if x.form == "story"), None)
            try:
                media_path: str | None = None
                if primary.form in {"quote_image", "story"}:
                    from backend.wave4 import resolve_render_style

                    base_template, user_style_kwargs = resolve_render_style(
                        db, user_id=agent.user_id,
                        template_id=primary.template_id or "quote")
                    from backend.media_engine.providers.phase2_templates import (
                        TEMPLATES as _PHASE2,
                    )

                    if base_template in _PHASE2:
                        result = render_template(
                            base_template,
                            text=primary.text,
                            display_name=agent.name,
                            handle=(getattr(agent, "persona", None) or {}).get("username") or f"@{agent.name}",
                            **{**style_kwargs, **user_style_kwargs},
                        )
                    elif base_template in ("twitter_light", "twitter_dark", "text_only"):
                        from backend.media_engine.providers.renderer import (
                            PillowRenderer,
                        )

                        result = PillowRenderer().render_twitter_style(
                            text=primary.text, title=None,
                            display_name=agent.name,
                            handle=(getattr(agent, "persona", None) or {}).get("username") or f"@{agent.name}",
                            template=base_template, size=(1080, 1080),
                        )
                    else:
                        # Legacy quote renderer ids (quote_1_* .. quote_9_*).
                        from backend.media_engine.providers.renderer import (
                            PillowRenderer,
                        )

                        result = PillowRenderer().render_quote_image(
                            text=primary.text, attribution=None,
                            size=(1080, 1080), template=base_template,
                        )
                    media_path = f"{run_dir}/{primary.platform}-{primary.page_id}-{primary.form}.png"
                    with open(media_path, "wb") as fh:
                        fh.write(result.png_bytes)
                part = int(series_part or 1)
                scheduled_time = _utcnow() + timedelta(hours=6 * (part - 1)) if part > 1 else None
                status = "scheduled" if scheduled_time else "queued"
                story_share = bool(story_spec and getattr(agent, "story_enabled", False))
                if page_id == agent.page_id and part == 1 and state.get("post_id"):
                    post = db.get(Post, state["post_id"])
                    post.content = primary.text
                    post.content_type = primary.form
                    post.media_urls = [media_path] if media_path else []
                    post.media_url = media_path
                    post.post_status = status
                    post.scheduled_time = scheduled_time
                    post.story_share = story_share
                else:
                    post = Post(
                        agent_id=agent.id,
                        page_id=page_id,
                        content=primary.text,
                        content_type=primary.form,
                        media_url=media_path,
                        media_urls=[media_path] if media_path else [],
                        post_status=status,
                        scheduled_time=scheduled_time,
                        approved=True,
                        approved_at=_utcnow(),
                        story_share=story_share,
                    )
                    db.add(post)
                    db.flush()
                asset = ChannelAsset(
                    user_id=agent.user_id,
                    agent_id=agent.id,
                    post_id=post.id if post else None,
                    platform=primary.platform,
                    page_id=page_id,
                    form=primary.form,
                    template_id=primary.template_id or None,
                    media_path=media_path,
                    text=primary.text,
                    series_id=primary.series_id,
                    series_part=primary.series_part,
                    series_total=primary.series_total,
                    source="draft",
                    status=status,
                )
                db.add(asset)
                db.commit()
                created.append(
                    {
                        "platform": primary.platform, "page_id": page_id,
                        "form": primary.form, "template_id": primary.template_id,
                        "post_id": post.id if post else None,
                        "media_path": media_path,
                        "series_id": primary.series_id, "series_part": primary.series_part,
                        "story_share": story_share,
                    }
                )
            except Exception as exc:  # one bad page must not fail the run
                db.rollback()
                state = _errors(state, f"adapt: {primary.platform}/{primary.form} failed: {exc}")
        state["adapted_assets"] = created
        return _steps(state, f"adapt: {len(created)} asset(s) across {len(pages)} page(s)")
    finally:
        db.close()


def engage_node(state: OrchestratorState) -> OrchestratorState:
    # P2: the engage step knows which comment keywords are live for this
    # influencer, so a comment carrying one can be matched to its action.
    # The lookup is read-only; sending stays gated (see
    # backend/engagement/keyword_actions.py:attempt_keyword_reply).
    try:
        from backend.engagement.keyword_actions import live_keywords

        keywords = live_keywords(state["agent_id"])
        state = _steps(state, f"engage: live keywords for agent: {keywords or 'none'}")
    except Exception as exc:  # lookup must never fail the run
        state = _steps(state, f"engage: live-keyword lookup skipped: {exc}")
    # Phase 1 publishes nothing to a platform, so there are no external
    # comments to fetch yet — skip the (network-bound) comment pipeline
    # entirely until at least one post is actually published.
    from backend.db.session import SessionLocal
    from backend.models.post import Post

    db = SessionLocal()
    try:
        published = (
            db.query(Post)
            .filter(Post.agent_id == state["agent_id"])
            .filter(Post.post_status == "published")
            .count()
        )
    finally:
        db.close()
    if not published:
        return _steps(state, "engage: no published posts yet — comment pipeline skipped")
    try:
        from backend.engagement.comment_intelligence.pipeline import (
            run_comment_pipeline_for_agent,
        )

        result = run_comment_pipeline_for_agent(agent_id=state["agent_id"])
        state = _steps(
            state,
            "engage: comment pipeline "
            f"fetched={getattr(result, 'fetched', 0)} "
            f"classified={getattr(result, 'classified', 0)} "
            f"replied={getattr(result, 'replied', 0)}",
        )
    except Exception as exc:  # engage must never fail the run
        state = _steps(state, f"engage: skipped (guarded): {exc}")
    return state


def analyze_node(state: OrchestratorState) -> OrchestratorState:
    """Read-only analytics: reuse counts from the DB, record insights, mutate nothing.

    Note: Post has no created_at column in this schema, so a true 30-day
    window is not possible yet — insights use all-time counts and say so.
    """
    from backend.db.session import SessionLocal
    from backend.models.agent import Agent
    from backend.models.post import Post

    db = SessionLocal()
    try:
        rows = db.query(Post).filter(Post.agent_id == state["agent_id"]).all()
        count = len(rows)
        avg_score = (
            sum(float(p.engagement_score or 0.0) for p in rows) / count if count else 0.0
        )
        total_points = sum(int(p.engagement_points or 0) for p in rows)
        insights = [
            f"{count} post(s) total (no 30d window: Post has no created_at yet)",
            f"avg engagement_score={avg_score:.2f}, total engagement_points={total_points}",
            "content_mix not adjusted yet (Phase 1 records insights only)",
        ]
        # P3 pacing: apply a measured update ONLY when a real measured
        # payoff/chapter signal exists for this agent's niche. There is
        # none in the DB today (Analytics has no retention/watch-time/
        # timing fields), so this no-ops and says so — never fabricate
        # a measurement to force an update.
        try:
            from backend.orchestrator.pacing import find_measured_pacing_signal

            agent = db.get(Agent, state["agent_id"]) if state.get("agent_id") else None
            niche = state.get("niche") or (getattr(agent, "niche", "") or "")
            signal = find_measured_pacing_signal(db, state["agent_id"])
            if signal["measured"] is not None:
                from backend.orchestrator.pacing import apply_measured_update

                updated = apply_measured_update(
                    db, niche, signal["measured"]["field"],
                    signal["measured"]["value"],
                    reason=signal["measured"]["reason"],
                )
                insights.append(
                    f"pacing: measured update for niche {niche or 'general'}: {updated}"
                    if updated else
                    f"pacing: measured signal for niche {niche or 'general'} "
                    "did not warrant an update"
                )
            else:
                insights.append(
                    f"pacing: no update for niche {niche or 'general'} — "
                    f"{signal['reason']}"
                )
        except Exception as exc:  # pacing must never fail the run
            insights.append(f"pacing: skipped (guarded): {exc}")
        state["insights"] = insights
        return _steps(state, "analyze: " + "; ".join(insights))
    finally:
        db.close()


# ---------------------------------------------------------------- routing

def _after_draft(state: OrchestratorState) -> str:
    return "judge" if state.get("draft_text") else END


def _after_judge(state: OrchestratorState) -> str:
    return "human_gate" if state.get("judge_passed") else END


def _after_human_gate(state: OrchestratorState) -> str:
    return "publish" if state.get("human_decision") == "approved" else END


def build_graph_v2():
    graph = StateGraph(OrchestratorState)
    graph.add_node("research", research_node)
    graph.add_node("draft", draft_node)
    graph.add_node("judge", judge_node)
    graph.add_node("human_gate", human_gate_node)
    graph.add_node("publish", publish_node)
    graph.add_node("adapt", adapt_node)
    graph.add_node("engage", engage_node)
    graph.add_node("analyze", analyze_node)
    graph.add_edge(START, "research")
    graph.add_edge("research", "draft")
    graph.add_conditional_edges("draft", _after_draft)
    graph.add_conditional_edges("judge", _after_judge)
    graph.add_conditional_edges("human_gate", _after_human_gate)
    graph.add_edge("publish", "adapt")
    graph.add_edge("adapt", "engage")
    graph.add_edge("engage", "analyze")
    graph.add_edge("analyze", END)
    return graph.compile(checkpointer=_CHECKPOINTER)


_GRAPH = build_graph_v2()


def _serializable_state(state: dict) -> dict:
    out: dict = {}
    for key, value in state.items():
        if key.startswith("__"):
            continue
        try:
            import json

            json.dumps(value)
            out[key] = value
        except (TypeError, ValueError):
            out[key] = str(value)
    return out


def _derive_status(state: dict, *, interrupted: bool, error: str | None = None) -> str:
    if error:
        return "failed"
    if interrupted:
        return "awaiting_approval"
    if str(state.get("publish_decision") or "").startswith("queued by carousel"):
        return "queued"
    if state.get("post_id"):
        return "published"
    if state.get("errors"):
        # e.g. draft generation failed before the judge ever ran: the run
        # failed, it was not "held" by the judge (judge_passed defaults False).
        return "failed"
    if state.get("human_decision") == "rejected":
        return "rejected"
    if state.get("judge_passed") is False:
        return "held"
    if str(state.get("publish_decision") or "").startswith("held:"):
        # e.g. the screenshot frequency guard held the run after the
        # judge passed — the run did not publish, it was held.
        return "held"
    return "done"


def _persist_run(
    *, agent_id: int, user_id: int, thread_id: str, state: dict,
    interrupted: bool, error: str | None = None,
):
    from backend.db.session import SessionLocal
    from backend.models.orchestrator_run import OrchestratorRun

    status = _derive_status(state, interrupted=interrupted, error=error)
    with SessionLocal() as db:
        run = db.query(OrchestratorRun).filter(OrchestratorRun.thread_id == thread_id).one_or_none()
        if run is None:
            run = OrchestratorRun(
                agent_id=agent_id, user_id=user_id, thread_id=thread_id,
                status=status, judge_score=state.get("judge_score"),
                state_json=_serializable_state(state), error=error,
            )
            db.add(run)
        else:
            run.status = status
            run.judge_score = state.get("judge_score")
            run.state_json = _serializable_state(state)
            run.error = error
        db.commit()
        db.refresh(run)
        run_id = run.id
        db.expunge(run)
    return {"run_id": run_id, "status": status}


def _resolve_require_approval(
    *, agent_id: int, require_approval: bool | None, auto_approve: bool,
) -> bool:
    """Explicit arg > auto_approve escape hatch > per-agent/global setting."""
    if require_approval is not None:
        return bool(require_approval)
    if auto_approve:
        return False
    from backend.db.session import SessionLocal
    from backend.models.agent import Agent
    from backend.orchestrator.approval import effective_require_human_approval

    with SessionLocal() as db:
        agent = db.get(Agent, agent_id)
        guardrails = dict(agent.guardrails or {}) if agent else {}
    return effective_require_human_approval(guardrails)


def run_cycle_v2(
    agent_id: int,
    user_id: int,
    *,
    draft_text: str | None = None,
    auto_approve: bool = False,
    require_approval: bool | None = None,
    media_kind: str | None = None,
    carousel_slides: list[dict] | None = None,
    carousel_keyword: str | None = None,
    screenshot_url: str | None = None,
    screenshot_handle: str | None = None,
    niche: str | None = None,
    word_timings: list | None = None,
) -> dict:
    """Start one orchestrator v2 cycle. Returns {thread_id, run_id, status, state}.

    Screenshot-repost mode: pass ``screenshot_url`` (a public post URL)
    and, when the author cannot be derived from it, ``screenshot_handle``.
    The credit line is derived up front (ValueError when no author can be
    determined); the caption is judged with the credit line attached and
    the 1-in-5 frequency guard is enforced at publish time.

    P3 fix (b): ``niche`` is a per-run override for the judge's payoff
    threshold (and the analyze node's niche): it is written into graph
    state ahead of the agent's stored niche, so e.g. ``niche="documentary"``
    judges the run at 180s instead of the 5.0s default. When absent, the
    judge resolves state niche → agent's stored niche → global default,
    exactly as before. ``word_timings`` (optional) supplies the timings
    the payoff check runs on; without them the check is skipped, never
    fabricated.
    """
    from backend.db.session import SessionLocal
    from backend.models.agent import Agent

    with SessionLocal() as db:
        agent = db.get(Agent, agent_id)
        if not agent or agent.user_id != user_id:
            raise ValueError(f"Agent {agent_id} not found for this user")

    # P2 screenshot-repost mode: validate the URL + derive the credit line
    # BEFORE the graph starts, so a bad URL or missing author fails fast
    # instead of mid-run.
    screenshot_credit = None
    if screenshot_url:
        from backend.orchestrator.screenshot_repost import credit_line_for
        from backend.orchestrator.screenshots import validate_screenshot_url

        screenshot_url = validate_screenshot_url(screenshot_url, allow_file=False)
        screenshot_credit = credit_line_for(screenshot_url, handle=screenshot_handle)

    thread_id = f"v2-{agent_id}-{uuid.uuid4().hex[:12]}"
    config = {"configurable": {"thread_id": thread_id}}
    initial: OrchestratorState = {
        "agent_id": agent_id,
        "user_id": user_id,
        "draft_text": draft_text,
        "media_kind": media_kind,
        "caption_job_id": None,
        "carousel_slides": list(carousel_slides or []),
        "carousel_keyword": carousel_keyword,
        "screenshot_url": screenshot_url,
        "screenshot_handle": screenshot_handle,
        "screenshot_credit": screenshot_credit,
        "screenshot_caption": None,
        "niche": niche,
        "word_timings": list(word_timings) if word_timings is not None else None,
        "payoff_threshold_s": None,
        "trend_score": None,
        "judge_score": None,
        "judge_reasons": [],
        "judge_passed": False,
        "subscores": None,
        "human_decision": None,
        "publish_decision": None,
        "post_id": None,
        "adapted_assets": [],
        "series_id": None,
        "steps": [],
        "errors": [],
        "insights": [],
        "require_approval": _resolve_require_approval(
            agent_id=agent_id, require_approval=require_approval, auto_approve=auto_approve
        ),
        "auto_approve": bool(auto_approve),
    }
    try:
        result = _GRAPH.invoke(initial, config=config)
    except Exception as exc:
        _persist_run(
            agent_id=agent_id, user_id=user_id, thread_id=thread_id,
            state=dict(initial), interrupted=False, error=safe_error_message(exc, "That run could not be completed. Try again."),
        )
        raise
    interrupted = "__interrupt__" in (result or {})
    persisted = _persist_run(
        agent_id=agent_id, user_id=user_id, thread_id=thread_id,
        state=dict(result or {}), interrupted=interrupted,
    )
    return {
        "thread_id": thread_id,
        "run_id": persisted["run_id"],
        "status": persisted["status"],
        "state": _serializable_state(dict(result or {})),
    }


def resume_run_v2(thread_id: str, decision: str) -> dict:
    """Resume an interrupted run with a human decision ('approved' | 'rejected').

    Raises ValueError if the run is not actually awaiting approval (e.g. it
    ran in autonomous mode) — the API maps that to HTTP 409.
    """
    if decision not in {"approved", "rejected"}:
        raise ValueError("decision must be 'approved' or 'rejected'")
    from backend.db.session import SessionLocal
    from backend.models.orchestrator_run import OrchestratorRun

    with SessionLocal() as db:
        run = db.query(OrchestratorRun).filter(OrchestratorRun.thread_id == thread_id).one_or_none()
        if not run:
            raise ValueError(f"Orchestrator run {thread_id} not found")
        if run.status != "awaiting_approval":
            raise ValueError(
                f"Run {thread_id} is not awaiting approval (status={run.status}) — "
                "autonomous mode runs do not pause for a human decision"
            )
        agent_id, user_id = run.agent_id, run.user_id
        db.expunge(run)

    config = {"configurable": {"thread_id": thread_id}}
    result = _GRAPH.invoke(Command(resume=decision), config=config)
    interrupted = "__interrupt__" in (result or {})
    persisted = _persist_run(
        agent_id=agent_id, user_id=user_id, thread_id=thread_id,
        state=dict(result or {}), interrupted=interrupted,
    )
    return {
        "thread_id": thread_id,
        "run_id": persisted["run_id"],
        "status": persisted["status"],
        "state": _serializable_state(dict(result or {})),
    }
