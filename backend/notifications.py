"""Notifications centre generation (WAVE 3C, perf wave 7).

Notifications are derived from state that already exists — post outcomes,
Instagram cross-post status, comments awaiting a reply, daily generation
quota usage, and Page credential issues — and materialised into the
``notifications`` table. Materialising (rather than computing on the fly)
is what makes read/unread durable.

Every candidate carries a stable ``source_key``; sync inserts only keys the
user does not already have, so it is idempotent, read rows stay read, and a
recurrence with a new event timestamp notifies again. All queries are
explicitly owner-scoped (Page/Agent user_id) on top of the tenant-scoped
session, so an unscoped worker session would still only see the owner's rows.

Wave 7 perf: reads no longer re-run the full multi-source sync on every
poll (the bell polls every minute, and several components fetch at once).
``sync_notifications_cached`` runs the sync at most once per
``SYNC_TTL_SECONDS`` per (database, user) in this process and reports the
bound honestly (``synced_at`` / ``max_staleness_seconds`` / ``cached``) so
callers never claim the inbox is fresher than it is; ``force=True`` (the
API's ``?refresh=true``, and read-all) always syncs. The sync itself is
also bounded: column-only selects (no ``content_json``/media blobs),
snippet text truncated in SQL, the lookback window pushed into the post
query, and both quota kinds fetched in one query.
"""
from __future__ import annotations

import threading
import time
import weakref
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import and_, func, or_
from sqlalchemy.exc import IntegrityError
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
# Read-path sync cache: a poll inside this window reuses the last sync.
# Worst-case staleness for a brand-new event is this many seconds (per
# process; another worker may sync sooner). Disclosed in API responses.
SYNC_TTL_SECONDS = 60
_SYNC_CACHE_MAX = 1024
# Snippets need at most 240 chars after whitespace collapsing; fetching
# more of a post/comment body than this is wasted transfer.
_SNIPPET_FETCH_CHARS = 1024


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

    # Publish success / failure / uncertain, and Instagram cross-post
    # failure. Column-only (never the full Post row: content_json and
    # media_urls are large JSON), snippet text truncated in SQL, and the
    # lookback pushed into WHERE with the exact old semantics:
    #   published: recent, or any age when the IG cross-post failed
    #   failed:    event time unknown, or recent
    #   uncertain: any age (needs a human to resolve it)
    failed_when = func.coalesce(
        Post.publish_started_at, Post.scheduled_time, Post.approved_at)
    rows = (
        db.query(
            Post.id, Post.page_id, Post.post_status,
            func.substr(Post.content, 1, _SNIPPET_FETCH_CHARS),
            func.substr(Post.error_message, 1, _SNIPPET_FETCH_CHARS),
            Post.published_time, Post.publish_started_at,
            Post.scheduled_time, Post.approved_at, Post.revision,
            Post.instagram_status, Page.page_name,
        )
        .join(Page, Page.id == Post.page_id)
        .filter(
            Page.user_id == user.id,
            or_(
                and_(Post.post_status == "published",
                     or_(Post.published_time >= since,
                         Post.instagram_status == "failed")),
                and_(Post.post_status == "failed",
                     or_(failed_when.is_(None), failed_when >= since)),
                Post.post_status == "uncertain",
            ),
        )
        .order_by(Post.id.desc())
        .limit(PER_SOURCE_CAP * 2)
        .all()
    )
    for (post_id, page_id, post_status, content, error_message,
         published_time, publish_started_at, scheduled_time, approved_at,
         revision, instagram_status, page_name) in rows:
        where = page_name or f"Page #{page_id}"
        if post_status == "published":
            when = _aware(published_time)
            if when and when >= since:
                add("publish_success", "info", f"Published to {where}",
                    _snippet(content), "/scheduler",
                    f"publish_success:post:{post_id}:{_stamp(published_time)}", when)
            if instagram_status == "failed":
                # Reason: publishing persists it on error_message
                # ("Facebook published. Instagram cross-post failed: …").
                # Dedupe: source_key is per post + publish attempt
                # (published_time), so re-syncs never re-notify and a
                # genuine re-publish notifies once more.
                reason = _snippet(error_message, 240)
                add("instagram_crosspost_failed", "warning",
                    f"Instagram cross-post failed for {where}",
                    "The Facebook post published, but the Instagram copy did not."
                    + (f" Reason: {reason}" if reason else "")
                    + f" Post: {_snippet(content)}",
                    f"/analytics?tab=top-posts&post_id={post_id}",
                    f"ig_failed:post:{post_id}:{_stamp(published_time)}",
                    when or now)
        elif post_status == "failed":
            when = _aware(publish_started_at) or _aware(scheduled_time) or _aware(approved_at)
            if when is None or when >= since:
                add("publish_failed", "error", f"Publishing failed for {where}",
                    _snippet(error_message) or _snippet(content),
                    "/studio",
                    f"publish_failed:post:{post_id}:{_stamp(when)}:{revision}", when or now)
        elif post_status == "uncertain":
            when = _aware(publish_started_at)
            add("publish_failed", "warning", f"Delivery uncertain for {where}",
                "Facebook may have accepted this post. Check the Page before resolving it in the Studio.",
                "/studio",
                f"publish_uncertain:post:{post_id}:{_stamp(when)}", when or now)

    # Comments still awaiting a reply.
    comment_rows = (
        db.query(
            Comment.id, Comment.author,
            func.substr(Comment.content, 1, _SNIPPET_FETCH_CHARS),
            Comment.created_at, Page.page_name,
        )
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
    for comment_id, author, content, created_at, page_name in comment_rows:
        who = author or "Someone"
        add("comment_needs_reply", "info",
            f"Comment needs a reply on {page_name or 'your Page'}",
            f"{who}: {_snippet(content)}", "/comments",
            f"comment_reply:{comment_id}", _aware(created_at) or now)

    # Page token / credential issues.
    for page_id, platform_page_id, page_name, issue_at in db.query(
            Page.id, Page.page_id, Page.page_name, Page.credential_issue_at).filter(
            Page.user_id == user.id, Page.credential_issue_at.is_not(None)).all():
        add("token_issue", "error",
            f"Reconnect {page_name or platform_page_id}",
            "Facebook rejected this Page's access token, so publishing and "
            "comment sync are paused for it until it is reconnected.",
            "/pages",
            f"token_issue:page:{page_id}:{_stamp(issue_at)}",
            _aware(issue_at) or now)

    # Daily generation quota (account timezone, same day key quotas.py uses).
    # Both kinds in one query (was one query per kind).
    try:
        zone = ZoneInfo(user.timezone or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        zone = timezone.utc
    day = now.astimezone(zone).date().isoformat()
    usage = {
        kind: count for kind, count in db.query(
            GenerationUsage.kind, GenerationUsage.count).filter(
            GenerationUsage.user_id == user.id, GenerationUsage.day == day,
            GenerationUsage.kind.in_(("text", "image"))).all()
    }
    for kind, limit in (("text", user.daily_text_limit), ("image", user.daily_image_limit)):
        if not limit:
            continue
        used = usage.get(kind, 0)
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
    were created. Idempotent: existing source keys (read or not) are left
    untouched. This always runs the full sync; read paths should prefer
    ``sync_notifications_cached``."""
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
    fresh = [c for c in candidates if c["source_key"] not in existing]
    if not fresh:
        return 0
    db.add_all([Notification(user_id=user.id, **c) for c in fresh])
    try:
        db.commit()
    except IntegrityError:
        # A concurrent sync (another worker/request) materialised some of
        # the same source keys first. Its rows win; the next sync fills
        # any gap. Never surface a unique-key race as a failed read.
        db.rollback()
        return 0
    return len(fresh)


# (id(bind), user_id) -> (weakref(bind), monotonic_at, synced_at_iso).
# Keyed by bind as well as user so separate databases (tests, tenants on
# different engines) never share a stamp; the weakref check guards against
# id() reuse after an engine is disposed.
_sync_cache: dict[tuple[int, int], tuple[weakref.ref, float, str]] = {}
_sync_cache_lock = threading.Lock()


def reset_sync_cache() -> None:
    """Drop all cached sync stamps (tests; ops if a sync must re-run)."""
    with _sync_cache_lock:
        _sync_cache.clear()


def sync_notifications_cached(db: Session, user: User, *,
                              force: bool = False,
                              ttl_seconds: float = SYNC_TTL_SECONDS,
                              now: datetime | None = None) -> dict:
    """Bounded sync for read paths.

    Runs the full sync at most once per ``ttl_seconds`` per (database,
    user) in this process; inside the window it is a no-query cache hit.
    Returns honest freshness metadata for the API response:
    ``created``, ``cached``, ``synced_at`` (when the last real sync ran)
    and ``max_staleness_seconds`` (the bound a new event may lag by).
    ``force=True`` always syncs and restamps.
    """
    bind = db.get_bind()
    try:
        bind_ref = weakref.ref(bind)
    except TypeError:  # un-weakref-able bind: never cache, always sync
        bind_ref = None
    key = (id(bind), user.id)
    if not force and bind_ref is not None and ttl_seconds > 0:
        with _sync_cache_lock:
            hit = _sync_cache.get(key)
        if hit is not None and hit[0]() is bind \
                and time.monotonic() - hit[1] < ttl_seconds:
            return {"created": 0, "cached": True, "synced_at": hit[2],
                    "max_staleness_seconds": ttl_seconds}
    created = sync_notifications(db, user, now=now)
    synced_at = (_aware(now) or datetime.now(timezone.utc)).isoformat()
    if bind_ref is not None:
        with _sync_cache_lock:
            if len(_sync_cache) >= _SYNC_CACHE_MAX:
                # Bound memory: drop expired entries, then oldest.
                cutoff = time.monotonic() - max(ttl_seconds, SYNC_TTL_SECONDS)
                for stale_key in [k for k, v in _sync_cache.items()
                                  if v[1] < cutoff or v[0]() is None]:
                    del _sync_cache[stale_key]
                while len(_sync_cache) >= _SYNC_CACHE_MAX:
                    del _sync_cache[min(_sync_cache, key=lambda k: _sync_cache[k][1])]
            _sync_cache[key] = (bind_ref, time.monotonic(), synced_at)
    return {"created": created, "cached": False, "synced_at": synced_at,
            "max_staleness_seconds": ttl_seconds}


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
