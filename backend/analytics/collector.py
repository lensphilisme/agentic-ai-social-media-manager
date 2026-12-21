from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import anyio
import logging
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db.session import SessionLocal
from backend.engagement.scoring import engagement_points
from backend.integrations.facebook.service import build_facebook_mcp_client
from backend.models.agent import Agent
from backend.models.analytics import Analytics
from backend.models.instagram_metric import InstagramMetric
from backend.models.page import Page
from backend.models.page_metric import PageMetric
from backend.models.post import Post


logger = logging.getLogger(__name__)


def _is_deadlock(exc: BaseException) -> bool:
    """Postgres deadlock (40P01) / serialization failure (40001)."""
    orig = getattr(exc, "orig", None)
    pgcode = getattr(orig, "pgcode", None) or getattr(exc, "pgcode", None)
    if pgcode in {"40P01", "40001"}:
        return True
    text = f"{type(exc).__name__}: {exc}"
    return "DeadlockDetected" in text or "deadlock detected" in text.lower()


def _commit_with_deadlock_retry(db: Session, apply, *, retries: int = 2) -> None:
    """Run ``apply()`` (stage writes) + commit, retrying deadlocks.

    First live cron tick (2026-12-15) hit DeadlockDetected in the
    analytics step: per-post UPDATEs locked rows in sampling-priority
    order while a concurrent transaction locked them in another order.
    Callers now also write in id order; this retry (fresh transaction
    after rollback, ``apply`` re-stages the writes) absorbs the rest.
    """
    for attempt in range(retries + 1):
        try:
            apply()
            db.commit()
            return
        except Exception as exc:
            db.rollback()
            if attempt >= retries or not _is_deadlock(exc):
                raise
            logger.warning("Analytics write deadlocked; retrying (%d)", attempt + 1)


@dataclass(frozen=True)
class CollectorResult:
    pages_sampled: int
    posts_sampled: int
    analytics_rows_written: int
    instagram_posts_sampled: int = 0
    instagram_rows_written: int = 0


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def collect_page_fans(*, db: Session, user_id: int | None = None) -> int:
    """
    Collect fan_count for all pages (facebook only for now).
    """
    q = db.query(Page)
    if user_id is not None:
        q = q.filter(Page.user_id == user_id)
    pages = q.order_by(Page.id).all()
    sampled = 0
    for page in pages:
        if page.platform != "facebook" or page.credential_issue_at:
            continue

        async def _fans() -> dict[str, int]:
            client = build_facebook_mcp_client(page)
            return await client.get_page_audience_counts()

        try:
            audience = anyio.run(_fans)
            fan_count = audience['fan_count']
            if isinstance(fan_count, bool) or not isinstance(fan_count, int) or fan_count < 0:
                continue  # malformed audience payload; never store it
        except Exception as exc:
            logger.warning("Page metrics collection failed for page %s (%s)", page.id, type(exc).__name__)
            continue

        def _stage(page_id=page.id, fans=fan_count, followers=audience.get('followers_count')):
            db.add(PageMetric(page_id=page_id, fan_count=fans, followers_count=followers))

        try:
            _commit_with_deadlock_retry(db, _stage)
        except Exception as exc:
            logger.warning("Page metric write failed for page %s (%s)", page.id, type(exc).__name__)
            continue
        sampled += 1
    return sampled


def collect_post_metrics(*, db: Session, lookback_days: int = 7, limit: int = 50, user_id: int | None = None) -> tuple[int, int]:
    """
    Collect post reach + engagement metrics and write Analytics snapshots.
    """
    now = _utcnow()
    since = now - timedelta(days=max(1, min(int(lookback_days or 7), 365)))
    # Oldest-sampled posts first: a busy page cannot starve the rest of the lookback window.
    last_sample = select(func.max(Analytics.timestamp)).where(Analytics.post_id == Post.id).correlate(Post).scalar_subquery()
    q = db.query(Post)
    if user_id is not None:
        q = q.join(Agent, Agent.id == Post.agent_id).filter(Agent.user_id == user_id)
    posts = (
        q
        .filter(Post.post_status == "published")
        .filter(Post.published_time.isnot(None))
        .filter(Post.published_time >= since)
        .order_by(last_sample.asc().nullsfirst(), Post.published_time.desc())
        .limit(max(1, min(int(limit), 500)))
        .all()
    )

    # Sampling priority chose WHICH posts; writes then run in id order so
    # row locks are always taken in the same sequence (deadlock-safe
    # against concurrent publishers/collectors locking by id).
    posts = sorted(posts, key=lambda p: p.id)
    posts_sampled = 0
    rows_written = 0
    for post in posts:
        if not post.platform_post_id:
            continue
        page = db.get(Page, post.page_id)
        if not page or page.platform != "facebook" or page.credential_issue_at:
            continue

        async def _metrics() -> dict[str, Any]:
            client = build_facebook_mcp_client(page)
            shares = await client.get_post_share_count(str(post.platform_post_id))
            reactions = await client.get_post_reactions_breakdown(str(post.platform_post_id))
            comment_count = await client.get_number_of_comments(str(post.platform_post_id))
            impressions = await client.get_post_impressions(str(post.platform_post_id))
            return {
                "shares": shares,
                "reactions": reactions,
                "comment_count": comment_count,
                "impressions": impressions,
            }

        try:
            m = anyio.run(_metrics)
        except Exception as exc:
            logger.warning("Post metrics collection failed for post %s (%s)", post.id, type(exc).__name__)
            continue

        # Wave 18: negative/garbage counts from a malformed Graph
        # payload must not poison points/rate (or crash int()).
        def _count(value) -> int:
            try:
                return max(0, int(value or 0))
            except (TypeError, ValueError):
                return 0

        likes = 0
        if isinstance(m.get("reactions"), dict):
            likes = _count(m["reactions"].get("post_reactions_like_total"))
        comments = _count(m.get("comment_count"))
        shares = _count(m.get("shares"))

        impressions = None
        imp_raw = m.get("impressions")
        if isinstance(imp_raw, dict) and "data" in imp_raw:
            for item in imp_raw.get("data") or []:
                if not isinstance(item, dict) or item.get("name") != "post_impressions":
                    continue
                values = item.get('values')
                first = values[0] if isinstance(values, list) and values else None
                val = first.get('value') if isinstance(first, dict) else None
                if type(val) is int and val >= 0:
                    impressions = val
                break

        if impressions is None:
            # Keep the likes/comments/shares we did measure; impressions
            # are simply unmeasured (stored 0, rate 0) instead of
            # discarding the whole sample.
            logger.warning('No impressions measurement available for post %s; keeping engagement counts', post.id)
            impressions = 0

        points = engagement_points(likes=likes, comments=comments, shares=shares)
        engagement_rate = float((likes + comments + shares) / impressions) if impressions > 0 else 0.0

        def _stage(post_id=post.id):
            db.add(
                Analytics(
                    post_id=post_id,
                    likes=likes,
                    comments=comments,
                    shares=shares,
                    impressions=impressions,
                    engagement_rate=engagement_rate,
                    engagement_points=points,
                )
            )
            row = db.get(Post, post_id)
            if row is not None:
                row.engagement_score = engagement_rate
                row.engagement_points = points

        try:
            _commit_with_deadlock_retry(db, _stage)
        except Exception as exc:
            logger.warning("Post metric write failed for post %s (%s)", post.id, type(exc).__name__)
            continue

        posts_sampled += 1
        rows_written += 1

    return posts_sampled, rows_written



def collect_instagram_metrics(*, db: Session, lookback_days: int = 7, limit: int = 50,
                              user_id: int | None = None, transport=None) -> tuple[int, int]:
    """Persist Instagram insights snapshots — permission-gated, honest.

    For each Page, ``check_capability`` verifies the token really carries
    ``instagram_manage_insights`` before any fetch; a Page without it is
    skipped entirely (no rows, no zero-filled metrics). A metric Meta
    omits is stored NULL. Fetch/write failures skip that post only.
    ``transport`` is injectable for tests (mocked Graph).
    """
    from backend.analytics import instagram_insights

    now = _utcnow()
    since = now - timedelta(days=max(1, min(int(lookback_days or 7), 365)))
    last_sample = (select(func.max(InstagramMetric.timestamp))
                   .where(InstagramMetric.post_id == Post.id)
                   .correlate(Post).scalar_subquery())
    q = db.query(Post)
    if user_id is not None:
        q = q.join(Agent, Agent.id == Post.agent_id).filter(Agent.user_id == user_id)
    posts = (
        q.filter(Post.post_status == "published")
        .filter(Post.instagram_media_id.isnot(None))
        .filter((Post.instagram_status.is_(None)) | (Post.instagram_status == "published"))
        .filter(Post.published_time.isnot(None), Post.published_time >= since)
        .order_by(last_sample.asc().nullsfirst(), Post.published_time.desc())
        .limit(max(1, min(int(limit), 500)))
        .all()
    )
    posts = sorted(posts, key=lambda p: p.id)  # id-order writes (deadlock-safe)
    capable: dict[int, bool] = {}
    sampled = rows_written = 0
    for post in posts:
        page = db.get(Page, post.page_id)
        if not page or page.platform != "facebook" or page.credential_issue_at:
            continue
        if page.id not in capable:
            capable[page.id] = bool(
                instagram_insights.check_capability(page, transport=transport).get("capable"))
            if not capable[page.id]:
                logger.info("Instagram insights unmeasured for page %s "
                            "(permission not verified); skipping", page.id)
        if not capable[page.id]:
            continue
        try:
            metrics = instagram_insights.fetch_media_insights(
                page, str(post.instagram_media_id), transport=transport)
        except Exception as exc:
            logger.warning("Instagram insights fetch failed for post %s (%s)",
                           post.id, type(exc).__name__)
            continue

        def _stage(post_id=post.id, page_id=page.id, media_id=str(post.instagram_media_id),
                   metrics=metrics):
            db.add(InstagramMetric(
                post_id=post_id, page_id=page_id, instagram_media_id=media_id,
                reach=metrics.get("reach"), likes=metrics.get("likes"),
                comments=metrics.get("comments"), shares=metrics.get("shares"),
                saved=metrics.get("saved")))

        try:
            _commit_with_deadlock_retry(db, _stage)
        except Exception as exc:
            logger.warning("Instagram metric write failed for post %s (%s)",
                           post.id, type(exc).__name__)
            continue
        sampled += 1
        rows_written += 1
    return sampled, rows_written


def run_collector(user_id: int | None = None) -> CollectorResult:
    db = SessionLocal()
    try:
        pages_sampled = collect_page_fans(db=db, user_id=user_id)
        posts_sampled, rows_written = collect_post_metrics(db=db, user_id=user_id)
        # Instagram insights: persists snapshots only where the Page token
        # verifiably carries instagram_manage_insights; elsewhere this is
        # a no-op and Instagram stays honestly unmeasured. Best-effort.
        ig_sampled = ig_rows = 0
        try:
            ig_sampled, ig_rows = collect_instagram_metrics(db=db, user_id=user_id)
        except Exception as exc:  # noqa: BLE001 - collector must not fail on IG
            db.rollback()
            logger.warning("Instagram metrics collection failed (%s)", type(exc).__name__)
        # P3 learning loop: fold freshly collected Analytics rows into
        # A/B results for template-stamped posts. Additive only — a sync
        # failure must never break collection.
        try:
            from backend.orchestrator.ab_select import sync_ab_results_from_analytics

            _commit_with_deadlock_retry(db, lambda: sync_ab_results_from_analytics(db))
        except Exception as exc:  # noqa: BLE001 - collector must not fail on sync
            logger.warning("A/B results sync failed (%s)", type(exc).__name__)
        # Competitor tracking: daily public-metrics snapshot per tracked
        # Page (official Graph API; blocked/insufficient states recorded
        # honestly). Best-effort — never break collection.
        try:
            from backend.analytics.competitors import refresh_due_competitors

            refresh_due_competitors(db)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Competitor refresh failed (%s)", type(exc).__name__)
        return CollectorResult(
            pages_sampled=pages_sampled,
            posts_sampled=posts_sampled,
            analytics_rows_written=rows_written,
            instagram_posts_sampled=ig_sampled,
            instagram_rows_written=ig_rows,
        )
    finally:
        db.close()

