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

from sqlalchemy import case, func
from sqlalchemy.orm import Session, load_only, selectinload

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
                 now: datetime | None = None, summary: bool = False,
                 quota_only: bool = False) -> dict:
    now = now or datetime.now(timezone.utc)
    user = db.get(User, user_id)
    quota = _quota(db, user, now) if user else {
        "scope": "account", "day": now.date().isoformat(), "timezone": "UTC",
        "text_used": 0, "text_limit": 0, "image_used": 0, "image_limit": 0,
    }
    if quota_only:
        # Wave 50: QuotaBar (dashboard) needs only the account quota;
        # it used to download every agent's health to read one dict.
        return {"generated_at": now.isoformat(), "quota": quota}
    quota_exhausted = (
        quota["text_limit"] <= 0 or quota["text_used"] >= quota["text_limit"]
    )
    week_ago = now - timedelta(days=7)
    # Wave 14: batch every per-agent aggregate. This was 7+ queries
    # per agent plus a lazy pages load each (183 SQL for 20 agents);
    # now a fixed ~9 queries however many agents the account has.
    # Wave 50: column-only rows. Health reads identity/status/schedule
    # off the agent and name/platform/credential state off its Pages;
    # the full config (instructions, mixes, hashtag bank) and Page
    # credential columns never leave the database for this endpoint.
    agents = (
        db.query(Agent).options(
            load_only(Agent.id, Agent.user_id, Agent.page_id, Agent.name,
                      Agent.status, Agent.posting_frequency,
                      Agent.posting_schedule),
            selectinload(Agent.pages).load_only(
                Page.id, Page.user_id, Page.page_name, Page.platform,
                Page.credential_issue_at))
        .filter(Agent.user_id == user_id)
        .order_by(Agent.name).all()
    )
    agent_ids = [int(a.id) for a in agents]
    last_runs: dict[int, OrchestratorRun] = {}
    last_action: dict[int, datetime] = {}
    counts_by_agent: dict[int, dict[str, int]] = {}
    overdue_by_agent: dict[int, int] = {}
    next_by_agent: dict[int, datetime] = {}
    failed_runs_by_agent: dict[int, int] = {}
    last_failed_error: dict[int, str] = {}
    primary_map: dict[int, Page] = {}
    if agent_ids:
        latest_run_ids = (
            db.query(func.max(OrchestratorRun.id))
            .filter(OrchestratorRun.agent_id.in_(agent_ids),
                    OrchestratorRun.user_id == user_id)
            .group_by(OrchestratorRun.agent_id))
        for run in db.query(OrchestratorRun).filter(
                OrchestratorRun.id.in_(latest_run_ids)).all():
            last_runs[int(run.agent_id)] = run
        last_action = {
            int(agent_id): created
            for agent_id, created in db.query(
                AgentActionLog.agent_id, func.max(AgentActionLog.created_at))
            .filter(AgentActionLog.agent_id.in_(agent_ids))
            .group_by(AgentActionLog.agent_id).all()
        }
        queued = Post.post_status.in_(("scheduled", "queued"))
        for agent_id, status, count in (
                db.query(Post.agent_id, Post.post_status, func.count(Post.id))
                .filter(Post.agent_id.in_(agent_ids))
                .group_by(Post.agent_id, Post.post_status).all()):
            counts_by_agent.setdefault(int(agent_id), {})[status] = int(count)
        for agent_id, overdue, next_scheduled in (
                db.query(
                    Post.agent_id,
                    func.coalesce(func.sum(case(
                        (queued & Post.scheduled_time.isnot(None)
                         & (Post.scheduled_time < now), 1), else_=0)), 0),
                    func.min(case(
                        (queued & Post.scheduled_time.isnot(None)
                         & (Post.scheduled_time >= now),
                         Post.scheduled_time))))
                .filter(Post.agent_id.in_(agent_ids))
                .group_by(Post.agent_id).all()):
            overdue_by_agent[int(agent_id)] = int(overdue or 0)
            if next_scheduled is not None:
                next_by_agent[int(agent_id)] = next_scheduled
        failed_runs_by_agent = {
            int(agent_id): int(count)
            for agent_id, count in db.query(
                OrchestratorRun.agent_id, func.count(OrchestratorRun.id))
            .filter(OrchestratorRun.agent_id.in_(agent_ids),
                    OrchestratorRun.user_id == user_id,
                    OrchestratorRun.status == "failed",
                    OrchestratorRun.created_at >= week_ago)
            .group_by(OrchestratorRun.agent_id).all()
        }
        latest_failed_ids = (
            db.query(func.max(Post.id))
            .filter(Post.agent_id.in_(agent_ids),
                    Post.post_status == "failed")
            .group_by(Post.agent_id))
        for post_id, agent_id, error in (
                db.query(Post.id, Post.agent_id, Post.error_message)
                .filter(Post.id.in_(latest_failed_ids)).all()):
            if error:
                last_failed_error[int(agent_id)] = str(error)[:300]
        primary_ids = {int(a.page_id) for a in agents if a.page_id}
        if primary_ids:
            primary_map = {
                int(page.id): page
                for page in db.query(Page).options(load_only(
                    Page.id, Page.user_id, Page.page_name, Page.platform,
                    Page.credential_issue_at))
                .filter(Page.id.in_(primary_ids)).all()
            }
    items: list[dict] = []
    for agent in agents:
        last_run = last_runs.get(int(agent.id))
        last_run_at = (_aware(last_run.created_at) if last_run
                       else _aware(last_action.get(int(agent.id))))
        counts = counts_by_agent.get(int(agent.id), {})
        queue_depth = counts.get("scheduled", 0) + counts.get("queued", 0)
        overdue = overdue_by_agent.get(int(agent.id), 0)
        next_scheduled = next_by_agent.get(int(agent.id))
        failed_runs_7d = failed_runs_by_agent.get(int(agent.id), 0)
        last_error = None
        if last_run is not None and last_run.status == "failed" and last_run.error:
            last_error = str(last_run.error)[:300]
        elif last_failed_error.get(int(agent.id)):
            last_error = last_failed_error[int(agent.id)]

        pages = []
        for page in selected_pages(db, agent, primary_map=primary_map):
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

        item = {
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
        }
        if summary:
            # Wave 50 summary=true: the dashboard reads the account
            # quota once from the top level (the per-agent copy was
            # the single biggest chunk), queue draft/published and
            # Page id/platform are never rendered, token_status is
            # derivable from pages, and nulls are omitted. The
            # default shape above is unchanged.
            item["queue"] = {k: item["queue"][k]
                             for k in ("scheduled", "queued", "overdue")}
            item["pages"] = [{"name": p["name"],
                              "token_status": p["token_status"]}
                             for p in pages]
            if last_error is None:
                del item["failures"]["last_error"]
            for gone in ("quota", "token_status"):
                del item[gone]
            for key in ("last_run_at", "last_run_status",
                        "next_scheduled_post_at", "next_posting_slot_at"):
                if item[key] is None:
                    del item[key]
        items.append(item)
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
