"""Content calendar feed (WAVE 3C).

One range query for the month/week views: scheduled posts in the window,
already converted to the account timezone (``local_date``/``local_time`` are
the wall-clock values the grid renders, DST-correct via ZoneInfo), plus
conflict flags (two posts for the same Page close together) and queue-slot
hints from each agent's custom posting schedule.

Rescheduling itself reuses ``PATCH /posts/{id}`` (single) and
``POST /posts/bulk`` (many), which share the past-time policy in
``backend.validation``.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from backend.db.session import get_db
from backend.models.agent import Agent
from backend.models.page import Page
from backend.models.post import Post
from backend.security.auth import require_user
from backend.validation import as_utc

router = APIRouter()

MAX_RANGE_DAYS = 62
MAX_ITEMS = 500
# Two posts for the same Page closer than this are flagged as a conflict.
CONFLICT_WINDOW = timedelta(minutes=30)
DEFAULT_STATUSES = ("scheduled", "queued", "publishing", "failed", "published")


def account_zone(user) -> ZoneInfo:
    try:
        return ZoneInfo(user.timezone or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def _parse_range(from_iso: str, to_iso: str) -> tuple[datetime, datetime]:
    try:
        start = as_utc(datetime.fromisoformat(from_iso.replace("Z", "+00:00")))
        end = as_utc(datetime.fromisoformat(to_iso.replace("Z", "+00:00")))
    except ValueError:
        raise HTTPException(422, "Dates must use ISO 8601 format") from None
    if start is None or end is None or end <= start:
        raise HTTPException(422, "The calendar range must end after it starts")
    if end - start > timedelta(days=MAX_RANGE_DAYS):
        raise HTTPException(422, f"Calendar range is limited to {MAX_RANGE_DAYS} days")
    return start, end


def _slot_hints(agent: Agent | None, local: datetime, account_tz: str) -> list[str]:
    """Queue-slot hint for one post from its agent's custom schedule."""
    schedule = (agent.posting_schedule or {}) if agent else {}
    if schedule.get("type") != "custom":
        return []
    times = [t for t in schedule.get("times") or [] if isinstance(t, str)]
    if not times:
        return []
    slot_tz = schedule.get("timezone") or account_tz
    # Slot times are wall-clock in the schedule's zone; only compare directly
    # when that is the account zone the calendar renders in. Otherwise just
    # name the slots so the user can judge.
    if slot_tz != account_tz:
        return [f"Agent queue slots: {', '.join(sorted(times))} ({slot_tz})"]
    current = local.strftime("%H:%M")
    if current in times:
        return [f"On an agent queue slot ({current})"]
    nearest = min(times, key=lambda t: abs(
        (int(t[:2]) * 60 + int(t[3:])) - (local.hour * 60 + local.minute)))
    return [f"Not on an agent queue slot; nearest slot is {nearest}"]


@router.get("")
def calendar(request: Request, from_iso: str, to_iso: str,
             status: str | None = None, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    zone = account_zone(user)
    start, end = _parse_range(from_iso, to_iso)
    statuses = [s.strip() for s in status.split(",") if s.strip()] if status else list(DEFAULT_STATUSES)
    if not statuses or len(statuses) > 10:
        raise HTTPException(422, "Invalid status filter")

    # Published posts are placed by published_time, everything else by
    # scheduled_time; both must fall in the window.
    rows = (
        db.query(Post, Agent.name, Page.page_name)
        .join(Page, Page.id == Post.page_id)
        .outerjoin(Agent, Agent.id == Post.agent_id)
        .filter(Page.user_id == user.id, Post.post_status.in_(statuses))
        .filter(
            ((Post.post_status == "published")
             & (Post.published_time >= start) & (Post.published_time < end))
            | ((Post.post_status != "published")
               & (Post.scheduled_time >= start) & (Post.scheduled_time < end))
        )
        .order_by(Post.scheduled_time.asc(), Post.published_time.asc(), Post.id.asc())
        .limit(MAX_ITEMS + 1)
        .all()
    )
    truncated = len(rows) > MAX_ITEMS
    rows = rows[:MAX_ITEMS]

    agents = {a.id: a for a in db.query(Agent).filter(Agent.user_id == user.id).all()}

    items = []
    for post, agent_name, page_name in rows:
        when = as_utc(post.published_time if post.post_status == "published" else post.scheduled_time)
        local = when.astimezone(zone)
        items.append({
            "id": post.id,
            "revision": post.revision,
            "agent_id": post.agent_id,
            "agent_name": agent_name or f"Agent #{post.agent_id}",
            "page_id": post.page_id,
            "page_name": page_name or f"Page #{post.page_id}",
            "content": post.content,
            "content_type": post.content_type,
            "post_status": post.post_status,
            "approved": post.approved,
            "instagram_status": post.instagram_status,
            "scheduled_time": as_utc(post.scheduled_time).isoformat() if post.scheduled_time else None,
            "published_time": as_utc(post.published_time).isoformat() if post.published_time else None,
            "local_date": local.date().isoformat(),
            "local_time": local.strftime("%H:%M"),
            "movable": post.post_status in ("draft", "scheduled", "failed", "canceled"),
            "conflicts_with": [],
            "hints": _slot_hints(agents.get(post.agent_id), local, str(zone)),
            "_when": when,
        })

    # Conflicts: same Page, movable/queued posts within the window of each
    # other. Published history is not a conflict.
    by_page: dict[int, list[dict]] = {}
    for item in items:
        if item["post_status"] in ("scheduled", "queued", "publishing"):
            by_page.setdefault(item["page_id"], []).append(item)
    for group in by_page.values():
        group.sort(key=lambda i: i["_when"])
        for index, item in enumerate(group):
            for other in group[index + 1:]:
                if other["_when"] - item["_when"] > CONFLICT_WINDOW:
                    break
                item["conflicts_with"].append(other["id"])
                other["conflicts_with"].append(item["id"])
    for item in items:
        if item["conflicts_with"]:
            minutes = int(CONFLICT_WINDOW.total_seconds() // 60)
            item["hints"].append(
                f"Conflict: another post for this Page is within {minutes} minutes")
        del item["_when"]

    queue_slots = []
    for agent in agents.values():
        schedule = agent.posting_schedule or {}
        if schedule.get("type") == "custom" and schedule.get("times"):
            queue_slots.append({
                "agent_id": agent.id,
                "agent_name": agent.name,
                "times": sorted(t for t in schedule["times"] if isinstance(t, str)),
                "timezone": schedule.get("timezone") or str(zone),
            })

    return {
        "timezone": str(zone),
        "from_iso": start.isoformat(),
        "to_iso": end.isoformat(),
        "items": items,
        "queue_slots": queue_slots,
        "conflict_window_minutes": int(CONFLICT_WINDOW.total_seconds() // 60),
        "truncated": truncated,
    }
