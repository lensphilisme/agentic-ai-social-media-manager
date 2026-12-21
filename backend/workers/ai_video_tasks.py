"""Celery task for background AI-video jobs (proposal 1).

One job = one row in ``ai_video_jobs`` (``backend/models/ai_video_job.py``),
one render through the SAME pipeline as the synchronous Studio path
(``backend/manual/video_service.py:generate_ai_video``): judge gate
first — a failing script raises before any paid provider call — then
provider generation via the registry, chaining, narration, caption
burn-in, and draft-Post stamping. The task only owns the job row's
lifecycle (pending -> running -> done/failed) and never retries
automatically: a failed generation stays failed with its error on the
row, and the user re-enqueues from the Studio.

In no-Docker dev mode (``CELERY_ALWAYS_EAGER=true``) the task runs
inline on enqueue, so the enqueue response already carries a finished
job; in real Celery mode the Studio polls ``GET
/manual/ai-video/jobs/{job_id}`` for the same row.
"""
from __future__ import annotations

import json

from backend.workers.celery_app import celery_app
from backend.errors import safe_error_message


def _load_job(db, job_id: int):
    from backend.models.ai_video_job import AiVideoJob

    job = db.get(AiVideoJob, job_id)
    if job is None:
        raise ValueError(f"AiVideoJob {job_id} not found")
    return job


def run_ai_video_job(job_id: int) -> dict:
    """Run one background AI-video job to done/failed. Returns a summary.

    Imported lazily inside the Celery task so the module can be
    imported without a database; the task wrapper below is the Celery
    entry point.
    """
    from backend.db.session import SessionLocal
    from backend.manual.video_service import generate_ai_video
    from backend.models.agent import Agent

    with SessionLocal() as db:
        job = None
        claimed = False
        try:
            job = _load_job(db, job_id)
            # CAS claim (wave 14): acks_late + reject_on_worker_lost
            # can redeliver, and enqueue/resume both dispatch — a
            # duplicate delivery used to re-render (double provider
            # spend) and overwrite a done/failed row. Only the
            # pending->running winner renders; everyone else skips.
            from backend.models.ai_video_job import AiVideoJob

            won = (db.query(AiVideoJob)
                   .filter(AiVideoJob.id == job_id,
                           AiVideoJob.status == "pending")
                   .update({AiVideoJob.status: "running",
                            AiVideoJob.progress: 10,
                            AiVideoJob.error: None},
                           synchronize_session=False))
            db.commit()
            if not won:
                db.expire(job)
                return {"ok": True, "job_id": job_id, "status": job.status,
                        "skipped": True}
            claimed = True
            db.expire(job)
            request = json.loads(job.request_json or "{}")
            agent = db.get(Agent, job.agent_id) if job.agent_id else None
            if agent is None:
                raise ValueError(f"Agent {job.agent_id} not found for AiVideoJob {job_id}")
            job.progress = 50
            db.commit()
            # Heartbeat: a live render touches updated_at every 30s so
            # stale-job recovery (10 min silence = dead) never kills a
            # legit long render, and a crashed/OOM-killed one is
            # detected at poll/enqueue instead of blocking forever.
            import threading as _threading
            _stop = _threading.Event()
            def _heartbeat():
                from backend.db.session import SessionLocal as _SL
                from backend.models.ai_video_job import AiVideoJob as _Job
                from datetime import datetime as _dt, timezone as _tz
                while not _stop.wait(30):
                    try:
                        with _SL() as _db:
                            _db.query(_Job).filter(
                                _Job.id == job_id,
                                _Job.status == "running",
                            ).update({_Job.updated_at: _dt.now(_tz.utc)},
                                     synchronize_session=False)
                            _db.commit()
                    except Exception as _exc:  # never silent: a dead
                        # heartbeat makes a live render look crashed
                        import logging as _logging
                        _logging.getLogger(__name__).warning(
                            "ai-video heartbeat failed job=%s: %s", job_id, _exc)
            # SQLite (dev/tests) shares one connection across sessions;
            # a heartbeat thread racing it corrupts/closes the DB.
            # Postgres (production) gets the heartbeat.
            from config.settings import settings as _cfg
            _hb = None
            if not str(_cfg.database_url or "").startswith("sqlite"):
                _hb = _threading.Thread(
                    target=_heartbeat, daemon=True,
                    name=f"ai-video-heartbeat-{job_id}")
                _hb.start()
            try:
                result = generate_ai_video(
                    agent=agent,
                    prompt=request.get("prompt") or job.prompt,
                    source_text=request.get("source_text"),
                    template_key=request.get("template_key"),
                    captions_mode=request.get("captions_mode", job.captions_mode),
                    render_style="ai",
                    page_id=request.get("page_id"),
                    ab_test_id=request.get("ab_test_id"),
                    db=db,
                    video_template=request.get("video_template") or job.video_template,
                    provider_name=job.provider,
                )
            finally:
                _stop.set()
                if _hb is not None:
                    _hb.join(timeout=2)
            # Guarded completion: if stale-recovery already failed
            # this row (and refunded quota) while we rendered, do
            # not resurrect it to done.
            from backend.models.ai_video_job import AiVideoJob as _Job

            finished = (db.query(_Job)
                        .filter(_Job.id == job_id, _Job.status == "running")
                        .update({_Job.status: "done", _Job.progress: 100},
                                synchronize_session=False))
            if not finished:
                db.rollback()
                db.expire(job)
                return {"ok": False, "job_id": job_id,
                        "status": job.status, "skipped": True}
            db.expire(job)
            job.progress = 100
            # Durable /media-files/ path when the render was stamped
            # onto a draft (Studio preview can play it, and it survives
            # redeploys); the local artefact path only when unstamped.
            job.video_path = result.get("media_url") or result.get("video_path")
            job.post_id = result.get("post_id")
            job.estimated_cost_usd = result.get("estimated_cost_usd")
            job.result_json = json.dumps(result, default=str)
            db.commit()
            return {
                "ok": True,
                "job_id": job.id,
                "status": job.status,
                "video_path": job.video_path,
                "post_id": job.post_id,
                "estimated_cost_usd": job.estimated_cost_usd,
            }
        except Exception as exc:  # noqa: BLE001 - failure is recorded on the row
            error = safe_error_message(exc, "Video generation failed. Try again.")
            if job is not None and claimed:
                # Only the claim winner may fail the row, and only
                # while it is still running (stale-recovery may
                # already have finalized + refunded it).
                from backend.models.ai_video_job import AiVideoJob as _Job

                db.rollback()
                db.query(_Job).filter(
                    _Job.id == job_id, _Job.status == "running").update(
                    {_Job.status: "failed", _Job.error: error},
                    synchronize_session=False)
                db.commit()
            return {"ok": False, "job_id": job_id, "status": "failed",
                    "error": error}


@celery_app.task(name="ai_video.run", acks_late=True, reject_on_worker_lost=True, soft_time_limit=1800, time_limit=1860)
def ai_video_task(job_id: int) -> dict:
    return run_ai_video_job(job_id)
