from __future__ import annotations

from collections import defaultdict
from statistics import mean
from datetime import datetime, timedelta, timezone

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.models.agent import Agent
from backend.models.page import Page
from backend.models.analytics import Analytics
from backend.models.page_metric import PageMetric
from backend.models.post import Post


WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
# A snapshot older than this is labelled stale (collector runs far more
# often than daily when healthy, so >24h means collection is behind).
STALE_AFTER = timedelta(hours=24)
# Best-time honesty thresholds: a suggestion needs a real sample behind it.
BEST_TIME_MIN_POSTS = 8
BEST_TIME_MIN_PER_SLOT = 2


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _zone(name: str | None):
    try:
        return ZoneInfo(name or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return timezone.utc


def _posts_query(db: Session, *, user_id=None, agent_id=None, page_id=None,
                 date_from: datetime | None = None, date_to: datetime | None = None):
    """Published posts, ownership- and filter-scoped. ``date_to`` is exclusive."""
    q = db.query(Post).filter(Post.post_status == "published")
    if user_id is not None:
        q = q.join(Agent, Agent.id == Post.agent_id).filter(Agent.user_id == user_id)
    if agent_id is not None:
        q = q.filter(Post.agent_id == agent_id)
    if page_id is not None:
        q = q.filter(Post.page_id == page_id)
    if date_from is not None:
        q = q.filter(Post.published_time.isnot(None), Post.published_time >= _aware(date_from))
    if date_to is not None:
        q = q.filter(Post.published_time.isnot(None), Post.published_time < _aware(date_to))
    return q


def _latest_map(db: Session, post_ids: list[int]) -> dict[int, Analytics]:
    """Latest Analytics snapshot per post (one query, newest first)."""
    if not post_ids:
        return {}
    rows = (db.query(Analytics).filter(Analytics.post_id.in_(post_ids))
            .order_by(Analytics.timestamp.desc(), Analytics.id.desc()).all())
    out: dict[int, Analytics] = {}
    for row in rows:
        out.setdefault(int(row.post_id), row)
    return out


def _metrics(row: Analytics | None, post: Post | None = None, *, now: datetime | None = None) -> dict:
    """Metrics with honest freshness (item 5).

    Unmeasured posts keep numeric zeros only for shape compatibility —
    ``measured=False`` + ``freshness_label="not measured yet"`` is the
    truth the UI must show instead of those zeros. A measured snapshot
    carries ``measured_at`` and, past ``STALE_AFTER``, ``stale=True``
    with a "stale as of …" label.
    """
    if row is None:
        return {"likes": 0, "comments": 0, "shares": 0, "impressions": 0,
                "engagement_rate": float(post.engagement_score) if post else 0.0,
                "engagement_points": int(post.engagement_points) if post else 0,
                "measured": False, "measured_at": None, "stale": False,
                "freshness_label": "not measured yet"}
    measured_at = _aware(row.timestamp)
    now = _aware(now) or datetime.now(timezone.utc)
    stale = measured_at is not None and now - measured_at > STALE_AFTER
    if measured_at is None:
        label = "measured (time unknown)"
    elif stale:
        label = f"stale as of {measured_at.isoformat()}"
    else:
        label = f"measured {measured_at.isoformat()}"
    return {"likes": int(row.likes), "comments": int(row.comments), "shares": int(row.shares),
            "impressions": int(row.impressions),
            "engagement_rate": float(row.engagement_rate),
            "engagement_points": int(row.engagement_points), "measured": True,
            "measured_at": measured_at.isoformat() if measured_at else None,
            "stale": stale, "freshness_label": label}


def _snippet(post: Post) -> str:
    text = " ".join((post.content or "").split())
    return text[:140] + ("…" if len(text) > 140 else "")


def _post_summary(post: Post, row: Analytics | None) -> dict:
    return {"post_id": post.id, "agent_id": post.agent_id, "page_id": post.page_id,
            "platform_post_id": post.platform_post_id,
            "published_time": _aware(post.published_time).isoformat() if post.published_time else None,
            "content_type": post.content_type, "template_key": post.template_key,
            "snippet": _snippet(post), **_metrics(row, post)}


def _averages(rows: list[Analytics]) -> dict:
    if not rows:
        return {"posts": 0, "avg_engagement_points": None, "avg_engagement_rate": None,
                "avg_impressions": None, "avg_likes": None, "avg_comments": None, "avg_shares": None}
    rated = [float(r.engagement_rate) for r in rows if int(r.impressions) > 0]
    return {"posts": len(rows),
            "avg_engagement_points": mean(int(r.engagement_points) for r in rows),
            "avg_engagement_rate": mean(rated) if rated else None,
            "avg_impressions": mean(int(r.impressions) for r in rows),
            "avg_likes": mean(int(r.likes) for r in rows),
            "avg_comments": mean(int(r.comments) for r in rows),
            "avg_shares": mean(int(r.shares) for r in rows)}


def _delta_pct(value: float | None, average: float | None) -> float | None:
    if value is None or not average:
        return None
    return (value - average) / average * 100.0


def follower_growth_over_time(*, db: Session, page_id: int, days: int = 30, user_id: int | None = None, followers: bool = False, timezone_name: str = "UTC") -> list[dict]:
    """Latest sample per *account-local* day (not UTC day)."""
    days = max(1, min(int(days), 365))
    since = datetime.now(timezone.utc) - timedelta(days=days)
    if user_id is not None and db.query(Page.id).filter(Page.id == page_id, Page.user_id == user_id).first() is None:
        return []
    try:
        zone = ZoneInfo(timezone_name or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        zone = timezone.utc
    value = PageMetric.followers_count if followers else PageMetric.fan_count
    rows = (
        db.query(PageMetric.timestamp, value)
        .filter(PageMetric.page_id == page_id, PageMetric.timestamp >= since, value.is_not(None))
        .order_by(PageMetric.timestamp.desc(), PageMetric.id.desc())
        .limit(10000)
        .all()
    )
    latest: dict[str, int] = {}
    for timestamp, count in rows:
        if timestamp is None:
            continue
        aware = timestamp.replace(tzinfo=timezone.utc) if timestamp.tzinfo is None else timestamp
        day = aware.astimezone(zone).date().isoformat()
        latest.setdefault(day, int(count))  # rows are newest-first
    name = 'followers_count' if followers else 'fan_count'
    return [{"day": day, name: latest[day]} for day in sorted(latest)]


def engagement_rate_per_post(*, db: Session, agent_id: int | None = None, limit: int = 50, user_id: int | None = None, page_id: int | None = None, date_from: datetime | None = None, date_to: datetime | None = None) -> list[dict]:
    posts = (_posts_query(db, user_id=user_id, agent_id=agent_id, page_id=page_id, date_from=date_from, date_to=date_to)
             .order_by(Post.published_time.desc()).limit(max(1, min(int(limit), 200))).all())
    latest = _latest_map(db, [p.id for p in posts])
    return [_post_summary(p, latest.get(p.id)) for p in posts]


def top_performing_posts(*, db: Session, agent_id: int | None = None, limit: int = 10, user_id: int | None = None, page_id: int | None = None, date_from: datetime | None = None, date_to: datetime | None = None) -> list[dict]:
    posts = (_posts_query(db, user_id=user_id, agent_id=agent_id, page_id=page_id, date_from=date_from, date_to=date_to)
             .order_by(Post.engagement_points.desc(), Post.published_time.desc()).limit(500).all())
    latest = _latest_map(db, [p.id for p in posts])
    summaries = [_post_summary(p, latest.get(p.id)) for p in posts]
    summaries.sort(key=lambda x: (x["engagement_points"], x["published_time"] or ""), reverse=True)
    return summaries[:max(1, min(int(limit), 200))]


def best_performing_content_type(*, db: Session, agent_id: int | None = None, days: int = 30, user_id: int | None = None, page_id: int | None = None, date_from: datetime | None = None, date_to: datetime | None = None) -> list[dict]:
    if date_from is None and date_to is None:
        date_from = datetime.now(timezone.utc) - timedelta(days=max(1, min(int(days), 365)))
    posts = _posts_query(db, user_id=user_id, agent_id=agent_id, page_id=page_id, date_from=date_from, date_to=date_to).filter(Post.published_time.isnot(None)).limit(2000).all()

    buckets: dict[str, list[int]] = defaultdict(list)
    for p in posts:
        buckets[p.content_type].append(int(p.engagement_points))

    results = []
    for ct, pts in buckets.items():
        avg = sum(pts) / max(len(pts), 1)
        results.append({"content_type": ct, "avg_engagement_points": avg, "posts": len(pts)})
    results.sort(key=lambda x: x["avg_engagement_points"], reverse=True)
    return results


def post_insights(*, db: Session, post_id: int, user_id: int) -> dict | None:
    """Per-post drill-down, or None when the post is not the user's.

    History is every recorded Analytics snapshot (oldest first); the
    agent average uses the latest snapshot of the agent's *other*
    published posts, so this post never inflates its own benchmark.
    """
    post = (db.query(Post).join(Agent, Agent.id == Post.agent_id)
            .filter(Post.id == post_id, Agent.user_id == user_id).first())
    if post is None:
        return None
    agent = db.get(Agent, post.agent_id)
    page = db.get(Page, post.page_id)
    history_rows = (db.query(Analytics).filter(Analytics.post_id == post.id)
                    .order_by(Analytics.timestamp.desc(), Analytics.id.desc()).limit(500).all())
    history_rows.reverse()
    latest = history_rows[-1] if history_rows else None
    current = _metrics(latest, post)

    peers = (db.query(Post).filter(Post.agent_id == post.agent_id, Post.id != post.id,
                                   Post.post_status == "published")
             .order_by(Post.published_time.desc()).limit(500).all())
    peer_latest = _latest_map(db, [p.id for p in peers])
    peer_rows = [peer_latest[p.id] for p in peers if p.id in peer_latest]
    agent_average = _averages(peer_rows)

    template_block = None
    if post.template_key:
        same = (db.query(Post).join(Agent, Agent.id == Post.agent_id)
                .filter(Agent.user_id == user_id, Post.template_key == post.template_key,
                        Post.post_status == "published")
                .order_by(Post.published_time.desc()).limit(500).all())
        same_latest = _latest_map(db, [p.id for p in same])
        measured = [(p, same_latest[p.id]) for p in same if p.id in same_latest]
        rank = None
        if latest is not None and measured:
            ranked = sorted(measured, key=lambda pair: int(pair[1].engagement_points), reverse=True)
            rank = next((i + 1 for i, (p, _r) in enumerate(ranked) if p.id == post.id), None)
        template_block = {
            "template_key": post.template_key,
            "agent_posts": sum(1 for p in same if p.agent_id == post.agent_id),
            "rank_by_points": rank,
            **_averages([row for _p, row in measured]),
        }

    return {
        "post": {**_post_summary(post, latest), "post_status": post.post_status,
                 "agent_name": agent.name if agent else None,
                 "page_name": (page.page_name if page else None),
                 "platform": (page.platform if page else None)},
        "history": [{"timestamp": _aware(r.timestamp).isoformat() if r.timestamp else None,
                     **_metrics(r)} for r in history_rows],
        "agent_average": agent_average,
        "vs_agent_average": {
            "engagement_points_delta_pct": _delta_pct(
                float(current["engagement_points"]), agent_average["avg_engagement_points"]),
            "engagement_rate_delta_pct": _delta_pct(
                float(current["engagement_rate"]) if current["impressions"] else None,
                agent_average["avg_engagement_rate"]),
            "impressions_delta_pct": _delta_pct(
                float(current["impressions"]), agent_average["avg_impressions"]),
        },
        "template_performance": template_block,
    }


def template_performance(*, db: Session, user_id: int, agent_id: int | None = None,
                         page_id: int | None = None, date_from: datetime | None = None,
                         date_to: datetime | None = None, limit: int = 50) -> list[dict]:
    """Measured performance per template_key from latest snapshots only.

    Posts without a template_key or without any Analytics row are not
    counted — a template with no measurements never appears with zeros.
    """
    posts = (_posts_query(db, user_id=user_id, agent_id=agent_id, page_id=page_id,
                          date_from=date_from, date_to=date_to)
             .filter(Post.template_key.isnot(None), Post.template_key != "")
             .order_by(Post.published_time.desc()).limit(2000).all())
    latest = _latest_map(db, [p.id for p in posts])
    grouped: dict[str, list[Analytics]] = defaultdict(list)
    agents: dict[str, set[int]] = defaultdict(set)
    for post in posts:
        row = latest.get(post.id)
        if row is None:
            continue
        grouped[str(post.template_key)].append(row)
        agents[str(post.template_key)].add(int(post.agent_id))
    out = [{"template_key": key, "agents": len(agents[key]),
            "total_impressions": sum(int(r.impressions) for r in rows),
            **_averages(rows)} for key, rows in grouped.items()]
    out.sort(key=lambda x: (x["avg_engagement_points"] or 0), reverse=True)
    return out[:max(1, min(int(limit), 200))]


def best_time_to_post(*, db: Session, user_id: int, agent_id: int | None = None,
                      page_id: int | None = None, date_from: datetime | None = None,
                      date_to: datetime | None = None,
                      timezone_name: str = "UTC") -> dict:
    """Best weekday/hour slots from the user's own measured posts.

    Honest by construction: below BEST_TIME_MIN_POSTS measured posts, or
    with no weekday+hour slot holding BEST_TIME_MIN_PER_SLOT posts, the
    result is ``sufficient: False`` with no suggestions and a plain
    reason. Ranking uses average engagement points (likes/comments/
    shares weighted), which exists even when view counts do not.
    """
    zone = _zone(timezone_name)
    posts = (_posts_query(db, user_id=user_id, agent_id=agent_id, page_id=page_id,
                          date_from=date_from, date_to=date_to)
             .filter(Post.published_time.isnot(None))
             .order_by(Post.published_time.desc()).limit(2000).all())
    latest = _latest_map(db, [p.id for p in posts])
    measured = [(p, latest[p.id]) for p in posts if p.id in latest]
    base = {"timezone": str(timezone_name or "UTC"), "posts_analyzed": len(measured),
            "min_posts_needed": BEST_TIME_MIN_POSTS,
            "min_posts_per_slot": BEST_TIME_MIN_PER_SLOT,
            "suggestions": [], "by_weekday": [], "by_hour": []}
    if not measured:
        return {**base, "sufficient": False,
                "reason": "No measured posts yet. Publish posts and refresh analytics, then check back."}
    overall_points = mean(int(r.engagement_points) for _p, r in measured)

    def bucket(key_fn):
        groups: dict = defaultdict(list)
        for post, row in measured:
            groups[key_fn(_aware(post.published_time).astimezone(zone))].append(row)
        return groups

    def summarise(rows: list[Analytics]) -> dict:
        avg = _averages(rows)
        return {"posts": len(rows),
                "avg_engagement_points": avg["avg_engagement_points"],
                "avg_engagement_rate": avg["avg_engagement_rate"],
                "vs_overall_pct": _delta_pct(avg["avg_engagement_points"], overall_points)}

    by_weekday = [{"weekday": day, "label": WEEKDAY_NAMES[day], **summarise(rows)}
                  for day, rows in sorted(bucket(lambda dt: dt.weekday()).items())]
    by_hour = [{"hour": hour, **summarise(rows)}
               for hour, rows in sorted(bucket(lambda dt: dt.hour).items())]
    base.update({"by_weekday": by_weekday, "by_hour": by_hour,
                 "overall_avg_engagement_points": overall_points})

    if len(measured) < BEST_TIME_MIN_POSTS:
        return {**base, "sufficient": False,
                "reason": (f"Only {len(measured)} measured post(s) so far — at least "
                           f"{BEST_TIME_MIN_POSTS} are needed before a best time means anything.")}
    slots = bucket(lambda dt: (dt.weekday(), dt.hour))
    ranked = sorted(
        ({"weekday": day, "weekday_label": WEEKDAY_NAMES[day], "hour": hour,
          **summarise(rows)} for (day, hour), rows in slots.items()
         if len(rows) >= BEST_TIME_MIN_PER_SLOT),
        key=lambda x: (x["avg_engagement_points"] or 0, x["posts"]), reverse=True)
    if not ranked:
        return {**base, "sufficient": False,
                "reason": (f"No weekday-and-hour slot has {BEST_TIME_MIN_PER_SLOT}+ measured posts yet, "
                           "so any 'best time' would be a guess. Keep posting and check back.")}
    return {**base, "sufficient": True, "reason": None, "suggestions": ranked[:3]}
