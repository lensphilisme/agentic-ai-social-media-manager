from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import Any

import anyio
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.content_engine.engine import ContentGenerationEngine
from backend.content_engine.models import ContentRequest, ViralPostSpec
from backend.db.session import SessionLocal
from backend.engagement.comment_intelligence.replies import ReplyContext, generate_reply_template
from backend.engagement.comment_intelligence.sentiment import (
    classify_comment, classify_comment_full, stored_category,
)
from backend.engagement.comment_intelligence.auto_reply import (
    audit, evaluate_auto_reply, rules_for_agent,
)
from backend.integrations.facebook.service import build_facebook_mcp_client
from backend.models.agent import Agent
from backend.models.comment import Comment
from backend.models.page import Page
from backend.models.post import Post
from backend.models.agent_action_log import AgentActionLog
from backend.engagement.comment_intelligence.publishing import publish_comment_reply
import logging

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CommentPipelineResult:
    fetched: int
    classified: int
    replied: int
    skipped_spam: int


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _parse_fb_time(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        # Facebook commonly returns RFC3339/ISO8601 like "2026-03-16T01:23:45+0000"
        # Normalize +0000 to +00:00 for fromisoformat compatibility.
        t = s.replace("Z", "+00:00")
        if t.endswith("+0000"):
            t = t[:-5] + "+00:00"
        return datetime.fromisoformat(t)
    except Exception:
        return None


def sync_recent_page_posts(*, db: Session, agent: Agent, page: Page, limit: int = 10, lookback_days: int = 14) -> int:
    """
    Best-effort: pull recent page posts from Facebook and ensure they exist in our DB.

    This allows comment auto-replies to work even for posts that were published outside this app
    (as long as we can read them via MCP).
    """
    if page.platform != "facebook":
        return 0

    cutoff = _utcnow() - timedelta(days=int(lookback_days))

    async def _run() -> dict[str, Any]:
        client = build_facebook_mcp_client(page)
        return await client.get_page_posts()

    raw = anyio.run(_run)
    if not isinstance(raw, dict):
        return 0

    created = 0
    for item in (raw.get("data") or [])[:limit]:
        if not isinstance(item, dict):
            continue
        pid = item.get("id")
        if not pid:
            continue
        pid = str(pid)

        exists = db.query(Post).filter(Post.platform_post_id == pid).first()
        if exists:
            continue

        msg = str(item.get("message") or "").strip()
        # Some posts might not have message; keep a placeholder so comments can still be tracked.
        if not msg:
            msg = "[External post]"

        published_time = _parse_fb_time(item.get("created_time"))
        if published_time and published_time.tzinfo is None:
            published_time = published_time.replace(tzinfo=timezone.utc)
        if published_time and published_time < cutoff:
            continue

        media_url = None
        full_picture = item.get("full_picture") or item.get("fullPicture")
        if isinstance(full_picture, str) and full_picture.startswith("http"):
            media_url = full_picture

        db.add(
            Post(
                agent_id=agent.id,
                page_id=page.id,
                content=msg,
                media_url=media_url,
                content_type="external",
                platform_post_id=pid,
                post_status="published",
                approved=True,
                approved_at=_utcnow(),
                published_time=published_time or _utcnow(),
            )
        )
        created += 1

    if created:
        db.commit()
    return created


def _refresh_existing_comment(existing: Comment, *, message: str,
                              like_count: int) -> bool:
    """Wave 93 edit semantics for an already-stored comment.

    Returns True when the row changed. An edit while still
    actionable (pending/review) resets classification + draft —
    they describe text that no longer exists — and returns the
    row to pending for reclassification. Replied/skipped rows
    only take the new text/like count, never a status reset.
    """
    dirty = False
    if existing.like_count != like_count:
        existing.like_count = like_count
        dirty = True
    if existing.content != message:
        existing.content = message
        dirty = True
        if existing.reply_status in {"pending", "review"}:
            existing.sentiment = None
            existing.category = None
            existing.sentiment_label = None
            existing.classification_confidence = None
            existing.suggested_reply = None
            existing.reply_status = "pending"
    return dirty


def _store_new_comment(db: Session, *, post_id: int, comment_id: str,
                       parent_id: str | None, author: str | None,
                       message: str, like_count: int) -> bool:
    """Insert one polled comment; True when this poll created it.

    Wave 94: uq_comments_post_comment_id makes the insert itself
    the arbiter between concurrent polls of the same post. The
    loser gets IntegrityError inside a savepoint (so the rest of
    its batch survives, and Postgres does not poison the outer
    transaction) and treats it as a dedupe hit: refresh the
    winner row with Wave 93 edit semantics instead of creating
    a duplicate inbox row or failing the whole poll.
    """
    try:
        with db.begin_nested():
            db.add(Comment(
                post_id=post_id,
                comment_id=comment_id,
                parent_comment_id=parent_id,
                author=author,
                content=message,
                sentiment=None,
                reply_status="pending",
                like_count=like_count,
            ))
            db.flush()
        return True
    except IntegrityError:
        existing = (db.query(Comment)
                    .filter(Comment.post_id == post_id,
                            Comment.comment_id == comment_id)
                    .first())
        if existing is None:
            raise  # not the dedupe index; do not swallow
        _refresh_existing_comment(existing, message=message,
                                  like_count=like_count)
        return False


def fetch_and_store_comments(*, db: Session, post: Post, page: Page, max_comments: int = 50) -> int:
    """
    Fetch comments from the platform (facebook) for a given internal post.
    Store only new comment ids (at most ``max_comments`` new per poll).

    Wave 93 soak fixes: edited comments refresh their stored text (and
    reset classification/draft while still actionable) instead of being
    auto-replied/DM'd on stale wording; hidden or emptied comments are
    parked skipped; our own comments are recognised by Page *and*
    linked-Instagram id, in review as well as pending; IG-shaped
    payloads (``text``/``username``) parse instead of dropping; nested
    replies keep their parent link at any depth; and the new-comment
    cap counts creations, not payload position, so 50 already-known
    comments can no longer starve a new one forever.

    Wave 94: identity is (post_id, comment_id), enforced by
    uq_comments_post_comment_id; concurrent polls of the same post
    dedupe at insert (loser refreshes the winner row), and lookups
    are post-scoped so tenants sharing a Page stay separate.
    """
    if page.platform != "facebook":
        return 0
    if not post.platform_post_id:
        return 0

    async def _run() -> dict[str, Any]:
        client = build_facebook_mcp_client(page)
        return await client.get_post_comments(str(post.platform_post_id))

    raw = anyio.run(_run)
    if not isinstance(raw, dict):
        return 0

    def _flatten_comments(items: list[dict[str, Any]],
                          parent_id: str | None = None) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for it in items:
            if not isinstance(it, dict):
                continue
            if parent_id and not (isinstance(it.get("parent"), dict)
                                  and it["parent"].get("id")):
                it = {**it, "parent": {"id": parent_id}}
            out.append(it)
            replies = it.get("comments")
            if isinstance(replies, dict):
                out.extend(_flatten_comments(
                    [r for r in (replies.get("data") or [])
                     if isinstance(r, dict)],
                    parent_id=str(it.get("id") or "") or None))
        return out

    flat = _flatten_comments([x for x in (raw.get("data") or []) if isinstance(x, dict)])

    # Wave 94: comment identity is (post_id, comment_id) — post
    # scopes page/account/tenant. Own-reply and existing-row
    # lookups are scoped to this post so another tenant who
    # connected the same Page neither suppresses nor refreshes
    # this tenant's rows (and vice versa).
    own_reply_ids = {str(r[0]) for r in db.query(Comment.platform_reply_id).filter(Comment.post_id == post.id, Comment.platform_reply_id.isnot(None)).all()}
    own_author_ids = {str(v) for v in (page.page_id, getattr(page, "instagram_id", None)) if v}
    seen_ids = set()
    created = 0
    dirty = False
    for c in flat:
        comment_id = c.get("id")
        if not comment_id or str(comment_id) in seen_ids:
            continue
        seen_ids.add(str(comment_id))
        # FB shape: message/from{name,id}; IG shape: text/username.
        message = c.get("message") or c.get("text") or ""
        if not isinstance(message, str):
            message = str(message)
        author_id = str((c.get("from") or {}).get("id") or "") if isinstance(c.get("from"), dict) else ""
        existing = db.query(Comment).filter(Comment.post_id == post.id, Comment.comment_id == str(comment_id)).first()
        gone = c.get("is_hidden") is True or not message.strip()
        if author_id in own_author_ids or str(comment_id) in own_reply_ids or gone:
            # Never reply to our own, hidden, or emptied/deleted-text
            # comments; park any actionable row so it leaves the queue.
            if existing and existing.reply_status in {"pending", "review", "failed"}:
                existing.reply_status = "skipped"
                dirty = True
            continue
        like_count = 0
        try:
            like_count = int(c.get("like_count") or 0)
        except Exception:
            like_count = 0
        if existing:
            if _refresh_existing_comment(existing, message=message,
                                         like_count=like_count):
                dirty = True
            continue
        if created >= max_comments:
            continue
        author = None
        if isinstance(c.get("from"), dict):
            author = c["from"].get("name") or c["from"].get("username")
        author = author or c.get("username")
        parent_id = None
        if isinstance(c.get("parent"), dict) and c["parent"].get("id"):
            parent_id = str(c["parent"]["id"])
        # Savepointed insert: losing a concurrent-poll race is a
        # dedupe hit (refresh the winner), not a failed poll, and
        # does not count against the new-comment cap.
        if _store_new_comment(db, post_id=post.id,
                              comment_id=str(comment_id),
                              parent_id=parent_id, author=author,
                              message=message, like_count=like_count):
            created += 1
        dirty = True

    if dirty:
        db.commit()
    return created


def classify_pending_comments(*, db: Session, post_id: int, max_to_classify: int = 100) -> tuple[int, int]:
    """
    Classify sentiment for pending comments on a post.
    Returns (classified, skipped_spam).
    """
    pending = (
        db.query(Comment)
        .filter(Comment.post_id == post_id)
        .filter(Comment.sentiment.is_(None))
        .filter(Comment.reply_status == "pending")
        .order_by(Comment.id.asc())
        .limit(max_to_classify)
        .all()
    )

    classified = 0
    skipped_spam = 0
    for c in pending:
        result = classify_comment_full(c.content)
        # Legacy column keeps storing the category; new columns carry the
        # explicit category / sentiment label / confidence for filters
        # and the auto-reply threshold.
        c.sentiment = result.category
        c.category = result.category
        c.sentiment_label = result.sentiment
        c.classification_confidence = result.confidence
        classified += 1
        if result.category == "spam":
            skipped_spam += 1
            c.reply_status = "skipped"
        elif result.category == 'criticism':
            c.reply_status = 'review'
    if classified:
        db.commit()
    return classified, skipped_spam


def reply_to_pending_comments(*, db: Session, agent: Agent, page: Page, post: Post, max_replies: int = 15) -> int:
    """
    Generate and publish replies for pending comments (non-spam).
    """
    if page.platform != "facebook" or not post.platform_post_id:
        return 0

    if not agent.auto_reply_enabled and not getattr(agent, "dm_automation_enabled", False):
        return 0
    rules = rules_for_agent(agent)
    # Wave 3B: rules are OFF by default. When off (or a rule blocks a
    # specific comment) we still generate the draft and park it in
    # review for bulk approve — we just never auto-send.
    # Enforce per-agent reply rate limit (max replies per hour); the
    # rules may set a tighter cap.
    hour_ago = _utcnow() - timedelta(hours=1)
    recent = (
        db.query(AgentActionLog)
        .filter(AgentActionLog.agent_id == agent.id)
        .filter(AgentActionLog.action_type == "reply_comment")
        .filter(AgentActionLog.created_at >= hour_ago)
        .count()
    )
    cap = int(agent.max_replies_per_hour or 0)
    if rules.get("max_per_hour"):
        cap = min(cap, int(rules["max_per_hour"]))
    remaining = max(cap - int(recent), 0)

    pending = (
        db.query(Comment)
        .filter(Comment.post_id == post.id)
        .filter(Comment.reply_status == "pending")
        .order_by(Comment.id.asc())
        .limit(max_replies)
        .all()
    )

    if not pending:
        return 0

    try:
        engine = ContentGenerationEngine(user_id=agent.user_id)
    except RuntimeError:
        engine = None
    replied = 0
    ctx = ReplyContext(
        agent_name=agent.name or "",
        personality=agent.personality or "",
        tone=agent.tone or "",
        writing_style=agent.writing_style or "",
        engagement_style=agent.engagement_style or "",
    )

    for c in pending:
        if not c.category:
            result = classify_comment_full(c.content)
            c.sentiment = result.category
            c.category = result.category
            c.sentiment_label = result.sentiment
            c.classification_confidence = result.confidence
        category = stored_category(c)
        if category == "spam":
            c.reply_status = "skipped"
            continue
        if category in {'complaint', 'criticism'}:
            c.sentiment = 'criticism'
            c.category = 'criticism'
            c.reply_status = 'review'
            continue

        # Comment-to-DM keyword automation (default OFF, capability-gated;
        # see backend/engagement/dm_automation.py). A matched keyword is
        # handled here and never also gets a generic auto-reply.
        if getattr(agent, "dm_automation_enabled", False):
            try:
                from backend.engagement.dm_automation import attempt_dm_for_comment

                dm = attempt_dm_for_comment(db, agent=agent, page=page, comment=c,
                                            post_id=post.id)
            except Exception:
                logger.exception("DM automation attempt failed for comment %s", c.id)
                dm = None
            if dm is not None:
                if dm["status"] == "sent":
                    c.reply_status = "replied"
                    c.replied_at = _utcnow()
                elif c.reply_status == "pending":
                    # Blocked/failed: park for human review with the reason
                    # in the audit log — never pretend a DM went out.
                    c.reply_status = "review"
                db.commit()
                continue
        if not agent.auto_reply_enabled:
            continue

        # Baseline safe reply
        template = generate_reply_template(category if category in {"positive", "question"} else "positive", c.content, ctx)
        reply_text = template

        # Build thread context (reply chains). If the user replies to our reply, include that.
        thread_lines: list[str] = []
        try:
            if getattr(c, "parent_comment_id", None):
                parent = db.query(Comment).filter(Comment.post_id == post.id).filter(Comment.comment_id == c.parent_comment_id).first()
                if parent:
                    thread_lines.append(f"Parent comment ({parent.author or 'user'}): {parent.content}")
                    if parent.approved_reply:
                        thread_lines.append(f"Our reply: {parent.approved_reply}")
                else:
                    # If parent is our platform reply id, find the original comment we replied to.
                    orig = db.query(Comment).filter(Comment.post_id == post.id).filter(Comment.platform_reply_id == c.parent_comment_id).first()
                    if orig:
                        thread_lines.append(f"Original comment ({orig.author or 'user'}): {orig.content}")
                        if orig.approved_reply:
                            thread_lines.append(f"Our reply: {orig.approved_reply}")
        except Exception:
            thread_lines = []

        # LLM upgrade: use the content engine to produce a better reply if provider is configured.
        try: 
            spec = ViralPostSpec( 
                topic=( 
                    f"Post: {post.content}\n\n" 
                    + (("Thread:\n" + "\n".join(thread_lines) + "\n\n") if thread_lines else "")
                    + f"User comment: {c.content}\n\n" 
                    f"Comment category: {category}\n" 
                    f"Engagement style: {agent.engagement_style or ''}" 
                ), 
                tone=[x for x in [agent.tone or "engaging", agent.writing_style or "", "short"] if x], 
            ) 
            req = ContentRequest(
                agent_id=agent.id,
                platform="facebook",
                content_type="comment_reply",
                spec=spec,
                max_chars=280,
            )
            if engine is None:
                raise RuntimeError("No text provider configured")
            res = engine.generate(agent=agent, req=req) 
            out = res.output or {} 
            if isinstance(out, dict) and out.get("reply"): 
                reply_text = str(out["reply"]).strip() or reply_text 
        except Exception: 
            # Keep the template reply. 
            pass 

        # Replies should not include hashtags; strip if present.
        try:
            from backend.content_engine.postprocess import strip_hashtags_from_text

            reply_text = strip_hashtags_from_text(reply_text)
        except Exception:
            pass

        if not reply_text:
            c.reply_status = "skipped"
            continue

        # Auto-reply rules + self-judge gate. Blocked replies become a
        # review draft (never silently dropped, never auto-sent).
        decision = evaluate_auto_reply(agent, c, reply_text)
        if not decision.allowed or remaining <= 0:
            reason = decision.reason if not decision.allowed else "hourly auto-reply limit reached"
            c.suggested_reply = reply_text
            c.reply_status = "review"
            audit(db, agent_id=agent.id, action_type="auto_reply_blocked", comment=c, detail={
                "reason": reason, "category": decision.category,
                "confidence": round(decision.confidence, 3),
                # None = judge never ran (blocked earlier) — Wave 93.
                "judge_passed": (decision.judge or {}).get("passed"),
                "judge_reasons": (decision.judge or {}).get("reasons", []),
            })
            db.commit()
            continue
        try:
            if publish_comment_reply(db=db, agent=agent, page=page, post=post, comment=c, text=reply_text):
                replied += 1
                remaining -= 1
                audit(db, agent_id=agent.id, action_type="auto_reply_sent", comment=c, detail={
                    "reason": decision.reason, "category": decision.category,
                    "confidence": round(decision.confidence, 3),
                    "judge_score": (decision.judge or {}).get("score"),
                })
                db.commit()
            else:
                c.suggested_reply = reply_text
                if c.reply_status == "pending":
                    c.reply_status = "review"
                audit(db, agent_id=agent.id, action_type="auto_reply_blocked", comment=c, detail={
                    "reason": "publishing guardrails or hourly limit blocked the send",
                    "category": decision.category,
                    "confidence": round(decision.confidence, 3),
                })
                db.commit()
        except Exception:
            logger.exception("Reply failed for comment %s", c.id)
            audit(db, agent_id=agent.id, action_type="auto_reply_failed", comment=c, detail={
                "reason": c.reply_error or "send failed",
                "category": decision.category,
                "confidence": round(decision.confidence, 3),
            })
            db.commit()

    db.commit()
    return replied


def run_comment_pipeline_for_agent(*, agent_id: int, max_posts: int = 10) -> CommentPipelineResult:
    db = SessionLocal()
    fetched = 0
    classified = 0
    replied = 0
    skipped_spam = 0
    try:
        agent = db.get(Agent, agent_id)
        if not agent or agent.status != "active":
            return CommentPipelineResult(0, 0, 0, 0)
        from backend.engagement.comment_intelligence.publishing import recover_interrupted_replies
        recover_interrupted_replies(db, user_id=agent.user_id)

        from backend.page_selection import selected_pages

        pages = [
            p for p in selected_pages(db, agent)
            if p.platform == "facebook" and not p.credential_issue_at
        ]
        if not pages:
            return CommentPipelineResult(0, 0, 0, 0)
        pages_by_id = {int(p.id): p for p in pages}

        # Sync some recent page posts into our DB so auto-replies can work on "external" posts too.
        for page in pages:
            try:
                # Best-effort: cover "someone commented on an older/manual post" scenarios.
                # Higher values cost more Graph/MCP calls, but reduce "why didn't it reply?" confusion.
                sync_recent_page_posts(db=db, agent=agent, page=page, limit=25, lookback_days=30)
            except Exception:
                logger.exception("External post sync failed for agent %s page %s", agent_id, page.id)

        posts = (
            db.query(Post)
            .filter(Post.agent_id == agent.id)
            .filter(Post.post_status == "published")
            .order_by(Post.published_time.desc())
            .limit(max_posts)
            .all()
        )

        for p in posts:
            # Act with the post's own Page credentials (multi-page agents).
            page = pages_by_id.get(int(p.page_id))
            if page is None:
                continue
            try:
                fetched += fetch_and_store_comments(db=db, post=p, page=page)
                c_count, spam_count = classify_pending_comments(db=db, post_id=p.id)
                classified += c_count
                skipped_spam += spam_count
                replied += reply_to_pending_comments(db=db, agent=agent, page=page, post=p)
            except Exception:
                db.rollback()
                logger.exception("Comment pipeline failed for post %s", p.id)

        return CommentPipelineResult(fetched, classified, replied, skipped_spam)
    finally:
        db.close()
