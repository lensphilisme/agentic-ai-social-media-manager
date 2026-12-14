"""Free-cron tick: autonomous agents without a paid worker/beat.

Production runs as a single free Render web service (no Celery worker,
no beat), so nothing fires the orchestrator/scheduler on its own. An
external free cron (GitHub Actions schedule, cron-job.org, ...) POSTs
here every ~5 minutes with the ``X-Cron-Secret`` header; the tick runs
the same work beat would, eagerly in-process.

Auth is the shared secret only (env ``CRON_SECRET``) — no user session,
and this route is exempt from the gateway HMAC in ``backend/api/main.py``
(the secret is its auth). Unset secret -> 503, never open. Safe to call
repeatedly: queue filling is buffer-capped with generation keys/leases,
publishing claims due posts, and an in-process lock makes overlapping
ticks skip instead of stacking.
"""
from __future__ import annotations

import hmac
import logging
import threading
import time

from fastapi import APIRouter, HTTPException, Request

from config.settings import settings

logger = logging.getLogger(__name__)

router = APIRouter()

_tick_lock = threading.Lock()


def _active_agent_ids() -> list[int]:
    from backend.db.session import SessionLocal
    from backend.models.agent import Agent

    db = SessionLocal()
    try:
        return [
            a.id
            for a in db.query(Agent)
            .filter(Agent.status == "active")
            .order_by(Agent.id)
            .all()
        ]
    finally:
        db.close()


def _summarize(result: object) -> object:
    """Keep tick results small/JSON-safe (agent cycles return big state)."""
    if isinstance(result, dict):
        return {
            k: _summarize(v)
            for k, v in result.items()
            if k not in {"state", "group_id"}
        }
    if isinstance(result, (list, tuple)):
        return [_summarize(v) for v in result]
    if isinstance(result, (str, int, float, bool)) or result is None:
        return result
    return str(result)


def _run_step(name: str, fn, results: dict) -> None:
    try:
        results[name] = _summarize(fn())
    except Exception as exc:  # one failing step must not kill the tick
        logger.exception("cron tick step %s failed", name)
        results[name] = {"ok": False, "error": str(exc)}


def _run_tick_work() -> dict:
    """The work beat would do, composed from the same task functions.

    Mirrors ``build_beat_schedule``: publish-due + job recovery always;
    with the orchestrator enabled also scheduler (RSS + batch-create
    scheduled queue + publish due), per-agent cycles, per-agent
    engagement, and analytics. With it disabled, scheduler only (the
    separate comment/engagement/analytics/agent-engine cadences are
    not replicated here).
    """
    from backend.workers import tasks
    from backend.workers.jobs import recover as jobs_recover

    results: dict = {}
    _run_step("jobs_recover", jobs_recover, results)
    _run_step("publish_due", tasks.post_scheduler_worker_tick, results)
    _run_step("scheduler", tasks.scheduler_tick, results)
    if settings.orchestrator_enabled:
        agent_ids = _active_agent_ids()
        results["agent_count"] = len(agent_ids)
        cycles = {}
        for agent_id in agent_ids:
            _run_step(
                f"agent_{agent_id}",
                lambda aid=agent_id: tasks.run_agent_cycle(aid),
                cycles,
            )
        results["agent_cycles"] = cycles
        engagement = {}
        for agent_id in agent_ids:
            _run_step(
                f"agent_{agent_id}",
                lambda aid=agent_id: tasks.engagement_run_for_agent(aid),
                engagement,
            )
        results["engagement"] = engagement
        _run_step("analytics", tasks.analytics_tick, results)
    return results


@router.post("/internal/cron/tick")
def cron_tick(request: Request) -> dict:
    secret = settings.cron_secret
    if not secret:
        raise HTTPException(status_code=503, detail="cron tick not configured")
    provided = request.headers.get("x-cron-secret") or ""
    if not hmac.compare_digest(provided, secret):
        raise HTTPException(status_code=401, detail="invalid cron secret")
    if not _tick_lock.acquire(blocking=False):
        return {"ok": True, "skipped": "already_running"}
    started = time.monotonic()
    try:
        results = _run_tick_work()
    finally:
        _tick_lock.release()
    return {
        "ok": True,
        "orchestrator_enabled": settings.orchestrator_enabled,
        "duration_s": round(time.monotonic() - started, 3),
        "results": results,
    }
