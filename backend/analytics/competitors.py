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
from sqlalchemy import case, func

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


def _count(value) -> int | None:
    """A measured count or None. Bool is an int subclass and negative
    counts are malformed — neither is a measurement (wave 24)."""
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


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
            likes = [v for v in (_count(_summary(p, "reactions")) for p in posts) if v is not None]
            comments = [v for v in (_count(_summary(p, "comments")) for p in posts) if v is not None]
            # Wave 24 measured-only: a post with no shares node was
            # averaged in as 0 shares, dragging avg_shares down exactly
            # like the impressions=0 bug. Missing is excluded, and each
            # average carries its own sample size.
            shares = [v for v in (_count((p.get("shares") or {}).get("count")
                                          if isinstance(p.get("shares"), dict) else None)
                                  for p in posts) if v is not None]
            created = [p.get("created_time") for p in posts
                       if isinstance(p.get("created_time"), str)]
            engagement = {
                "posts_sampled": len(posts),
                "reactions_sampled": len(likes),
                "comments_sampled": len(comments),
                "shares_sampled": len(shares),
                "avg_reactions": round(sum(likes) / len(likes), 1) if likes else None,
                "avg_comments": round(sum(comments) / len(comments), 1) if comments else None,
                "avg_shares": round(sum(shares) / len(shares), 1) if shares else None,
                # Graph order is not a contract; take the max timestamp.
                "latest_post_at": max(created) if created else None,
            }
    except Exception:
        engagement = {}

    if _count(fan) is None and _count(followers) is None and not engagement:
        snap = CompetitorSnapshot(
            competitor_id=competitor.id, status="insufficient_data",
            detail=INSUFFICIENT_DETAIL, name=data.get("name"),
            talking_about_count=_count(talking))
        return _store(db, competitor, snap, now)
    snap = CompetitorSnapshot(
        competitor_id=competitor.id, status="ok", detail="",
        name=data.get("name"),
        fan_count=_count(fan),
        followers_count=_count(followers),
        talking_about_count=_count(talking),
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


def _growth_summary(history) -> dict:
    """Measured growth between first and latest ok snapshots (wave 24).

    ``history`` is newest-first ok snapshots. One snapshot is a level,
    not growth: delta fields stay None until two measured values span
    real time. Nothing is extrapolated beyond the observed window.
    """
    # Wave 86: normalize naive stamps to UTC before any comparison —
    # a mix of naive (legacy/imported) and aware rows crashed the
    # sort/span math with TypeError.
    def _at(snap):
        captured = snap.captured_at
        if captured is None:
            return None
        return (captured.replace(tzinfo=timezone.utc)
                if captured.tzinfo is None else captured.astimezone(timezone.utc))

    ordered = sorted(history, key=lambda snap: (_at(snap) is None,
                                                _at(snap), snap.id or 0))
    summary: dict = {"snapshots": len(ordered), "measured": False,
                     "followers_delta": None, "followers_delta_pct": None,
                     "fan_delta": None, "span_days": None,
                     "followers_per_day": None, "stale": False,
                     "latest_captured_at": None}
    if not ordered:
        return summary
    latest = ordered[-1]
    if _at(latest) is not None:
        captured = _at(latest)
        summary["latest_captured_at"] = captured.isoformat()
        summary["stale"] = datetime.now(timezone.utc) - captured > timedelta(hours=48)
    for field, key in (("followers_count", "followers"), ("fan_count", "fan")):
        points = [(_at(snap), _count(getattr(snap, field)))
                  for snap in ordered if _count(getattr(snap, field)) is not None]
        if len(points) < 2:
            continue
        (first_at, first), (last_at, last) = points[0], points[-1]
        # Wave 86: two snapshots at the same instant (or with unknown
        # times) span no time — their difference is not growth.
        if first_at is None or last_at is None or last_at <= first_at:
            continue
        summary[f"{key}_delta"] = last - first
        if key == "followers":
            summary["measured"] = True
            if first:
                summary["followers_delta_pct"] = round((last - first) / first * 100, 1)
            if first_at is not None and last_at is not None:
                span = (last_at - first_at).total_seconds() / 86400
                if span > 0:
                    summary["span_days"] = round(span, 1)
                    summary["followers_per_day"] = round((last - first) / span, 1)
    return summary


def _competitor_dict(competitor, latest, history) -> dict:
    return {
        "id": competitor.id,
        "platform": competitor.platform,
        "platform_page_id": competitor.platform_page_id,
        "label": competitor.label or (latest.name if latest else "") or competitor.platform_page_id,
        "last_status": competitor.last_status,
        "last_status_detail": competitor.last_status_detail,
        "last_checked_at": competitor.last_checked_at.isoformat() if competitor.last_checked_at else None,
        "latest": snapshot_to_dict(latest) if latest else None,
        "growth": _growth_summary(history),
        "history": [snapshot_to_dict(s) for s in reversed(history)],
    }


def _newest_first():
    """Snapshot recency = captured_at, not insertion id (wave 86: a
    backfilled older snapshot inserted later became "latest").
    NULL captured_at sorts last on every dialect."""
    return (case((CompetitorSnapshot.captured_at.is_(None), 1), else_=0),
            CompetitorSnapshot.captured_at.desc(),
            CompetitorSnapshot.id.desc())


def competitor_to_dict(db, competitor: CompetitorPage) -> dict:
    latest = (db.query(CompetitorSnapshot)
              .filter(CompetitorSnapshot.competitor_id == competitor.id)
              .order_by(*_newest_first()).first())
    history = (db.query(CompetitorSnapshot)
               .filter(CompetitorSnapshot.competitor_id == competitor.id,
                       CompetitorSnapshot.status == "ok")
               .order_by(*_newest_first()).limit(30).all())
    return _competitor_dict(competitor, latest, history)


def competitors_to_dicts(db, competitors: list[CompetitorPage]) -> list[dict]:
    """List form of competitor_to_dict in 2 queries total (wave 14).

    The list endpoint used to run latest+history per competitor
    (2N queries); history is the newest 30 ok snapshots per
    competitor via a row_number window, same rows/order as the
    single form.
    """
    ids = [int(c.id) for c in competitors]
    if not ids:
        return []
    latest_ranked = (
        db.query(
            CompetitorSnapshot.id.label("id"),
            func.row_number().over(
                partition_by=CompetitorSnapshot.competitor_id,
                order_by=_newest_first()).label("rn"))
        .filter(CompetitorSnapshot.competitor_id.in_(ids))
        .subquery())
    latest_ids = (db.query(latest_ranked.c.id)
                  .filter(latest_ranked.c.rn == 1))
    latest_by_id = {
        int(snap.competitor_id): snap
        for snap in db.query(CompetitorSnapshot)
        .filter(CompetitorSnapshot.id.in_(latest_ids)).all()
    }
    ranked = (
        db.query(
            CompetitorSnapshot.id.label("id"),
            func.row_number().over(
                partition_by=CompetitorSnapshot.competitor_id,
                order_by=_newest_first()).label("rn"))
        .filter(CompetitorSnapshot.competitor_id.in_(ids),
                CompetitorSnapshot.status == "ok")
        .subquery())
    history_by_id: dict[int, list] = {}
    for snap in (db.query(CompetitorSnapshot)
                 .join(ranked, ranked.c.id == CompetitorSnapshot.id)
                 .filter(ranked.c.rn <= 30)
                 .order_by(*_newest_first()).all()):
        history_by_id.setdefault(int(snap.competitor_id), []).append(snap)
    return [
        _competitor_dict(c, latest_by_id.get(int(c.id)),
                         history_by_id.get(int(c.id), []))
        for c in competitors
    ]


def snapshot_to_dict(snap: CompetitorSnapshot) -> dict:
    return {
        "id": snap.id, "status": snap.status, "detail": snap.detail,
        "name": snap.name, "fan_count": _count(snap.fan_count),
        "followers_count": _count(snap.followers_count),
        "talking_about_count": _count(snap.talking_about_count),
        "engagement": snap.engagement or {},
        "captured_at": snap.captured_at.isoformat() if snap.captured_at else None,
    }
