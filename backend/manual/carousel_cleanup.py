"""Carousel orphan-draft cleanup (item 4).

Safe by construction — a row is deleted only when ALL of these hold:

- ``content_type == "carousel"`` and ``post_status == "draft"``,
- not approved, never scheduled, no platform post id,
- no comments, no analytics rows, no channel assets pointing at it
  (nothing else references the draft),
- and either it is a *true orphan* (no slides in ``content_json`` AND
  no media — it can never be published, ``publish_draft_posts`` rejects
  media-less drafts) or it is *abandoned*: ``created_at`` is known and
  older than the retention window. Rows with unknown age (predating
  ``posts.created_at``) are never deleted on age alone.

Bounded per run (``limit``), dry-run first with the candidate count
logged either way, and owner-scopable (``user_id``) for per-user runs;
the cron tick runs it unscoped under the tick lock. Idempotent: a
second run finds nothing the first one deleted.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from backend.models.agent import Agent
from backend.models.analytics import Analytics
from backend.models.channel_asset import ChannelAsset
from backend.models.comment import Comment
from backend.models.post import Post

logger = logging.getLogger(__name__)

RETENTION_DAYS = 90
DEFAULT_LIMIT = 200


def _has_slides(post: Post) -> bool:
    payload = post.content_json if isinstance(post.content_json, dict) else {}
    slides = payload.get("slides")
    return isinstance(slides, list) and len(slides) > 0


def _has_media(post: Post) -> bool:
    return bool(post.media_url) or bool([u for u in (post.media_urls or []) if u])


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def find_orphan_carousel_drafts(
    db: Session, *, user_id: int | None = None,
    retention_days: int = RETENTION_DAYS, limit: int = DEFAULT_LIMIT,
    now: datetime | None = None,
) -> list[Post]:
    """Candidate orphans, oldest first, bounded. Deletes nothing."""
    now = _aware(now) or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=max(1, int(retention_days)))
    query = (
        db.query(Post)
        .filter(
            Post.content_type == "carousel",
            Post.post_status == "draft",
            Post.approved.is_(False),
            Post.scheduled_time.is_(None),
            Post.platform_post_id.is_(None),
        )
        .order_by(Post.id.asc())
    )
    if user_id is not None:
        query = query.join(Agent, Agent.id == Post.agent_id).filter(Agent.user_id == user_id)
    # Scan a bounded window wider than the delete limit so referenced /
    # healthy drafts in front do not starve the cleanup forever.
    rows = query.limit(max(1, int(limit)) * 5).all()
    if not rows:
        return []
    ids = [p.id for p in rows]
    referenced: set[int] = set()
    for model in (Comment, Analytics, ChannelAsset):
        referenced.update(
            row[0] for row in db.query(model.post_id).filter(model.post_id.in_(ids)).all()
            if row[0] is not None
        )
    out: list[Post] = []
    for post in rows:
        if post.id in referenced:
            continue
        true_orphan = not _has_slides(post) and not _has_media(post)
        created = _aware(post.created_at)
        abandoned = created is not None and created < cutoff
        if true_orphan or abandoned:
            out.append(post)
            if len(out) >= max(1, int(limit)):
                break
    return out


def cleanup_orphan_carousel_drafts(
    db: Session, *, user_id: int | None = None,
    retention_days: int = RETENTION_DAYS, limit: int = DEFAULT_LIMIT,
    dry_run: bool = False, now: datetime | None = None,
) -> dict:
    """Delete orphan carousel drafts (or count them, ``dry_run``).

    The candidate count is logged before any delete, so a cron run's
    dry-run/scope is visible in logs even when nothing is removed.
    """
    candidates = find_orphan_carousel_drafts(
        db, user_id=user_id, retention_days=retention_days, limit=limit, now=now,
    )
    logger.info(
        "carousel orphan cleanup: %d candidate(s) (dry_run=%s, user_id=%s, retention_days=%d)",
        len(candidates), dry_run, user_id, retention_days,
    )
    if dry_run or not candidates:
        return {"candidates": len(candidates), "deleted": 0, "dry_run": dry_run,
                "post_ids": [p.id for p in candidates]}
    ids = [p.id for p in candidates]
    for post in candidates:
        db.delete(post)
    db.commit()
    logger.info("carousel orphan cleanup: deleted %d draft(s) %s", len(ids), ids)
    return {"candidates": len(ids), "deleted": len(ids), "dry_run": False, "post_ids": ids}


def cleanup_orphan_carousel_drafts_tick() -> dict:
    """Cron-tick entry point: own session, bounded, never raises upward
    beyond the tick's per-step guard."""
    from backend.db.session import SessionLocal

    with SessionLocal() as db:
        return cleanup_orphan_carousel_drafts(db)
