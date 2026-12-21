"""Phase 2 integration routes — discovery, trends, manual publishing.

Nothing here is enabled by default. Each endpoint fails loudly (400/503)
when its integration is not configured, instead of silently doing nothing.
Manual publishing endpoints are admin-only; autonomous publishing goes
through the LangGraph orchestrator + judge gate, never through these routes.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from backend.errors import safe_error_message
from pydantic import Field
from backend.validation import StrictBaseModel

from backend.security.auth import require_admin, require_user
from config.settings import settings

router = APIRouter()


@router.get("/status")
def status(request: Request) -> dict:
    """Which integrations are configured/enabled (booleans only — no secrets)."""
    require_user(request)
    return {
        "ok": True,
        "integrations": {
            "discovery_crawlee_trafilatura": {"enabled": True, "note": "No keys needed; respects robots.txt/ToS"},
            "trends_pytrends": {"enabled": True, "note": "Unofficial Google Trends; fragile, one signal only"},
            "tiktok_research": {"enabled": True, "note": "Research only — never posting"},
            "x_tweepy": {
                "enabled": bool(settings.x_api_key and settings.x_api_secret),
                "note": "Needs X dev app + OAuth; posting historically needs a paid X tier",
            },
            "youtube": {
                "enabled": bool(settings.youtube_credentials_file),
                "note": "Needs Google Cloud OAuth client-secrets JSON",
            },
            "postiz_sidecar": {
                "enabled": bool(settings.postiz_enabled and settings.postiz_base_url),
                "note": "AGPL sidecar over HTTP only; see POSTIZ.md",
            },
            "kokoro_tts": {
                "enabled": bool(settings.kokoro_base_url),
                "note": "Separate microservice services/kokoro-tts/",
            },
            "remotion": {
                "enabled": settings.remotion_enabled,
                "note": "Optional Node render service; custom licence",
            },
            "avatar": {
                "enabled": settings.avatar_enabled,
                "note": "GPU-gated (LivePortrait/SadTalker/OpenVoice/Coqui) — OFF on CPU-only hosts",
            },
        },
    }


class CrawlRequest(StrictBaseModel):
    urls: list[Annotated[str, Field(max_length=2048)]] = Field(min_length=1, max_length=20)
    max_requests: int = Field(default=10, ge=1, le=100)


@router.post("/discover/crawl", status_code=202)
def discover_crawl(payload: CrawlRequest, request: Request) -> dict:
    """Enqueue a capped niche crawl (Crawlee + Trafilatura). Returns task id."""
    require_user(request)
    from backend.workers.integration_tasks import crawl_urls_task

    job = crawl_urls_task.delay(urls=payload.urls, max_requests=payload.max_requests)
    return {"ok": True, "task_id": job.id}


class TrendsRequest(StrictBaseModel):
    keywords: list[Annotated[str, Field(max_length=200)]] = Field(min_length=1, max_length=10)


@router.post("/trends", status_code=202)
def trends(payload: TrendsRequest, request: Request) -> dict:
    """Enqueue a Google Trends lookup (pytrends — one fragile signal)."""
    require_user(request)
    from backend.workers.integration_tasks import trends_task

    job = trends_task.delay(keywords=payload.keywords)
    return {"ok": True, "task_id": job.id}


class XPostRequest(StrictBaseModel):
    text: str = Field(min_length=1, max_length=280)
    media_paths: list[Annotated[str, Field(max_length=2048)]] | None = Field(default=None, max_length=4)


@router.post("/x/post")
def x_post(payload: XPostRequest, request: Request) -> dict:
    """Manual X post (admin only). Autonomous posting uses the orchestrator."""
    require_admin(request)
    from backend.integrations import x as x_mod

    try:
        return x_mod.post_tweet(payload.text, media_paths=payload.media_paths)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=safe_error_message(exc, "Something went wrong on our side. Try again in a moment."))


class YouTubeUploadRequest(StrictBaseModel):
    video_path: str = Field(min_length=1, max_length=2048)
    title: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=5000)
    tags: list[Annotated[str, Field(max_length=100)]] | None = Field(default=None, max_length=30)
    privacy: str = Field(default="private", max_length=16)


@router.post("/youtube/upload")
def youtube_upload(payload: YouTubeUploadRequest, request: Request) -> dict:
    """Manual YouTube upload (admin only). Defaults to private — never public by accident."""
    require_admin(request)
    from backend.integrations import youtube as yt_mod

    try:
        return yt_mod.upload_video(
            payload.video_path,
            title=payload.title,
            description=payload.description,
            tags=payload.tags,
            privacy=payload.privacy,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=safe_error_message(exc, "Something went wrong on our side. Try again in a moment."))


class PostizScheduleRequest(StrictBaseModel):
    integration_id: str = Field(min_length=1, max_length=128)
    value: list[dict] = Field(min_length=1, max_length=10)
    date: str | None = Field(default=None, max_length=64)
    draft: bool = False


@router.post("/postiz/schedule")
def postiz_schedule(payload: PostizScheduleRequest, request: Request) -> dict:
    """Manual Postiz sidecar schedule/publish (admin only)."""
    require_admin(request)
    from backend.integrations import postiz as postiz_mod

    try:
        return postiz_mod.schedule_post(
            integration_id=payload.integration_id,
            value=payload.value,
            date=payload.date,
            draft=payload.draft,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=safe_error_message(exc, "Something went wrong on our side. Try again in a moment."))


class TikTokResearchRequest(StrictBaseModel):
    hashtag: str = Field(min_length=1, max_length=100)
    count: int = Field(default=10, ge=1, le=50)


@router.post("/tiktok/research")
def tiktok_research(payload: TikTokResearchRequest, request: Request) -> dict:
    """TikTok hashtag research (admin only, research-only — never posting)."""
    require_admin(request)
    from backend.integrations import tiktok_research as tt_mod

    try:
        return tt_mod.search_hashtag(payload.hashtag, count=payload.count)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=safe_error_message(exc, "Something went wrong on our side. Try again in a moment."))
