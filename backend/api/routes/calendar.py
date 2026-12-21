"""Content calendar feed (WAVE 3C, perf wave 7).

One range query for the month/week views: scheduled posts in the window,
already converted to the account timezone (``local_date``/``local_time`` are
the wall-clock values the grid renders, DST-correct via ZoneInfo), plus
conflict flags (two posts for the same Page close together) and queue-slot
hints from each agent's custom posting schedule.

Wave 32: conflict flags also see neighbours just outside the window /
page and approval-waiting drafts holding a slot (they were invisible
conflicts before); malformed queue-slot times are ignored instead of
500ing the feed; item content is a bounded preview
(``content_truncated``) so a month of long captions is not megabytes;
ordering is by the time each post is placed at (published_time for
published posts), so pagination cannot drop/repeat rows whose
scheduled_time differs from their published_time.

Wave 46: opt-in ``summary=true`` for the grid/agenda UI — content
preview 120 chars (chips/agenda clamp to two lines, the detail panel
already labels truncation), empty ``hints``/``conflicts_with`` and
null ``instagram_status``/``published_time``/``scheduled_time`` keys
omitted, ``agent_name``/``page_name`` deduplicated into feed-level
``agents``/``pages`` id->name maps (items keep ``agent_id``/``page_id``),
``movable`` omitted (derivable from ``post_status``), and the conflict
sentence dropped from ``hints`` (it
duplicates ``conflicts_with``, which the UI renders itself). Default
response is byte-for-byte the pre-wave shape. Note the in-view search
already only saw the 280-char preview; summary narrows that to 120.

Pagination/windowing (wave 7): the range is required and capped at
``MAX_RANGE_DAYS``; ``limit`` (1..``MAX_ITEMS``, default ``MAX_ITEMS``) and
``offset`` page through the window in a stable order, and the response
carries ``limit``/``offset``/``has_more``/``next_offset`` alongside the
original ``truncated`` flag. Defaults reproduce the pre-wave-7 response
exactly (the current frontend sends only the range and ignores the new
fields). Conflict flags are computed within the returned page, so a
conflict straddling a page boundary is only flagged on the page that
contains both posts — with the default limit that is the whole window,
as before. Queries are column-only: full Post rows (``content_json``,
``media_urls``) and full Agent rows are never transferred.

Rescheduling itself reuses ``PATCH /posts/{id}`` (single) and
``POST /posts/bulk`` (many), which share the past-time policy in
``backend.validation``.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import case
from sqlalchemy.orm import Session

from backend.db.session import get_db
from backend.models.agent import Agent
from backend.models.page import Page
from backend.models.post import Post
from backend.security.auth import require_user
from backend.security.roles import effective_owner_id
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
    except (ValueError, OverflowError):
        # Overflow: a bound at the representable edge whose UTC form
        # does not exist (wave 109; as_utc already maps it to
        # ValueError, this keeps the route clean either way).
        raise HTTPException(422, "Dates must use ISO 8601 format") from None
    if start is None or end is None or end <= start:
        raise HTTPException(422, "The calendar range must end after it starts")
    if end - start > timedelta(days=MAX_RANGE_DAYS):
        raise HTTPException(422, f"Calendar range is limited to {MAX_RANGE_DAYS} days")
    return start, end


def _slot_minutes(value) -> int | None:
    """Minutes after midnight for a queue-slot time, else None.

    Stored schedules are user/agent data: "9:00" is normalised, junk
    ("bad", "25:99", non-strings) is ignored — never a 500.
    """
    if not isinstance(value, str):
        return None
    parts = value.strip().split(":")
    if len(parts) != 2:
        return None
    try:
        hour, minute = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return hour * 60 + minute


def _valid_slot_times(schedule: dict | None) -> list[str]:
    times = []
    for raw in (schedule or {}).get("times") or []:
        minutes = _slot_minutes(raw)
        if minutes is not None:
            times.append(f"{minutes // 60:02d}:{minutes % 60:02d}")
    return sorted(set(times))


def _slot_hints(schedule: dict | None, local: datetime, account_tz: str) -> list[str]:
    """Queue-slot hint for one post from its agent's custom schedule."""
    schedule = schedule or {}
    if schedule.get("type") != "custom":
        return []
    times = _valid_slot_times(schedule)
    if not times:
        return []
    slot_tz = schedule.get("timezone") or account_tz
    # Slot times are wall-clock in the schedule's zone; only compare directly
    # when that is the account zone the calendar renders in. Otherwise just
    # name the slots so the user can judge.
    if slot_tz != account_tz:
        return [f"Agent queue slots: {', '.join(times)} ({slot_tz})"]
    current = local.strftime("%H:%M")
    if current in times:
        return [f"On an agent queue slot ({current})"]
    nearest = min(times, key=lambda t: abs(
        _slot_minutes(t) - (local.hour * 60 + local.minute)))
    return [f"Not on an agent queue slot; nearest slot is {nearest}"]


@router.get("")
def calendar(request: Request, from_iso: str, to_iso: str,
             status: str | None = None, limit: int = MAX_ITEMS,
             offset: int = 0, summary: bool = False,
             db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    zone = account_zone(user)
    start, end = _parse_range(from_iso, to_iso)
    statuses = [s.strip() for s in status.split(",") if s.strip()] if status else list(DEFAULT_STATUSES)
    if not statuses or len(statuses) > 10:
        raise HTTPException(422, "Invalid status filter")
    if not 1 <= limit <= MAX_ITEMS or not 0 <= offset <= 100000:
        raise HTTPException(422, f"limit must be 1..{MAX_ITEMS} and offset >= 0")

    # Published posts are placed by published_time, everything else by
    # scheduled_time; both must fall in the window. Column-only select:
    # the grid needs none of Post's JSON/media columns. Fetch one extra
    # row to report has_more/next_offset without a COUNT query.
    rows = (
        db.query(Post.id, Post.revision, Post.agent_id, Post.page_id,
                 Post.content, Post.content_type, Post.post_status,
                 Post.approved, Post.instagram_status,
                 Post.scheduled_time, Post.published_time,
                 Agent.name, Page.page_name)
        .join(Page, Page.id == Post.page_id)
        .outerjoin(Agent, Agent.id == Post.agent_id)
        .filter(Page.user_id == owner_id, Post.post_status.in_(statuses))
        .filter(
            ((Post.post_status == "published")
             & (Post.published_time >= start) & (Post.published_time < end))
            | ((Post.post_status != "published")
               & (Post.scheduled_time >= start) & (Post.scheduled_time < end))
        )
        .order_by(
            case((Post.post_status == "published", Post.published_time),
                 else_=Post.scheduled_time).asc(),
            Post.id.asc())
        .offset(offset)
        .limit(limit + 1)
        .all()
    )
    has_more = len(rows) > limit
    rows = rows[:limit]

    # Queue slots/hints need every agent's schedule, but only three
    # columns of it.
    agents = {
        agent_id: (name, schedule)
        for agent_id, name, schedule in db.query(
            Agent.id, Agent.name, Agent.posting_schedule)
        .filter(Agent.user_id == owner_id).all()
    }

    items = []
    for (post_id, revision, agent_id, page_id, content, content_type,
         post_status, approved, instagram_status, scheduled_time,
         published_time, agent_name, page_name) in rows:
        when = as_utc(published_time if post_status == "published" else scheduled_time)
        local = when.astimezone(zone)
        agent = agents.get(agent_id)
        items.append({
            "id": post_id,
            "revision": revision,
            "agent_id": agent_id,
            "agent_name": agent_name or f"Agent #{agent_id}",
            "page_id": page_id,
            "page_name": page_name or f"Page #{page_id}",
            "content": (content or "")[:120 if summary else 280],
            "content_truncated": len(content or "") > (120 if summary else 280),
            "content_type": content_type,
            "post_status": post_status,
            "approved": approved,
            "instagram_status": instagram_status,
            "scheduled_time": as_utc(scheduled_time).isoformat() if scheduled_time else None,
            "published_time": as_utc(published_time).isoformat() if published_time else None,
            "local_date": local.date().isoformat(),
            "local_time": local.strftime("%H:%M"),
            "movable": post_status in ("draft", "scheduled", "failed", "canceled"),
            "conflicts_with": [],
            "hints": _slot_hints(agent[1] if agent else None, local, str(zone)),
            "_when": when,
        })

    # Conflicts: same Page, slot-holding posts within the window of
    # each other. Published history is not a conflict; approval-
    # waiting drafts ARE (they already hold their slot time).
    # Wave 32: neighbours just outside the visible window/page are
    # queried too, so an edge post no longer looks conflict-free
    # when the post 10 minutes before the window is on its Page.
    participants = [item for item in items
                    if item["post_status"] in
                    ("scheduled", "queued", "publishing", "draft")]
    if participants:
        # Clamp the neighbour window: a range touching the
        # representable edge must not overflow on +/- CONFLICT_WINDOW
        # (wave 109).
        try:
            neighbour_from = start - CONFLICT_WINDOW
        except OverflowError:
            neighbour_from = datetime.min.replace(tzinfo=timezone.utc)
        try:
            neighbour_to = end + CONFLICT_WINDOW
        except OverflowError:
            neighbour_to = datetime.max.replace(tzinfo=timezone.utc)
        neighbour_rows = (
            db.query(Post.id, Post.page_id, Post.scheduled_time)
            .join(Page, Page.id == Post.page_id)
            .filter(Page.user_id == owner_id,
                    Post.post_status.in_(
                        ("scheduled", "queued", "publishing", "draft")),
                    Post.scheduled_time >= neighbour_from,
                    Post.scheduled_time < neighbour_to,
                    Post.page_id.in_({i["page_id"] for i in participants}))
            .all()
        )
        item_ids = {item["id"] for item in items}
        neighbours = [
            {"id": int(r[0]), "page_id": int(r[1]), "_when": as_utc(r[2])}
            for r in neighbour_rows if int(r[0]) not in item_ids
        ]
        by_page: dict[int, list[dict]] = {}
        for entry in [*participants, *neighbours]:
            by_page.setdefault(entry["page_id"], []).append(entry)
        for group in by_page.values():
            group.sort(key=lambda i: i["_when"])
            for index, item in enumerate(group):
                for other in group[index + 1:]:
                    if other["_when"] - item["_when"] > CONFLICT_WINDOW:
                        break
                    if "conflicts_with" in item:
                        item["conflicts_with"].append(other["id"])
                    if "conflicts_with" in other:
                        other["conflicts_with"].append(item["id"])
        for item in participants:
            item["conflicts_with"] = sorted(set(item["conflicts_with"]))
    for item in items:
        if item["conflicts_with"] and not summary:
            minutes = int(CONFLICT_WINDOW.total_seconds() // 60)
            item["hints"].append(
                f"Conflict: another post for this Page is within {minutes} minutes")
        del item["_when"]
    summary_names = {}
    if summary:
        # Repeated per item, identical for every post of an agent/Page.
        summary_names = {
            "agents": {str(i["agent_id"]): i["agent_name"] for i in items},
            "pages": {str(i["page_id"]): i["page_name"] for i in items},
        }
        for item in items:
            del item["agent_name"], item["page_name"], item["movable"]
            # Keys the grid reads only when present/non-empty; sending
            # 500 copies of []/null was ~35KB of the 395KB feed.
            if not item["hints"]:
                del item["hints"]
            if not item["conflicts_with"]:
                del item["conflicts_with"]
            if not item["content_truncated"]:
                del item["content_truncated"]
            for key in ("instagram_status", "published_time",
                        "scheduled_time"):
                if item[key] is None:
                    del item[key]

    queue_slots = []
    for agent_id, (agent_name, schedule) in agents.items():
        schedule = schedule or {}
        slot_times = _valid_slot_times(schedule) \
            if schedule.get("type") == "custom" else []
        if slot_times:
            queue_slots.append({
                "agent_id": agent_id,
                "agent_name": agent_name,
                "times": slot_times,
                "timezone": schedule.get("timezone") or str(zone),
            })

    return {
        **summary_names,
        "timezone": str(zone),
        "from_iso": start.isoformat(),
        "to_iso": end.isoformat(),
        "items": items,
        "queue_slots": queue_slots,
        "conflict_window_minutes": int(CONFLICT_WINDOW.total_seconds() // 60),
        # ``truncated`` is the original flag (more items exist beyond
        # this page); has_more/next_offset are its pagination spelling.
        "truncated": has_more,
        "limit": limit,
        "offset": offset,
        "has_more": has_more,
        "next_offset": offset + len(items) if has_more else None,
    }
