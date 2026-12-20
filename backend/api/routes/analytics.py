"""Analytics API: every endpoint is signed-in and ownership-scoped.

``get_db`` already scopes the session to the signed-in user; handlers
also pass ``user_id`` explicitly and 404 on a foreign agent/page/post
instead of returning another tenant's numbers or a misleading empty set.
Date filters accept ``YYYY-MM-DD`` (interpreted in the user's timezone,
``date_to`` covering the whole day) or a full ISO datetime.
"""
from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from backend.analytics.queries import (
    best_performing_content_type,
    best_time_to_post,
    engagement_rate_per_post,
    follower_growth_over_time,
    post_insights,
    template_performance,
    top_performing_posts,
)
from backend.db.session import get_db
from backend.models.agent import Agent
from backend.models.page import Page
from backend.security.auth import require_user
from backend.security.roles import effective_owner_id
from backend.workers.tasks import analytics_tick

router = APIRouter()


def _zone(name: str | None):
    try:
        return ZoneInfo(name or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return timezone.utc


def _parse_bound(value: str | None, *, timezone_name: str, end_of_day: bool) -> datetime | None:
    """Parse a date/datetime bound to aware UTC; date_to is exclusive."""
    if not value:
        return None
    text = value.strip()
    zone = _zone(timezone_name)
    try:
        if len(text) == 10:
            day = datetime.strptime(text, "%Y-%m-%d").date()
            local = datetime.combine(day + timedelta(days=1) if end_of_day else day,
                                     time.min, tzinfo=zone)
            return local.astimezone(timezone.utc)
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(400, "Dates must look like 2026-12-01.") from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=zone)
    return parsed.astimezone(timezone.utc)


def _filters(request: Request, db: Session, *, agent_id, page_id, date_from, date_to):
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    if agent_id is not None and db.get(Agent, agent_id) is None:
        raise HTTPException(404, "Agent not found")
    if page_id is not None and db.get(Page, page_id) is None:
        raise HTTPException(404, "Page not found")
    start = _parse_bound(date_from, timezone_name=user.timezone, end_of_day=False)
    end = _parse_bound(date_to, timezone_name=user.timezone, end_of_day=True)
    if start and end:
        if end <= start:
            raise HTTPException(400, "The end date must be after the start date.")
        if end - start > timedelta(days=366):
            raise HTTPException(400, "Pick a date range of a year or less.")
    return user, {"user_id": owner_id, "agent_id": agent_id, "page_id": page_id,
                  "date_from": start, "date_to": end}


@router.post("/tick")
def tick(request: Request) -> dict:
    job = analytics_tick.delay(user_id=effective_owner_id(request))
    return {"ok": True, "job_id": job.id}


@router.get("/follower-growth")
def follower_growth(page_id: int, request: Request,
                    days: int = Query(30, ge=1, le=365),
                    db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    if db.get(Page, page_id) is None:
        raise HTTPException(404, "Page not found")
    tz = user.timezone or "UTC"
    return {"page_id": page_id, "timezone": tz,
            "series": follower_growth_over_time(db=db, page_id=page_id, days=days,
                                                user_id=owner_id, timezone_name=tz),
            "followers_series": follower_growth_over_time(
                db=db, page_id=page_id, days=days, user_id=owner_id,
                followers=True, timezone_name=tz)}


@router.get("/engagement-rate")
def engagement_rate(request: Request, agent_id: int | None = None,
                    page_id: int | None = None, date_from: str | None = None,
                    date_to: str | None = None,
                    limit: int = Query(50, ge=1, le=200),
                    db: Session = Depends(get_db)) -> dict:
    _user, filters = _filters(request, db, agent_id=agent_id, page_id=page_id,
                               date_from=date_from, date_to=date_to)
    return {"series": engagement_rate_per_post(db=db, limit=limit, **filters)}


@router.get("/top-posts")
def top_posts(request: Request, agent_id: int | None = None,
              page_id: int | None = None, date_from: str | None = None,
              date_to: str | None = None,
              limit: int = Query(10, ge=1, le=200),
              db: Session = Depends(get_db)) -> dict:
    _user, filters = _filters(request, db, agent_id=agent_id, page_id=page_id,
                               date_from=date_from, date_to=date_to)
    return {"posts": top_performing_posts(db=db, limit=limit, **filters)}


@router.get("/best-content-type")
def best_content_type(request: Request, agent_id: int | None = None,
                      page_id: int | None = None, date_from: str | None = None,
                      date_to: str | None = None,
                      days: int = Query(30, ge=1, le=365),
                      db: Session = Depends(get_db)) -> dict:
    _user, filters = _filters(request, db, agent_id=agent_id, page_id=page_id,
                               date_from=date_from, date_to=date_to)
    return {"buckets": best_performing_content_type(db=db, days=days, **filters)}


@router.get("/posts/{post_id}/insights")
def post_insights_endpoint(post_id: int, request: Request,
                           db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    result = post_insights(db=db, post_id=post_id, user_id=owner_id)
    if result is None:
        raise HTTPException(404, "Post not found")
    return result


@router.get("/template-performance")
def template_performance_endpoint(request: Request, agent_id: int | None = None,
                                  page_id: int | None = None,
                                  date_from: str | None = None,
                                  date_to: str | None = None,
                                  limit: int = Query(50, ge=1, le=200),
                                  db: Session = Depends(get_db)) -> dict:
    _user, filters = _filters(request, db, agent_id=agent_id, page_id=page_id,
                               date_from=date_from, date_to=date_to)
    return {"templates": template_performance(db=db, limit=limit, **filters)}


@router.get("/best-time")
def best_time(request: Request, agent_id: int | None = None,
              page_id: int | None = None, date_from: str | None = None,
              date_to: str | None = None,
              db: Session = Depends(get_db)) -> dict:
    user, filters = _filters(request, db, agent_id=agent_id, page_id=page_id,
                              date_from=date_from, date_to=date_to)
    return best_time_to_post(db=db, timezone_name=user.timezone or "UTC", **filters)


@router.get("/weekly-report")
def weekly_report_endpoint(request: Request, week_start: str | None = None,
                           agent_id: int | None = None, page_id: int | None = None,
                           db: Session = Depends(get_db)) -> dict:
    """In-app weekly summary (no email): posts, engagement, top post,
    follower delta, next week's queue — plus copy-ready plain text.
    ``week_start`` is any date in the wanted week (user timezone)."""
    from backend import wave4

    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    try:
        return wave4.weekly_report(db, user_id=owner_id, timezone_name=user.timezone,
                                   week_start=week_start, agent_id=agent_id, page_id=page_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc) or "Not found") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/weekly-report/export")
def weekly_report_export(request: Request, format: str = "html",
                         week_start: str | None = None,
                         agent_id: int | None = None, page_id: int | None = None,
                         db: Session = Depends(get_db)):
    """Downloadable email-ready weekly report (HTML or plain text).

    Export only — no SMTP, no email is sent. Same tenant scoping and
    measured-only data as the in-app weekly report.
    """
    from fastapi.responses import Response

    from backend import wave4
    from backend.report_export import (
        render_html_email, render_text_email, report_filename, report_subject)

    if format not in {"html", "text"}:
        raise HTTPException(422, "format must be html or text")
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    try:
        report = wave4.weekly_report(db, user_id=owner_id, timezone_name=user.timezone,
                                     week_start=week_start, agent_id=agent_id, page_id=page_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc) or "Not found") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if format == "html":
        body, media, ext = render_html_email(report), "text/html; charset=utf-8", "html"
    else:
        body, media, ext = render_text_email(report), "text/plain; charset=utf-8", "txt"
    return Response(
        content=body, media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="{report_filename(report, ext)}"',
            "X-Report-Subject": report_subject(report).encode("ascii", "replace").decode(),
        })
