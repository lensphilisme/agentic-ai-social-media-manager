"""One durable publishing path for API requests, scheduled work and agent cycles.

Queued rows are an outbox: dispatch failures leave them queued for the next tick.
A conditional UPDATE claims a row before any external call. Network ambiguity is
never automatically retried, since Facebook has no general idempotency key.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone

import anyio
from sqlalchemy import func, or_

from backend.db.session import SessionLocal
from backend.errors import safe_error_message
from backend.integrations.facebook.results import (
    FacebookAPIError, FacebookCredentialError, require_object_id)
from backend.integrations.facebook.service import build_facebook_mcp_client
from backend.models.agent import Agent
from backend.models.agent_action_log import AgentActionLog
from backend.models.page import Page
from backend.models.post import Post
from backend.security.guardrails import validate_post

logger = logging.getLogger(__name__)


class InstagramRetryConflict(Exception):
    """Retry is not allowed for this post right now (HTTP 409)."""



def _is_transient_db_error(exc: BaseException) -> bool:
    """Deadlock / serialization / SQLite-locked: safe to retry a CAS.

    Only used BEFORE any external send, where re-running the same
    conditional UPDATE cannot double-post. Never retry a commit that
    records an external send: ambiguity there stays 'uncertain'.
    """
    orig = getattr(exc, "orig", None)
    pgcode = getattr(orig, "pgcode", None) or getattr(exc, "pgcode", None)
    if pgcode in {"40P01", "40001", "55P03"}:
        return True
    text = f"{type(exc).__name__}: {exc}".lower()
    return ("deadlock" in text or "could not serialize" in text
            or "database is locked" in text or "database table is locked" in text)


def _cas_update(db, make_query, values, *, retries: int = 5) -> int:
    """Run a conditional UPDATE + commit, retrying transient DB errors.

    ``make_query`` is re-called per attempt (a rolled-back session
    cannot reuse the old query state safely).
    """
    for attempt in range(retries + 1):
        try:
            changed = make_query().update(values, synchronize_session=False)
            db.commit()
            return int(changed or 0)
        except Exception as exc:
            db.rollback()
            if attempt >= retries or not _is_transient_db_error(exc):
                raise
            logger.warning("publishing CAS hit transient DB error; retrying (%d)", attempt + 1)
            time.sleep(min(1.6, 0.1 * (2 ** attempt)))  # ride out lock contention under load
    return 0  # pragma: no cover


def caption_only_video_reason(media_url: str) -> str | None:
    """Refusal reason when a resolvable video has no visual layer.

    Our own media (local path or ``/media-files/...`` storage) is
    frame-sampled with ``visuals.analyze_video_visuals``; a
    caption-only/blank video returns a clear refusal so it can never
    publish. Unresolvable media (external https URL, missing bytes,
    QA tooling unavailable) returns None — existing publish error
    handling owns those, and this gate must not invent a verdict it
    did not measure.
    """
    import tempfile
    from pathlib import Path

    value = str(media_url or "").strip()
    local: Path | None = None
    temp_path: Path | None = None
    try:
        if value.startswith("/media-files/"):
            from backend.media_engine.storage import get_media_storage

            got = get_media_storage().get_bytes(
                key=value[len("/media-files/"):])
            if not got:
                return None
            suffix = Path(value.split("?")[0]).suffix or ".mp4"
            with tempfile.NamedTemporaryFile(
                    suffix=suffix, delete=False) as fh:
                fh.write(got[0])
                temp_path = Path(fh.name)
            local = temp_path
        elif value and not value.startswith(("http://", "https://")):
            candidate = Path(value)
            if candidate.is_file():
                local = candidate
        if local is None:
            return None
        from backend.video_pipeline.visuals import analyze_video_visuals

        qa = analyze_video_visuals(local)
        if qa["passed"]:
            return None
        # Only a measured caption-only/blank verdict refuses; a QA
        # tooling failure (no frames sampled) must not block publish.
        if not qa.get("frames"):
            logger.warning("visual QA could not sample %s: %s",
                           value, qa.get("reasons"))
            return None
        return (
            "Publishing blocked: this video has no visual layer "
            "(caption-only/blank frames) — regenerate it with a visual "
            "before publishing."
        )
    except Exception:  # noqa: BLE001 - gate must never crash publishing
        logger.exception("caption-only publish gate failed for %s", value)
        return None
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def crosspost_instagram_feed(db, post: Post, agent: Agent, page: Page,
                             media_urls: list[str],
                             actor: str | int | None = None) -> dict:
    """Publish one feed post to the Page's linked Instagram account.

    Shared by the first publish and the manual retry so both persist the
    same outcome: instagram_status/media id/caption-truncation on the
    Post plus a publish_instagram / publish_instagram_failed action log.
    Never touches Facebook. Returns {"ok": True, "id": ..., ...} or
    {"ok": False, "error": <user-safe message>}; the caller decides how
    to surface the failure (error_message wording differs by path).
    """
    try:
        from backend.integrations.instagram import InstagramClient
        ig_result = InstagramClient(page).publish_feed(
            media_urls=media_urls, caption=post.content)
    except Exception as exc:
        logger.exception("Instagram cross-post failed for post %s", post.id)
        error = safe_error_message(exc, "Instagram could not accept the post. Try again.")
        post.instagram_status = "failed"
        db.add(AgentActionLog(
            agent_id=agent.id, action_type="publish_instagram_failed",
            target_id=str(post.id),
            detail={"error": error,
                    "actor": actor if actor is not None
                    else f"agent:{agent.id}"}))
        db.commit()
        return {"ok": False, "error": error}
    post.instagram_media_id = str(ig_result["id"])
    post.instagram_status = "published"
    post.instagram_caption_truncated = bool(ig_result.get("caption_truncated"))
    db.add(AgentActionLog(
        agent_id=agent.id, action_type="publish_instagram",
        target_id=str(ig_result["id"]),
        detail={"actor": actor if actor is not None
                else f"agent:{agent.id}"}))
    db.commit()
    return {"ok": True, **ig_result}


def _notify_instagram_retry(db, *, user_id: int, post: Post, page: Page,
                            ok: bool, error: str | None) -> None:
    """One notification per retry attempt (unique source_key per attempt)."""
    from backend.models.notification import Notification

    now = datetime.now(timezone.utc)
    where = page.page_name or f"Page #{post.page_id}"
    db.add(Notification(
        user_id=user_id,
        kind="instagram_crosspost_published" if ok else "instagram_crosspost_failed",
        severity="info" if ok else "warning",
        title=(f"Instagram cross-post published for {where}" if ok
               else f"Instagram cross-post failed again for {where}"),
        body=("The retry published the Instagram copy; Facebook was not re-sent."
              if ok else
              "The Facebook post is still live; only the Instagram copy failed."
              + (f" Reason: {error}" if error else "")),
        href="/scheduler",
        source_key=f"ig_retry:post:{post.id}:{now.isoformat()}:{'ok' if ok else 'failed'}",
        event_at=now,
    ))
    db.commit()


def retry_instagram_crosspost(db, *, post_id: int, user_id: int,
                              replacement_media_url: str | None = None,
                              actor_id: int | None = None) -> dict:
    """Re-run ONLY the Instagram half of a published post whose cross-post
    failed (e.g. PUBLIC_BASE_URL was unset for a video, now fixed).

    Ownership-scoped (foreign post = LookupError/404). Only
    instagram_status='failed' may retry; already-published and every
    other state raise InstagramRetryConflict (409), so a repeat call is
    a clear no-op. A compare-and-set claim (failed -> retrying, with the
    claim time in publish_started_at) stops two concurrent retries from
    both sending; a claim older than 30 minutes is treated as crashed
    and may be reclaimed. Facebook is never re-sent.
    """
    post = (db.query(Post).join(Agent, Agent.id == Post.agent_id)
            .filter(Post.id == post_id, Agent.user_id == user_id).first())
    if post is None:
        raise LookupError("Post not found")
    if post.instagram_status == "published":
        raise InstagramRetryConflict(
            "This post is already on Instagram — nothing to retry.")
    now = datetime.now(timezone.utc)
    stale_before = now - timedelta(minutes=30)
    if post.instagram_status not in {"failed", "retrying"}:
        raise InstagramRetryConflict(
            "Only a failed Instagram cross-post can be retried "
            f"(current Instagram status: {post.instagram_status or 'none'}).")
    if post.post_status != "published" or not post.platform_post_id:
        raise InstagramRetryConflict(
            "The Facebook post is not published, so there is no cross-post to retry.")
    agent = db.get(Agent, post.agent_id)
    page = db.get(Page, post.page_id)
    if agent is None or page is None or page.user_id != user_id:
        raise LookupError("Post not found")
    original_started_at = post.publish_started_at
    claimed = _cas_update(db, lambda: db.query(Post).filter(
        Post.id == post_id,
        or_(Post.instagram_status == "failed",
            (Post.instagram_status == "retrying")
            & ((Post.publish_started_at.is_(None))
               | (Post.publish_started_at < stale_before))),
    ), {Post.instagram_status: "retrying",
        Post.publish_started_at: now,
        Post.revision: Post.revision + 1})
    if not claimed:
        raise InstagramRetryConflict(
            "An Instagram retry is already running for this post.")
    db.refresh(post)

    def finish(result: dict) -> dict:
        # Restore the original publish timestamp the claim borrowed, and
        # keep error_message honest about which half failed.
        post.publish_started_at = original_started_at
        if result["ok"]:
            post.error_message = None
            if post.instagram_caption_truncated:
                post.error_message = (
                    "Instagram published. Caption was truncated to 2,200 "
                    "characters (the Facebook post keeps the full text).")
        else:
            post.instagram_status = "failed"
            post.error_message = (
                f"Facebook published. Instagram cross-post failed: {result['error']}")
        db.commit()
        _notify_instagram_retry(db, user_id=user_id, post=post, page=page,
                                ok=bool(result["ok"]),
                                error=result.get("error"))
        return {"ok": bool(result["ok"]), "post_id": post.id,
                "instagram_status": post.instagram_status,
                "instagram_media_id": post.instagram_media_id,
                "error": result.get("error")}

    if not getattr(page, "instagram_id", None):
        return finish({"ok": False, "error":
                       "No Instagram account is linked to this Page anymore — "
                       "reconnect the Page, then retry."})
    if page.credential_issue_at:
        return finish({"ok": False, "error":
                       "Reconnect this Page before retrying the Instagram cross-post."})

    if replacement_media_url:
        # Original upload lost to a redeploy (pre-durable-media): the
        # owner re-uploads the same file and attaches it here. Only
        # their own manual uploads may replace the media — never an
        # arbitrary URL or another user's file.
        prefix = f"/media-files/manual_uploads/user_{user_id}/"
        if not replacement_media_url.startswith(prefix) or ".." in replacement_media_url:
            return finish({"ok": False, "error":
                           "Replacement media must be your own re-uploaded file."})
        post.media_url = replacement_media_url
        post.media_urls = [replacement_media_url]
        db.commit()
    urls = [str(u) for u in (post.media_urls or []) if u]
    if not urls and post.media_url:
        urls = [post.media_url]
    if not urls:
        # Text-only post: render the same quote image the first publish
        # would have used (4:5, Instagram's feed range).
        try:
            from backend.media_engine.engine import MediaGenerationEngine
            from backend.media_engine.models import MediaGenerateRequest
            asset = MediaGenerationEngine().generate(MediaGenerateRequest(
                agent_id=agent.id, kind="twitter_style", text=post.content[:520],
                template=agent.story_template, display_name=(page.page_name or agent.name),
                provider="render", size="1080x1350", return_b64=False))
            urls = [asset.url]
        except Exception:
            logger.exception("Instagram retry media render failed for post %s", post_id)
            return finish({"ok": False, "error":
                           "could not render an image for the text post"})
    # Honest media-missing error instead of a Graph rejection: local
    # media that no longer exists (ephemeral uploads) cannot be fetched
    # by Instagram no matter how often we retry.
    from backend.security.media import private_key, stat_media
    for url in urls:
        try:
            key = private_key(url)
        except Exception:
            key = None
        if key:
            try:
                stat_media(key)
            except Exception:
                return finish({"ok": False, "error":
                               "The media file is missing on the server "
                               "(uploads do not survive redeploys), so Instagram "
                               "cannot fetch it. Re-upload it, then retry."})
    # Media URLs are re-derived here: InstagramClient rebuilds the public
    # URL per attempt (unpublished Page photo for images, fresh signed
    # PUBLIC_BASE_URL link for local videos), so a retry after fixing
    # PUBLIC_BASE_URL works without touching the stored post.
    return finish(crosspost_instagram_feed(
        db, post, agent, page, urls,
        actor=actor_id if actor_id is not None else user_id))


def dispatch_post(post_id: int) -> bool:
    from backend.workers.tasks import publish_post

    try:
        publish_post.delay(post_id)
        return True
    except Exception:
        logger.exception("Post %s remains queued after dispatch failure", post_id)
        return False


def dispatch_due_posts(*, user_id: int | None = None) -> dict:
    now = datetime.now(timezone.utc)
    db = SessionLocal()
    enqueued = 0
    try:
        all_posts = db.query(Post).join(Agent)
        if user_id is not None:
            all_posts = all_posts.filter(Agent.user_id == user_id)
        manual_now = (Post.post_status == 'queued') & Post.scheduled_time.is_(None)
        q = all_posts.join(Page, Page.id == Post.page_id).filter(
            Page.credential_issue_at.is_(None),
            or_(Agent.status == 'active', (Agent.status == 'paused') & manual_now),
        )
        # An interrupted worker may have published externally. Flag for review,
        # rather than send the post again and risk a duplicate.
        try:
            # Wave 18: a 'publishing' row with no start stamp (legacy/
            # corrupt claim) was never swept and wedged forever; it is
            # just as unknowable as a stale one -> uncertain, not resent.
            stale_before = now - timedelta(minutes=30)
            stale_rows = [(p.id, p.agent_id) for p in all_posts.filter(
                Post.post_status == "publishing",
                or_(Post.publish_started_at.is_(None),
                    Post.publish_started_at < stale_before)).all()]
            # Wave 83: per-row CAS in one transaction so every swept
            # row gets its own audit log atomically -- the old bulk
            # update left restart-interrupted posts with no audit row
            # at all (only successes were ever logged).
            swept = 0
            for stale_id, stale_agent_id in stale_rows:
                changed = db.query(Post).filter(
                    Post.id == stale_id, Post.post_status == "publishing",
                    or_(Post.publish_started_at.is_(None),
                        Post.publish_started_at < stale_before),
                ).update(
                    {Post.post_status: "uncertain",
                     Post.error_message: "Publishing interrupted; check Facebook before retrying"},
                    synchronize_session=False)
                if changed:
                    swept += 1
                    db.add(AgentActionLog(
                        agent_id=stale_agent_id,
                        action_type="publish_failed",
                        target_id=str(stale_id),
                        detail={"actor": f"agent:{stale_agent_id}",
                                "status": "uncertain",
                                "error": "Publishing interrupted; check Facebook before retrying"}))
            if stale_rows:
                db.commit()
        except Exception:
            # A failed stale sweep (deadlock, slow DB) must not block due
            # posts: stale 'publishing' rows are not in the due set anyway.
            db.rollback()
            logger.exception("stale publishing sweep failed; continuing with due posts")
        # Wave 18 fairness: due order alone let one agent with a deep
        # backlog monopolise every 100-post dispatch batch and starve
        # other agents/users indefinitely. Wave 83: the candidate
        # WINDOW itself was still due-ordered, so one agent with
        # >1000 manual queued posts (null scheduled_time sorts first)
        # filled the whole window and every other agent's due posts
        # never even became candidates. Rank within each agent and
        # take the window round-robin-major (every agent's 1st due
        # post before anyone's 2nd), then round-robin for the batch.
        # Queued-but-not-yet-due rows are not candidates at all: they
        # used to occupy batch slots every tick and halve due
        # throughput until their slot arrived.
        due = or_(
            (Post.post_status == "queued")
            & or_(Post.scheduled_time.is_(None),
                  Post.scheduled_time <= now),
            (Post.post_status == "scheduled")
            & (Post.scheduled_time <= now))
        ranked = (
            db.query(
                Post.id.label("post_id"),
                Post.agent_id.label("agent_id"),
                Post.scheduled_time.label("scheduled_time"),
                func.row_number().over(
                    partition_by=Post.agent_id,
                    order_by=(Post.scheduled_time.asc().nullsfirst(),
                              Post.id.asc())).label("rn"))
            .join(Agent, Agent.id == Post.agent_id)
            .join(Page, Page.id == Post.page_id)
            .filter(
                Page.credential_issue_at.is_(None),
                or_(Agent.status == 'active',
                    (Agent.status == 'paused') & manual_now),
                Post.approved.is_(True),
                Post.platform_post_id.is_(None),
                due)
        )
        if user_id is not None:
            ranked = ranked.filter(Agent.user_id == user_id)
        ranked = ranked.subquery()
        candidates = (
            db.query(ranked.c.post_id, ranked.c.agent_id)
            .order_by(ranked.c.rn.asc(),
                      ranked.c.scheduled_time.asc().nullsfirst(),
                      ranked.c.post_id.asc())
            .limit(1000).all())
        by_agent: dict[int, list[int]] = {}
        for post_id, agent_id in candidates:
            by_agent.setdefault(agent_id, []).append(post_id)
        ids: list[int] = []
        queues = list(by_agent.values())
        while queues and len(ids) < 100:
            for queue in list(queues):
                if len(ids) >= 100:
                    break
                ids.append(queue.pop(0))
                if not queue:
                    queues.remove(queue)
        failed = 0
        for post_id in ids:
            try:
                _cas_update(db, lambda pid=post_id: db.query(Post).filter(
                    Post.id == pid, Post.post_status == "scheduled", Post.approved.is_(True),
                    Post.scheduled_time <= now, Post.platform_post_id.is_(None)),
                    {Post.post_status: "queued"})
                # Recheck after the conditional transition: an editor may have
                # canceled or rescheduled this row after the initial due snapshot.
                eligible = db.query(Post.id).filter(
                    Post.id == post_id, Post.post_status == "queued", Post.approved.is_(True),
                    Post.platform_post_id.is_(None),
                    or_(Post.scheduled_time.is_(None), Post.scheduled_time <= now),
                ).first()
                if eligible and dispatch_post(post_id):
                    enqueued += 1
            except Exception:
                # One post's deadlock/DB error must not starve the rest
                # of the due queue; it stays scheduled/queued for next tick.
                db.rollback()
                failed += 1
                logger.exception("dispatch of due post %s failed; continuing", post_id)
        return {"enqueued": enqueued, "failed": failed}
    finally:
        db.close()



def _emit_post_outcome(post_id: int, result: dict) -> dict:
    """Emit post.published / post.failed webhooks (Wave 8), return result.

    Best-effort and deduped by stable event_id: never breaks publishing.
    """
    if result.get("skipped"):
        return result
    try:
        with SessionLocal() as db:
            post = db.get(Post, post_id)
            if post is None:
                return result
            agent = db.get(Agent, post.agent_id)
            page = db.get(Page, post.page_id)
            if agent is None:
                return result
            data = {
                "post_id": post.id, "agent_id": post.agent_id,
                "agent_name": agent.name, "page_id": post.page_id,
                "page_name": page.page_name if page else None,
                "content_type": post.content_type,
                "snippet": " ".join((post.content or "").split())[:200],
                "platform_post_id": post.platform_post_id,
                "status": post.post_status,
                "error": post.error_message if post.post_status != "published" else None,
            }
            from backend.external_access import emit_event

            if post.post_status == "published":
                stamp = post.published_time.isoformat() if post.published_time else "unknown"
                emit_event(db, user_id=agent.user_id, event_type="post.published",
                           event_id=f"post.published:{post.id}:{stamp}", data=data)
            elif post.post_status in {"failed", "uncertain"}:
                stamp = (post.publish_started_at.isoformat()
                         if post.publish_started_at else f"rev{post.revision}")
                emit_event(db, user_id=agent.user_id, event_type="post.failed",
                           event_id=f"post.failed:{post.id}:{stamp}", data=data)
    except Exception:
        logger.exception("webhook emit after publish failed for post %s", post_id)
    return result

def _fail_post(db, post: Post, agent, message: str,
               status: str = "failed") -> dict:
    """Terminal publish outcome + its audit row, committed together.

    Wave 83: only successes wrote an AgentActionLog, so a soak/audit
    could not account for failed/uncertain posts from the log. The
    CAS claim in publish_prepared_post guarantees one terminal
    transition per attempt, so one row per attempt, never a dup.
    """
    post.post_status = status
    post.error_message = message
    if agent is not None:
        db.add(AgentActionLog(
            agent_id=agent.id, action_type="publish_failed",
            target_id=str(post.id),
            detail={"actor": f"agent:{agent.id}", "status": status,
                    "error": message}))
    db.commit()
    return _emit_post_outcome(
        post.id, {"ok": False, "error": message, "status": status})


def publish_prepared_post(post_id: int) -> dict:
    db = SessionLocal()
    try:
        # This compare-and-set also works with SQLite, where FOR UPDATE is ignored.
        claimed = _cas_update(db, lambda: db.query(Post).filter(
            Post.id == post_id, Post.post_status == "queued", Post.approved.is_(True), Post.platform_post_id.is_(None)
        ), {Post.post_status: "publishing", Post.publish_started_at: datetime.now(timezone.utc)})
        if not claimed:
            return {"ok": True, "skipped": True, "reason": "post is not approved and queued, or already claimed"}
        post = db.get(Post, post_id)
        agent = db.get(Agent, post.agent_id)
        page = db.get(Page, post.page_id)
        if page and page.credential_issue_at:
            post.post_status = 'queued'
            post.publish_started_at = None
            post.error_message = 'Reconnect this Page before publishing.'
            db.commit()
            return {'ok': True, 'skipped': True, 'reason': 'Reconnect Page'}
        issues = validate_post(text=post.content or "", guardrails=agent.guardrails or {}) if agent else ["missing agent"]
        try:
            max_chars = max(1, min(63206, int((agent.guardrails or {}).get("max_chars", 63206)))) if agent else 63206
        except (TypeError, ValueError):
            max_chars = 63206
        if len(post.content or "") > max_chars:
            issues.append("content_too_long")
        if agent and agent.status == 'paused' and post.scheduled_time is not None:
            post.post_status = 'scheduled'
            post.publish_started_at = None
            db.commit()
            return {'ok': True, 'skipped': True, 'reason': 'Scheduled publishing is paused'}
        if agent and page and agent.user_id == page.user_id and page.platform == "facebook":
            from backend.page_selection import agent_can_use_page

            if not agent_can_use_page(db, agent, page.id):
                return _fail_post(db, post, agent, (
                    "Publishing blocked: this Page is not selected for the agent. "
                    "Select it in the agent's Pages, then retry."))
        if not agent or agent.status not in {'active', 'paused'} or not page or agent.user_id != page.user_id or page.platform != "facebook" or issues or not (post.content or "").strip():
            return _fail_post(
                db, post, agent,
                "Publishing blocked: inactive agent, invalid page, empty content or guardrails")
        if post.scheduled_time:
            when = post.scheduled_time
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            if when > datetime.now(timezone.utc):
                post.post_status = "scheduled"
                post.publish_started_at = None
                db.commit()
                return {"ok": True, "skipped": True, "reason": "not due"}
        urls = [str(u) for u in (post.media_urls or []) if u]
        if not urls and post.media_url:
            urls = [post.media_url]
        if post.content_type.startswith("story") and not urls:
            return _fail_post(db, post, agent,
                              "Story publishing requires an image")

        is_video = bool(urls) and (
            post.content_type.startswith("video")
            or urls[0].split("?")[0].lower().endswith((".mp4", ".mov", ".webm"))
        )
        if is_video:
            # Caption-only gate: a finished video must carry a visual
            # layer, not just narration + captions on flat colour.
            refusal = caption_only_video_reason(urls[0])
            if refusal:
                return _fail_post(db, post, agent, refusal)

        async def send():
            client = build_facebook_mcp_client(page)
            if post.content_type.startswith("story"):
                return await client.post_photo_story_to_facebook(urls[0])
            if is_video:
                return await client.post_video_to_facebook(urls[0], post.content)
            if len(urls) > 1:
                return await client.post_carousel_to_facebook(urls, post.content)
            if urls:
                return await client.post_image_to_facebook(urls[0], post.content)
            return await client.post_to_facebook(post.content)

        try:
            result = anyio.run(send)
            platform_id = require_object_id(result)
        except Exception as exc:
            if isinstance(exc, FacebookCredentialError):
                # Wave 83: the token died mid-publish. Graph
                # definitively did not accept the post, and the
                # credential callback stamps the Page -- so behave
                # exactly like the pre-send credential check: back
                # to queued, dispatch holds it until reconnect, then
                # it publishes. Previously this was terminal
                # "failed" and the scheduled post was simply lost.
                post.post_status = 'queued'
                post.publish_started_at = None
                post.error_message = 'Reconnect this Page before publishing.'
                db.add(AgentActionLog(
                    agent_id=agent.id, action_type="publish_deferred",
                    target_id=str(post.id),
                    detail={"actor": f"agent:{agent.id}",
                            "status": "queued",
                            "error": post.error_message}))
                db.commit()
                logger.warning(
                    "Publishing post %s deferred: Page credential rejected",
                    post_id)
                return {'ok': True, 'skipped': True,
                        'reason': 'Reconnect Page'}
            media_missing = isinstance(exc, FileNotFoundError) or getattr(exc, "status_code", None) == 404
            status = "failed" if isinstance(exc, FacebookAPIError) or media_missing else "uncertain"
            message = ('The media file is missing on the server (uploads do not survive redeploys). Re-upload it, then publish again.' if media_missing else 'Facebook rejected this post. Check the Page connection and post format.' if isinstance(exc, FacebookAPIError) else 'Delivery could not be confirmed. Check Facebook before reconciling.')
            logger.warning("Publishing post %s ended in %s", post_id, status)
            return _fail_post(db, post, agent, message, status=status)
        post.platform_post_id = platform_id
        post.post_status = "published"
        post.published_time = datetime.now(timezone.utc)
        if getattr(post, "evergreen_source_id", None):
            source = db.get(Post, post.evergreen_source_id)
            if source is not None:
                source.evergreen_recycle_count = int(source.evergreen_recycle_count or 0) + 1
                source.evergreen_last_recycled_at = post.published_time
        post.error_message = None
        db.add(AgentActionLog(agent_id=agent.id, action_type="publish_post", target_id=str(post.id), detail={"actor": f"agent:{agent.id}"}))
        # Save feed success before optional Story work so a Story failure cannot
        # cause the feed to be sent again.
        db.commit()
        # Per-post choice wins; None falls back to the agent default.
        # Facebook photo Stories take no caption/link, so the Story is the
        # cover image only (the feed post carries the caption).
        share_to_story = post.story_share if getattr(post, "story_share", None) is not None else (
            agent.story_enabled and agent.story_share_all_posts)
        # Instagram rides on its Page: when the Page has a linked
        # professional account, the same action cross-posts there (feed,
        # plus Story when the story toggle is on) instead of the user
        # posting twice. Opt out per agent via guardrails
        # {"instagram_crosspost": false}. Story-only posts stay FB-only:
        # their content_type already is the story.
        # Explicit per-agent toggle: new agents default ON (column True);
        # pre-existing agents have NULL = not chosen yet and stay OFF until
        # the user turns it on (an explicit guardrails opt-in also counts).
        _ig_toggle = getattr(agent, "instagram_crosspost_enabled", None)
        if _ig_toggle is None:
            _ig_toggle = (agent.guardrails or {}).get("instagram_crosspost") is True
        crosspost_instagram = bool(
            getattr(page, "instagram_id", None)
            and not post.content_type.startswith("story")
            and _ig_toggle
            and (agent.guardrails or {}).get("instagram_crosspost", True)
        )
        if getattr(page, "instagram_id", None) and not post.content_type.startswith("story") and not crosspost_instagram:
            post.instagram_status = "skipped"
            db.commit()
        crosspost: dict = {}
        failures: list[str] = []

        # Text-only posts still need media for Instagram/Stories: render
        # one quote image and reuse it everywhere (4:5 when Instagram is
        # involved — its feed range — else the 9:16 story canvas).
        media_urls = list(urls)
        if (crosspost_instagram or share_to_story) and not media_urls \
                and not post.content_type.startswith("story"):
            try:
                from backend.media_engine.engine import MediaGenerationEngine
                from backend.media_engine.models import MediaGenerateRequest
                asset = MediaGenerationEngine().generate(MediaGenerateRequest(
                    agent_id=agent.id, kind="twitter_style", text=post.content[:520],
                    template=agent.story_template, display_name=(page.page_name or agent.name),
                    provider="render",
                    size="1080x1350" if crosspost_instagram else "1080x1920",
                    return_b64=False))
                media_urls = [asset.url]
            except Exception:
                logger.exception("Cross-post media render failed for post %s", post_id)
                if crosspost_instagram:
                    # Persist the failure like the publish path does, so
                    # the notifications centre can surface it (item 6) —
                    # previously this only landed in error_message.
                    post.instagram_status = "failed"
                    db.commit()  # retryable state must survive a crash here
                    crosspost["instagram"] = {
                        "ok": False,
                        "error": "could not render an image for the text post",
                    }
                    failures.append("Instagram cross-post failed: could not render an image for the text post")

        if crosspost_instagram and media_urls:
            # Claim the IG half before sending (same 'retrying' state the
            # manual retry CAS uses): a crash mid-IG then leaves a stale
            # claim the retry path can reclaim after 30 min, instead of
            # instagram_status=NULL which no retry may touch. A concurrent
            # manual retry sees the fresh claim and 409s. Restore the FB
            # publish timestamp afterwards (the claim borrows the column).
            _fb_started_at = post.publish_started_at
            _ig_claimed = _cas_update(db, lambda: db.query(Post).filter(
                Post.id == post.id,
                or_(Post.instagram_status.is_(None),
                    Post.instagram_status == "skipped"),
            ), {Post.instagram_status: "retrying",
                Post.publish_started_at: datetime.now(timezone.utc)})
            db.refresh(post)
            if not _ig_claimed:
                crosspost["instagram"] = {"ok": False, "error": "Instagram cross-post already claimed"}
                failures.append("Instagram cross-post already claimed; not sent again")
                ig_result = None
            else:
                ig_result = crosspost_instagram_feed(db, post, agent, page, media_urls)
                post.publish_started_at = _fb_started_at
                db.commit()
            if ig_result is not None:
                crosspost["instagram"] = ig_result
            if ig_result and ig_result["ok"]:
                if post.instagram_caption_truncated:
                    failures.append(
                        "Instagram caption was truncated to 2,200 characters "
                        "(the Facebook post keeps the full text)")
            elif ig_result:
                failures.append(f"Instagram cross-post failed: {ig_result['error']}")

        if share_to_story and not post.content_type.startswith("story"):
            story_url = media_urls[0] if media_urls else None
            if not story_url:
                failures.append("Story share failed: no image could be rendered")
            if story_url and is_video:
                failures.append("Facebook Story share skipped: photo Stories cannot use a video")
            elif story_url:
                try:
                    async def send_story():
                        if agent.story_delay_seconds > 0:
                            await anyio.sleep(min(agent.story_delay_seconds, 300))
                        return await build_facebook_mcp_client(page).post_photo_story_to_facebook(story_url)
                    story_id = require_object_id(anyio.run(send_story))
                    crosspost["facebook_story"] = {"ok": True, "id": story_id}
                    db.add(AgentActionLog(agent_id=agent.id, action_type="publish_story", target_id=story_id, detail={"actor": f"agent:{agent.id}"}))
                    db.commit()
                except Exception:
                    logger.exception("Optional Story failed for published post %s", post_id)
                    crosspost["facebook_story"] = {"ok": False}
                    failures.append("Facebook Story share failed")
            # The story toggle covers the linked Instagram account too.
            if crosspost_instagram and story_url:
                try:
                    from backend.integrations.instagram import InstagramClient
                    ig_story = InstagramClient(page).publish_story(image_url=story_url)
                    crosspost["instagram_story"] = {"ok": True, **ig_story}
                    db.add(AgentActionLog(
                        agent_id=agent.id,
                        action_type="publish_instagram_story",
                        target_id=str(ig_story["id"]),
                        detail={"actor": f"agent:{agent.id}"}))
                    db.commit()
                except Exception as exc:
                    logger.exception("Instagram Story failed for published post %s", post_id)
                    error = safe_error_message(exc, "Instagram could not accept the Story. Try again.")
                    crosspost["instagram_story"] = {"ok": False, "error": error}
                    failures.append(f"Instagram Story failed: {error}")
                    db.add(AgentActionLog(
                        agent_id=agent.id,
                        action_type="publish_instagram_story_failed",
                        target_id=str(post.id),
                        detail={"actor": f"agent:{agent.id}"}))
                    db.commit()

        if failures:
            # Facebook is live; say exactly what did not cross-post so it
            # is visible in the workspace instead of silently missing.
            post.error_message = "Facebook published. " + "; ".join(failures)
            db.commit()
        return _emit_post_outcome(post_id, {"ok": True, "result": result, "crosspost": crosspost})
    finally:
        db.close()

