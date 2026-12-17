"""Wave 4 — per-agent health dashboard data.

Plain-language status derived from what the system already records:
orchestrator runs / action log (last run), post queue, failed posts
and runs, Page credential state (token status — never the token),
account generation quota for today, and the next scheduled post /
posting slot. Owner-scoped by explicit ``user_id`` filters.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.models.agent import Agent
from backend.models.agent_action_log import AgentActionLog
from backend.models.operations import GenerationUsage
from backend.models.orchestrator_run import OrchestratorRun
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.page_selection import selected_pages
from backend.scheduler.policy import ScheduleConfig, compute_next_slots


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _iso(value: datetime | None) -> str | None:
    value = _aware(value)
    return value.isoformat() if value else None


def _next_slot(agent: Agent, now: datetime, account_tz: str) -> datetime | None:
    if agent.status != "active":
        return None
    cfg = agent.posting_schedule if isinstance(agent.posting_schedule, dict) else {}
    tz = str(cfg.get("timezone")
             or (account_tz if cfg.get("timezone_mode") == "account" else "UTC"))
    if str(cfg.get("type") or "frequency") == "custom" and cfg.get("times"):
        schedule = ScheduleConfig(type="custom", timezone=tz,
                                  times=[str(x) for x in cfg["times"]])
    else:
        schedule = ScheduleConfig(
            type="frequency", timezone=tz,
            posts_per_day=int(cfg.get("posts_per_day") or agent.posting_frequency or 1))
    try:
        slots = compute_next_slots(schedule, now_utc=now, horizon_hours=72)
    except Exception:
        return None
    return slots[0] if slots else None


def _quota(db: Session, user: User, now: datetime) -> dict:
    try:
        day = now.astimezone(ZoneInfo(user.timezone or "UTC")).date().isoformat()
    except Exception:
        day = now.date().isoformat()
    rows = {
        row.kind: int(row.count or 0)
        for row in db.query(GenerationUsage)
        .filter(GenerationUsage.user_id == user.id, GenerationUsage.day == day)
        .all()
    }
    return {
        "scope": "account",  # usage is tracked per account, not per agent
        "day": day,
        "timezone": user.timezone,
        "text_used": rows.get("text", 0),
        "text_limit": int(user.daily_text_limit or 0),
        "image_used": rows.get("image", 0),
        "image_limit": int(user.daily_image_limit or 0),
    }


def agent_health(db: Session, *, user_id: int,
                 now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    user = db.get(User, user_id)
    quota = _quota(db, user, now) if user else {
        "scope": "account", "day": now.date().isoformat(), "timezone": "UTC",
        "text_used": 0, "text_limit": 0, "image_used": 0, "image_limit": 0,
    }
    quota_exhausted = (
        quota["text_limit"] <= 0 or quota["text_used"] >= quota["text_limit"]
    )
    week_ago = now - timedelta(days=7)
    agents = (
        db.query(Agent).filter(Agent.user_id == user_id)
        .order_by(Agent.name).all()
    )
    items: list[dict] = []
    for agent in agents:
        last_run = (
            db.query(OrchestratorRun)
            .filter(OrchestratorRun.agent_id == agent.id,
                    OrchestratorRun.user_id == user_id)
            .order_by(OrchestratorRun.id.desc()).first()
        )
        last_action_at = (
            db.query(func.max(AgentActionLog.created_at))
            .filter(AgentActionLog.agent_id == agent.id).scalar()
        )
        last_run_at = _aware(last_run.created_at) if last_run else _aware(last_action_at)

        counts = {
            status: int(count)
            for status, count in db.query(Post.post_status, func.count(Post.id))
            .filter(Post.agent_id == agent.id)
            .group_by(Post.post_status).all()
        }
        queue_depth = counts.get("scheduled", 0) + counts.get("queued", 0)
        overdue = int(
            db.query(func.count(Post.id))
            .filter(Post.agent_id == agent.id,
                    Post.post_status.in_(("scheduled", "queued")),
                    Post.scheduled_time.isnot(None),
                    Post.scheduled_time < now)
            .scalar() or 0
        )
        next_scheduled = (
            db.query(func.min(Post.scheduled_time))
            .filter(Post.agent_id == agent.id,
                    Post.post_status.in_(("scheduled", "queued")),
                    Post.scheduled_time.isnot(None),
                    Post.scheduled_time >= now)
            .scalar()
        )
        failed_runs_7d = int(
            db.query(func.count(OrchestratorRun.id))
            .filter(OrchestratorRun.agent_id == agent.id,
                    OrchestratorRun.user_id == user_id,
                    OrchestratorRun.status == "failed",
                    OrchestratorRun.created_at >= week_ago)
            .scalar() or 0
        )
        last_failed_post = (
            db.query(Post)
            .filter(Post.agent_id == agent.id, Post.post_status == "failed")
            .order_by(Post.id.desc()).first()
        )
        last_error = None
        if last_run is not None and last_run.status == "failed" and last_run.error:
            last_error = str(last_run.error)[:300]
        elif last_failed_post is not None and last_failed_post.error_message:
            last_error = str(last_failed_post.error_message)[:300]

        pages = []
        for page in selected_pages(db, agent):
            if page.user_id != user_id:
                continue
            pages.append({
                "id": int(page.id),
                "name": page.page_name or f"Page #{page.id}",
                "platform": page.platform,
                "token_status": "needs_reconnect" if page.credential_issue_at else "connected",
            })
        token_issue = any(p["token_status"] == "needs_reconnect" for p in pages)
        no_page = not pages

        # Plain status, most-actionable first.
        if agent.status != "active":
            plain, detail = "paused", "Paused — it will not post until you start it."
        elif token_issue or no_page:
            plain = "needs_attention"
            detail = ("A connected Page needs reconnecting before this agent can post."
                      if token_issue else
                      "No Page is connected to this agent.")
        elif overdue:
            plain = "needs_attention"
            detail = f"{overdue} post(s) are overdue in the queue."
        elif quota_exhausted:
            plain = "needs_attention"
            detail = "Today's text generation quota is used up; it resets at midnight."
        elif failed_runs_7d or counts.get("failed", 0):
            plain = "needs_attention"
            detail = "Recent failures — check the last error below."
        elif queue_depth:
            plain, detail = "healthy", f"Running — {queue_depth} post(s) in the queue."
        elif last_run_at is None:
            plain, detail = "idle", "Has not run yet."
        else:
            plain, detail = "idle", "Running, with nothing queued right now."

        items.append({
            "agent_id": int(agent.id),
            "name": agent.name,
            "status": agent.status,
            "plain_status": plain,
            "plain_detail": detail,
            "last_run_at": _iso(last_run_at),
            "last_run_status": last_run.status if last_run else None,
            "queue_depth": queue_depth,
            "queue": {
                "scheduled": counts.get("scheduled", 0),
                "queued": counts.get("queued", 0),
                "draft": counts.get("draft", 0),
                "published": counts.get("published", 0),
                "overdue": overdue,
            },
            "failures": {
                "failed_posts": counts.get("failed", 0),
                "failed_runs_7d": failed_runs_7d,
                "last_error": last_error,
            },
            "pages": pages,
            "token_status": ("needs_reconnect" if token_issue
                             else "missing" if no_page else "connected"),
            "quota": quota,
            "next_scheduled_post_at": _iso(_aware(next_scheduled)),
            "next_posting_slot_at": _iso(
                _next_slot(agent, now, quota["timezone"] or "UTC")),
        })
    summary = {
        "agents": len(items),
        "healthy": sum(1 for i in items if i["plain_status"] == "healthy"),
        "idle": sum(1 for i in items if i["plain_status"] == "idle"),
        "paused": sum(1 for i in items if i["plain_status"] == "paused"),
        "needs_attention": sum(
            1 for i in items if i["plain_status"] == "needs_attention"),
        "queue_depth": sum(i["queue_depth"] for i in items),
    }
    return {"generated_at": now.isoformat(), "quota": quota,
            "summary": summary, "agents": items}
