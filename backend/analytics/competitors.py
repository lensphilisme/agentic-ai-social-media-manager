"""Competitor tracking via the official Graph API — honest about limits.

What Meta actually allows: reading another Page's public fields
(name, fan_count, followers_count, talking_about_count) and recent posts
with engagement summaries requires the ``pages_read_engagement``
permission AND, for Pages you do not manage, the "Page Public Content
Access" feature (App Review). Without that feature Graph returns an
error (commonly code 100/200) even though the data is public on
facebook.com. There is no official free alternative, and scraping is
out of bounds — so a blocked snapshot is recorded as ``blocked`` with
that exact reason, never filled with invented numbers.

Snapshots are taken with one of the owner's own connected Page tokens
(the only token we legitimately hold). ``refresh_due_competitors`` runs
from the analytics collector tick (periodic, ~daily per competitor) and
on demand from the UI.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import requests

from backend.integrations.facebook.graph import graph_version
from backend.models.feature_stack import CompetitorPage, CompetitorSnapshot
from backend.models.page import Page
from backend.security.crypto import decrypt_token

BLOCKED_DETAIL = (
    "Meta blocked reading this Page's public metrics. Reading Pages you "
    "do not manage needs the 'Page Public Content Access' feature "
    "(Meta App Review) on top of pages_read_engagement. No numbers were "
    "invented — connect/approve that feature, or track a Page you manage."
)
INSUFFICIENT_DETAIL = (
    "Meta returned the Page but without follower/fan counts, so there is "
    "not enough public data to compare yet."
)


def _get(transport, path: str, params: dict):
    url = f"https://graph.facebook.com/{graph_version()}/{path.lstrip('/')}"
    fn = transport or (lambda method, u, **kw: requests.request(method, u, timeout=30, **kw))
    resp = fn("GET", url, params=params)
    try:
        data = resp.json()
    except Exception:
        data = {}
    return resp.status_code, data if isinstance(data, dict) else {}


def _owner_token(db, user_id: int) -> str | None:
    page = (db.query(Page)
            .filter(Page.user_id == user_id, Page.platform == "facebook")
            .order_by(Page.id.asc()).first())
    if page is None or not (page.access_token or "").strip():
        return None
    try:
        return decrypt_token(page.access_token)
    except Exception:
        return None


def snapshot_competitor(db, competitor: CompetitorPage, *, transport=None) -> CompetitorSnapshot:
    """Take one snapshot now; always records a row with an honest status."""
    now = datetime.now(timezone.utc)
    token = _owner_token(db, competitor.user_id)
    if not token:
        snap = CompetitorSnapshot(
            competitor_id=competitor.id, status="blocked",
            detail="No connected Facebook Page token to query Meta with — "
                   "connect one of your Pages first.")
        return _store(db, competitor, snap, now)
    pid = competitor.platform_page_id
    try:
        status, data = _get(transport, pid, {
            "fields": "name,fan_count,followers_count,talking_about_count",
            "access_token": token,
        })
    except Exception:
        snap = CompetitorSnapshot(
            competitor_id=competitor.id, status="error",
            detail="Could not reach Meta to refresh this competitor. Try again later.")
        return _store(db, competitor, snap, now)
    if status >= 400 or data.get("error"):
        code = ((data.get("error") or {}).get("code"))
        snap = CompetitorSnapshot(
            competitor_id=competitor.id, status="blocked",
            detail=f"{BLOCKED_DETAIL} (Graph error code {code}.)")
        return _store(db, competitor, snap, now)

    fan = data.get("fan_count")
    followers = data.get("followers_count")
    talking = data.get("talking_about_count")
    engagement: dict = {}
    try:
        p_status, p_data = _get(transport, f"{pid}/posts", {
            "fields": "created_time,shares,reactions.summary(true),comments.summary(true)",
            "limit": 10, "access_token": token,
        })
        posts = p_data.get("data") or [] if p_status < 400 else []
        if posts:
            def _summary(post, key):
                node = post.get(key) or {}
                return ((node.get("summary") or {}).get("total_count")
                        if isinstance(node, dict) else None)
            likes = [v for v in (_summary(p, "reactions") for p in posts) if isinstance(v, int)]
            comments = [v for v in (_summary(p, "comments") for p in posts) if isinstance(v, int)]
            shares = [int((p.get("shares") or {}).get("count") or 0) for p in posts]
            engagement = {
                "posts_sampled": len(posts),
                "avg_reactions": round(sum(likes) / len(likes), 1) if likes else None,
                "avg_comments": round(sum(comments) / len(comments), 1) if comments else None,
                "avg_shares": round(sum(shares) / len(shares), 1) if shares else None,
                "latest_post_at": posts[0].get("created_time"),
            }
    except Exception:
        engagement = {}

    if fan is None and followers is None and not engagement:
        snap = CompetitorSnapshot(
            competitor_id=competitor.id, status="insufficient_data",
            detail=INSUFFICIENT_DETAIL, name=data.get("name"),
            talking_about_count=talking if isinstance(talking, int) else None)
        return _store(db, competitor, snap, now)
    snap = CompetitorSnapshot(
        competitor_id=competitor.id, status="ok", detail="",
        name=data.get("name"),
        fan_count=fan if isinstance(fan, int) else None,
        followers_count=followers if isinstance(followers, int) else None,
        talking_about_count=talking if isinstance(talking, int) else None,
        engagement=engagement)
    return _store(db, competitor, snap, now)


def _store(db, competitor, snap, now):
    db.add(snap)
    competitor.last_status = snap.status
    competitor.last_status_detail = snap.detail
    competitor.last_checked_at = now
    if snap.name and not competitor.label:
        competitor.label = snap.name
    db.commit()
    db.refresh(snap)
    return snap


def refresh_due_competitors(db, *, max_age_hours: int = 24, limit: int = 50,
                            transport=None) -> int:
    """Periodic snapshot for competitors not checked in ``max_age_hours``."""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)
    rows = (db.query(CompetitorPage)
            .filter((CompetitorPage.last_checked_at.is_(None)) |
                    (CompetitorPage.last_checked_at < cutoff))
            .order_by(CompetitorPage.id.asc()).limit(limit).all())
    done = 0
    for row in rows:
        try:
            snapshot_competitor(db, row, transport=transport)
            done += 1
        except Exception:
            db.rollback()
    return done


def competitor_to_dict(db, competitor: CompetitorPage) -> dict:
    latest = (db.query(CompetitorSnapshot)
              .filter(CompetitorSnapshot.competitor_id == competitor.id)
              .order_by(CompetitorSnapshot.id.desc()).first())
    history = (db.query(CompetitorSnapshot)
               .filter(CompetitorSnapshot.competitor_id == competitor.id,
                       CompetitorSnapshot.status == "ok")
               .order_by(CompetitorSnapshot.id.desc()).limit(30).all())
    return {
        "id": competitor.id,
        "platform": competitor.platform,
        "platform_page_id": competitor.platform_page_id,
        "label": competitor.label or (latest.name if latest else "") or competitor.platform_page_id,
        "last_status": competitor.last_status,
        "last_status_detail": competitor.last_status_detail,
        "last_checked_at": competitor.last_checked_at.isoformat() if competitor.last_checked_at else None,
        "latest": snapshot_to_dict(latest) if latest else None,
        "history": [snapshot_to_dict(s) for s in reversed(history)],
    }


def snapshot_to_dict(snap: CompetitorSnapshot) -> dict:
    return {
        "id": snap.id, "status": snap.status, "detail": snap.detail,
        "name": snap.name, "fan_count": snap.fan_count,
        "followers_count": snap.followers_count,
        "talking_about_count": snap.talking_about_count,
        "engagement": snap.engagement or {},
        "captured_at": snap.captured_at.isoformat() if snap.captured_at else None,
    }
