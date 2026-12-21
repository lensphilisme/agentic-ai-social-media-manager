"""Manual Studio service layer (workstream D).

One code path for manual and autonomous: every manual flow reuses the
same services the LangGraph orchestrator uses — ContentGenerationEngine
for drafts, the deterministic judge for AI-assisted drafts, the discovery
service for link fetch/summarise, the video pipeline for long→shorts, and
the Post model / scheduler mechanism for publishing and scheduling.

Rules enforced here (not duplicated in the routes):
- Typed manual posts are the user's own words: NO judge gate, only the
  shared guardrails check (same as POST /posts).
- Every AI-assisted draft passes the judge; its score/reasons are returned
  to the UI, and a failing draft is held — never published.
- Scheduling reuses the existing scheduled-Post mechanism (post_status =
  "scheduled" + scheduled_time); publish-now reuses dispatch_post.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.content_engine.engine import ContentGenerationEngine
from backend.errors import safe_error_message
from backend.content_engine.models import ContentRequest, ViralPostSpec
from backend.integrations import discovery as _discovery
from backend.models.agent import Agent
from backend.models.page import Page
from backend.models.post import Post
from backend.orchestrator.carousel import build_carousel, render_carousel
from backend.orchestrator.judge import score_carousel, score_draft
from backend.publishing import dispatch_post
from backend.security.guardrails import validate_post
from backend.validation import validate_scheduled_time

# Indirection so tests can stub the network fetch without touching the
# discovery module itself: patch ``backend.manual.service.fetch_article``.
fetch_article = _discovery.extract_article


# ---------------------------------------------------------------------------
# Agent + page resolution
# ---------------------------------------------------------------------------

def get_owned_agent(db: Session, agent_id: int, user_id: int) -> Agent:
    agent = db.get(Agent, agent_id)
    if not agent or agent.user_id != user_id:
        raise HTTPException(status_code=404, detail="Agent / influencer not found")
    return agent


def selected_pages(db: Session, agent: Agent) -> list[Page]:
    """The agent's selected pages (M2M), primary first, legacy fallback."""
    from backend.page_selection import selected_pages as _selected_pages

    return _selected_pages(db, agent)


def validate_page_selection(
    db: Session, agent: Agent, page_ids: list[int] | None, user_id: int
) -> list[Page]:
    """Resolve the requested pages, in order.

    Empty/omitted selection means "all of the agent's selected pages".
    Any id that is unknown, belongs to another user, or is not among the
    agent's selected pages is a 400 — never silently dropped.
    """
    selected = selected_pages(db, agent)
    if not selected:
        raise HTTPException(status_code=400, detail="Agent has no pages selected")
    allowed = {int(p.id): p for p in selected}
    if not page_ids:
        return selected
    wanted = list(dict.fromkeys(int(pid) for pid in page_ids))
    unknown = [pid for pid in wanted if pid not in allowed]
    if unknown:
        # Distinguish "does not exist / not yours" from "not selected for
        # this influencer" only in the message; both are 400.
        existing = {int(p.id) for p in db.query(Page).filter(Page.id.in_(unknown)).all()}
        not_found = [pid for pid in unknown if pid not in existing]
        not_selected = [pid for pid in unknown if pid in existing]
        detail = []
        if not_found:
            detail.append(f"Pages not found: {not_found}")
        if not_selected:
            detail.append(
                f"Pages not selected for this agent: {not_selected}"
            )
        raise HTTPException(status_code=400, detail="; ".join(detail))
    return [allowed[pid] for pid in wanted]


# ---------------------------------------------------------------------------
# Post creation (shared by typed + approved-AI flows)
# ---------------------------------------------------------------------------

def post_to_dict(post: Post) -> dict:
    return {
        "id": post.id,
        "agent_id": post.agent_id,
        "page_id": post.page_id,
        "content": post.content,
        "media_url": post.media_url,
        "media_urls": list(post.media_urls or []),
        "content_type": post.content_type,
        "post_status": post.post_status,
        "scheduled_time": post.scheduled_time.isoformat() if post.scheduled_time else None,
        "published_time": post.published_time.isoformat() if post.published_time else None,
        "approved": post.approved,
    }


def create_posts_for_pages(
    db: Session,
    *,
    agent: Agent,
    pages: list[Page],
    content: str,
    content_type: str = "text_post",
    media_url: str | None = None,
    media_urls: list[str] | None = None,
    scheduled_time: datetime | None = None,
    publish_now: bool = False,
    content_json: dict | None = None,
    story_share: bool | None = None,
    idempotency_key: str | None = None,
) -> list[Post]:
    """Create one Post per page via the existing Post/scheduler mechanism.

    Guardrails (the shared safety check, same as POST /posts) still apply
    to manual text; the judge does NOT — callers decide that upstream.

    ``idempotency_key`` (optional, caller-generated per submit): a repeat
    call with the same key + same payload returns the original posts
    instead of creating duplicates that would each publish (double-click,
    client retry after a timeout). Same key + different payload is a 409.
    Without a key behaviour is unchanged: identical reposts stay allowed.
    """
    text = (content or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Post text is empty")
    issues = validate_post(text=text, guardrails=dict(agent.guardrails or {}))
    if issues:
        raise HTTPException(status_code=400, detail={"guardrails_blocked": issues})
    if scheduled_time is not None and not publish_now:
        try:
            scheduled_time = validate_scheduled_time(scheduled_time)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
    if publish_now and scheduled_time is not None:
        raise HTTPException(status_code=400, detail="Choose either publish now or a scheduled time, not both")

    approved = bool(publish_now or scheduled_time is not None)
    request_keys: dict[int, str] = {}
    fingerprint = None
    if idempotency_key:
        fingerprint = hashlib.sha256(json.dumps({
            "agent_id": agent.id, "page_ids": [int(pg.id) for pg in pages],
            "content": text, "content_type": content_type,
            "media_url": media_url, "media_urls": list(media_urls or []),
            "scheduled_time": scheduled_time.isoformat() if scheduled_time else None,
            "publish_now": publish_now, "story_share": story_share,
            "content_json": content_json,
        }, sort_keys=True, default=str).encode()).hexdigest()
        for page in pages:
            request_keys[int(page.id)] = f"{agent.user_id}:{idempotency_key}:{int(page.id)}"
        existing = db.query(Post).filter(
            Post.request_key.in_(list(request_keys.values()))).all()
        if existing:
            if len(existing) != len(request_keys) or any(
                    e.request_fingerprint != fingerprint for e in existing):
                raise HTTPException(status_code=409, detail=(
                    "Idempotency key was already used for different content"))
            by_page = {e.page_id: e for e in existing}
            # Already created (and dispatched if publish_now): return as-is,
            # never dispatch again -- the publish CAS is the second guard.
            return [by_page[int(pg.id)] for pg in pages]
    created: list[Post] = []
    for page in pages:
        post = Post(
            request_key=request_keys.get(int(page.id)),
            request_fingerprint=fingerprint if idempotency_key else None,
            agent_id=agent.id,
            page_id=int(page.id),
            content=text,
            media_url=media_url,
            media_urls=list(media_urls or []),
            content_type=content_type,
            scheduled_time=None if publish_now else scheduled_time,
            post_status="queued" if publish_now else ("scheduled" if scheduled_time else "draft"),
            approved=approved,
            approved_at=datetime.now(timezone.utc) if approved else None,
            content_json=content_json,
            story_share=story_share,
        )
        db.add(post)
        created.append(post)
    try:
        db.commit()
    except IntegrityError:
        # Concurrent duplicate submit won the unique request_key race.
        db.rollback()
        if not idempotency_key:
            raise
        existing = db.query(Post).filter(
            Post.request_key.in_(list(request_keys.values()))).all()
        if len(existing) == len(request_keys) and all(
                e.request_fingerprint == fingerprint for e in existing):
            by_page = {e.page_id: e for e in existing}
            return [by_page[int(pg.id)] for pg in pages]
        raise HTTPException(status_code=409, detail=(
            "Idempotency key was already used for different content")) from None
    for post in created:
        db.refresh(post)
    if publish_now:
        for post in created:
            dispatch_post(post.id)
            db.refresh(post)
    return created


# ---------------------------------------------------------------------------
# Draft composition (same shape the Studio UI already composes from engine output)
# ---------------------------------------------------------------------------

def _join_hashtags(raw) -> str:
    tags = [str(t or "").strip() for t in (raw if isinstance(raw, list) else [])]
    tags = [t if t.startswith("#") else f"#{t.replace(' ', '')}" for t in tags if t]
    return f"\n\n{' '.join(tags)}" if tags else ""


def compose_engine_text(output: dict, content_type: str) -> str:
    """Turn a ContentGenerationEngine output dict into post text."""
    get = lambda k: output.get(k)  # noqa: E731
    if content_type == "text_post":
        seen: list[str] = []
        for k in ("hook", "insight", "body", "call_to_action"):
            part = str(get(k) or "").strip()
            if part and part not in seen:
                seen.append(part)
        body = "\n\n".join(seen)
        return f"{body}{_join_hashtags(get('hashtags'))}".strip()
    if content_type in ("caption", "meme_post", "quote_image", "carousel_post"):
        caption = str(get("caption") or "").strip()
        return f"{caption}{_join_hashtags(get('hashtags'))}".strip()
    if content_type == "story_image":
        return str(get("story_text") or "").strip()
    if content_type == "hashtags":
        return _join_hashtags(get("hashtags")).strip()
    if content_type == "reel_script":
        hook = str(get("hook") or "").strip()
        beats = [f"- {b}" for b in (get("beats") or []) if isinstance(b, str)]
        cta = str(get("call_to_action") or "").strip()
        caption = str(get("caption") or "").strip()
        body = "\n\n".join([x for x in [hook, "\n".join(beats), cta] if x])
        return f"{caption}\n\n{body}{_join_hashtags(get('hashtags'))}".strip() if caption else f"{body}{_join_hashtags(get('hashtags'))}".strip()
    return str(output or "").strip()


def judge_text(agent: Agent, text: str, *, topic: str | None = None,
               language: str | None = None, page=None) -> dict:
    """Score a draft with the same deterministic judge the orchestrator uses.

    P3: the result also carries ``subscores`` (hook/flow/value/trend +
    composite, "ranking signal, not a prediction"). Sub-scores rank
    drafts for review only — they never change the judge verdict and
    never appear in any publish decision path.
    """
    from backend.orchestrator.subscores import compute_subscores

    from backend.content_engine.language import resolve_expected_language

    result = score_draft(
        text or "", guardrails=dict(agent.guardrails or {}), topic=topic,
        language=resolve_expected_language(language, agent, page))
    result["subscores"] = compute_subscores(text or "", result, topic=topic)
    return result


def carousel_draft(
    *,
    agent: Agent,
    topic: str,
    ideas,
    style: str = "general",
    keyword: str | None = None,
    hook_formula: str = "numbered",
    hook_text: str | None = None,
    language: str | None = None,
    page=None,
    typed: bool = False,
    slides: list | None = None,
    caption: str | None = None,
) -> dict:
    """Build a P2 carousel (slides + caption) and judge-score it.

    ``typed=True`` means the slides are the user's own words: NO judge
    gate (guardrails only, applied at publish time by
    ``create_posts_for_pages``). Otherwise the carousel is AI-assisted
    and is scored by ``score_carousel``; ``publishable`` is False on a
    failing score and the caller must hold it (422 at publish time).
    Rendering is done by the route (it owns media storage).
    """
    if slides:
        # Edited draft: use the saved slides exactly as reviewed.
        from backend.orchestrator.carousel import carousel_from_slides

        carousel = carousel_from_slides(
            topic=topic, slides=slides, style=style, keyword=keyword,
            hook_formula=hook_formula, caption=caption,
        )
    else:
        from backend.orchestrator.carousel import build_carousel as _build

        carousel = _build(
            topic=topic, ideas=list(ideas or []), keyword=keyword,
            style=style, hook_formula=hook_formula, hook_text=hook_text,
        )
    if typed:
        judge = None
        publishable = True
    else:
        from backend.content_engine.language import resolve_expected_language

        judge = score_carousel(
            [s.to_dict() for s in carousel.slides],
            topic=topic, guardrails=dict(agent.guardrails or {}),
            language=resolve_expected_language(language, agent, page),
        )
        publishable = bool(judge["passed"])
        # P3: rank-only sub-scores on the carousel judge result (same
        # mapping as drafts; score_carousel nests base checks under
        # base_* keys, which compute_subscores reads as a fallback).
        from backend.orchestrator.subscores import compute_subscores

        judge["subscores"] = compute_subscores(
            carousel.caption or "", judge, topic=topic
        )
    return {
        "carousel": carousel,
        "slides": [s.to_dict() for s in carousel.slides],
        "caption": carousel.caption,
        "topic": topic,
        "style": carousel.style,
        "keyword": carousel.keyword,
        "hook_formula": carousel.hook_formula,
        "judge": judge,
        "publishable": publishable,
    }


def render_carousel_slides(agent: Agent, user_id: int, carousel) -> list[dict]:
    """Render a carousel's slides to real PNGs in local media storage.

    Returns the slide dicts with ``media_url`` set (``/media-files/...``).
    The summary slide is watermarked via the agent's style kwargs so it
    survives screenshots.
    """
    import uuid as _uuid

    from backend.media_engine.providers.phase2_templates import style_kwargs_for_agent
    from config.settings import settings

    out_dir = f"{settings.media_local_dir}/manual_uploads/user_{user_id}/carousel-{_uuid.uuid4().hex[:12]}"
    render_carousel(carousel, out_dir=out_dir, style_kwargs=style_kwargs_for_agent(agent))
    # The PNGs already live under media_local_dir, so their served URL is
    # the path relative to that root (same convention as LocalMediaStorage).
    from pathlib import Path

    root = Path(settings.media_local_dir)
    slides = [s.to_dict() for s in carousel.slides]
    for slide, obj in zip(slides, carousel.slides):
        rel = Path(obj.png_path).relative_to(root).as_posix()
        slide["media_url"] = f"/media-files/{rel}"
    return slides


def draft_from_prompt(
    *, agent: Agent, topic: str, content_type: str = "text_post",
    language: str | None = None, page=None,
) -> dict:
    """Draft via ContentGenerationEngine, then judge-score it. No keys → the
    engine raises RuntimeError with a clear message (never a fake draft)."""
    topic = (topic or "").strip()
    if not topic:
        raise HTTPException(status_code=400, detail="Topic/prompt is required")
    engine = ContentGenerationEngine()
    req = ContentRequest(
        agent_id=agent.id,
        platform="facebook",
        content_type=content_type,  # type: ignore[arg-type]
        spec=ViralPostSpec(topic=topic),
        max_chars=600,
    )
    res = engine.generate(agent=agent, req=req)
    draft = compose_engine_text(dict(res.output or {}), content_type)
    result = judge_text(agent, draft, topic=topic, language=language,
                        page=page)
    return {
        "draft": draft,
        "topic": topic,
        "content_type": content_type,
        "provider": res.provider,
        "judge": result,
        "publishable": bool(result["passed"]),
    }


def draft_from_link(
    *, agent: Agent, url: str, content_type: str = "text_post"
) -> dict:
    """Fetch + summarise a link via the discovery service, draft from it,
    judge-score the draft. The fetch is the real Trafilatura extraction;
    failures raise a clear RuntimeError (surfaced as 400/502 by the route)."""
    url = (url or "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="URL is required")
    page = fetch_article(url)
    title = (page.title or "").strip()
    excerpt = " ".join((page.text or "").split())[:800]
    topic = f"{title} — {excerpt[:300]}" if title else excerpt[:300]
    if not topic.strip():
        raise RuntimeError(f"No usable text extracted from {url}")
    drafted = draft_from_prompt(agent=agent, topic=topic, content_type=content_type)
    drafted["source_url"] = url
    drafted["source_title"] = title or None
    drafted["source_excerpt"] = excerpt
    return drafted


# ---------------------------------------------------------------------------
# P2 screenshot-repost (link -> screenshot -> caption -> judge -> post/schedule)
# ---------------------------------------------------------------------------

def screenshot_repost(
    db: Session,
    *,
    agent: Agent,
    pages: list[Page],
    url: str,
    caption: str,
    handle: str | None = None,
    scheduled_time: datetime | None = None,
    publish_now: bool = False,
    default_scheduled: bool = False,
) -> dict:
    """Manual screenshot-repost flow (shared rules, see
    ``backend/orchestrator/screenshot_repost.py``).

    Order matters: validate URL + caption + credit first, judge the
    caption WITH its credit line second (a failing caption returns
    before anything is captured), enforce the 1-in-5 frequency guard
    third, capture last. Raises HTTPException (400/422) or RuntimeError
    (capture failure, surfaced as 502 by the route) — nothing is created
    on any failure.
    """
    from backend.orchestrator.screenshot_repost import (
        ScreenshotFrequencyBlocked,
        build_repost_text,
        capture_and_store,
        check_frequency_guard,
        create_screenshot_repost,
        credit_line_for,
        judge_repost_caption,
        validate_repost_caption,
    )
    from backend.orchestrator.screenshots import validate_screenshot_url

    try:
        clean_url = validate_screenshot_url(url, allow_file=False)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
    try:
        clean_caption = validate_repost_caption(caption)
        credit = credit_line_for(clean_url, handle=handle)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
    full_text = build_repost_text(clean_caption, credit)
    from backend.content_engine.language import resolve_expected_language

    result = judge_repost_caption(
        full_text,
        guardrails=dict(agent.guardrails or {}),
        topic=getattr(agent, "niche", "") or "",
        # Page override wins when every target Page agrees on one;
        # mixed targets fall back to the agent language.
        language=resolve_expected_language(
            None, agent,
            pages[0] if pages and len({
                getattr(p, "caption_language", None) for p in pages}) == 1
            else None),
    )
    if not result["passed"]:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Caption failed the judge gate — nothing was captured or posted",
                "score": result["score"],
                "reasons": result["reasons"],
            },
        )
    try:
        check_frequency_guard(db, agent.id)
    except ScreenshotFrequencyBlocked as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
    try:
        preview_url, capture_report = capture_and_store(url=clean_url, user_id=agent.user_id)
    except (ValueError, RuntimeError) as exc:
        raise RuntimeError(safe_error_message(exc, "That request could not be completed.")) from exc
    posts = create_screenshot_repost(
        db,
        agent=agent,
        pages=pages,
        caption=clean_caption,
        credit_line=credit,
        source_url=clean_url,
        media_url=preview_url,
        scheduled_time=scheduled_time,
        publish_now=publish_now,
        default_scheduled=default_scheduled,
    )
    from backend.models.channel_asset import ChannelAsset

    assets = (
        db.query(ChannelAsset)
        .filter(ChannelAsset.post_id.in_([p.id for p in posts]))
        .all()
    )
    return {
        "preview_url": preview_url,
        "caption": clean_caption,
        "credit_line": credit,
        "source_url": clean_url,
        "judge": result,
        "capture": capture_report,
        "posts": posts,
        "assets": assets,
    }


# ---------------------------------------------------------------------------
# Carousel AI write / rewrite + publish-the-draft
# ---------------------------------------------------------------------------

def _ai_json(agent: Agent, system_prompt: str, user_prompt: str,
             *, family: str = "carousel") -> dict:
    """One provider JSON call; failures surface as a clear 502, never fake text.

    Skill injection: every caller here is carousel AI, so the
    carousel skill (backend/prompts/carousel.md) is resolved and
    injected by the engine into whatever provider answers."""
    try:
        engine = ContentGenerationEngine()
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
    try:
        return engine.generate_json(
            agent=agent, system_prompt=system_prompt,
            user_prompt=user_prompt, family=family)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail="AI provider did not answer — your text is unchanged. Try again.",
        ) from exc


def _parse_ai_slides(out) -> list[dict]:
    """Normalise provider slide JSON; copy may arrive under many keys."""
    raw = out.get("slides") if isinstance(out, dict) else None
    slides: list[dict] = []
    for row in raw or []:
        if not isinstance(row, dict):
            continue
        heading = str(row.get("heading") or row.get("title")
                      or row.get("headline") or "").strip()
        if not heading:
            continue
        body = ""
        for key in ("body", "text", "content", "description", "detail",
                    "details", "subtext", "copy"):
            value = str(row.get(key) or "").strip()
            if value and value != heading:
                body = value.split("\n\n", 1)[-1].strip() if key == "text" else value
                break
        role = str(row.get("role") or "body").strip()
        slides.append({
            "role": role if role in ("cover", "body", "end") else "body",
            "heading": heading,
            "body": body[:280],
        })
    if slides:
        slides[0]["role"] = "cover"
        slides[-1]["role"] = "end"
    return slides[:10]


def ai_write_carousel_slides(*, agent: Agent, topic: str, count: int) -> list[dict]:
    """AI-write a full slide set (cover + body slides + end) for a topic.

    Every slide must carry a real body (QA 2026-12-17: the old prompt
    asked for empty cover/end bodies and the parser accepted empty
    bodies everywhere, shipping title-only carousels). A title-only
    answer gets ONE repair call naming the deficient slides; a second
    title-only answer fails honestly with 502 — never returned as-is.
    """
    from backend.orchestrator.carousel import slide_body_problems

    topic = (topic or "").strip()
    if not topic:
        raise HTTPException(status_code=400, detail="Topic is required")
    count = max(2, min(10, int(count or 7)))
    niche = (getattr(agent, "niche", "") or "").strip()
    system = "You write short social-media carousel slides. Reply with JSON only."
    prompt = (
        f"Write a {count}-slide carousel about: {topic}"
        + (f" (niche: {niche})" if niche else "")
        + f". Voice: {agent.tone or 'clear and direct'}. "
        'Return {"slides":[{"role":"cover|body|end","heading":"<=8 words",'
        '"body":"60-140 characters"}]} — EVERY slide, cover and end '
        "included, MUST have a body of 60-140 characters (at least 8 "
        "words) with real, specific content; a heading alone is not a "
        "slide. First slide role cover: strong hook heading, body = one "
        "intro sentence saying what the reader will learn. Last slide "
        "role end: exactly one call-to-action heading, body = one "
        "sentence saying why it is worth doing. Middle slides role body, "
        "one idea each, body explains how or why, with a concrete detail."
    )
    slides = _parse_ai_slides(_ai_json(agent, system, prompt))
    problems = slide_body_problems(slides) if len(slides) >= 2 else ["too few slides"]
    if problems:
        repair = (
            prompt
            + "\n\nYour previous answer was rejected because these slides "
              "had no real body: " + "; ".join(problems)
            + ". Rewrite the FULL slide set now, with a 60-140 character "
              "body on every single slide."
        )
        slides = _parse_ai_slides(_ai_json(agent, system, repair))
        problems = slide_body_problems(slides) if len(slides) >= 2 else ["too few slides"]
    if len(slides) < 2 or problems:
        raise HTTPException(
            status_code=502,
            detail="AI returned title-only slides with no body content — "
                   "your text is unchanged. Try again.",
        )
    return slides


def ai_rewrite_carousel_text(
    *, agent: Agent, topic: str, kind: str, heading: str = "", body: str = "",
    caption: str = "",
) -> dict:
    """AI-rewrite one slide, or the intro/caption. Returns the new text only;
    the caller keeps the old text if this raises."""
    if kind == "intro":
        current = (caption or "").strip()
        out = _ai_json(
            agent,
            "You rewrite social-media captions. Reply with JSON only.",
            f"Rewrite this carousel caption/intro about '{topic}' so it hooks "
            f"in the first line and stays under 600 characters. "
            f'Current: """{current}"""\nReturn {{"caption":"..."}}.',
        )
        text = str(out.get("caption") or "").strip()
        if not text:
            raise HTTPException(status_code=502, detail="AI returned no caption — your text is unchanged.")
        return {"caption": text[:2000]}
    from backend.orchestrator.carousel import body_is_substantive

    system = "You rewrite social-media carousel slides. Reply with JSON only."
    prompt = (
        f"Rewrite this carousel slide about '{topic}' to be sharper and clearer. "
        f'Heading: "{heading}" Body: "{body}". '
        'Return {"heading":"<=8 words","body":"60-140 characters"}. '
        "The body MUST be 60-140 characters (at least 8 words) of real, "
        "specific content — never empty, never just the heading repeated."
    )
    for attempt in range(2):
        out = _ai_json(agent, system, prompt if attempt == 0 else
                       prompt + "\nYour previous answer had no real body. "
                                "Include a full 60-140 character body.")
        new_heading = str(out.get("heading") or out.get("title") or "").strip()
        new_body = ""
        for key in ("body", "text", "content", "description", "subtext"):
            value = str(out.get(key) or "").strip()
            if value and value != new_heading:
                new_body = value[:280]
                break
        if new_heading and body_is_substantive(new_body):
            return {"heading": new_heading, "body": new_body}
    raise HTTPException(
        status_code=502,
        detail="AI returned a title-only slide with no body — your text is unchanged.",
    )


def _assert_draft_media_present(post: Post) -> None:
    """Fail clearly when a saved carousel draft's slide file is gone.

    Carousel slides are saved as
    ``/media-files/...`` URLs; if the underlying file did not survive
    (ephemeral disk, redeploy before durable ingest), queueing the
    draft would only fail later at publish with dead media. Check
    every saved URL against the media stores up front — remote
    ``https://`` media is left to the publish path. Raises 400 and
    nothing is claimed, queued or scheduled.
    """
    from pathlib import Path

    from backend.security.media import private_key, stat_media

    urls = [str(u) for u in (post.media_urls or []) if u]
    if not urls and post.media_url:
        urls = [str(post.media_url)]
    for url in urls:
        if url.startswith(("https://", "http://")):
            continue
        present = False
        try:
            key = private_key(url)
            if key is not None:
                stat_media(key)
                present = True
            else:
                present = Path(url).is_file()
        except HTTPException:
            present = False
        if not present:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Draft post {post.id} has a missing media file on "
                    "the server (it did not survive a redeploy) — "
                    "re-create or re-save the draft, then publish again. "
                    "Nothing was published or scheduled."
                ),
            )


def publish_draft_posts(
    db: Session, *, agent: Agent, post_ids: list[int],
    publish_now: bool, scheduled_time: datetime | None,
    expected_content_type: str | None = None,
) -> list[Post]:
    """Publish/schedule saved draft posts exactly as saved — no regeneration.

    Only this agent's drafts (or scheduled posts being moved) are
    accepted; anything already published/queued is a 409, never re-sent.
    ``expected_content_type`` pins the flow (carousel vs screenshot
    repost) so one surface cannot publish another's drafts. The media
    on the draft row is the exact media that was previewed — nothing
    is re-captured or re-rendered here.
    """
    if publish_now and scheduled_time is not None:
        raise HTTPException(status_code=400, detail="Choose either publish now or a scheduled time, not both")
    if scheduled_time is not None:
        try:
            scheduled_time = validate_scheduled_time(scheduled_time)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
    posts: list[Post] = []
    for post_id in dict.fromkeys(int(i) for i in (post_ids or [])):
        post = db.get(Post, post_id)
        if post is None or post.agent_id != agent.id:
            raise HTTPException(status_code=404, detail=f"Draft post {post_id} not found")
        if expected_content_type and post.content_type != expected_content_type:
            raise HTTPException(
                status_code=400,
                detail=f"Post {post_id} is a {post.content_type}, not a {expected_content_type} draft",
            )
        if post.post_status not in ("draft", "scheduled") or post.platform_post_id:
            raise HTTPException(
                status_code=409,
                detail=f"Post {post_id} is {post.post_status} — only a saved draft can be published this way",
            )
        if not (post.media_urls or []):
            raise HTTPException(status_code=400, detail=f"Draft post {post_id} has no saved media — save it again")
        # Carousel slides are the saved-media risk here; other draft
        # types keep their existing publish-path handling.
        if post.content_type == "carousel":
            _assert_draft_media_present(post)
        posts.append(post)
    if not posts:
        raise HTTPException(status_code=400, detail="No draft posts given")
    # Claim each row on the exact state validated above: a concurrent
    # publish/schedule of the same draft must not both dispatch (the
    # publish CAS would stop a double-send, but a schedule-vs-publish
    # race could still overwrite the winner). All-or-nothing.
    for post in posts:
        claimed = db.query(Post).filter(
            Post.id == post.id, Post.agent_id == agent.id,
            Post.post_status == post.post_status,
            Post.platform_post_id.is_(None),
        ).update({
            Post.approved: True,
            Post.approved_at: datetime.now(timezone.utc),
            Post.scheduled_time: None if publish_now else scheduled_time,
            Post.post_status: "queued" if publish_now else "scheduled",
            Post.error_message: None,
        }, synchronize_session=False)
        if not claimed:
            db.rollback()
            raise HTTPException(
                status_code=409,
                detail=f"Post {post.id} changed while publishing — refresh before retrying",
            )
    db.commit()
    for post in posts:
        db.expire(post)
    if publish_now:
        for post in posts:
            dispatch_post(post.id)
            db.refresh(post)
    return posts
