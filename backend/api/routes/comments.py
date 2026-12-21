from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from backend.validation import StrictBaseModel
from sqlalchemy import and_, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.api.schemas.comment import (
    ApproveReplyRequest,
    AutoReplyRules,
    AutoReplyRulesResponse,
    BulkCommentActionRequest,
    BulkCommentActionResponse,
    BulkCommentResult,
    CommentAuditEntry,
    CommentResponse,
    ReplyReconcileRequest,
    SuggestRepliesBatchRequest,
    SuggestRepliesBatchResponse,
    SuggestReplyFailure,
    SuggestReplyResponse,
)
from backend.content_engine.engine import ContentGenerationEngine
from backend.content_engine.models import ContentRequest, ViralPostSpec
from backend.db.session import get_db
from backend.engagement.comment_intelligence.auto_reply import (
    audit, normalize_rules, rules_for_agent, rules_warnings,
)
from backend.engagement.comment_intelligence.publishing import publish_comment_reply
from backend.engagement.comment_intelligence.sentiment import (
    CATEGORIES, SENTIMENTS, stored_category, stored_confidence, stored_sentiment,
)
from backend.models.agent import Agent
from backend.models.agent_action_log import AgentActionLog
from backend.models.comment import Comment
from backend.models.operations import ReplyAttempt
from backend.models.page import Page
from backend.models.post import Post

router = APIRouter()

EDITABLE = ['pending', 'review', 'failed']


class ReplyDraftRequest(StrictBaseModel):
    suggested_reply: str = Field(max_length=5000)


def _owned_comment(db: Session, comment_id: int) -> Comment | None:
    """Comment visible to the tenant-scoped session, with an explicit
    ownership predicate when the session carries a tenant id (defense in
    depth alongside backend/security/tenant.py)."""
    q = db.query(Comment).filter(Comment.id == comment_id)
    uid = db.info.get("tenant_id")
    if uid is not None:
        q = (q.join(Post, Post.id == Comment.post_id)
               .join(Agent, Agent.id == Post.agent_id)
               .filter(Agent.user_id == uid))
    return q.first()


def _owned_agent(db: Session, agent_id: int) -> Agent | None:
    q = db.query(Agent).filter(Agent.id == agent_id)
    uid = db.info.get("tenant_id")
    if uid is not None:
        q = q.filter(Agent.user_id == uid)
    return q.first()


def _to_response(c: Comment, agent_id: int | None = None) -> CommentResponse:
    return CommentResponse(
        id=c.id,
        post_id=c.post_id,
        agent_id=agent_id,
        comment_id=c.comment_id,
        parent_comment_id=getattr(c, "parent_comment_id", None),
        author=c.author,
        content=c.content,
        sentiment=stored_sentiment(c),
        category=stored_category(c),
        classification_confidence=round(stored_confidence(c), 3),
        reply_status=c.reply_status,
        like_count=c.like_count,
        pinned=bool(c.pinned),
        suggested_reply=c.suggested_reply,
        approved_reply=c.approved_reply,
        platform_reply_id=c.platform_reply_id,
        replied_at=c.replied_at,
        reply_error=c.reply_error,
        created_at=c.created_at,
    )


@router.patch('/{comment_internal_id}')
def edit_reply(comment_internal_id: int, payload: ReplyDraftRequest, db: Session = Depends(get_db)):
    row = _owned_comment(db, comment_internal_id)
    if not row:
        raise HTTPException(404, 'Comment not found')
    # Clearing a draft is a real editor flow (Save stays enabled on
    # an emptied textarea), so empty is allowed — but a whitespace-
    # only draft stored verbatim was truthy in the API/UI while
    # draft_ready and approve treat it as no draft (wave 109).
    # Normalise it to the same cleared state; real drafts keep
    # their exact spacing.
    draft = payload.suggested_reply if payload.suggested_reply.strip() else ""
    changed = db.query(Comment).filter(Comment.id == row.id, Comment.reply_status.in_(EDITABLE)).update({Comment.suggested_reply: draft}, synchronize_session=False)
    if not changed:
        raise HTTPException(409, 'Reply is no longer editable')
    db.commit()
    return {'ok': True}


@router.get("", response_model=list[CommentResponse])
def list_comments(agent_id: int | None = None, post_id: int | None = None, limit: int = 50, offset: int = 0,
                  status: str | None = None, q: str | None = None, from_iso: str | None = None,
                  to_iso: str | None = None, sentiment: str | None = None, category: str | None = None,
                  sort: str = "newest", db: Session = Depends(get_db)) -> list[CommentResponse]:
    if not 1 <= limit <= 200 or not 0 <= offset <= 100000:
        raise HTTPException(422, 'Invalid pagination')
    if sort not in {"newest", "oldest", "likes", "confidence"}:
        raise HTTPException(422, 'sort must be newest, oldest, likes or confidence')
    query_text = q
    query = (db.query(Comment, Post.agent_id)
             .join(Post, Post.id == Comment.post_id))
    uid = db.info.get("tenant_id")
    if uid is not None:
        query = query.join(Agent, Agent.id == Post.agent_id).filter(Agent.user_id == uid)
    if post_id is not None:
        query = query.filter(Comment.post_id == post_id)
    if agent_id is not None:
        query = query.filter(Post.agent_id == agent_id)
    if status:
        query = query.filter(Comment.reply_status.in_(status.split(',')))
    if category:
        cats = [c.strip() for c in category.split(',') if c.strip()]
        if any(c not in CATEGORIES for c in cats):
            raise HTTPException(422, f'category must be drawn from {list(CATEGORIES)}')
        # Legacy rows have category NULL and the category in `sentiment`.
        query = query.filter(or_(Comment.category.in_(cats),
                                 and_(Comment.category.is_(None), Comment.sentiment.in_(cats))))
    if sentiment:
        labels = [s.strip() for s in sentiment.split(',') if s.strip()]
        if any(s not in SENTIMENTS for s in labels):
            raise HTTPException(422, f'sentiment must be drawn from {list(SENTIMENTS)}')
        legacy_cats = {"positive": ["positive"], "negative": ["criticism", "complaint"],
                       "neutral": ["question", "spam", "general"]}
        cats = [c for label in labels for c in legacy_cats[label]]
        query = query.filter(or_(Comment.sentiment_label.in_(labels),
                                 and_(Comment.sentiment_label.is_(None),
                                      or_(Comment.category.in_(cats),
                                          and_(Comment.category.is_(None),
                                               Comment.sentiment.in_(cats))))))
    if query_text:
        query = query.filter(Comment.content.ilike('%' + query_text[:200].replace('%', '\\%').replace('_', '\\_') + '%', escape='\\'))
    from backend.api.routes.posts_list import parse_time
    if from_iso:
        query = query.filter(Comment.created_at >= parse_time(from_iso))
    if to_iso:
        query = query.filter(Comment.created_at < parse_time(to_iso))
    order = {
        "newest": Comment.id.desc(),
        "oldest": Comment.id.asc(),
        "likes": Comment.like_count.desc(),
        "confidence": Comment.classification_confidence.desc().nullslast(),
    }[sort]
    rows = query.order_by(order, Comment.id.desc()).offset(offset).limit(limit).all()
    return [_to_response(c, agent_id=aid) for c, aid in rows]


@router.post('/{comment_internal_id}/reconcile')
def reconcile_reply(comment_internal_id: int, payload: ReplyReconcileRequest, db: Session = Depends(get_db)):
    if not _owned_comment(db, comment_internal_id):
        raise HTTPException(404, 'Comment not found')
    comment = db.query(Comment).filter(Comment.id == comment_internal_id).with_for_update().first()
    if not comment:
        raise HTTPException(404, 'Comment not found')
    if comment.reply_status != 'uncertain':
        raise HTTPException(409, 'Only uncertain replies can be reconciled')
    if payload.outcome == 'replied':
        if not payload.platform_reply_id:
            raise HTTPException(422, 'Provide the reply ID found on Facebook')
        comment.platform_reply_id = payload.platform_reply_id
        comment.replied_at = datetime.now(timezone.utc)
        comment.reply_status = 'replied'
    else:
        if payload.platform_reply_id:
            raise HTTPException(422, 'Do not provide a reply ID for a reply that was not sent')
        comment.reply_status = 'review'
        comment.platform_reply_id = None
    comment.reply_error = None
    comment.reply_started_at = None
    db.query(ReplyAttempt).filter(ReplyAttempt.comment_id == comment.id, ReplyAttempt.status == 'uncertain').update({ReplyAttempt.status: 'reconciled', ReplyAttempt.finished_at: datetime.now(timezone.utc)}, synchronize_session=False)
    db.commit()
    return {'ok': True, 'reply_status': comment.reply_status}


@router.post("/{comment_internal_id}/suggest-reply", response_model=SuggestReplyResponse)
def suggest_reply(comment_internal_id: int, db: Session = Depends(get_db)) -> SuggestReplyResponse:
    c = _owned_comment(db, comment_internal_id)
    if not c:
        raise HTTPException(status_code=404, detail="Comment not found")

    if c.reply_status not in {'pending', 'review', 'failed'}:
        raise HTTPException(409, 'Reply is no longer editable')

    post = db.get(Post, c.post_id)
    if not post:
        raise HTTPException(status_code=400, detail="Post not found for comment")

    agent = db.get(Agent, post.agent_id)
    if not agent:
        raise HTTPException(status_code=400, detail="Agent not found for post")

    # Provider is resolved per-user: the agent owner's saved AI provider
    # wins over the env default (ContentGenerationEngine._provider_for).
    engine = ContentGenerationEngine(user_id=agent.user_id)
    spec = ViralPostSpec(
        topic=f"Post: {post.content}\n\nUser comment: {c.content}",
        tone=[x for x in [agent.tone or "engaging", agent.writing_style or "", "short"] if x],
    )
    req = ContentRequest(
        agent_id=agent.id,
        platform="facebook",
        content_type="comment_reply",
        spec=spec,
        max_chars=280,
    )
    try:
        res = engine.generate(agent=agent, req=req)
    except RuntimeError as exc:
        # No AI provider configured (or provider misconfigured): a
        # clean, actionable 400 like /content/generate, not a 500.
        from backend.errors import safe_error_message
        raise HTTPException(status_code=400, detail=safe_error_message(
            exc, "That request could not be completed. Check the details and try again.")) from exc
    out = res.output or {}
    reply = str(out.get("reply") or "").strip()
    # Replies should not include hashtags; strip them if the model adds any.
    try:
        from backend.content_engine.postprocess import strip_hashtags_from_text

        reply = strip_hashtags_from_text(reply)
    except Exception:
        pass
    if not reply:
        raise HTTPException(status_code=400, detail="Failed to generate reply")

    changed = db.query(Comment).filter(Comment.id == c.id, Comment.reply_status.in_(EDITABLE)).update({Comment.suggested_reply: reply}, synchronize_session=False)
    if not changed:
        raise HTTPException(409, 'Reply changed while generating the suggestion')
    audit(db, agent_id=agent.id, action_type="reply_draft_generated", comment=c, detail={
        "category": stored_category(c), "confidence": round(stored_confidence(c), 3),
        "provider": getattr(res, "provider", None) or "per-user",
    })
    db.commit()
    return SuggestReplyResponse(comment_id=c.id, suggested_reply=reply)


def _approve_one(db: Session, c: Comment, reply_text: str, replace: bool = False) -> str:
    """Send one reviewed reply through the existing publishing pipeline.
    Returns a result detail; raises HTTPException on failure."""
    post = db.get(Post, c.post_id)
    if not post or not post.platform_post_id:
        raise HTTPException(status_code=400, detail="Post not published or missing platform_post_id")
    agent = db.get(Agent, post.agent_id)
    if not agent:
        raise HTTPException(status_code=400, detail="Agent not found for post")
    if c.reply_status in ["replied"] and not replace:
        return "already replied"
    try:
        from backend.content_engine.postprocess import strip_hashtags_from_text

        reply_text = strip_hashtags_from_text(reply_text)
    except Exception:
        pass
    if not reply_text.strip():
        raise HTTPException(status_code=400, detail="No reply text provided (generate suggestion or provide reply)")
    page = db.get(Page, post.page_id)
    if not page:
        raise HTTPException(status_code=400, detail="Page not found for post")
    if page.credential_issue_at:
        raise HTTPException(409, 'Reconnect the Facebook Page before sending a reply')
    try:
        sent = publish_comment_reply(db=db, agent=agent, page=page, post=post, comment=c,
                                     text=reply_text, manual=True, replace=replace)
    except Exception:
        raise HTTPException(status_code=502, detail=c.reply_error or 'Facebook could not confirm the reply. Refresh the comment before retrying.') from None
    if not sent:
        raise HTTPException(status_code=409, detail="Reply blocked by state, guardrails or hourly limit")
    audit(db, agent_id=agent.id, action_type="reply_approved_sent", comment=c, detail={
        "category": stored_category(c), "confidence": round(stored_confidence(c), 3),
    })
    db.commit()
    return "sent"


@router.post("/{comment_internal_id}/approve-reply")
def approve_reply(comment_internal_id: int, payload: ApproveReplyRequest, db: Session = Depends(get_db)) -> dict:
    c = _owned_comment(db, comment_internal_id)
    if not c:
        raise HTTPException(status_code=404, detail="Comment not found")
    if c.reply_status in ["replied"] and not payload.replace:
        return {"ok": True, "skipped": True, "reason": "already replied"}
    detail = _approve_one(db, c, (payload.reply or c.suggested_reply or "").strip(),
                          replace=payload.replace)
    return {"ok": True, "detail": detail}


@router.post("/{comment_internal_id}/ignore")
def ignore_comment(comment_internal_id: int, db: Session = Depends(get_db)) -> dict:
    c = _owned_comment(db, comment_internal_id)
    if not c:
        raise HTTPException(status_code=404, detail="Comment not found")
    if c.reply_status in {"replying", "uncertain", "replied"}:
        # Match bulk ignore: a sent reply must not be overwritten with
        # "skipped" (Wave 108; bulk already refused replied comments).
        raise HTTPException(status_code=409, detail=f"Cannot ignore a {c.reply_status} comment")
    # CAS on the blocked set, not the read value: a status that moved
    # pending->review is still ignorable, and re-ignoring a skipped
    # comment stays idempotent even on a stale read.
    changed = db.query(Comment).filter(Comment.id == c.id, Comment.reply_status.notin_(["replying", "uncertain", "replied"])).update({Comment.reply_status: "skipped"}, synchronize_session=False)
    if not changed:
        db.rollback()
        raise HTTPException(status_code=409, detail="Comment changed while ignoring; refresh")
    db.commit()
    return {"ok": True}


@router.post("/bulk", response_model=BulkCommentActionResponse)
def bulk_action(payload: BulkCommentActionRequest, db: Session = Depends(get_db)) -> BulkCommentActionResponse:
    """Bulk approve (send each saved draft) or ignore. Per-item results:
    one failure never rolls back the sends that already landed, and
    already-replied / in-flight comments are reported, not re-sent."""
    results: list[BulkCommentResult] = []
    sent = ignored = failed = 0
    for cid in dict.fromkeys(payload.comment_ids):
        c = _owned_comment(db, cid)
        if not c:
            results.append(BulkCommentResult(comment_id=cid, ok=False, detail="Comment not found"))
            failed += 1
            continue
        try:
            if payload.action == "ignore":
                if c.reply_status in {"replying", "uncertain", "replied"}:
                    raise HTTPException(409, f"Cannot ignore a {c.reply_status} comment")
                # CAS like the single-ignore route: a reply that
                # started sending since the read must not be skipped
                # underneath the sender.
                changed = db.query(Comment).filter(
                    Comment.id == c.id,
                    Comment.reply_status.notin_(
                        ["replying", "uncertain", "replied"]),
                ).update({Comment.reply_status: "skipped"},
                         synchronize_session=False)
                if not changed:
                    db.rollback()
                    raise HTTPException(409, "Comment changed while ignoring; refresh")
                db.commit()
                ignored += 1
                results.append(BulkCommentResult(comment_id=cid, ok=True, detail="ignored"))
            else:
                if c.reply_status == "replied":
                    results.append(BulkCommentResult(comment_id=cid, ok=True, detail="already replied"))
                    continue
                if c.reply_status not in EDITABLE:
                    raise HTTPException(409, f"Reply is {c.reply_status}, not ready to send")
                detail = _approve_one(db, c, (c.suggested_reply or "").strip())
                sent += 1
                results.append(BulkCommentResult(comment_id=cid, ok=True, detail=detail))
        except HTTPException as exc:
            db.rollback()
            failed += 1
            results.append(BulkCommentResult(comment_id=cid, ok=False, detail=str(exc.detail)))
    return BulkCommentActionResponse(results=results, sent=sent, ignored=ignored, failed=failed)


@router.get("/agents/{agent_id}/auto-reply-rules", response_model=AutoReplyRulesResponse)
def get_auto_reply_rules(agent_id: int, db: Session = Depends(get_db)) -> AutoReplyRulesResponse:
    agent = _owned_agent(db, agent_id)
    if not agent:
        raise HTTPException(404, 'Agent not found')
    rules = rules_for_agent(agent)
    return AutoReplyRulesResponse(agent_id=agent.id,
                                  auto_reply_enabled=bool(agent.auto_reply_enabled),
                                  rules=AutoReplyRules(**rules),
                                  warnings=rules_warnings(agent, rules))


@router.put("/agents/{agent_id}/auto-reply-rules", response_model=AutoReplyRulesResponse)
def put_auto_reply_rules(agent_id: int, payload: AutoReplyRules,
                         db: Session = Depends(get_db)) -> AutoReplyRulesResponse:
    agent = _owned_agent(db, agent_id)
    if not agent:
        raise HTTPException(404, 'Agent not found')
    try:
        rules = normalize_rules(payload.model_dump(mode="json"))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    agent.auto_reply_rules = rules
    audit(db, agent_id=agent.id, action_type="auto_reply_rules_updated", detail={
        "enabled": rules["enabled"], "categories": rules["categories"],
        "min_confidence": rules["min_confidence"],
        "quiet_hours": bool(rules["quiet_hours"]),
    })
    db.commit()
    return AutoReplyRulesResponse(agent_id=agent.id,
                                  auto_reply_enabled=bool(agent.auto_reply_enabled),
                                  rules=AutoReplyRules(**rules),
                                  warnings=rules_warnings(agent, rules))


@router.get("/audit", response_model=list[CommentAuditEntry])
def list_audit(agent_id: int | None = None, comment_id: int | None = None,
               limit: int = 50, db: Session = Depends(get_db)) -> list[CommentAuditEntry]:
    if not 1 <= limit <= 200:
        raise HTTPException(422, 'Invalid limit')
    q = db.query(AgentActionLog).filter(AgentActionLog.action_type.in_([
        "auto_reply_sent", "auto_reply_blocked", "auto_reply_failed",
        "auto_reply_rules_updated", "reply_approved_sent", "reply_draft_generated",
    ]))
    uid = db.info.get("tenant_id")
    if uid is not None:
        q = q.join(Agent, Agent.id == AgentActionLog.agent_id).filter(Agent.user_id == uid)
    if agent_id is not None:
        q = q.filter(AgentActionLog.agent_id == agent_id)
    if comment_id is not None:
        q = q.filter(AgentActionLog.comment_id == comment_id)
    rows = q.order_by(AgentActionLog.id.desc()).limit(limit).all()
    return [CommentAuditEntry(id=r.id, agent_id=r.agent_id, comment_id=r.comment_id,
                              action_type=r.action_type, detail=r.detail or {},
                              created_at=r.created_at) for r in rows]


@router.post("/suggest-batch", response_model=SuggestRepliesBatchResponse)
def suggest_batch(payload: SuggestRepliesBatchRequest, db: Session = Depends(get_db)) -> SuggestRepliesBatchResponse:
    """Bulk drafts with per-item outcomes (Wave 30).

    Previously the first failure (not found was silently skipped; a
    no-longer-editable comment or a provider error raised) aborted the
    whole batch, discarding drafts already generated and leaving the
    caller unable to tell which comments got one. Duplicate ids also
    generated (and billed) twice. Now: dedupe in order, report every
    failure, keep every success.
    """
    results: list[SuggestReplyResponse] = []
    failures: list[SuggestReplyFailure] = []
    for cid in dict.fromkeys(payload.comment_ids):
        c = _owned_comment(db, cid)
        if not c:
            failures.append(SuggestReplyFailure(
                comment_id=cid, detail="Comment not found"))
            continue
        if c.suggested_reply and not payload.regenerate:
            results.append(SuggestReplyResponse(
                comment_id=c.id, suggested_reply=c.suggested_reply))
            continue
        try:
            results.append(suggest_reply(comment_internal_id=c.id, db=db))
        except HTTPException as exc:
            db.rollback()
            failures.append(SuggestReplyFailure(
                comment_id=cid, detail=str(exc.detail)))
    return SuggestRepliesBatchResponse(results=results, failures=failures)


@router.get("/triage-summary")
def triage_summary(agent_id: int | None = None,
                   db: Session = Depends(get_db)) -> dict:
    """True inbox counts for triage chips (Wave 30).

    The inbox list is paginated/filtered, so counts derived from the
    loaded page understate the queue. One grouped query per dimension,
    owner-scoped exactly like list_comments. ``needs_attention`` is the
    work-first number: failed + uncertain sends, plus review comments
    in the never-auto categories (criticism/complaint/spam).
    """
    base = db.query(Comment).join(Post, Post.id == Comment.post_id)
    uid = db.info.get("tenant_id")
    if uid is not None:
        base = base.join(Agent, Agent.id == Post.agent_id).filter(
            Agent.user_id == uid)
    if agent_id is not None:
        base = base.filter(Post.agent_id == agent_id)

    def grouped(column) -> dict:
        rows = (base.with_entities(column, func.count(Comment.id))
                .group_by(column).all())
        return {str(k): int(v) for k, v in rows if k is not None}

    by_status = grouped(Comment.reply_status)
    # Legacy rows keep the category in `sentiment` (see list_comments).
    by_category: dict[str, int] = {}
    cat_rows = (base.with_entities(Comment.category, Comment.sentiment,
                                   func.count(Comment.id))
                .group_by(Comment.category, Comment.sentiment).all())
    for category, sentiment, count in cat_rows:
        key = category or (sentiment if sentiment in CATEGORIES else None)
        if key:
            by_category[key] = by_category.get(key, 0) + int(count)
    review_hard = (base.filter(Comment.reply_status == "review")
                   .filter(or_(Comment.category.in_(
                       ["criticism", "complaint", "spam"]),
                       and_(Comment.category.is_(None),
                            Comment.sentiment.in_(
                                ["criticism", "complaint", "spam"]))))
                   .count())
    draft_ready = (base.filter(Comment.reply_status.in_(EDITABLE))
                   .filter(Comment.suggested_reply.isnot(None),
                           func.length(func.trim(Comment.suggested_reply)) > 0)
                   .count())
    oldest_open = (base.with_entities(func.min(Comment.created_at))
                   .filter(Comment.reply_status.in_(
                       ["pending", "review", "failed", "uncertain"]))
                   .scalar())
    return {
        "by_status": by_status,
        "by_category": by_category,
        "needs_attention": int(by_status.get("failed", 0)
                               + by_status.get("uncertain", 0)
                               + review_hard),
        "draft_ready": int(draft_ready),
        "open": int(sum(by_status.get(s, 0) for s in
                        ("pending", "review", "failed", "uncertain"))),
        "oldest_open_at": (oldest_open.isoformat()
                           if oldest_open is not None else None),
    }


@router.post("/{comment_internal_id}/pin")
def pin_comment(comment_internal_id: int, db: Session = Depends(get_db)) -> dict:
    c = _owned_comment(db, comment_internal_id)
    if not c:
        raise HTTPException(status_code=404, detail="Comment not found")
    # Single-pin behavior, enforced (wave 109): lock the post row so
    # concurrent pin/unpin serialise (last one wins) instead of both
    # unpinning the old pin and both landing. The partial unique
    # index uq_comments_one_pinned_per_post is the backstop where
    # the lock cannot apply; losing that race is a clean 409.
    db.query(Post.id).filter(Post.id == c.post_id).with_for_update().first()
    db.query(Comment).filter(Comment.post_id == c.post_id).filter(Comment.pinned.is_(True)).update({"pinned": False})
    c.pinned = True
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Another comment was just pinned; refresh") from None
    return {"ok": True}


@router.post("/{comment_internal_id}/unpin")
def unpin_comment(comment_internal_id: int, db: Session = Depends(get_db)) -> dict:
    c = _owned_comment(db, comment_internal_id)
    if not c:
        raise HTTPException(status_code=404, detail="Comment not found")
    # Same post-row lock as pin, so a pin/unpin pair serialises.
    db.query(Post.id).filter(Post.id == c.post_id).with_for_update().first()
    c.pinned = False
    db.commit()
    return {"ok": True}
