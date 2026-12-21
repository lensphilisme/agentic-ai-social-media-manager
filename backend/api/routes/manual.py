"""Manual Studio API (workstream D) — prefix ``/manual``.

Everything the AI can do, the user can do by hand from the Studio UI.
All endpoints reuse the services the orchestrator uses (see
``backend/manual/service.py``); no engine logic is copied into the routes.

- Typed posts: the user's own words — NO judge gate (guardrails only).
- AI-assisted drafts (prompt / link): judge-scored, score returned to the
  UI; a failing draft is held with its reasons, never published. The
  approve step re-judges the (possibly edited) text.
- AI video (prompt / link): script → voice → edit via
  ``backend/manual/video_service.py``; missing LLM/TTS keys → 400 with a
  clear message, never a fake video.
- Long video → shorts: enqueues the existing video-pipeline Celery task
  (same as POST /video-pipeline/long-to-shorts); status via the Celery
  result backend.
- Upload: minimal media upload under the same local-media conventions
  (``/media-files/manual_uploads/...``).
- Scheduling reuses the existing scheduled-Post mechanism.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from backend.errors import safe_error_message
from pydantic import Field, field_validator
from sqlalchemy.orm import Session

from backend.api.routes.posts import post_response  # reuse the Post serializer
from backend.db.session import get_db
from backend.manual import service as manual
from backend.media_engine.storage import get_media_storage
from backend.models.agent import Agent
from backend.orchestrator.ab_select import record_post_template
from backend.security.auth import require_user
from backend.security.roles import effective_owner_id
from backend.validation import (
    StrictBaseModel, optional_http_url, optional_media_url,
    validate_http_url, validate_media_url, validate_scheduled_time,
)

router = APIRouter()

# 16 MiB request cap (proxy + backend middleware) incl. multipart overhead.
MAX_UPLOAD_BYTES = 16 * 1024 * 1024 - 64 * 1024
ALLOWED_UPLOAD_SUFFIXES = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".mp4", ".mov", ".webm"}

_UPLOAD_MIME = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".gif": "image/gif", ".webp": "image/webp",
    ".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm",
}


def _upload_magic_ok(suffix: str, data: bytes) -> bool:
    """Suffix alone is not proof: check the container magic bytes so a
    renamed HTML/script/other file is rejected instead of stored and
    later handed to Facebook/Instagram as an image/video."""
    if suffix in {".jpg", ".jpeg"}:
        return data.startswith(b"\xff\xd8\xff")
    if suffix == ".png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if suffix == ".gif":
        return data.startswith((b"GIF87a", b"GIF89a"))
    if suffix == ".webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    if suffix in {".mp4", ".mov"}:
        return len(data) >= 12 and data[4:8] == b"ftyp"
    if suffix == ".webm":
        return data.startswith(b"\x1a\x45\xdf\xa3")
    return False


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class ManualPostRequest(StrictBaseModel):
    agent_id: int
    page_ids: list[int] | None = Field(default=None, max_length=100)
    text: str = Field(max_length=63206)
    template_id: str | None = Field(default=None, max_length=128)
    # Invalid/huge media references are a 422 here, never a stored
    # broken post or a downstream fetch hang (wave 11). Blank = omitted.
    media_url: str | None = None
    media_urls: list[str] | None = Field(default=None, max_length=10)
    _media_url = field_validator('media_url')(optional_media_url)
    _media_urls = field_validator('media_urls')(
        lambda urls: [validate_media_url(u) for u in urls] if urls else urls)
    content_type: str = Field(default="text_post", max_length=50)
    scheduled_time: datetime | None = None
    _scheduled = field_validator('scheduled_time')(validate_scheduled_time)
    publish_now: bool = False
    # Per-post Story cross-post: None = agent default, True/False explicit.
    story_share: bool | None = None
    # Caller-generated per submit: repeat submits return the original
    # posts instead of double-posting (see create_posts_for_pages).
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=128)


# Matches ContentRequest's literal: an unknown content_type used to
# raise pydantic ValidationError inside the handler -> bare 500.
_DraftContentType = Literal[
    "text_post", "image_post", "meme_post", "quote_image",
    "carousel_post", "story_image", "reel_script", "hashtags",
    "caption", "comment_reply", "outreach_comment"]


class DraftRequest(StrictBaseModel):
    agent_id: int
    topic: str = Field(max_length=2000)
    content_type: _DraftContentType = "text_post"


class LinkDraftRequest(StrictBaseModel):
    agent_id: int
    url: str = Field(max_length=2048)
    _url = field_validator('url')(validate_http_url)
    content_type: _DraftContentType = "text_post"


class ScreenshotRepostRequest(StrictBaseModel):
    agent_id: int
    page_ids: list[int] | None = Field(default=None, max_length=100)
    url: str = Field(max_length=2048)
    _url = field_validator('url')(validate_http_url)
    caption: str = Field(max_length=2000)
    # Author handle, only needed when it cannot be derived from the URL
    # (e.g. a bare example.com link). Derived handles win over this.
    handle: str | None = Field(default=None, max_length=255)
    scheduled_time: datetime | None = None
    _scheduled = field_validator('scheduled_time')(validate_scheduled_time)
    publish_now: bool = False


class AiVideoRequest(StrictBaseModel):
    agent_id: int
    prompt: str | None = Field(default=None, max_length=10000)
    url: str | None = Field(default=None, max_length=2048)
    _url = field_validator('url')(optional_http_url)
    # None means "no choice" — generate_ai_video resolves it from the
    # template's pipeline caption (proposal 2 follow-up: the old default
    # "hormozi_classic" was a sentinel with this same meaning; None says
    # it plainly, so no default anywhere still resolves to classic).
    template_key: str | None = Field(default=None, max_length=128)
    # Proposal 4 route caveat (fixed, proposal 1): None means "not
    # passed" — generate_ai_video resolves it from the template's
    # pipeline mode. Previously this defaulted to "captions" and the
    # route always passed it, so Studio API calls overrode a
    # template's wordless default. An explicit value still wins over
    # the template.
    captions_mode: str | None = Field(default=None, max_length=50)
    # "classic" = P0 colour-base render (judge reported, not blocking);
    # "moneyprinter" = P1 MPT-style render (§6 defaults, script gate blocks);
    # "ai" = P5 hosted AI video via fal.ai (template prompt → ~5 s clips
    # chained, judge gate blocks a failing script before any paid call,
    # no FAL_API_KEY = 400 with the setup step, never a fake video).
    # The template's pipeline render style applies unless "ai" is passed.
    render_style: str = Field(default="classic", max_length=50)
    # P4 — deep video template. REQUIRED: there is no silent default —
    # null here is a 400 (ValueError from generate_ai_video). The Studio
    # picker always sends the template the user picked (it pre-selects one
    # and shows the selection). The template owns the prompt block,
    # caption template and render style. An unknown key is a 400.
    video_template: str | None = Field(default=None, max_length=128)
    # P3 fix (a): when given, the rendered video is also stamped onto a
    # draft Post for this page (template_key + ab_test_id), so caption-
    # template A/B tests can be fed from the burn. Without a page the
    # render stays a local artefact and no Post is created.
    page_id: int | None = None
    ab_test_id: int | None = None


class AiVideoJobRequest(StrictBaseModel):
    """Enqueue a background AI-video job (proposal 1).

    Same fields as AiVideoRequest, plus an optional ``provider`` engine
    name (``"fal"`` default, ``"fake"`` test-only — see
    docs/VIDEO-ENGINES.md). The job always renders with
    ``render_style="ai"`` through the same pipeline as the synchronous
    route: judge gate first, then provider generation, chaining,
    narration, caption burn-in, draft-Post stamping.
    """
    agent_id: int
    prompt: str | None = Field(default=None, max_length=10000)
    url: str | None = Field(default=None, max_length=2048)
    _url = field_validator('url')(optional_http_url)
    # None = no choice; the job resolves it from the template's pipeline
    # caption (same sentinel as AiVideoRequest — see there).
    template_key: str | None = Field(default=None, max_length=128)
    captions_mode: str | None = Field(default=None, max_length=50)
    video_template: str | None = Field(default=None, max_length=128)
    page_id: int | None = None
    ab_test_id: int | None = None
    provider: str | None = Field(default=None, max_length=32)


class LongToShortsRequest(StrictBaseModel):
    agent_id: int | None = None
    source_url: str | None = Field(default=None, max_length=2048)
    _source_url = field_validator('source_url')(optional_http_url)
    source_path: str | None = Field(default=None, max_length=2048)
    own_or_licensed: bool = False
    topic: str | None = Field(default=None, max_length=2000)
    top_n: int = Field(default=3, ge=1, le=10)


class CarouselIdea(StrictBaseModel):
    heading: str = Field(max_length=500)
    body: str = Field(default="", max_length=10000)


class CarouselSlideIn(StrictBaseModel):
    role: str = Field(default="body", max_length=32)
    heading: str = Field(max_length=500)
    body: str = Field(default="", max_length=10000)


class CarouselRequest(StrictBaseModel):
    agent_id: int
    topic: str = Field(max_length=2000)
    ideas: list[CarouselIdea | str] | None = Field(default=None, max_length=10)
    style: str = Field(default="general", max_length=50)
    keyword: str | None = Field(default=None, max_length=100)
    hook_formula: str = Field(default="numbered", max_length=50)
    hook_text: str | None = Field(default=None, max_length=500)
    # typed=True: the slides are the user's own words — no judge gate.
    typed: bool = False
    # Edited draft slides: used verbatim (publish-the-draft), never rebuilt
    # from the formula. caption overrides the generated caption/intro.
    slides: list[CarouselSlideIn] | None = Field(default=None, max_length=10)
    caption: str | None = Field(default=None, max_length=63206)
    # Per-post Story cross-post: None = agent default.
    story_share: bool | None = None
    # save_draft: persist draft Post rows (content_json) for page_ids
    # without publishing, so edits survive and publish uses the draft.
    save_draft: bool = False
    page_ids: list[int] | None = Field(default=None, max_length=100)
    scheduled_time: datetime | None = None
    _scheduled = field_validator('scheduled_time')(validate_scheduled_time)
    publish_now: bool = False
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=128)


class CarouselAiWriteRequest(StrictBaseModel):
    agent_id: int
    topic: str = Field(max_length=2000)
    count: int = Field(default=7, ge=2, le=10)


class CarouselAiRewriteRequest(StrictBaseModel):
    agent_id: int
    topic: str = Field(default="", max_length=2000)
    kind: str = Field(default="slide", max_length=32)  # slide | intro
    heading: str = Field(default="", max_length=500)
    body: str = Field(default="", max_length=10000)
    caption: str = Field(default="", max_length=63206)


class CarouselPublishDraftRequest(StrictBaseModel):
    agent_id: int
    post_ids: list[int] = Field(min_length=1, max_length=100)
    publish_now: bool = False
    scheduled_time: datetime | None = None
    _scheduled = field_validator('scheduled_time')(validate_scheduled_time)


class ShortsDraftRequest(StrictBaseModel):
    """One long-to-shorts clip -> one draft post (item 3)."""
    agent_id: int
    page_id: int
    clip_index: int = Field(ge=1, le=100)
    caption: str | None = Field(default=None, max_length=2200)


class CarouselDraftUpdate(StrictBaseModel):
    slides: list[CarouselSlideIn] = Field(min_length=1, max_length=10)
    caption: str | None = Field(default=None, max_length=63206)
    story_share: bool | None = None


class KeywordActionRequest(StrictBaseModel):
    agent_id: int
    keyword: str = Field(max_length=32)
    reply_text: str = Field(default="Sent! Check your DMs.", max_length=5000)
    dm_text: str = Field(default="", max_length=5000)
    action: str = Field(default="dm_guide", max_length=50)
    post_id: int | None = None


class KeywordActionUpdate(StrictBaseModel):
    reply_text: str | None = Field(default=None, max_length=5000)
    dm_text: str | None = Field(default=None, max_length=5000)
    action: str | None = Field(default=None, max_length=50)
    active: bool | None = None
    post_id: int | None = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _render_template_media(agent: Agent, user_id: int, template_id: str, text: str) -> str:
    """Render a quote template PNG (Phase 2 library) and store it locally.
    Returns the /media-files/... URL. Unknown template → 400."""
    from backend.media_engine.providers.phase2_templates import render_template, style_kwargs_for_agent

    try:
        result = render_template(
            template_id, text=text, display_name=agent.name or "Influencer",
            handle=f"@{(agent.name or 'agent').lower().replace(' ', '')[:15]}",
            **style_kwargs_for_agent(agent),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
    storage = get_media_storage()
    try:
        return storage.put_png(
            key=f"manual_uploads/user_{user_id}/{uuid.uuid4().hex[:12]}-{template_id}.png",
            png_bytes=result.png_bytes,
        )
    except RuntimeError as exc:
        # Durable-storage cap/quota: clear 413/507, not a bare 500
        # (same mapping as the upload route).
        raise HTTPException(
            status_code=getattr(exc, "status_code", 500),
            detail=safe_error_message(
                exc, "That file could not be stored. Try again."),
        ) from exc


def _resolve_manual_media(agent: Agent, user_id: int, payload: ManualPostRequest) -> tuple[str | None, str]:
    """Template vs upload precedence is explicit, never silent."""
    if payload.template_id and (payload.media_url or payload.media_urls):
        raise HTTPException(status_code=400, detail="Choose either a template image or your uploaded media, not both")
    if payload.template_id:
        return _render_template_media(agent, user_id, payload.template_id, payload.text), "image_post"
    media_url = payload.media_url
    content_type = payload.content_type or "text_post"
    urls = [media_url] if media_url else list(payload.media_urls or [])
    if urls and all(Path(u.split("?")[0]).suffix.lower() in {".mp4", ".mov", ".webm"} for u in urls):
        if len(urls) > 1:
            raise HTTPException(status_code=400, detail="Publish one video at a time")
        content_type = "video_post"
    elif urls and content_type == "text_post":
        content_type = "image_post"
    return media_url, content_type


def _pages_response(agent: Agent, db: Session) -> dict:
    pages = manual.selected_pages(db, agent)
    return {
        "agent_id": agent.id,
        "pages": [
            {
                "id": int(p.id),
                "platform": str(p.platform or ""),
                "page_id": str(p.page_id or ""),
                "page_name": p.page_name,
            }
            for p in pages
        ],
    }


# ---------------------------------------------------------------------------
# Pages for the picker
# ---------------------------------------------------------------------------

@router.get("/pages")
def manual_pages(agent_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = manual.get_owned_agent(db, agent_id, owner_id)
    return _pages_response(agent, db)


# ---------------------------------------------------------------------------
# 1. Type a post by hand — NO judge gate (user's own words)
# ---------------------------------------------------------------------------

@router.post("/typed")
def manual_typed(payload: ManualPostRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = manual.get_owned_agent(db, payload.agent_id, owner_id)
    pages = manual.validate_page_selection(db, agent, payload.page_ids, owner_id)
    media_url, content_type = _resolve_manual_media(agent, owner_id, payload)
    posts = manual.create_posts_for_pages(
        db, agent=agent, pages=pages, content=payload.text,
        content_type=content_type, media_url=media_url,
        media_urls=payload.media_urls,
        scheduled_time=payload.scheduled_time, publish_now=payload.publish_now,
        story_share=payload.story_share, idempotency_key=payload.idempotency_key,
    )
    return {
        "ok": True, "judged": False, "judge": None,
        "message": "Typed post saved without a judge score (your own words).",
        "posts": [post_response(p).model_dump(mode="json") for p in posts],
    }


# ---------------------------------------------------------------------------
# 5. Type a prompt/topic → AI draft (judge-scored, held unless approved)
# ---------------------------------------------------------------------------

@router.post("/draft")
def manual_draft(payload: DraftRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = manual.get_owned_agent(db, payload.agent_id, owner_id)
    try:
        return {"ok": True, **manual.draft_from_prompt(agent=agent, topic=payload.topic, content_type=payload.content_type)}
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc


@router.post("/draft/approve")
def manual_draft_approve(payload: ManualPostRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    """Approve a (possibly edited) AI draft. The text is re-judged here; a
    failing draft returns 422 with its score/reasons and nothing is created."""
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = manual.get_owned_agent(db, payload.agent_id, owner_id)
    result = manual.judge_text(agent, payload.text)
    if not result["passed"]:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Draft failed the judge gate — nothing was published or scheduled",
                "score": result["score"],
                "reasons": result["reasons"],
            },
        )
    pages = manual.validate_page_selection(db, agent, payload.page_ids, owner_id)
    media_url, content_type = _resolve_manual_media(agent, owner_id, payload)
    posts = manual.create_posts_for_pages(
        db, agent=agent, pages=pages, content=payload.text,
        content_type=content_type, media_url=media_url,
        media_urls=payload.media_urls,
        scheduled_time=payload.scheduled_time, publish_now=payload.publish_now,
        story_share=payload.story_share, idempotency_key=payload.idempotency_key,
    )
    return {
        "ok": True, "judged": True, "judge": result,
        "posts": [post_response(p).model_dump(mode="json") for p in posts],
    }


# ---------------------------------------------------------------------------
# 2. Paste a link → post (fetch + summarise + judge; approve to publish)
# ---------------------------------------------------------------------------

@router.post("/link")
def manual_link(payload: LinkDraftRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = manual.get_owned_agent(db, payload.agent_id, owner_id)
    try:
        return {"ok": True, **manual.draft_from_link(agent=agent, url=payload.url, content_type=payload.content_type)}
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=safe_error_message(exc, "Something went wrong on our side. Try again in a moment.")) from exc


# ---------------------------------------------------------------------------
# 2b. Screenshot repost — link -> screenshot -> caption -> judge -> post/schedule
# ---------------------------------------------------------------------------

@router.post("/screenshot-repost")
def manual_screenshot_repost(payload: ScreenshotRepostRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    """Screenshot-repost: snapshot a public post URL, add the influencer's
    own caption (1-2 sentences, judge-scored with the credit line), and
    post now or schedule it — image/story channels only, max 1 in 5 posts.

    The credit line is derived from the URL when possible, else from the
    supplied handle. Returns the captured image preview URL + caption +
    credit line preview so the frontend can show them before posting.
    """
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = manual.get_owned_agent(db, payload.agent_id, owner_id)
    pages = manual.validate_page_selection(db, agent, payload.page_ids, owner_id)
    try:
        result = manual.screenshot_repost(
            db,
            agent=agent,
            pages=pages,
            url=payload.url,
            caption=payload.caption,
            handle=payload.handle,
            scheduled_time=payload.scheduled_time,
            publish_now=payload.publish_now,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=safe_error_message(exc, "Something went wrong on our side. Try again in a moment.")) from exc
    posts = result.pop("posts")
    assets = result.pop("assets")
    return {
        "ok": True,
        "judged": True,
        **result,
        "assets": [
            {"platform": a.platform, "page_id": int(a.page_id), "form": a.form, "post_id": a.post_id}
            for a in assets
        ],
        "posts": [post_response(p).model_dump(mode="json") for p in posts],
    }


@router.post("/screenshot-repost/publish-draft")
def manual_screenshot_publish_draft(payload: CarouselPublishDraftRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    """Publish/schedule the exact previewed screenshot draft(s).

    The preview step already captured once and saved draft posts carrying
    that capture; this publishes those rows as-is — no re-capture, no
    regeneration, no duplicate draft left behind (item 1).
    """
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = manual.get_owned_agent(db, payload.agent_id, owner_id)
    if not payload.publish_now and payload.scheduled_time is None:
        raise HTTPException(status_code=400, detail="Choose publish now or a scheduled time")
    posts = manual.publish_draft_posts(
        db, agent=agent, post_ids=payload.post_ids,
        publish_now=payload.publish_now, scheduled_time=payload.scheduled_time,
        expected_content_type="screenshot_repost",
    )
    return {"ok": True, "posts": [post_response(p).model_dump(mode="json") for p in posts]}


# ---------------------------------------------------------------------------
# 3 + 6. Paste a link / type a prompt → AI video (script → voice → edit)
# ---------------------------------------------------------------------------

@router.post("/ai-video")
def manual_ai_video(payload: AiVideoRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = manual.get_owned_agent(db, payload.agent_id, owner_id)
    source_text = None
    if payload.url:
        try:
            page = manual.fetch_article(payload.url)
        except RuntimeError as exc:
            raise HTTPException(status_code=502, detail=safe_error_message(exc, "Something went wrong on our side. Try again in a moment.")) from exc
        source_text = " ".join((page.text or "").split())[:2000]
        if page.title:
            source_text = f"{page.title}. {source_text}"
    try:
        from backend.manual.video_service import generate_ai_video

        if payload.page_id is not None:
            # Validate the page selection up front (400 on unknown /
            # not-selected pages) — generate_ai_video re-checks before
            # rendering, but the route owns the HTTP error mapping.
            manual.validate_page_selection(db, agent, [payload.page_id], owner_id)
        elif payload.ab_test_id is not None:
            raise HTTPException(
                status_code=400,
                detail="ab_test_id needs a page_id — a caption-template A/B "
                "test can only be stamped onto a Post, and no Post is "
                "created without a page.",
            )
        return {
            "ok": True,
            **generate_ai_video(
                agent=agent, prompt=payload.prompt, source_text=source_text,
                template_key=payload.template_key, captions_mode=payload.captions_mode,
                render_style=payload.render_style,
                page_id=payload.page_id, ab_test_id=payload.ab_test_id, db=db,
                video_template=payload.video_template,
            ),
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc


# ---------------------------------------------------------------------------
# 3b. AI video as a background job (proposal 1) — enqueue + poll.
#
# A 12-clip video takes 15–30 min on a hosted engine's queue, which
# outlasts a browser request, so the Studio enqueues here and polls
# GET /ai-video/jobs/{job_id} instead of holding POST /ai-video open.
# The synchronous route above stays as the fallback for short clips.
# The job row (AiVideoJob: pending|running|done|failed, mirroring
# CaptionJob) is the status source in both modes: in no-Docker dev
# (CELERY_ALWAYS_EAGER=true) the task runs inline on enqueue, so the
# 202 already carries a finished job; in real Celery mode the row is
# pending/running until the worker finishes it.
# ---------------------------------------------------------------------------

# A pending/running job untouched this long is interrupted (worker died /
# deploy restarted it / OOM-killed). Live renders heartbeat updated_at
# every 30s (backend/workers/ai_video_tasks.py), so 10 min of silence
# is dead — fail it at poll/enqueue and refund its quota reservation
# instead of leaving it "running" and blocking new work with 429s.
AI_VIDEO_INTERRUPTED_AFTER_S = 10 * 60


def _fail_stale_ai_video_jobs(db, user_id: int) -> int:
    """Fail this user's silent pending/running jobs + refund quota."""
    from datetime import timedelta as _td

    from backend.models.ai_video_job import AiVideoJob
    from backend.security.quotas import refund_generation

    stale_before = datetime.now(timezone.utc) - _td(
        seconds=AI_VIDEO_INTERRUPTED_AFTER_S)
    stale = db.query(AiVideoJob).filter(
        AiVideoJob.user_id == user_id,
        AiVideoJob.status.in_(["pending", "running"]),
        AiVideoJob.updated_at < stale_before,
    ).all()
    failed = 0
    for job in stale:
        claimed = db.query(AiVideoJob).filter(
            AiVideoJob.id == job.id,
            AiVideoJob.status.in_(["pending", "running"]),
            AiVideoJob.updated_at < stale_before,
        ).update(
            {AiVideoJob.status: "failed",
             AiVideoJob.error: "Render interrupted (server restarted) — resume or re-run."},
            synchronize_session=False)
        if claimed:
            failed += 1
            refund_generation(user_id, "image")
    if failed:
        db.commit()
    return failed


def _ai_video_job_interrupted(job, *, now=None) -> bool:
    from datetime import timedelta, timezone

    if job.status not in ("pending", "running"):
        return False
    updated = job.updated_at or job.created_at
    if updated is None:
        return False
    if updated.tzinfo is None:
        updated = updated.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    return now - updated > timedelta(seconds=AI_VIDEO_INTERRUPTED_AFTER_S)


def _ai_video_job_payload(job) -> dict:
    result = None
    if job.result_json:
        try:
            result = json.loads(job.result_json)
        except ValueError:
            result = None
    interrupted = _ai_video_job_interrupted(job)
    # Preview must use the durable /media-files/ path when one exists:
    # older job rows carry the ephemeral absolute disk path (unplayable
    # in the Studio, dead after a redeploy) while the stored result
    # may already hold the durable media_url.
    _candidates = [job.video_path, (result or {}).get("media_url"),
                   (result or {}).get("video_path")]
    video_path = next(
        (c for c in _candidates
         if isinstance(c, str) and c.startswith(("/media-files/", "https://"))),
        job.video_path or (result or {}).get("video_path"),
    )
    return {
        "job_id": job.id,
        "agent_id": job.agent_id,
        "status": job.status,
        "state": job.status,
        "progress": job.progress,
        "provider": job.provider,
        "video_template": job.video_template,
        "video_path": video_path,
        "post_id": job.post_id,
        "estimated_cost_usd": job.estimated_cost_usd,
        "error": job.error,
        "result": result,
        # CTA contract for the Studio (item 2): Resume only when the job
        # can actually be re-run, Preview only with a finished video.
        "interrupted": interrupted,
        "can_resume": job.status == "failed" or interrupted,
        "can_preview": job.status == "done" and bool(video_path),
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "updated_at": job.updated_at.isoformat() if job.updated_at else None,
    }


def _dispatch_ai_video_job(job_id: int) -> None:
    """Worker dispatch; on the free tier (eager Celery, no worker) a
    daemon thread runs the render so the request returns immediately
    and the Studio polls the job row — inline eager rendering blows
    the frontend proxy timeout on real renders."""
    from config.settings import settings as _settings

    if _settings.celery_always_eager and str(
            _settings.database_url or "").startswith("sqlite"):
        # Dev/test (sqlite): run inline — a thread racing the
        # request's session/tmp dirs corrupts sqlite and loses work.
        from backend.workers.ai_video_tasks import run_ai_video_job

        run_ai_video_job(job_id)
    elif _settings.celery_always_eager:
        import threading

        from backend.workers.ai_video_tasks import run_ai_video_job

        threading.Thread(target=run_ai_video_job, args=(job_id,),
                         daemon=True, name=f"ai-video-job-{job_id}").start()
    else:
        from backend.workers.ai_video_tasks import ai_video_task

        ai_video_task.delay(job_id)


@router.post("/ai-video/jobs", status_code=202)
def manual_ai_video_enqueue(payload: AiVideoJobRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    from config.settings import settings as _settings

    from backend.models.ai_video_job import AiVideoJob
    from backend.video_pipeline.ai_video import AIProviderError, get_provider, list_providers
    from backend.workers.ai_video_tasks import ai_video_task

    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = manual.get_owned_agent(db, payload.agent_id, owner_id)
    source_text = None
    if payload.url:
        try:
            page = manual.fetch_article(payload.url)
        except RuntimeError as exc:
            raise HTTPException(status_code=502, detail=safe_error_message(exc, "Something went wrong on our side. Try again in a moment.")) from exc
        source_text = " ".join((page.text or "").split())[:2000]
        if page.title:
            source_text = f"{page.title}. {source_text}"
    if payload.page_id is not None:
        manual.validate_page_selection(db, agent, [payload.page_id], owner_id)
    elif payload.ab_test_id is not None:
        raise HTTPException(
            status_code=400,
            detail="ab_test_id needs a page_id — a caption-template A/B "
            "test can only be stamped onto a Post, and no Post is "
            "created without a page.",
        )
    provider_name = (payload.provider or _settings.ai_video_provider or "fal").strip().lower()
    if provider_name not in list_providers():
        raise HTTPException(
            status_code=400,
            detail=f"Unknown AI video provider {provider_name!r} — known providers: "
            f"{sorted(list_providers())} (see docs/VIDEO-ENGINES.md)",
        )
    try:
        # Fail fast, before any LLM/TTS work: constructing the engine
        # raises AIProviderNotConfiguredError when its key is missing
        # (fal without FAL_API_KEY) — the enqueue is a 400 with the
        # setup step, not a job that fails after minutes of rendering.
        get_provider(provider_name)
    except (ValueError, AIProviderError) as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
    # Daily quota + queued-work concurrency at enqueue time (the render
    # itself runs in a worker, outside any in-request generation slot).
    from backend.security.quotas import (
        check_generation_concurrency, reserve_generation,
        reserve_generation_slot)

    # Wave 63: stale-sweep+count+reserve+insert serialized per
    # user (shared with resume), dispatch outside the lock.
    with reserve_generation_slot(owner_id, "ai_video"):
        db.rollback()  # fresh snapshot; nothing pending yet
        # Crashed renders (host OOM/restart) leave jobs "running" forever
        # and would block enqueueing; stale ones are failed honestly first.
        _fail_stale_ai_video_jobs(db, owner_id)
        active = db.query(AiVideoJob).filter(
            AiVideoJob.user_id == owner_id,
            AiVideoJob.status.in_(["pending", "running"]),
        ).count()
        check_generation_concurrency(active)
        quota_token = reserve_generation(owner_id, "image")
        job_request = {
            "prompt": payload.prompt,
            "source_text": source_text,
            "template_key": payload.template_key,
            "captions_mode": payload.captions_mode,
            "video_template": payload.video_template,
            "page_id": payload.page_id,
            "ab_test_id": payload.ab_test_id,
        }
        job = AiVideoJob(
            user_id=owner_id,
            agent_id=agent.id,
            status="pending",
            progress=0,
            provider=provider_name,
            video_template=payload.video_template,
            prompt=payload.prompt,
            source_url=payload.url,
            captions_mode=payload.captions_mode,
            page_id=payload.page_id,
            request_json=json.dumps(job_request),
        )
        db.add(job)
        try:
            db.commit()
        except Exception:
            # Wave 59: quota was reserved above but no job row exists —
            # refund instead of charging for work that never queued.
            db.rollback()
            from backend.security.quotas import refund_generation

            refund_generation(owner_id, "image", token=quota_token)
            raise
        db.refresh(job)
    _dispatch_ai_video_job(job.id)
    db.refresh(job)
    return {"ok": True, **_ai_video_job_payload(job)}


@router.get("/ai-video/jobs/{job_id}")
def manual_ai_video_job_status(job_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    from backend.models.ai_video_job import AiVideoJob

    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    _fail_stale_ai_video_jobs(db, owner_id)
    job = db.get(AiVideoJob, job_id)
    if job is None or job.user_id != owner_id:
        raise HTTPException(status_code=404, detail="AI video job not found")
    db.expire(job)
    return {"ok": True, **_ai_video_job_payload(job)}


@router.get("/ai-video/jobs")
def manual_ai_video_job_list(request: Request, agent_id: int | None = None,
                             limit: int = 20, db: Session = Depends(get_db)) -> dict:
    """The user's recent AI-video jobs, newest first (item 2).

    Lets the Studio re-show Resume/Preview CTAs after a reload instead of
    losing the job when the polling tab closes. Own jobs only.
    """
    from backend.models.ai_video_job import AiVideoJob

    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    _fail_stale_ai_video_jobs(db, owner_id)
    query = db.query(AiVideoJob).filter(AiVideoJob.user_id == owner_id)
    if agent_id is not None:
        manual.get_owned_agent(db, agent_id, owner_id)
        query = query.filter(AiVideoJob.agent_id == agent_id)
    jobs = query.order_by(AiVideoJob.id.desc()).limit(max(1, min(int(limit), 100))).all()
    return {"ok": True, "jobs": [_ai_video_job_payload(j) for j in jobs]}


@router.post("/ai-video/jobs/{job_id}/resume", status_code=202)
def manual_ai_video_job_resume(job_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    """Re-run a failed/interrupted AI-video job from its saved request.

    Same job row, same request_json — the user does not retype the prompt.
    A running (not interrupted) or done job is a 409, never double-run.
    Quota/concurrency are charged like a fresh enqueue: a resume is a
    real new render.
    """
    from backend.models.ai_video_job import AiVideoJob
    from backend.security.quotas import (
        check_generation_concurrency, reserve_generation,
        reserve_generation_slot)
    from backend.workers.ai_video_tasks import ai_video_task

    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    job = db.get(AiVideoJob, job_id)
    if job is None or job.user_id != owner_id:
        raise HTTPException(status_code=404, detail="AI video job not found")
    if not (job.status == "failed" or _ai_video_job_interrupted(job)):
        raise HTTPException(
            status_code=409,
            detail=f"Job {job_id} is {job.status} — only a failed or interrupted job can be resumed",
        )
    # Wave 63: count+claim+reserve serialized with ai-video
    # creates (same slot), or concurrent enqueues overshoot.
    with reserve_generation_slot(owner_id, "ai_video"):
        db.rollback()  # fresh snapshot for the count below
        job = db.get(AiVideoJob, job_id)
        if job is None or job.user_id != owner_id:
            raise HTTPException(status_code=404, detail="AI video job not found")
        if not (job.status == "failed" or _ai_video_job_interrupted(job)):
            raise HTTPException(
                status_code=409,
                detail=f"Job {job_id} is {job.status} — only a failed or interrupted job can be resumed",
            )
        # Interrupted rows are dead, not active work — they must not block
        # their own (or another job's) resume.
        active = sum(
            1 for other in db.query(AiVideoJob).filter(
                AiVideoJob.user_id == owner_id,
                AiVideoJob.status.in_(["pending", "running"]),
                AiVideoJob.id != job.id,
            ).all()
            if not _ai_video_job_interrupted(other)
        )
        check_generation_concurrency(active)
        # Claim atomically on the exact row state observed: two
        # concurrent resumes must not both charge quota and double-run
        # the render. The loser gets a 409; quota is charged only by
        # the winner, and a quota rejection releases the claim.
        old_status, old_error, old_updated = job.status, job.error, job.updated_at
        claimed = db.query(AiVideoJob).filter(
            AiVideoJob.id == job.id, AiVideoJob.user_id == owner_id,
            AiVideoJob.status == old_status,
            AiVideoJob.updated_at == old_updated,
        ).update(
            {AiVideoJob.status: "pending", AiVideoJob.progress: 0,
             AiVideoJob.error: None,
             AiVideoJob.updated_at: datetime.now(timezone.utc)},
            synchronize_session=False,
        )
        db.commit()
        if not claimed:
            raise HTTPException(
                status_code=409,
                detail=f"Job {job_id} changed while resuming — refresh before retrying",
            )
        try:
            reserve_generation(owner_id, "image")
        except Exception:
            db.query(AiVideoJob).filter(
                AiVideoJob.id == job.id, AiVideoJob.status == "pending",
            ).update(
                {AiVideoJob.status: old_status, AiVideoJob.error: old_error},
                synchronize_session=False,
            )
            db.commit()
            raise
    db.expire(job)
    _dispatch_ai_video_job(job.id)
    db.refresh(job)
    return {"ok": True, **_ai_video_job_payload(job)}


# ---------------------------------------------------------------------------
# 4. Long video → shorts (existing pipeline, enqueued as a Celery task)
# ---------------------------------------------------------------------------

@router.post("/long-to-shorts", status_code=202)
def manual_long_to_shorts(payload: LongToShortsRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    if payload.agent_id is not None:
        manual.get_owned_agent(db, payload.agent_id, owner_id)
    if bool(payload.source_url) == bool(payload.source_path):
        raise HTTPException(status_code=422, detail="Provide exactly one of source_url or source_path")
    if payload.source_url and not payload.own_or_licensed:
        raise HTTPException(
            status_code=422,
            detail="Refusing URL ingest without own_or_licensed=True — only the "
            "influencer's own uploads, licensed, or public-domain material.",
        )
    from backend.video_pipeline.job_tracking import enqueue_long_to_shorts

    job = enqueue_long_to_shorts(db, user_id=owner_id, payload={
        "source_url": payload.source_url,
        "source_path": payload.source_path,
        "own_or_licensed": payload.own_or_licensed,
        "topic": payload.topic,
        "top_n": payload.top_n,
        # Caller scope for source_path validation in the worker.
        "user_id": owner_id,
        "agent_id": payload.agent_id,
    })
    return {"ok": True, "task_id": job.id}


@router.get("/long-to-shorts/{task_id}")
def manual_long_to_shorts_status(task_id: str, request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    from backend.video_pipeline.job_tracking import (
        owned_long_to_shorts_job,
        sync_long_to_shorts_status,
    )

    # Ownership first: another user's task id is a 404, never a result.
    job = owned_long_to_shorts_job(db, task_id=task_id, user_id=owner_id)
    return sync_long_to_shorts_status(db, job)


@router.post("/long-to-shorts/{task_id}/draft")
def manual_long_to_shorts_draft(task_id: str, payload: ShortsDraftRequest,
                                request: Request, db: Session = Depends(get_db)) -> dict:
    """Turn one finished clip into a draft post in one action (item 3).

    Ownership-scoped end to end: the job row must be the caller's, the
    agent/page must be theirs, and the clip file must live under their
    own ``video_pipeline/user_<id>/`` media dir. The draft carries the
    clip as its media; nothing publishes.
    """
    from backend.video_pipeline.job_tracking import (
        clip_to_draft_post,
        owned_long_to_shorts_job,
        sync_long_to_shorts_status,
    )

    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    job = owned_long_to_shorts_job(db, task_id=task_id, user_id=owner_id)
    agent = manual.get_owned_agent(db, payload.agent_id, owner_id)
    pages = manual.validate_page_selection(db, agent, [payload.page_id], owner_id)
    status = sync_long_to_shorts_status(db, job)
    result = status.get("result") or (job.result if isinstance(job.result, dict) else None) or {}
    clips = result.get("clips") or []
    clip = next((c for c in clips if isinstance(c, dict) and c.get("index") == payload.clip_index), None)
    if clip is None:
        raise HTTPException(status_code=404, detail=f"Clip {payload.clip_index} not found — the job may not be finished")
    if not clip.get("path"):
        raise HTTPException(status_code=400, detail=f"Clip {payload.clip_index} failed to render and cannot become a draft")
    post = clip_to_draft_post(
        db, user_id=owner_id, agent=agent, page=pages[0],
        clip=clip, caption=payload.caption,
        topic=(job.payload or {}).get("topic") if isinstance(job.payload, dict) else None,
    )
    return {"ok": True, "post": post_response(post).model_dump(mode="json")}


# ---------------------------------------------------------------------------
# 8. Carousel — topic + ideas -> slide set (judge-scored unless typed),
#    then pick pages and post now or schedule.
# ---------------------------------------------------------------------------

@router.post("/carousel")
def manual_carousel(payload: CarouselRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = manual.get_owned_agent(db, payload.agent_id, owner_id)
    ideas = [
        ({"heading": i.heading, "body": i.body} if isinstance(i, CarouselIdea) else str(i))
        for i in (payload.ideas or [])
    ]
    edited = [sl.model_dump() for sl in payload.slides] if payload.slides else None
    try:
        drafted = manual.carousel_draft(
            agent=agent, topic=payload.topic, ideas=ideas, style=payload.style,
            keyword=payload.keyword, hook_formula=payload.hook_formula,
            hook_text=payload.hook_text, typed=payload.typed,
            slides=edited, caption=payload.caption,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
    slides = manual.render_carousel_slides(agent, owner_id, drafted["carousel"])
    content_json = {
        "kind": "carousel",
        "topic": drafted["topic"],
        "style": drafted["style"],
        "keyword": drafted["keyword"],
        "hook_formula": drafted["hook_formula"],
        "caption": drafted["caption"],
        "slides": [
            {"role": sl["role"], "heading": sl["heading"], "body": sl["body"]}
            for sl in slides
        ],
    }
    response = {
        "ok": True,
        "judged": not payload.typed,
        "judge": drafted["judge"],
        "publishable": drafted["publishable"],
        "topic": drafted["topic"],
        "style": drafted["style"],
        "keyword": drafted["keyword"],
        "hook_formula": drafted["hook_formula"],
        "caption": drafted["caption"],
        "slides": slides,
        "story_share": payload.story_share,
        "posts": [],
    }
    if not payload.publish_now and payload.scheduled_time is None and not payload.save_draft:
        # Draft only: the Studio UI shows the slides + judge score and
        # calls back with save_draft / publish_now / scheduled_time.
        return response
    if (payload.publish_now or payload.scheduled_time is not None) and not drafted["publishable"]:
        judge = drafted["judge"] or {}
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Carousel failed the judge gate — nothing was published or scheduled",
                "score": judge.get("score"),
                "reasons": judge.get("reasons"),
            },
        )
    pages = manual.validate_page_selection(db, agent, payload.page_ids, owner_id)
    media_urls = [sl["media_url"] for sl in slides if sl.get("media_url")]
    posts = manual.create_posts_for_pages(
        db, agent=agent, pages=pages, content=drafted["caption"],
        content_type="carousel", media_urls=media_urls,
        scheduled_time=payload.scheduled_time, publish_now=payload.publish_now,
        content_json=content_json, story_share=payload.story_share,
        idempotency_key=payload.idempotency_key,
    )
    # P3 learning loop: stamp each post with the cover-hook formula that
    # rendered it, so later Analytics rows can feed A/B selection.
    for post in posts:
        record_post_template(db, post, f"carousel_cover:{drafted['hook_formula']}")
    response["posts"] = [post_response(p).model_dump(mode="json") for p in posts]
    return response


@router.post("/carousel/ai-write")
def manual_carousel_ai_write(payload: CarouselAiWriteRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    """AI-write all slides for a topic (provider-agnostic, gateway included)."""
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = manual.get_owned_agent(db, payload.agent_id, owner_id)
    slides = manual.ai_write_carousel_slides(agent=agent, topic=payload.topic, count=payload.count)
    return {"ok": True, "slides": slides}


@router.post("/carousel/ai-rewrite")
def manual_carousel_ai_rewrite(payload: CarouselAiRewriteRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    """AI-rewrite one slide (kind=slide) or the intro/caption (kind=intro)."""
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = manual.get_owned_agent(db, payload.agent_id, owner_id)
    if payload.kind not in ("slide", "intro"):
        raise HTTPException(status_code=400, detail="kind must be slide or intro")
    result = manual.ai_rewrite_carousel_text(
        agent=agent, topic=payload.topic, kind=payload.kind,
        heading=payload.heading, body=payload.body, caption=payload.caption,
    )
    return {"ok": True, **result}


@router.post("/carousel/publish-draft")
def manual_carousel_publish_draft(payload: CarouselPublishDraftRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    """Publish/schedule saved carousel drafts exactly as saved."""
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = manual.get_owned_agent(db, payload.agent_id, owner_id)
    if not payload.publish_now and payload.scheduled_time is None:
        raise HTTPException(status_code=400, detail="Choose publish now or a scheduled time")
    posts = manual.publish_draft_posts(
        db, agent=agent, post_ids=payload.post_ids,
        publish_now=payload.publish_now, scheduled_time=payload.scheduled_time,
    )
    return {"ok": True, "posts": [post_response(p).model_dump(mode="json") for p in posts]}


@router.patch("/carousel/{post_id}")
def manual_carousel_update_draft(post_id: int, payload: CarouselDraftUpdate, request: Request, db: Session = Depends(get_db)) -> dict:
    """Save edited slides/caption/story choice onto a draft post and re-render.

    Only draft/scheduled carousel posts can be edited; published or queued
    posts are a 409 so a live post is never silently changed.
    """
    from backend.models.post import Post

    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    post = db.get(Post, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="Post not found")
    agent = manual.get_owned_agent(db, post.agent_id, owner_id)
    if post.content_type != "carousel":
        raise HTTPException(status_code=400, detail="Only carousel posts have editable slides")
    if post.post_status not in ("draft", "scheduled") or post.platform_post_id:
        raise HTTPException(status_code=409, detail=f"Post is {post.post_status} — slides can no longer be edited")
    saved = post.content_json or {}
    try:
        drafted = manual.carousel_draft(
            agent=agent, topic=saved.get("topic") or post.content[:80],
            ideas=[], style=saved.get("style") or "general",
            keyword=saved.get("keyword"), hook_formula=saved.get("hook_formula") or "numbered",
            typed=True, slides=[sl.model_dump() for sl in payload.slides],
            caption=payload.caption,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
    slides = manual.render_carousel_slides(agent, owner_id, drafted["carousel"])
    post.content = drafted["caption"]
    post.media_urls = [sl["media_url"] for sl in slides if sl.get("media_url")]
    post.content_json = {
        **saved,
        "kind": "carousel",
        "caption": drafted["caption"],
        "slides": [
            {"role": sl["role"], "heading": sl["heading"], "body": sl["body"]}
            for sl in slides
        ],
    }
    if payload.story_share is not None:
        post.story_share = payload.story_share
    db.commit()
    db.refresh(post)
    return {"ok": True, "post": post_response(post).model_dump(mode="json"), "slides": slides}


# ---------------------------------------------------------------------------
# 9. Comment-keyword actions — create / list / configure.
#    The mapping is plumbing only: the actual auto-reply send stays gated
#    behind the engagement/permissions model (see
#    backend/engagement/keyword_actions.py) and fails loudly without the
#    Facebook Page + messages access it needs.
# ---------------------------------------------------------------------------

@router.post("/keywords")
def manual_keyword_create(payload: KeywordActionRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    from backend.engagement.keyword_actions import (
        create_keyword_action,
        keyword_action_to_dict,
    )

    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = manual.get_owned_agent(db, payload.agent_id, owner_id)
    try:
        row = create_keyword_action(
            db, agent_id=agent.id, keyword=payload.keyword,
            reply_text=payload.reply_text, dm_text=payload.dm_text,
            action=payload.action, post_id=payload.post_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
    return {"ok": True, **keyword_action_to_dict(row)}


@router.get("/keywords")
def manual_keyword_list(agent_id: int, request: Request, active_only: bool = False,
                        db: Session = Depends(get_db)) -> dict:
    from backend.engagement.keyword_actions import (
        keyword_action_to_dict,
        list_keyword_actions,
    )

    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = manual.get_owned_agent(db, agent_id, owner_id)
    rows = list_keyword_actions(db, agent_id=agent.id, active_only=active_only)
    return {"ok": True, "agent_id": agent.id,
            "keywords": [keyword_action_to_dict(r) for r in rows]}


@router.get("/keywords/live")
def manual_keyword_live(agent_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    """Live keywords for an influencer + whether auto-reply can send.

    ``ready`` is False until the engagement/permissions gate passes;
    see the ``reason`` for the exact missing piece.
    """
    from backend.engagement.keyword_actions import (
        check_keyword_reply_ready,
        live_keywords,
    )

    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    agent = manual.get_owned_agent(db, agent_id, owner_id)
    ready, reason = check_keyword_reply_ready(db, agent=agent)
    return {
        "ok": True, "agent_id": agent.id,
        "live_keywords": live_keywords(agent.id, db=db),
        "ready_to_reply": ready, "reason": reason,
    }


@router.patch("/keywords/{action_id}")
def manual_keyword_update(action_id: int, payload: KeywordActionUpdate, request: Request,
                          db: Session = Depends(get_db)) -> dict:
    from backend.engagement.keyword_actions import (
        get_keyword_action,
        keyword_action_to_dict,
        update_keyword_action,
    )
    from backend.models.keyword_action import KeywordAction

    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    # The agent is resolved through the row's owner, not the payload.
    row = db.get(KeywordAction, action_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Keyword action not found")
    agent = manual.get_owned_agent(db, row.agent_id, owner_id)
    row = get_keyword_action(db, action_id=action_id, agent_id=agent.id)
    if row is None:
        raise HTTPException(status_code=404, detail="Keyword action not found")
    updated = update_keyword_action(
        db, row=row,
        reply_text=payload.reply_text, dm_text=payload.dm_text,
        action=payload.action, active=payload.active,
        **({"post_id": payload.post_id} if payload.post_id is not None else {}),
    )
    return {"ok": True, **keyword_action_to_dict(updated)}


# ---------------------------------------------------------------------------
# 7. Upload media (minimal, same local-media conventions)
# ---------------------------------------------------------------------------

@router.post("/upload")
async def manual_upload(request: Request, file: UploadFile = File(...)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    # Sanitise the client filename before it reaches a storage key:
    # Path().name strips POSIX dirs but not backslash traversal
    # ("..\\..\\evil.png" survived verbatim into the key), spaces,
    # control chars, or unbounded length. Same rule as media pools.
    filename = re.sub(
        r"[^A-Za-z0-9._-]+", "-",
        Path((file.filename or "upload").replace("\\", "/")).name,
    ).strip(".-")[:120] or "upload"
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_UPLOAD_SUFFIXES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type {suffix or '(none)'} — allowed: {sorted(ALLOWED_UPLOAD_SUFFIXES)}",
        )
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds the 16 MB cap")
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    if not _upload_magic_ok(suffix, data):
        raise HTTPException(
            status_code=400,
            detail=f"File content does not match its {suffix} type — upload a real image or video file",
        )
    if suffix in {".jpg", ".jpeg", ".png", ".gif", ".webp"}:
        # Wave 19: magic bytes alone let a decompression bomb (small
        # file, tens of megapixels) through to every later decoder.
        # Verify it decodes as the claimed format within a pixel cap.
        import io as _io

        from PIL import Image as _Image

        try:
            with _Image.open(_io.BytesIO(data)) as _img:
                _img.verify()
            with _Image.open(_io.BytesIO(data)) as _img:
                _w, _h = _img.size
                _fmt = (_img.format or "").lower()
        except Exception:
            raise HTTPException(
                status_code=400,
                detail="That image could not be read — upload a real image file",
            ) from None
        _expected = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png",
                     "gif": "gif", "webp": "webp"}[suffix.lstrip(".")]
        if _fmt != _expected:
            raise HTTPException(
                status_code=400,
                detail=f"File content does not match its {suffix} type — upload a real image or video file",
            )
        if _w * _h > 40_000_000:
            raise HTTPException(
                status_code=413,
                detail=f"That image is {_w}x{_h}; uploads are capped at 40 MP — resize it and re-upload",
            )
    storage = get_media_storage()
    content_type = _UPLOAD_MIME[suffix]
    try:
        url = storage.put_bytes(
            key=f"manual_uploads/user_{owner_id}/{uuid.uuid4().hex[:12]}-{filename}",
            data=data,
            content_type=content_type,
        )
    except RuntimeError as exc:
        # e.g. DB media quota cap: clear 413/507, not 500.
        raise HTTPException(
            status_code=getattr(exc, "status_code", 500),
            detail=safe_error_message(
                exc, "That file could not be stored. Try again."),
        ) from exc
    return {"ok": True, "url": url, "filename": filename, "content_type": content_type, "size": len(data)}

