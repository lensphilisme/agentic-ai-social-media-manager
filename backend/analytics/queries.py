from __future__ import annotations

import logging
from collections import defaultdict
from statistics import mean
from datetime import datetime, timedelta, timezone

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import Integer, case, cast, func, select
from sqlalchemy.orm import Session, load_only

from backend.models.agent import Agent
from backend.models.page import Page
from backend.models.analytics import Analytics
from backend.models.page_metric import PageMetric
from backend.models.post import Post

logger = logging.getLogger(__name__)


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


def _tomorrow_start_utc(zone) -> datetime:
    """Start of tomorrow in ``zone`` as UTC (wave 86 upper bound for
    follower samples: a sample later today is clock skew and counts,
    a sample dated a future day must not chart a future point)."""
    from datetime import time as _time
    local = datetime.now(timezone.utc).astimezone(zone)
    tomorrow = local.date() + timedelta(days=1)
    return datetime.combine(tomorrow, _time.min, tzinfo=zone).astimezone(timezone.utc)


def _safe_int(value) -> int:
    """Measured count from a possibly legacy/imported row.

    NULL, bool, non-numeric and negative values are not measurements;
    they read as 0 here and callers that can say "not measured" do so
    via their measured/impressions_measured flags (wave 24: the same
    guard _metrics had, now shared by averages/rankings/templates,
    where int(None) used to crash the whole payload).
    """
    if isinstance(value, bool):
        return 0
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _safe_rate(value) -> float:
    if isinstance(value, bool):
        return 0.0
    try:
        rate = float(value or 0)
    except (TypeError, ValueError):
        return 0.0
    return rate if rate == rate and rate not in (float("inf"), float("-inf")) and rate > 0 else 0.0


def _posts_query(db: Session, *, user_id=None, agent_id=None, page_id=None,
                 date_from: datetime | None = None, date_to: datetime | None = None):
    """Published posts, ownership- and filter-scoped. ``date_to`` is exclusive.

    Wave 44: column-only — every caller renders summaries/buckets
    (id/agent/page/type/template/snippet/metrics), so content_json,
    media_urls and the evergreen block are never transferred for up
    to 2,000 rows. Accessing an unloaded column would lazy-load it
    per row; the column list covers every attribute callers read.
    """
    q = (db.query(Post)
         .options(load_only(Post.id, Post.agent_id, Post.page_id,
                            Post.platform_post_id, Post.published_time,
                            Post.content_type, Post.template_key,
                            Post.content, Post.engagement_score,
                            Post.engagement_points))
         .filter(Post.post_status == "published"))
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
    """Latest Analytics snapshot per post (one query).

    Wave 6 perf: a ROW_NUMBER window keeps only the newest snapshot per
    post in the DB instead of transferring every historical snapshot
    (collector writes one per tick, so this grew without bound).
    Ordering matches the old newest-first scan: timestamp desc, id desc.
    """
    if not post_ids:
        return {}
    ranked = (
        select(Analytics.id.label("id"),
               func.row_number().over(
                   partition_by=Analytics.post_id,
                   order_by=(Analytics.timestamp.desc(), Analytics.id.desc()),
               ).label("rn"))
        .where(Analytics.post_id.in_(post_ids))
        .subquery()
    )
    rows = (db.query(Analytics)
            .join(ranked, ranked.c.id == Analytics.id)
            .filter(ranked.c.rn == 1)
            .all())
    return {int(row.post_id): row for row in rows}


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
                "engagement_rate": _safe_rate(post.engagement_score) if post else 0.0,
                "engagement_points": _safe_int(post.engagement_points) if post else 0,
                "measured": False, "measured_at": None, "stale": False,
                "impressions_measured": False,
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
    return {"likes": _safe_int(row.likes), "comments": _safe_int(row.comments),
            "shares": _safe_int(row.shares),
            "impressions": _safe_int(row.impressions),
            "engagement_rate": _safe_rate(row.engagement_rate),
            "engagement_points": _safe_int(row.engagement_points), "measured": True,
            # Collector stores impressions=0 when Meta gave no view count,
            # so 0 means "no view count", never a measured zero audience.
            "impressions_measured": _safe_int(row.impressions) > 0,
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
    rated = [_safe_rate(r.engagement_rate) for r in rows if _safe_int(r.impressions) > 0]
    # Wave 18: avg_impressions averaged in impressions=0 rows where
    # Meta gave NO view count, dragging the average toward zero and
    # contradicting the measured-only rule avg_engagement_rate
    # already followed. Only real view counts average; none -> None.
    viewed = [_safe_int(r.impressions) for r in rows if _safe_int(r.impressions) > 0]
    return {"posts": len(rows),
            "avg_engagement_points": mean(_safe_int(r.engagement_points) for r in rows),
            "avg_engagement_rate": mean(rated) if rated else None,
            "avg_impressions": mean(viewed) if viewed else None,
            "avg_likes": mean(_safe_int(r.likes) for r in rows),
            "avg_comments": mean(_safe_int(r.comments) for r in rows),
            "avg_shares": mean(_safe_int(r.shares) for r in rows)}


def _delta_pct(value: float | None, average: float | None) -> float | None:
    if value is None or not average:
        return None
    return (value - average) / average * 100.0


def follower_growth_over_time(*, db: Session, page_id: int, days: int = 30, user_id: int | None = None, followers: bool = False, timezone_name: str = "UTC", meta: dict | None = None) -> list[dict]:
    """Latest sample per *account-local* day (not UTC day).

    Wave 24 honesty: the scan is capped (collector can write a sample
    every tick, so 365 days can exceed the cap). ``meta`` (when given)
    reports ``truncated``/``days_requested``/``days_returned`` so the
    caller can say the series starts later than requested instead of
    presenting a shortened series as the full range. Negative legacy
    counts are malformed, never charted.
    """
    days = max(1, min(int(days), 365))
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    if user_id is not None and db.query(Page.id).filter(Page.id == page_id, Page.user_id == user_id).first() is None:
        return []
    try:
        zone = ZoneInfo(timezone_name or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        zone = timezone.utc
    value = PageMetric.followers_count if followers else PageMetric.fan_count
    rows = (
        db.query(PageMetric.timestamp, value)
        .filter(PageMetric.page_id == page_id, PageMetric.timestamp >= since,
                PageMetric.timestamp < _tomorrow_start_utc(zone), value.is_not(None))
        .order_by(PageMetric.timestamp.desc(), PageMetric.id.desc())
        .limit(10001)
        .all()
    )
    truncated = len(rows) > 10000
    latest: dict[str, int] = {}
    for timestamp, count in rows[:10000]:
        if timestamp is None or isinstance(count, bool) or count is None or count < 0:
            continue
        aware = timestamp.replace(tzinfo=timezone.utc) if timestamp.tzinfo is None else timestamp
        day = aware.astimezone(zone).date().isoformat()
        latest.setdefault(day, int(count))  # rows are newest-first
    if truncated and latest:
        # The oldest day may be missing its latest sample (scan cut
        # mid-day); drop it rather than chart a wrong value for it.
        latest.pop(min(latest), None)
    name = 'followers_count' if followers else 'fan_count'
    series = [{"day": day, name: latest[day]} for day in sorted(latest)]
    if meta is not None:
        meta.update({"truncated": truncated, "days_requested": days,
                     "days_returned": len(series),
                     "earliest_day": series[0]["day"] if series else None})
    return series


def follower_series_both(*, db: Session, page_id: int, days: int = 30,
                         timezone_name: str = "UTC", user_id: int | None = None,
                         meta: dict | None = None) -> tuple[list[dict], list[dict]]:
    """(fan_count series, followers_count series) in ONE query.

    Wave 6 perf: the dashboard called follower_growth_over_time twice
    (same rows, different column). Semantics per series are identical
    to that function: latest non-null sample per account-local day.
    """
    days = max(1, min(int(days), 365))
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    if user_id is not None and db.query(Page.id).filter(Page.id == page_id, Page.user_id == user_id).first() is None:
        if meta is not None:
            meta.update({"truncated": False, "days_requested": days,
                         "days_returned": 0, "earliest_day": None})
        return [], []
    try:
        zone = ZoneInfo(timezone_name or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        zone = timezone.utc
    rows = (
        db.query(PageMetric.timestamp, PageMetric.fan_count, PageMetric.followers_count)
        .filter(PageMetric.page_id == page_id, PageMetric.timestamp >= since,
                PageMetric.timestamp < _tomorrow_start_utc(zone))
        .order_by(PageMetric.timestamp.desc(), PageMetric.id.desc())
        .limit(10001)
        .all()
    )
    truncated = len(rows) > 10000
    rows = rows[:10000]
    fan: dict[str, int] = {}
    followers: dict[str, int] = {}
    for timestamp, fan_count, followers_count in rows:
        if timestamp is None:
            continue
        aware = timestamp.replace(tzinfo=timezone.utc) if timestamp.tzinfo is None else timestamp
        day = aware.astimezone(zone).date().isoformat()
        if fan_count is not None and not isinstance(fan_count, bool) and fan_count >= 0:
            fan.setdefault(day, int(fan_count))
        if followers_count is not None and not isinstance(followers_count, bool) and followers_count >= 0:
            followers.setdefault(day, int(followers_count))
    if truncated:
        for series_map in (fan, followers):
            if series_map:
                series_map.pop(min(series_map), None)
    fan_series = [{"day": d, "fan_count": fan[d]} for d in sorted(fan)]
    followers_series = [{"day": d, "followers_count": followers[d]} for d in sorted(followers)]
    if meta is not None:
        returned = max(len(fan_series), len(followers_series))
        meta.update({"truncated": truncated, "days_requested": days,
                     "days_returned": returned,
                     "earliest_day": min([s[0]["day"] for s in (fan_series, followers_series) if s], default=None)})
    return fan_series, followers_series


def engagement_rate_per_post(*, db: Session, agent_id: int | None = None, limit: int = 50, user_id: int | None = None, page_id: int | None = None, date_from: datetime | None = None, date_to: datetime | None = None) -> list[dict]:
    posts = (_posts_query(db, user_id=user_id, agent_id=agent_id, page_id=page_id, date_from=date_from, date_to=date_to)
             .order_by(Post.published_time.desc(), Post.id.desc())
             .limit(max(1, min(int(limit), 200))).all())
    latest = _latest_map(db, [p.id for p in posts])
    return [_post_summary(p, latest.get(p.id)) for p in posts]


def top_performing_posts(*, db: Session, agent_id: int | None = None, limit: int = 10, user_id: int | None = None, page_id: int | None = None, date_from: datetime | None = None, date_to: datetime | None = None) -> list[dict]:
    """True measured top posts (wave 24).

    Before, candidates were the 500 posts with the highest *stale*
    ``Post.engagement_points`` column, re-sorted by measured points —
    so the genuinely best measured post was silently excluded whenever
    500 other posts had higher stale/default column values. Now the
    latest snapshot is joined in SQL and ordering (measured first,
    then measured points, then recency) happens before the LIMIT, so
    only ``limit`` posts are transferred at all.
    """
    limit = max(1, min(int(limit), 200))
    ranked = (
        select(Analytics.post_id.label("post_id"),
               Analytics.engagement_points.label("points"),
               func.row_number().over(
                   partition_by=Analytics.post_id,
                   order_by=(Analytics.timestamp.desc(), Analytics.id.desc()),
               ).label("rn"))
        .subquery()
    )
    posts = (_posts_query(db, user_id=user_id, agent_id=agent_id, page_id=page_id,
                          date_from=date_from, date_to=date_to)
             .outerjoin(ranked, (ranked.c.post_id == Post.id) & (ranked.c.rn == 1))
             .order_by(case((ranked.c.post_id.isnot(None), 1), else_=0).desc(),
                       # Wave 86: clamp like _safe_int does for display —
                       # a legacy negative-points post ranked below a
                       # measured 0 while both displayed 0 points.
                       func.coalesce(case((ranked.c.points > 0, ranked.c.points),
                                          else_=0), 0).desc(),
                       Post.published_time.desc(), Post.id.desc())
             .limit(limit).all())
    latest = _latest_map(db, [p.id for p in posts])
    return [_post_summary(p, latest.get(p.id)) for p in posts]


def best_performing_content_type(*, db: Session, agent_id: int | None = None, days: int = 30, user_id: int | None = None, page_id: int | None = None, date_from: datetime | None = None, date_to: datetime | None = None, meta: dict | None = None) -> list[dict]:
    if date_from is None and date_to is None:
        date_from = datetime.now(timezone.utc) - timedelta(days=max(1, min(int(days), 365)))
    # Deterministic truncation (Wave 18): unordered LIMIT sampled an
    # arbitrary slice; most-recent-first matches template_performance.
    # Wave 86: fetch one past the cap so a sampled breakdown is
    # labelled truncated instead of reading as the full range.
    posts = _posts_query(db, user_id=user_id, agent_id=agent_id, page_id=page_id, date_from=date_from, date_to=date_to).filter(Post.published_time.isnot(None)).order_by(Post.published_time.desc(), Post.id.desc()).limit(2001).all()
    if meta is not None:
        meta.update({"truncated": len(posts) > 2000,
                     "posts_sampled": min(len(posts), 2000),
                     "sample_cap": 2000})
    posts = posts[:2000]

    # Averages come from measured snapshots only. Unmeasured posts are
    # counted (posts / posts_measured) but never averaged in as zeros,
    # and a type with no measurements reports avg=None, not 0.
    latest = _latest_map(db, [p.id for p in posts])
    buckets: dict[str, list[int]] = defaultdict(list)
    totals: dict[str, int] = defaultdict(int)
    for p in posts:
        totals[p.content_type] += 1
        row = latest.get(p.id)
        if row is not None:
            buckets[p.content_type].append(_safe_int(row.engagement_points))

    results = []
    for ct, total in totals.items():
        pts = buckets.get(ct, [])
        results.append({"content_type": ct,
                        "avg_engagement_points": (sum(pts) / len(pts)) if pts else None,
                        "posts": total, "posts_measured": len(pts),
                        "measured": bool(pts)})
    results.sort(key=lambda x: (x["avg_engagement_points"] is not None,
                                x["avg_engagement_points"] or 0), reverse=True)
    return results


def post_insights(*, db: Session, post_id: int, user_id: int) -> dict | None:
    """Per-post drill-down, or None when the post is not the user's.

    History is every recorded Analytics snapshot (oldest first); the
    agent average uses the latest snapshot of the agent's *other*
    published posts, so this post never inflates its own benchmark.
    """
    post = (db.query(Post)
            .options(load_only(Post.id, Post.agent_id, Post.page_id,
                               Post.platform_post_id, Post.published_time,
                               Post.content_type, Post.template_key,
                               Post.content, Post.engagement_score,
                               Post.engagement_points, Post.post_status))
            .join(Agent, Agent.id == Post.agent_id)
            .filter(Post.id == post_id, Agent.user_id == user_id).first())
    if post is None:
        return None
    agent_name = (db.query(Agent.name).filter(Agent.id == post.agent_id).scalar())
    page_row = (db.query(Page.page_name, Page.platform)
                .filter(Page.id == post.page_id).first())
    history_rows = (db.query(Analytics).filter(Analytics.post_id == post.id)
                    .order_by(Analytics.timestamp.desc(), Analytics.id.desc()).limit(500).all())
    history_rows.reverse()
    latest = history_rows[-1] if history_rows else None
    current = _metrics(latest, post)

    peers = (db.query(Post.id).filter(Post.agent_id == post.agent_id, Post.id != post.id,
                                   Post.post_status == "published")
             .order_by(Post.published_time.desc()).limit(500).all())
    peer_latest = _latest_map(db, [p[0] for p in peers])
    peer_rows = [peer_latest[p[0]] for p in peers if p[0] in peer_latest]
    agent_average = _averages(peer_rows)

    template_block = None
    if post.template_key:
        same = (db.query(Post.id, Post.agent_id).join(Agent, Agent.id == Post.agent_id)
                .filter(Agent.user_id == user_id, Post.template_key == post.template_key,
                        Post.post_status == "published")
                .order_by(Post.published_time.desc()).limit(500).all())
        same_latest = _latest_map(db, [p[0] for p in same])
        measured = [(p, same_latest[p[0]]) for p in same if p[0] in same_latest]
        rank = None
        if latest is not None and measured:
            ranked = sorted(measured, key=lambda pair: _safe_int(pair[1].engagement_points), reverse=True)
            rank = next((i + 1 for i, (p, _r) in enumerate(ranked) if p[0] == post.id), None)
        template_block = {
            "template_key": post.template_key,
            "agent_posts": sum(1 for p in same if p[1] == post.agent_id),
            "rank_by_points": rank,
            **_averages([row for _p, row in measured]),
        }

    return {
        "post": {**_post_summary(post, latest), "post_status": post.post_status,
                 "agent_name": agent_name,
                 "page_name": (page_row[0] if page_row else None),
                 "platform": (page_row[1] if page_row else None)},
        "history": [{"timestamp": _aware(r.timestamp).isoformat() if r.timestamp else None,
                     **_metrics(r)} for r in history_rows],
        "agent_average": agent_average,
        # No deltas for an unmeasured post (its numbers are placeholders),
        # and no impressions delta without a real view count.
        "vs_agent_average": {
            "engagement_points_delta_pct": _delta_pct(
                float(current["engagement_points"]) if current["measured"] else None,
                agent_average["avg_engagement_points"]),
            "engagement_rate_delta_pct": _delta_pct(
                float(current["engagement_rate"]) if current["impressions"] else None,
                agent_average["avg_engagement_rate"]),
            "impressions_delta_pct": _delta_pct(
                float(current["impressions"]) if current["impressions"] else None,
                agent_average["avg_impressions"]),
        },
        "template_performance": template_block,
    }


def template_performance(*, db: Session, user_id: int, agent_id: int | None = None,
                         page_id: int | None = None, date_from: datetime | None = None,
                         date_to: datetime | None = None, limit: int = 50,
                         meta: dict | None = None) -> list[dict]:
    """Measured performance per template_key from latest snapshots only.

    Posts without a template_key or without any Analytics row are not
    counted — a template with no measurements never appears with zeros.
    Wave 86: ``meta`` reports when the 2,000-post sample cap cut the
    range, so a sampled breakdown never reads as complete.
    """
    posts = (_posts_query(db, user_id=user_id, agent_id=agent_id, page_id=page_id,
                          date_from=date_from, date_to=date_to)
             .filter(Post.template_key.isnot(None), Post.template_key != "")
             .order_by(Post.published_time.desc(), Post.id.desc())
             .limit(2001).all())
    if meta is not None:
        meta.update({"truncated": len(posts) > 2000,
                     "posts_sampled": min(len(posts), 2000),
                     "sample_cap": 2000})
    posts = posts[:2000]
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
            "total_impressions": sum(_safe_int(r.impressions) for r in rows),
            **_averages(rows)} for key, rows in grouped.items()]
    out.sort(key=lambda x: (x["avg_engagement_points"] or 0), reverse=True)
    return out[:max(1, min(int(limit), 200))]



def _best_time_slot_sums(*, db: Session, user_id: int, agent_id=None,
                         page_id=None, date_from=None, date_to=None,
                         zone, timezone_name: str,
                         meta: dict | None = None) -> dict[tuple[int, int], list]:
    """Measured-post sums per local (weekday, hour) slot, aggregated in SQL.

    Wave 7 perf: this used to transfer up to 2000 full Post rows plus
    their latest Analytics rows and bucket them in Python. Now one query
    does the scoping (same filters/order/cap as before: most recent 2000
    published posts), the latest-snapshot window join, and the GROUP BY;
    only per-slot sums cross the wire (<= 7*24 rows on Postgres).

    Slot sums are [posts, sum_points, sum_rated_rate, rated_posts] where
    "rated" mirrors _averages: engagement_rate only counts when
    impressions > 0. Weekday/hour/overall figures are derived from these
    sums exactly, so no second query is needed.

    Local-time grouping per dialect:
    - PostgreSQL: ``extract(isodow/hour from published_time AT TIME ZONE
      tz)`` — DST-correct in the database.
    - SQLite (tests/dev; no tz database): GROUP BY 15-minute UTC epoch
      bucket in SQL, then map each bucket to its local slot with
      ZoneInfo. Every modern zone offset is a multiple of 15 minutes and
      DST transitions fall on bucket boundaries, so a bucket never
      straddles two local hours.
    - Anything else: same aggregation without GROUP BY over light
      columns (still one query, no ORM entities), bucketed in Python.
    """
    # Wave 105: scoped_total (window count, computed before the LIMIT)
    # rides the same one query so best_time_to_post can label the
    # 2,000-post sample cap (wave 86) without a second count query —
    # the wave 7 one-query contract holds again. meta, when given,
    # receives {"scoped_total", "sample_truncated"}.
    scoped = select(Post.id.label("post_id"),
                    Post.published_time.label("published_time"),
                    func.count().over().label("scoped_total")).where(
        Post.post_status == "published", Post.published_time.isnot(None))
    if user_id is not None:
        scoped = scoped.join(Agent, Agent.id == Post.agent_id).where(
            Agent.user_id == user_id)
    if agent_id is not None:
        scoped = scoped.where(Post.agent_id == agent_id)
    if page_id is not None:
        scoped = scoped.where(Post.page_id == page_id)
    if date_from is not None:
        scoped = scoped.where(Post.published_time >= _aware(date_from))
    if date_to is not None:
        scoped = scoped.where(Post.published_time < _aware(date_to))
    scoped = scoped.order_by(Post.published_time.desc()).limit(2000).subquery()

    ranked = (
        select(Analytics.post_id.label("post_id"),
               Analytics.engagement_points.label("points"),
               Analytics.engagement_rate.label("rate"),
               Analytics.impressions.label("impressions"),
               func.row_number().over(
                   partition_by=Analytics.post_id,
                   order_by=(Analytics.timestamp.desc(), Analytics.id.desc()),
               ).label("rn"))
        .where(Analytics.post_id.in_(select(scoped.c.post_id)))
        .subquery()
    )
    # LEFT JOIN: unmeasured scoped posts stay in the row set so
    # scoped_total survives even when nothing is measured yet; the
    # aggregates count only measured rows (is_measured).
    measured = (
        select(scoped.c.published_time.label("published_time"),
               scoped.c.scoped_total.label("scoped_total"),
               ranked.c.post_id.isnot(None).label("is_measured"),
               ranked.c.points.label("points"),
               ranked.c.rate.label("rate"),
               ranked.c.impressions.label("impressions"))
        .join(ranked,
              (ranked.c.post_id == scoped.c.post_id) & (ranked.c.rn == 1),
              isouter=True)
        .subquery()
    )
    aggregates = (
        func.coalesce(func.sum(case(
            (measured.c.is_measured, 1), else_=0)), 0).label("posts"),
        func.coalesce(func.max(measured.c.scoped_total), 0)
        .label("scoped_total"),
        func.coalesce(func.sum(case((measured.c.points > 0, measured.c.points), else_=0)), 0).label("sum_points"),
        func.coalesce(func.sum(case(
            ((measured.c.impressions > 0) & (measured.c.rate > 0), measured.c.rate), else_=0.0)), 0.0
        ).label("sum_rated_rate"),
        func.coalesce(func.sum(case(
            (measured.c.impressions > 0, 1), else_=0)), 0).label("rated_posts"),
    )

    slots: dict[tuple[int, int], list] = {}
    scoped_total = [0]

    def note_total(value):
        scoped_total[0] = max(scoped_total[0], int(value or 0))

    def finish():
        if meta is not None:
            meta["scoped_total"] = scoped_total[0]
            meta["sample_truncated"] = scoped_total[0] > 2000
        return slots

    def add(weekday: int, hour: int, posts, sum_points, sum_rate, rated):
        if not int(posts):
            return  # unmeasured-only slot: no measured sums to report
        slot = slots.setdefault((weekday, hour), [0, 0, 0.0, 0])
        slot[0] += int(posts)
        slot[1] += int(sum_points)
        slot[2] += float(sum_rate)
        slot[3] += int(rated)

    def python_slots():
        rows = db.execute(select(
            measured.c.published_time, measured.c.points,
            measured.c.rate, measured.c.impressions,
            measured.c.scoped_total, measured.c.is_measured)).all()
        for (published_time, points, rate, impressions,
             total, is_measured) in rows:
            note_total(total)
            if not is_measured:
                continue
            local = _aware(published_time).astimezone(zone)
            add(local.weekday(), local.hour, 1, _safe_int(points),
                _safe_rate(rate) if impressions and impressions > 0 else 0.0,
                1 if impressions and impressions > 0 else 0)

    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        # _zone already fell back to UTC for a name ZoneInfo rejects, but
        # ZoneInfo accepting a name does not guarantee Postgres does
        # (e.g. "localtime"/"Factory", or a zone newer than the server's
        # tzdata): timezone() then raises and would 500 the endpoint on
        # Postgres only. Fall back to Python bucketing instead.
        tz_sql = timezone_name if isinstance(zone, ZoneInfo) else "UTC"
        local = func.timezone(tz_sql, measured.c.published_time)
        weekday = cast(func.extract("isodow", local), Integer) - 1
        hour = cast(func.extract("hour", local), Integer)
        try:
            rows = db.execute(
                select(weekday.label("weekday"), hour.label("hour"), *aggregates)
                .group_by(weekday, hour)).all()
        except Exception:
            logger.warning("best-time Postgres aggregation failed for tz %r; "
                           "falling back to Python bucketing", tz_sql,
                           exc_info=True)
            db.rollback()
            slots.clear()
            scoped_total[0] = 0
            python_slots()
            return finish()
        for row in rows:
            note_total(row.scoped_total)
            add(int(row.weekday), int(row.hour), row.posts, row.sum_points,
                row.sum_rated_rate, row.rated_posts)
    elif dialect == "sqlite":
        bucket = (cast(func.strftime("%s", measured.c.published_time), Integer)
                  // 900).label("bucket")
        rows = db.execute(
            select(bucket, *aggregates).group_by(bucket)).all()
        for row in rows:
            note_total(row.scoped_total)
            if row.bucket is None:
                continue
            local = datetime.fromtimestamp(int(row.bucket) * 900,
                                           tz=timezone.utc).astimezone(zone)
            add(local.weekday(), local.hour, row.posts, row.sum_points,
                row.sum_rated_rate, row.rated_posts)
    else:
        python_slots()
    return finish()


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
    Aggregation is pushed to SQL (see _best_time_slot_sums).
    """
    zone = _zone(timezone_name)
    meta: dict = {}
    slots = _best_time_slot_sums(
        db=db, user_id=user_id, agent_id=agent_id, page_id=page_id,
        date_from=date_from, date_to=date_to, zone=zone,
        timezone_name=timezone_name or "UTC", meta=meta)
    measured_count = sum(s[0] for s in slots.values())
    # Wave 86: slot sums cover the most recent 2,000 published posts;
    # say so when the range held more, instead of presenting a
    # sampled ranking as the whole history. Wave 105: the truncation
    # flag rides the slot query itself (window count), no 2nd query.
    truncated = bool(meta.get("sample_truncated"))
    base = {"timezone": str(timezone_name or "UTC"),
            "posts_analyzed": measured_count,
            "sample_truncated": truncated,
            "sample_cap": 2000,
            "sample_note": ("Based on your most recent 2,000 published "
                            "posts in this range; older posts were not "
                            "included." if truncated else None),
            "min_posts_needed": BEST_TIME_MIN_POSTS,
            "min_posts_per_slot": BEST_TIME_MIN_PER_SLOT,
            # Wave 24 explainability: say exactly what was ranked, so a
            # suggestion is never read as a prediction or industry data.
            "method": ("Ranked by average engagement points (likes, comments and "
                       "shares weighted) of your own measured posts in each "
                       "weekday-and-hour slot, in your timezone. It describes "
                       "your past posts only — it is not a prediction."),
            "suggestions": [], "by_weekday": [], "by_hour": []}
    if not measured_count:
        return {**base, "sufficient": False,
                "reason": "No measured posts yet. Publish posts and refresh analytics, then check back."}
    overall_points = sum(s[1] for s in slots.values()) / measured_count

    def summarise(sums: list) -> dict:
        posts, sum_points, sum_rate, rated = sums
        avg_points = sum_points / posts if posts else None
        return {"posts": posts,
                "avg_engagement_points": avg_points,
                "avg_engagement_rate": (sum_rate / rated) if rated else None,
                "vs_overall_pct": _delta_pct(avg_points, overall_points)}

    def merge(keys) -> list:
        total = [0, 0, 0.0, 0]
        for key in keys:
            for i in range(4):
                total[i] += slots[key][i]
        return total

    by_weekday = [{"weekday": day, "label": WEEKDAY_NAMES[day],
                   **summarise(merge([k for k in slots if k[0] == day]))}
                  for day in sorted({k[0] for k in slots})]
    by_hour = [{"hour": hour,
                **summarise(merge([k for k in slots if k[1] == hour]))}
               for hour in sorted({k[1] for k in slots})]
    base.update({"by_weekday": by_weekday, "by_hour": by_hour,
                 "overall_avg_engagement_points": overall_points})

    if overall_points <= 0:
        # Every measured post scored zero: slots differ only by noise,
        # so naming a "best" slot would invent a signal (wave 24).
        return {**base, "sufficient": False,
                "reason": ("Your measured posts have no engagement yet, so no "
                           "posting time stands out. Once posts start getting "
                           "likes, comments or shares, check back.")}
    if measured_count < BEST_TIME_MIN_POSTS:
        return {**base, "sufficient": False,
                "reason": (f"Only {measured_count} measured post(s) so far — at least "
                           f"{BEST_TIME_MIN_POSTS} are needed before a best time means anything.")}
    ranked = sorted(
        ({"weekday": day, "weekday_label": WEEKDAY_NAMES[day], "hour": hour,
          **summarise(sums)} for (day, hour), sums in slots.items()
         if sums[0] >= BEST_TIME_MIN_PER_SLOT),
        # Deterministic tie-break (weekday, then hour) where the old
        # Python bucketing depended on row order.
        key=lambda x: (-(x["avg_engagement_points"] or 0), -x["posts"],
                       x["weekday"], x["hour"]))
    if not ranked:
        return {**base, "sufficient": False,
                "reason": (f"No weekday-and-hour slot has {BEST_TIME_MIN_PER_SLOT}+ measured posts yet, "
                           "so any 'best time' would be a guess. Keep posting and check back.")}
    suggestions = []
    for slot in ranked[:3]:
        posts = slot["posts"]
        share = round(posts / measured_count * 100, 1) if measured_count else 0.0
        confidence = ("higher" if posts >= 8 and share >= 15
                      else "medium" if posts >= 4 else "low")
        vs = slot["vs_overall_pct"]
        beats = vs is not None and vs > 0
        explanation = (
            f"{slot['weekday_label']} {slot['hour']:02d}:00 averaged "
            f"{slot['avg_engagement_points']:.1f} engagement points across "
            f"{posts} measured post(s) ({share}% of the {measured_count} analysed)"
            + (f", {vs:+.0f}% vs your overall average of {overall_points:.1f}."
               if vs is not None else "."))
        caution = None
        if not beats:
            caution = ("This slot does not beat your overall average — it is "
                       "only the strongest slot with enough posts. Treat it "
                       "as a starting point, not a proven best time.")
        elif confidence == "low":
            caution = (f"Based on only {posts} post(s) in this slot, so one "
                       "strong post can move it. Keep posting to confirm.")
        suggestions.append({**slot, "sample_share_pct": share,
                            "confidence": confidence,
                            "beats_overall_average": beats,
                            "explanation": explanation, "caution": caution})
    return {**base, "sufficient": True, "reason": None,
            "suggestions": suggestions}
