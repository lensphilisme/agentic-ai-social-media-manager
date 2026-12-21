"""Free-cron tick: autonomous agents without a paid worker/beat.

Production runs as a single free Render web service (no Celery worker,
no beat), so nothing fires the orchestrator/scheduler on its own. An
external free cron (GitHub Actions schedule, cron-job.org, ...) POSTs
here every ~5 minutes with the ``X-Cron-Secret`` header; the tick runs
the same work beat would, eagerly in-process.

Auth is the shared secret only (env ``CRON_SECRET``) — no user session,
and this route is exempt from the gateway HMAC in ``backend/api/main.py``
(the secret is its auth). Unset secret -> 503, never open.

Stall-proofing (a due post must never wait behind slow generation):
- Publish-due runs FIRST, in its own thread with its own deadline
  (``CRON_PUBLISH_DEADLINE_S``), and again after each generation
  phase. Publishing claims are CAS, so overlapping publish phases
  cannot double-send.
- The rest of the tick has a time budget (``CRON_TICK_BUDGET_S``):
  optional steps (recovery, scheduler, agent cycles, engagement,
  analytics) are not started once it is exhausted. One in-flight
  generation can overrun the budget — that is exactly why publish
  is separate.
- Generation starts are capped per tick across scheduler + agent
  cycles (``CRON_TICK_MAX_GENERATION_SLOTS``); the rest defer.
- Overlapping ticks do not stack generation, but they DO still run
  the publish-due phase: a tick that arrives while a previous tick
  is stuck in a 240s gateway generation publishes due posts instead
  of skipping everything.
- Mutual exclusion is a Postgres advisory lock when the database is
  Postgres (multi-instance safe), with the in-process lock as the
  always-on fallback (SQLite/local, or advisory lock unavailable).
"""
from __future__ import annotations

import hmac
import logging
import threading
import time

from fastapi import APIRouter, HTTPException, Request

from backend.errors import safe_error_message
from config.settings import settings

logger = logging.getLogger(__name__)

router = APIRouter()

_tick_lock = threading.Lock()
_publish_lock = threading.Lock()

# Stable advisory-lock keys (arbitrary, namespaced by value).
_TICK_LOCK_KEY = 727001
_PUBLISH_LOCK_KEY = 727002


class _AdvisoryLock:
    """Postgres session advisory lock, held on a dedicated connection.

    ``acquire`` returns "acquired", "contended" (another instance
    holds it), or "fallback" (not Postgres / lock unavailable: the
    in-process lock is the only guard, which is correct for the
    single-instance free deployment and local SQLite).
    """

    def __init__(self, key: int) -> None:
        self._key = key
        self._conn = None

    def acquire(self) -> str:
        try:
            from sqlalchemy import text

            from backend.db.session import engine

            if engine.dialect.name != "postgresql":
                return "fallback"
            conn = engine.connect()
            try:
                got = conn.execute(
                    text("SELECT pg_try_advisory_lock(:k)"), {"k": self._key}
                ).scalar()
                conn.commit()
            except Exception:
                conn.close()
                raise
            if not got:
                conn.close()
                return "contended"
            self._conn = conn
            return "acquired"
        except Exception:
            logger.warning(
                "cron advisory lock %s unavailable; in-process lock only",
                self._key, exc_info=True,
            )
            return "fallback"

    def release(self) -> None:
        conn, self._conn = self._conn, None
        if conn is None:
            return
        try:
            from sqlalchemy import text

            conn.execute(
                text("SELECT pg_advisory_unlock(:k)"), {"k": self._key}
            )
            conn.commit()
        except Exception:
            logger.warning("cron advisory unlock %s failed", self._key, exc_info=True)
        finally:
            conn.close()


def _active_agent_ids() -> list[int]:
    from backend.db.session import SessionLocal
    from backend.models.agent import Agent

    db = SessionLocal()
    try:
        # Wave 44: ids only — full Agent rows (instructions, hashtag
        # banks, schedules) were transferred to read one integer each.
        return [
            int(row[0])
            for row in db.query(Agent.id)
            .filter(Agent.status == "active")
            .order_by(Agent.id)
            .all()
        ]
    finally:
        db.close()


def _rotate_agent_ids(agent_ids: list[int]) -> list[int]:
    """Rotate the per-tick agent order by 5-minute wall-clock bucket.

    Wave 83: cycles/engagement always ran in agent-id order, so a
    tick whose budget died inside the first agents deferred the SAME
    later agents every tick -- permanent starvation for agent cycles
    and engagement (the scheduler phase still fed their queues).
    Stateless rotation (restart-safe, no DB row) moves the starting
    agent each cadence bucket, so over an hour every agent leads
    some ticks. Bucket drift may repeat/skip a lead occasionally;
    it can never pin one forever.
    """
    if len(agent_ids) < 2:
        return list(agent_ids)
    offset = (int(time.time()) // 300) % len(agent_ids)
    return list(agent_ids[offset:]) + list(agent_ids[:offset])


def _summarize(result: object, _depth: int = 0) -> object:
    """Keep tick results small/JSON-safe (agent cycles return big state).

    Wave 14 bounds: depth/list/dict/string caps — a step returning a
    huge nested structure (or a self-referential one) must not blow
    up the tick response or recurse forever; truncation is marked.
    """
    if _depth > 6:
        return "<truncated>"
    if isinstance(result, dict):
        items = [(k, v) for k, v in result.items()
                 if k not in {"state", "group_id"}]
        out = {k: _summarize(v, _depth + 1) for k, v in items[:100]}
        if len(items) > 100:
            out["_truncated_keys"] = len(items) - 100
        return out
    if isinstance(result, (list, tuple)):
        out = [_summarize(v, _depth + 1) for v in result[:50]]
        if len(result) > 50:
            out.append(f"<{len(result) - 50} more truncated>")
        return out
    if isinstance(result, str):
        return result if len(result) <= 500 else result[:500] + "<truncated>"
    if isinstance(result, (int, float, bool)) or result is None:
        return result
    return str(result)[:500]


def _run_step(name: str, fn, results: dict, timings: dict | None = None):
    """Run one step, record its summary, return the raw result.

    Wave 44: per-phase wall time lands in ``timings`` (when given) so
    a tick that exhausts its budget says WHICH phase ate it, instead
    of only reporting that later phases were skipped.
    """
    started = time.monotonic()
    try:
        raw = fn()
        results[name] = _summarize(raw)
        return raw
    except Exception as exc:  # one failing step must not kill the tick
        logger.exception("cron tick step %s failed", name)
        results[name] = {"ok": False, "error": safe_error_message(exc, f"Cron step {name} failed.")}
        return None
    finally:
        if timings is not None:
            timings[name] = round((time.monotonic() - started) * 1000, 1)


def _run_optional(name: str, fn, results: dict, deadline: float,
                  timings: dict | None = None):
    """Optional work: never started once the tick budget is spent."""
    if time.monotonic() >= deadline:
        results[name] = {"skipped": "budget_exhausted"}
        if timings is not None:
            timings[name] = 0.0
        return None
    return _run_step(name, fn, results, timings)


def _publish_due_phase() -> dict:
    """Publish due posts now, bounded by its own deadline.

    Runs in a daemon thread so a slow publish (network) cannot hold
    the tick hostage, and is gated by its own lock (not the tick
    lock) so an overlapping tick can publish while generation from
    the previous tick is still running. If the deadline passes the
    thread keeps publishing in the background and holds the publish
    lock until done; CAS post claims prevent double-sends.
    """
    if not _publish_lock.acquire(blocking=False):
        return {"skipped": "publish_already_running"}
    advisory = _AdvisoryLock(_PUBLISH_LOCK_KEY)
    if advisory.acquire() == "contended":
        _publish_lock.release()
        return {"skipped": "publish_already_running"}

    outcome: dict = {}

    def work() -> None:
        try:
            from backend.workers import tasks

            outcome["result"] = _summarize(tasks.post_scheduler_worker_tick())
        except Exception as exc:
            logger.exception("cron publish-due phase failed")
            outcome["result"] = {"ok": False, "error": safe_error_message(exc, "Publish-due phase failed.")}
        finally:
            advisory.release()
            _publish_lock.release()

    thread = threading.Thread(target=work, name="cron-publish-due", daemon=True)
    try:
        thread.start()
    except Exception as exc:  # never leak the locks: publish would wedge forever
        logger.exception("cron publish-due thread failed to start")
        advisory.release()
        _publish_lock.release()
        return {"ok": False, "error": safe_error_message(exc, "Publish-due phase failed to start.")}
    thread.join(timeout=max(1, int(settings.cron_publish_deadline_s)))
    if thread.is_alive():
        return {
            "ok": False,
            "error": "publish_deadline_exceeded",
            "still_running": True,
        }
    return outcome.get("result", {"ok": False, "error": "publish produced no result"})


def _generation_slots_used(raw: object) -> int:
    """Slots a scheduler/agent-cycle result reports having started."""
    if not isinstance(raw, dict):
        return 0
    # Wave 22 soak: a buggy/negative/huge reported count must never
    # widen the per-tick cap (remaining = cap - used) or go negative.
    ensured = raw.get("ensured")
    if isinstance(ensured, dict) and isinstance(ensured.get("generation_slots_used"), int) \
            and not isinstance(ensured.get("generation_slots_used"), bool):
        return max(0, min(10_000, ensured["generation_slots_used"]))
    state = raw.get("state")
    if isinstance(state, dict):
        generation = state.get("generation")
        if isinstance(generation, dict) and isinstance(
            generation.get("generation_slots_used"), int
        ) and not isinstance(generation.get("generation_slots_used"), bool):
            return max(0, min(10_000, generation["generation_slots_used"]))
    return 0


def _renders_used(raw: object) -> int:
    """Motion/video renders a scheduler/agent-cycle result started."""
    if not isinstance(raw, dict):
        return 0
    ensured = raw.get("ensured")
    if isinstance(ensured, dict) and isinstance(ensured.get("renders_used"), int) \
            and not isinstance(ensured.get("renders_used"), bool):
        return max(0, min(10_000, ensured["renders_used"]))
    state = raw.get("state")
    if isinstance(state, dict):
        generation = state.get("generation")
        if isinstance(generation, dict) and isinstance(
            generation.get("renders_used"), int
        ) and not isinstance(generation.get("renders_used"), bool):
            return max(0, min(10_000, generation["renders_used"]))
    return 0


def _run_tick_work() -> dict:
    """The work beat would do, composed from the same task functions.

    Order is the fix: publish-due first (own deadline), then bounded
    optional work, publishing again after generation phases. With
    the orchestrator enabled also per-agent cycles, per-agent
    engagement, and analytics; with it disabled, scheduler only (the
    separate comment/engagement/analytics/agent-engine cadences are
    not replicated here).
    """
    from backend.workers import tasks
    from backend.workers.jobs import recover as jobs_recover

    budget_s = max(1, int(settings.cron_tick_budget_s))
    slot_cap = max(0, int(settings.cron_tick_max_generation_slots))
    deadline = time.monotonic() + budget_s
    results: dict = {"budget_s": budget_s, "generation_slots_cap": slot_cap}
    timings: dict = {}
    results["phase_ms"] = timings

    publish_busy = {"value": False}

    def publish_phase(name: str) -> None:
        # A publish phase that just reported still-running holds the
        # publish lock; immediately re-entering only reports the same
        # skip. Record it directly once — the NEXT phase retries for
        # real, since the background publish may have finished by then.
        if publish_busy["value"]:
            publish_busy["value"] = False
            results[name] = {"skipped": "publish_already_running"}
            timings[name] = 0.0
            return
        started = time.monotonic()
        results[name] = _publish_due_phase()
        timings[name] = round((time.monotonic() - started) * 1000, 1)
        outcome = results[name] if isinstance(results[name], dict) else {}
        publish_busy["value"] = bool(
            outcome.get("still_running")
            or outcome.get("skipped") == "publish_already_running")

    # 1) Due posts first -- never behind recovery/RSS/generation.
    publish_phase("publish_due")

    # 2) Bounded optional work.
    _run_optional("jobs_recover", jobs_recover, results, deadline, timings)
    # Item 4: bounded carousel orphan-draft cleanup (dry-run count logged).
    # Import inside the step: a broken optional module must not kill the tick.
    def _carousel_cleanup():
        from backend.manual.carousel_cleanup import cleanup_orphan_carousel_drafts_tick

        return cleanup_orphan_carousel_drafts_tick()

    _run_optional("carousel_orphan_cleanup", _carousel_cleanup, results, deadline, timings)
    scheduler_raw = _run_optional(
        "scheduler",
        lambda: tasks.scheduler_tick(
            max_generation_slots=slot_cap,
            deadline_monotonic=deadline,
            publish_first=False,  # just published above
            # One motion/video render per tick across all phases
            # (motion_video.MAX_RENDERS_PER_TICK); agent cycles below
            # only get what the scheduler did not use.
            max_renders=1,
        ),
        results,
        deadline,
        timings,
    )
    # Cumulative accounting is capped at the tick caps themselves:
    # an over-reporting phase reads as "cap exhausted", never as
    # negative remaining budget for later phases.
    slots_used = min(slot_cap, _generation_slots_used(scheduler_raw))
    renders_used = min(1, _renders_used(scheduler_raw))

    # 3) Posts that became due while the scheduler generated.
    publish_phase("publish_due_after_scheduler")

    if settings.orchestrator_enabled:
        # Slow/deadlocked DB here must not kill the tick: publish already
        # ran, and analytics below is independent of the agent list.
        agent_ids = _rotate_agent_ids(
            _run_step("active_agents", _active_agent_ids, results, timings) or [])
        results["agent_count"] = len(agent_ids)
        cycles: dict = {}
        for agent_id in agent_ids:
            remaining = max(0, slot_cap - slots_used)
            renders_remaining = max(0, 1 - renders_used)
            raw = _run_optional(
                f"agent_{agent_id}",
                lambda aid=agent_id, rem=remaining, rrem=renders_remaining: tasks.run_agent_cycle(
                    aid, max_generation_slots=rem, deadline_monotonic=deadline,
                    max_renders=rrem,
                ),
                cycles,
                deadline,
                timings.setdefault("agent_cycles", {}),
            )
            slots_used = min(slot_cap, slots_used + _generation_slots_used(raw))
            renders_used = min(1, renders_used + _renders_used(raw))
        results["agent_cycles"] = cycles
        results["agent_cycles_deferred"] = sum(
            1 for v in cycles.values()
            if isinstance(v, dict) and v.get("skipped") == "budget_exhausted")
        if agent_ids:
            publish_phase("publish_due_after_agents")
        engagement: dict = {}
        for agent_id in agent_ids:
            _run_optional(
                f"agent_{agent_id}",
                lambda aid=agent_id: tasks.engagement_run_for_agent(aid),
                engagement,
                deadline,
                timings.setdefault("engagement", {}),
            )
        results["engagement"] = engagement
        results["engagement_deferred"] = sum(
            1 for v in engagement.values()
            if isinstance(v, dict) and v.get("skipped") == "budget_exhausted")
        _run_optional("analytics", tasks.analytics_tick, results, deadline, timings)
    def _webhook_deliveries():
        from backend.db.session import SessionLocal
        from backend.external_access import process_due_deliveries

        with SessionLocal() as db:
            return process_due_deliveries(db, limit=20)

    _run_optional("webhook_deliveries", _webhook_deliveries, results, deadline, timings)
    results["budget_remaining_s"] = round(max(0.0, deadline - time.monotonic()), 3)
    results["generation_slots_used"] = slots_used
    results["renders_used"] = renders_used
    return results


@router.post("/internal/cron/tick")
def cron_tick(request: Request) -> dict:
    secret = settings.cron_secret or ""
    if not secret:
        raise HTTPException(status_code=503, detail="cron tick not configured")
    provided = request.headers.get("x-cron-secret") or ""
    if not hmac.compare_digest(provided, secret):
        raise HTTPException(status_code=401, detail="invalid cron secret")
    started = time.monotonic()
    if not _tick_lock.acquire(blocking=False):
        # A previous tick is still running (e.g. stuck in a slow
        # gateway generation): do not stack another generation
        # phase, but DO publish due posts -- they must not wait.
        return {
            "ok": True,
            "skipped": "already_running",
            "publish_due": _publish_due_phase(),
            "duration_s": round(time.monotonic() - started, 3),
        }
    advisory = _AdvisoryLock(_TICK_LOCK_KEY)
    try:
        if advisory.acquire() == "contended":
            return {
                "ok": True,
                "skipped": "already_running",
                "publish_due": _publish_due_phase(),
                "duration_s": round(time.monotonic() - started, 3),
            }
        try:
            results = _run_tick_work()
        except Exception as exc:  # partial tick: report, never 500 the cron caller
            logger.exception("cron tick failed")
            results = {"ok": False, "error": safe_error_message(exc, "Cron tick failed.")}
    finally:
        advisory.release()
        _tick_lock.release()
    return {
        "ok": True,
        "orchestrator_enabled": settings.orchestrator_enabled,
        "duration_s": round(time.monotonic() - started, 3),
        "results": results,
    }
