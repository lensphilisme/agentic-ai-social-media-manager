"""Notifications centre generation (WAVE 3C).

Notifications are derived from state that already exists — post outcomes,
Instagram cross-post status, comments awaiting a reply, daily generation
quota usage, and Page credential issues — and materialised into the
``notifications`` table on read (list / unread-count). Materialising (rather
than computing on the fly) is what makes read/unread durable.

Every candidate carries a stable ``source_key``; sync inserts only keys the
user does not already have, so it is idempotent, read rows stay read, and a
recurrence with a new event timestamp notifies again. All queries are
explicitly owner-scoped (Page/Agent user_id) on top of the tenant-scoped
session, so an unscoped worker session would still only see the owner's rows.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session

from backend.models.comment import Comment
from backend.models.notification import Notification
from backend.models.operations import GenerationUsage
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User

# Only materialise recent history; older events are Activity's job.
LOOKBACK = timedelta(days=30)
PER_SOURCE_CAP = 100
QUOTA_WARN_RATIO = 0.8


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _stamp(value: datetime | None) -> str:
    aware = _aware(value)
    return aware.isoformat() if aware else "unknown"


def _snippet(text: str | None, limit: int = 120) -> str:
    cleaned = " ".join((text or "").split())
    return cleaned if len(cleaned) <= limit else cleaned[: limit - 1].rstrip() + "…"


def _candidates(db: Session, user: User, now: datetime) -> list[dict]:
    since = now - LOOKBACK
    out: list[dict] = []

    def add(kind, severity, title, body, href, source_key, event_at):
        out.append({
            "kind": kind, "severity": severity, "title": title, "body": body,
            "href": href, "source_key": source_key,
            "event_at": _aware(event_at) or now,
        })

    owned_posts = (
        db.query(Post, Page.page_name)
        .join(Page, Page.id == Post.page_id)
        .filter(Page.user_id == user.id)
    )

    # Publish success / failure / uncertain, and Instagram cross-post failure.
    rows = (
        owned_posts.filter(
            Post.post_status.in_(["published", "failed", "uncertain"])
        )
        .order_by(Post.id.desc())
        .limit(PER_SOURCE_CAP * 2)
        .all()
    )
    for post, page_name in rows:
        where = page_name or f"Page #{post.page_id}"
        if post.post_status == "published":
            when = _aware(post.published_time)
            if when and when >= since:
                add("publish_success", "info", f"Published to {where}",
                    _snippet(post.content), "/scheduler",
                    f"publish_success:post:{post.id}:{_stamp(post.published_time)}", when)
            if post.instagram_status == "failed":
                # Reason: publishing persists it on error_message
                # ("Facebook published. Instagram cross-post failed: …").
                # Dedupe: source_key is per post + publish attempt
                # (published_time), so re-syncs never re-notify and a
                # genuine re-publish notifies once more.
                reason = _snippet(post.error_message, 240)
                add("instagram_crosspost_failed", "warning",
                    f"Instagram cross-post failed for {where}",
                    "The Facebook post published, but the Instagram copy did not."
                    + (f" Reason: {reason}" if reason else "")
                    + f" Post: {_snippet(post.content)}",
                    f"/analytics?tab=top-posts&post_id={post.id}",
                    f"ig_failed:post:{post.id}:{_stamp(post.published_time)}",
                    when or now)
        elif post.post_status == "failed":
            when = _aware(post.publish_started_at) or _aware(post.scheduled_time) or _aware(post.approved_at)
            if when is None or when >= since:
                add("publish_failed", "error", f"Publishing failed for {where}",
                    _snippet(post.error_message) or _snippet(post.content),
                    "/studio",
                    f"publish_failed:post:{post.id}:{_stamp(when)}:{post.revision}", when or now)
        elif post.post_status == "uncertain":
            when = _aware(post.publish_started_at)
            add("publish_failed", "warning", f"Delivery uncertain for {where}",
                "Facebook may have accepted this post. Check the Page before resolving it in the Studio.",
                "/studio",
                f"publish_uncertain:post:{post.id}:{_stamp(when)}", when or now)

    # Comments still awaiting a reply.
    comment_rows = (
        db.query(Comment, Page.page_name)
        .join(Post, Post.id == Comment.post_id)
        .join(Page, Page.id == Post.page_id)
        .filter(
            Page.user_id == user.id,
            Comment.reply_status == "pending",
            Comment.replied_at.is_(None),
            Comment.parent_comment_id.is_(None),
            Comment.created_at >= since,
        )
        .order_by(Comment.id.desc())
        .limit(PER_SOURCE_CAP)
        .all()
    )
    for comment, page_name in comment_rows:
        who = comment.author or "Someone"
        add("comment_needs_reply", "info",
            f"Comment needs a reply on {page_name or 'your Page'}",
            f"{who}: {_snippet(comment.content)}", "/comments",
            f"comment_reply:{comment.id}", _aware(comment.created_at) or now)

    # Page token / credential issues.
    for page in db.query(Page).filter(
        Page.user_id == user.id, Page.credential_issue_at.is_not(None)
    ).all():
        add("token_issue", "error",
            f"Reconnect {page.page_name or page.page_id}",
            "Facebook rejected this Page's access token, so publishing and "
            "comment sync are paused for it until it is reconnected.",
            "/pages",
            f"token_issue:page:{page.id}:{_stamp(page.credential_issue_at)}",
            _aware(page.credential_issue_at) or now)

    # Daily generation quota (account timezone, same day key quotas.py uses).
    try:
        zone = ZoneInfo(user.timezone or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        zone = timezone.utc
    day = now.astimezone(zone).date().isoformat()
    for kind, limit in (("text", user.daily_text_limit), ("image", user.daily_image_limit)):
        if not limit:
            continue
        row = db.query(GenerationUsage).filter_by(user_id=user.id, day=day, kind=kind).first()
        used = row.count if row else 0
        if used >= limit:
            add("quota", "warning", f"Daily {kind} quota used up",
                f"{used} of {limit} {kind} generations used today. It resets at "
                f"midnight in {user.timezone}.", "/account",
                f"quota:{kind}:{day}:exhausted", now)
        elif used >= limit * QUOTA_WARN_RATIO:
            add("quota", "info", f"Daily {kind} quota almost used up",
                f"{used} of {limit} {kind} generations used today. It resets at "
                f"midnight in {user.timezone}.", "/account",
                f"quota:{kind}:{day}:warning", now)

    return out


def sync_notifications(db: Session, user: User, *, now: datetime | None = None) -> int:
    """Materialise any missing notifications for ``user``. Returns how many
    were created. Safe to call on every read: existing source keys (read or
    not) are left untouched."""
    now = _aware(now) or datetime.now(timezone.utc)
    candidates = _candidates(db, user, now)
    if not candidates:
        return 0
    existing = {
        key for (key,) in db.query(Notification.source_key)
        .filter(Notification.user_id == user.id,
                Notification.source_key.in_([c["source_key"] for c in candidates]))
        .all()
    }
    created = 0
    for candidate in candidates:
        if candidate["source_key"] in existing:
            continue
        db.add(Notification(user_id=user.id, **candidate))
        created += 1
    if created:
        db.commit()
    return created


def notification_dict(row: Notification) -> dict:
    return {
        "id": row.id,
        "kind": row.kind,
        "severity": row.severity,
        "title": row.title,
        "body": row.body,
        "href": row.href,
        "event_at": _stamp(row.event_at),
        "read": row.read_at is not None,
        "read_at": _stamp(row.read_at) if row.read_at else None,
        "created_at": _stamp(row.created_at),
    }
