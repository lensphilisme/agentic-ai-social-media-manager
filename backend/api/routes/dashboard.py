from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from backend.analytics.queries import follower_series_both
from backend.validation import unwrap_query_default
from backend.db.session import get_db
from backend.models.agent import Agent
from backend.models.comment import Comment
from backend.models.page import Page
from backend.models.post import Post
from backend.models.topic import Topic
from backend.models.topic_source import TopicSource
from backend.models.draft import Draft
from backend.models.user import User

router = APIRouter()


@router.get("/overview")
def overview(user_id: int, days: int = Query(30, ge=1, le=365), db: Session = Depends(get_db)) -> dict:
    """
    Dashboard overview metrics for the web UI.
    """
    days = unwrap_query_default(days)
    pages_connected = db.query(Page).filter(Page.user_id == user_id).count()
    active_agents = db.query(Agent).filter(Agent.user_id == user_id).filter(Agent.status == "active").count()

    now = datetime.now(timezone.utc)
    user = db.get(User, user_id)
    local_now = now.astimezone(ZoneInfo(user.timezone)) if user else now
    start_of_day = local_now.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)

    # Wave 6 perf: conditional aggregation — one scan per table instead
    # of 4 post counts + 3 comment counts (was 13 count queries total).
    def _count_if(cond):
        return func.coalesce(func.sum(case((cond, 1), else_=0)), 0)

    post_counts = (
        db.query(
            func.count(Post.id),
            _count_if((Post.post_status == "published")
                      & Post.published_time.isnot(None)
                      & (Post.published_time >= start_of_day)),
            _count_if((Post.post_status == "scheduled")
                      & Post.scheduled_time.isnot(None)
                      & (Post.scheduled_time > now)),
            _count_if((Post.post_status == "scheduled")
                      & (Post.approved == False)),  # noqa: E712
        )
        .join(Agent, Agent.id == Post.agent_id)
        .filter(Agent.user_id == user_id)
        .one()
    )
    total_posts, posts_published_today, scheduled_posts_upcoming, pending_post_approvals = (
        int(v or 0) for v in post_counts)

    comment_counts = (
        db.query(
            _count_if((Comment.reply_status == "replied")
                      & (Comment.replied_at >= start_of_day)),
            _count_if(Comment.reply_status == "replied"),
            _count_if(Comment.reply_status.in_(["pending", "review"])),
        )
        .join(Post, Post.id == Comment.post_id)
        .join(Agent, Agent.id == Post.agent_id)
        .filter(Agent.user_id == user_id)
        .one()
    )
    comments_replied_today, total_comments_replied, pending_comments = (
        int(v or 0) for v in comment_counts)

    topic_sources = (
        db.query(func.count(TopicSource.id))
        .join(Agent, Agent.id == TopicSource.agent_id)
        .filter(Agent.user_id == user_id)
        .scalar()
        or 0
    )
    topics_new = (
        db.query(func.count(Topic.id))
        .join(Agent, Agent.id == Topic.agent_id)
        .filter(Agent.user_id == user_id)
        .filter(Topic.status == "new")
        .scalar()
        or 0
    )

    pending_drafts = (
        db.query(func.count(Draft.id))
        .join(Agent, Agent.id == Draft.agent_id)
        .filter(Agent.user_id == user_id)
        .filter(Draft.status == "pending")
        .scalar()
        or 0
    )

    # Follower growth series: for MVP, pick the first page for this user.
    page = db.query(Page).filter(Page.user_id == user_id).order_by(Page.id.asc()).first()
    tz = user.timezone if user else "UTC"
    follower_series, measured_followers = (
        follower_series_both(db=db, page_id=page.id, days=days, timezone_name=tz)
        if page else ([], []))

    return {
        "user_id": user_id,
        "timezone": user.timezone if user else "UTC",
        "pages_connected": pages_connected,
        "active_agents": active_agents,
        "total_posts": int(total_posts),
        "scheduled_posts_upcoming": int(scheduled_posts_upcoming),
        "posts_published_today": posts_published_today,
        "comments_replied_today": comments_replied_today,
        "total_comments_replied": int(total_comments_replied),
        "pending_comments": int(pending_comments),
        "topic_sources": int(topic_sources),
        "topics_new": int(topics_new),
        "pending_post_approvals": int(pending_post_approvals),
        "pending_drafts": int(pending_drafts),
        "follower_growth": follower_series,
        "followers_series": measured_followers,
    }


@router.get("/top-comments")
def top_comments(user_id: int, limit: int = Query(15, ge=1, le=50), offset: int = Query(0, ge=0, le=100000), db: Session = Depends(get_db)) -> dict:
    limit, offset = unwrap_query_default(limit), unwrap_query_default(offset)
    rows = (
        db.query(Comment, Post, Agent)
        .join(Post, Post.id == Comment.post_id)
        .join(Agent, Agent.id == Post.agent_id)
        .filter(Agent.user_id == user_id)
        .order_by(Comment.like_count.desc(), Comment.id.desc())
        .offset(offset).limit(limit)
        .all()
    )
    out = []
    for c, p, a in rows:
        out.append(
            {
                "comment_internal_id": c.id,
                "comment_id": c.comment_id,
                "post_id": p.id,
                "agent_id": a.id,
                "agent_name": a.name,
                "author": c.author,
                "content": c.content,
                "like_count": int(c.like_count or 0),
                "pinned": bool(c.pinned),
                "reply_status": c.reply_status,
                "created_at": c.created_at.isoformat() if c.created_at else None,
            }
        )
    return {"rows": out}
