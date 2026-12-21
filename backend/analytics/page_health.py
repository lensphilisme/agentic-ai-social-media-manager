"""Page health score (Wave 6, partial Task 6).

Computed ONLY from data the system actually has, per component:

- token_health (30): stored credential state. A recorded credential
  issue or a missing token scores 0; a stored token with no recorded
  issue scores 100. This is NOT a live Meta verification — the detail
  says so.
- recent_failures (25): delivery attempts in the window (Facebook
  published/failed + Instagram published/failed). No attempts ->
  insufficient data, never a perfect score by default.
- cadence (25): published posts vs the active agents' configured
  posting_frequency over the exposure window. No active agent, or a
  Page connected <3 days ago, -> insufficient data.
- engagement (20): measured posts only — latest Facebook Analytics
  snapshot and/or Instagram insights snapshot per post, scored on
  engagement rate (interactions / impressions-or-reach; 5%+ = 100,
  linear below). No measured post with a denominator -> insufficient
  data, never 0.

The overall score is the weighted average over MEASURED components
only (weights renormalised). If measured weight is under half the
total, or nothing but token state is known, the overall is
``score: None, status: "insufficient_data"`` — an honest "not enough
data yet" instead of a fabricated number.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.models.agent import Agent
from backend.models.agent_page import agent_pages
from backend.models.analytics import Analytics
from backend.models.instagram_metric import InstagramMetric
from backend.models.page import Page
from backend.models.post import Post

WINDOW_DAYS = 14
WEIGHTS = {"token_health": 30, "recent_failures": 25, "cadence": 25, "engagement": 20}
ENGAGEMENT_FULL_RATE = 0.05  # 5% interactions per view/reach = 100


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _component(key: str, label: str, score: float | None, detail: str, **extra) -> dict:
    return {"key": key, "label": label, "weight": WEIGHTS[key],
            "score": round(score, 1) if score is not None else None,
            "status": "measured" if score is not None else "insufficient_data",
            "detail": detail, **extra}


def _token_component(page: Page) -> dict:
    # Empty token first: disconnect deletes the token AND stamps
    # credential_issue_at, so checking the stamp first would blame
    # Facebook for a disconnect the user chose (wave 34).
    if not (page.access_token or "").strip():
        return _component("token_health", "Token health", 0.0,
                          "Disconnected — no Page access token stored. "
                          "Reconnect the Page to resume posting.")
    if page.credential_issue_at:
        return _component("token_health", "Token health", 0.0,
                          "Facebook rejected this Page's access; reconnect needed. "
                          "Posting and sync are paused for it.")
    return _component("token_health", "Token health", 100.0,
                      "Token stored and no credential issue recorded. "
                      "Not live-verified with Meta in this score.")


def _window_posts(db: Session, page: Page, since: datetime) -> list[Post]:
    """Posts with delivery activity in the window (attempt time =
    published, else publish start, else row creation for failures)."""
    posts = (db.query(Post).filter(Post.page_id == page.id)
             .filter(or_(Post.published_time >= since,
                         Post.publish_started_at >= since,
                         Post.created_at >= since))
             .order_by(Post.id).limit(2000).all())
    out = []
    for post in posts:
        when = _aware(post.published_time) or _aware(post.publish_started_at) \
            or _aware(post.created_at)
        if when is not None and when >= since:
            out.append(post)
    return out


def _failures_component(posts: list[Post]) -> dict:
    fb_attempts = [p for p in posts if p.post_status in ("published", "failed", "uncertain")]
    fb_failed = [p for p in fb_attempts if p.post_status in ("failed", "uncertain")]
    ig_attempts = [p for p in posts if p.instagram_status in ("published", "failed")]
    ig_failed = [p for p in ig_attempts if p.instagram_status == "failed"]
    attempts = len(fb_attempts) + len(ig_attempts)
    failures = len(fb_failed) + len(ig_failed)
    if attempts == 0:
        return _component("recent_failures", "Recent delivery", None,
                          f"No delivery attempts in the last {WINDOW_DAYS} days, "
                          "so reliability cannot be judged yet.",
                          attempts=0, failures=0)
    score = 100.0 * (1 - failures / attempts)
    return _component("recent_failures", "Recent delivery", score,
                      f"{attempts - failures} of {attempts} delivery attempt(s) "
                      f"succeeded in the last {WINDOW_DAYS} days "
                      f"({len(fb_failed)} Facebook, {len(ig_failed)} Instagram failed).",
                      attempts=attempts, failures=failures)


def _cadence_component(db: Session, page: Page, posts: list[Post],
                       since: datetime, now: datetime) -> dict:
    agent_ids = {row[0] for row in db.query(Agent.id)
                 .filter(Agent.page_id == page.id, Agent.status == "active").all()}
    agent_ids |= {row[0] for row in db.query(agent_pages.c.agent_id)
                  .join(Agent, Agent.id == agent_pages.c.agent_id)
                  .filter(agent_pages.c.page_id == page.id,
                          Agent.status == "active").all()}
    agents = db.query(Agent).filter(Agent.id.in_(agent_ids)).all() if agent_ids else []
    expected_per_day = sum(max(0, int(a.posting_frequency or 0)) for a in agents)
    if not agents or expected_per_day <= 0:
        return _component("cadence", "Posting cadence", None,
                          "No active agent with a posting frequency feeds this Page, "
                          "so there is no cadence target to measure against.",
                          published=None, expected=None)
    connected = _aware(page.created_at) or since
    exposure_start = max(since, connected)
    exposure_days = (now - exposure_start).total_seconds() / 86400
    if exposure_days < 3:
        return _component("cadence", "Posting cadence", None,
                          "Page connected too recently to judge cadence "
                          "(needs at least 3 days).",
                          published=None, expected=None)
    expected = expected_per_day * exposure_days
    published = sum(1 for p in posts if p.post_status == "published")
    score = 100.0 * min(1.0, published / expected) if expected > 0 else None
    return _component("cadence", "Posting cadence", score,
                      f"{published} post(s) published vs ~{expected:.0f} expected "
                      f"({expected_per_day}/day from {len(agents)} active agent(s)) "
                      f"over the last {exposure_days:.0f} day(s).",
                      published=published, expected=round(expected, 1))


def _engagement_component(db: Session, posts: list[Post]) -> dict:
    published = [p for p in posts if p.post_status == "published"]
    rates: list[float] = []
    if published:
        ids = [p.id for p in published]
        latest_fb: dict[int, Analytics] = {}
        for row in (db.query(Analytics).filter(Analytics.post_id.in_(ids))
                    .order_by(Analytics.timestamp.desc(), Analytics.id.desc()).all()):
            latest_fb.setdefault(int(row.post_id), row)
        for row in latest_fb.values():
            if row.impressions and row.impressions > 0:
                rates.append((row.likes + row.comments + row.shares) / row.impressions)
        latest_ig: dict[int, InstagramMetric] = {}
        for row in (db.query(InstagramMetric).filter(InstagramMetric.post_id.in_(ids))
                    .order_by(InstagramMetric.timestamp.desc(), InstagramMetric.id.desc()).all()):
            latest_ig.setdefault(int(row.post_id), row)
        for row in latest_ig.values():
            interactions = [row.likes, row.comments, row.shares, row.saved]
            if row.reach and row.reach > 0 and any(v is not None for v in interactions):
                rates.append(sum(v or 0 for v in interactions) / row.reach)
    if not rates:
        return _component("engagement", "Engagement (measured only)", None,
                          "No measured post with views/reach in the window yet — "
                          "unmeasured engagement is never scored as zero.",
                          measured_posts=0, avg_engagement_rate=None)
    avg_rate = sum(rates) / len(rates)
    score = 100.0 * min(1.0, avg_rate / ENGAGEMENT_FULL_RATE)
    return _component("engagement", "Engagement (measured only)", score,
                      f"Average {avg_rate * 100:.2f}% interactions per view/reach "
                      f"across {len(rates)} measured post(s) "
                      f"(5% or more scores 100).",
                      measured_posts=len(rates),
                      avg_engagement_rate=round(avg_rate, 6))


def page_health(db: Session, page: Page, *, now: datetime | None = None) -> dict:
    now = _aware(now) or datetime.now(timezone.utc)
    since = now - timedelta(days=WINDOW_DAYS)
    posts = _window_posts(db, page, since)
    components = [
        _token_component(page),
        _failures_component(posts),
        _cadence_component(db, page, posts, since, now),
        _engagement_component(db, posts),
    ]
    measured = [c for c in components if c["score"] is not None]
    measured_weight = sum(c["weight"] for c in measured)
    total_weight = sum(WEIGHTS.values())
    # Token state alone (or a minority of the weight) is not a health score.
    enough = measured_weight >= total_weight / 2 and len(measured) >= 2
    if enough:
        score = round(sum(c["score"] * c["weight"] for c in measured) / measured_weight, 1)
        status = "healthy" if score >= 80 else "watch" if score >= 60 else "at_risk"
        summary = (f"Scored from {len(measured)} of {len(components)} components "
                   f"({measured_weight}/{total_weight} weight measured); "
                   "unmeasured components are excluded, not zero-filled.")
    else:
        score, status = None, "insufficient_data"
        summary = ("Not enough measured data yet to score this Page honestly "
                   f"({measured_weight}/{total_weight} weight measured). "
                   "Connect an agent, publish, and let analytics collect.")
    return {
        "page_id": page.id,
        "page_name": page.page_name,
        "platform": page.platform,
        "score": score,
        "status": status,
        "summary": summary,
        "window_days": WINDOW_DAYS,
        "measured_weight": measured_weight,
        "total_weight": total_weight,
        "components": components,
        "generated_at": now.isoformat(),
    }
