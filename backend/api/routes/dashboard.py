from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, select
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
    now = datetime.now(timezone.utc)
    # Wave 44: timezone column only (was the full User row), and the
    # six small counts below collapse into one scalar-subquery
    # SELECT (was six round trips: pages, active agents, topic
    # sources, new topics, pending drafts, first Page).
    user_timezone = (db.query(User.timezone)
                     .filter(User.id == user_id).scalar())
    # Wave 86: an invalid stored timezone crashed the dashboard
    # (every other analytics surface falls back to UTC), and "today"
    # had no upper bound, so future-dated posts counted as today's.
    try:
        zone = ZoneInfo(user_timezone) if user_timezone else timezone.utc
    except (ZoneInfoNotFoundError, ValueError):
        zone = timezone.utc
    local_now = now.astimezone(zone)
    start_local = local_now.replace(hour=0, minute=0, second=0, microsecond=0)
    start_of_day = start_local.astimezone(timezone.utc)
    end_of_day = (start_local + timedelta(days=1)).astimezone(timezone.utc)

    # Wave 6 perf: conditional aggregation — one scan per table instead
    # of 4 post counts + 3 comment counts (was 13 count queries total).
    def _count_if(cond):
        return func.coalesce(func.sum(case((cond, 1), else_=0)), 0)

    post_counts = (
        db.query(
            func.count(Post.id),
            _count_if((Post.post_status == "published")
                      & Post.published_time.isnot(None)
                      & (Post.published_time >= start_of_day)
                      & (Post.published_time < end_of_day)),
            # Queued is upcoming too (weekly report counts both);
            # scheduled-only under-reported the queue (wave 86).
            _count_if(Post.post_status.in_(("scheduled", "queued"))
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
                      & (Comment.replied_at >= start_of_day)
                      & (Comment.replied_at < end_of_day)),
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

    def _count_subquery(model, *filters, join_agent=True):
        q = select(func.count(model.id))
        if join_agent:
            q = q.join(Agent, Agent.id == model.agent_id).where(Agent.user_id == user_id)
        return q.where(*filters).scalar_subquery()

    (pages_connected, active_agents, topic_sources, topics_new,
     pending_drafts, first_page_id) = db.query(
        select(func.count(Page.id)).where(Page.user_id == user_id).scalar_subquery(),
        select(func.count(Agent.id)).where(
            Agent.user_id == user_id, Agent.status == "active").scalar_subquery(),
        _count_subquery(TopicSource),
        _count_subquery(Topic, Topic.status == "new"),
        _count_subquery(Draft, Draft.status == "pending"),
        select(func.min(Page.id)).where(Page.user_id == user_id).scalar_subquery(),
    ).one()

    # Follower growth series: for MVP, pick the first page for this user.
    tz = str(zone) if user_timezone else "UTC"
    follower_series, measured_followers = (
        follower_series_both(db=db, page_id=int(first_page_id), days=days, timezone_name=tz)
        if first_page_id else ([], []))

    return {
        "user_id": user_id,
        "timezone": tz,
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
    # Wave 44: column-only — full Comment/Post/Agent rows transferred
    # content_json, suggested replies and agent config for 50 rows
    # that render eleven fields.
    rows = (
        db.query(Comment.id, Comment.comment_id, Post.id, Agent.id,
                 Agent.name, Comment.author, Comment.content,
                 Comment.like_count, Comment.pinned, Comment.reply_status,
                 Comment.created_at)
        .join(Post, Post.id == Comment.post_id)
        .join(Agent, Agent.id == Post.agent_id)
        .filter(Agent.user_id == user_id)
        .order_by(Comment.like_count.desc(), Comment.id.desc())
        .offset(offset).limit(limit)
        .all()
    )
    out = []
    for (cid, comment_id, post_id, agent_id, agent_name, author, content,
         like_count, pinned, reply_status, created_at) in rows:
        out.append(
            {
                "comment_internal_id": cid,
                "comment_id": comment_id,
                "post_id": post_id,
                "agent_id": agent_id,
                "agent_name": agent_name,
                "author": author,
                "content": content,
                "like_count": int(like_count or 0),
                "pinned": bool(pinned),
                "reply_status": reply_status,
                "created_at": created_at.isoformat() if created_at else None,
            }
        )
    return {"rows": out}
