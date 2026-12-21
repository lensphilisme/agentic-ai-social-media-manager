from __future__ import annotations

from fastapi import HTTPException, Request, APIRouter
from backend.errors import safe_error_message
from pydantic import Field
from backend.validation import StrictBaseModel

from backend.db.session import SessionLocal
from backend.models.agent import Agent
from backend.models.orchestrator_run import OrchestratorRun
from backend.orchestrator.approval import (
    get_global_require_human_approval,
    set_global_require_human_approval,
)
from backend.orchestrator.graph_v2 import resume_run_v2, run_cycle_v2
from backend.security.auth import require_user, require_admin
from backend.security.roles import effective_owner_id

from backend.workers.tasks import orchestrator_tick
from backend.dev.heartbeat import snapshot

router = APIRouter()


class RunRequest(StrictBaseModel):
    agent_id: int
    draft_text: str | None = Field(default=None, max_length=63206)
    # Test/dev only: skip the human gate for this one run.
    auto_approve: bool = False
    # None = read the effective setting; True/False = explicit override for this run.
    require_approval: bool | None = None
    # P3 fix (b): per-run niche override for the judge's payoff threshold
    # (e.g. "documentary" → 180s). None = agent's stored niche, then default.
    niche: str | None = Field(default=None, max_length=255)


class DecisionRequest(StrictBaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")


class OrchestratorSettingsRequest(StrictBaseModel):
    require_human_approval: bool


def _owned_run(thread_id: str, user_id: int) -> OrchestratorRun:
    with SessionLocal() as db:
        run = db.query(OrchestratorRun).filter(OrchestratorRun.thread_id == thread_id).one_or_none()
        if not run or run.user_id != user_id:
            raise HTTPException(status_code=404, detail="Orchestrator run not found")
        db.expunge(run)
    return run


def _run_payload(run: OrchestratorRun) -> dict:
    return {
        "run_id": run.id,
        "thread_id": run.thread_id,
        "agent_id": run.agent_id,
        "status": run.status,
        "judge_score": run.judge_score,
        "state": run.state_json or {},
        "error": run.error,
    }


def _resume(thread_id: str, user_id: int, decision: str) -> dict:
    _owned_run(thread_id, user_id)
    try:
        result = resume_run_v2(thread_id, decision)
    except ValueError as exc:
        # Not awaiting approval (e.g. autonomous mode) -> 409.
        raise HTTPException(status_code=409, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
    return {"thread_id": result["thread_id"], "run_id": result["run_id"], "status": result["status"]}


@router.post("/tick")
def tick(request: Request) -> dict:
    job = orchestrator_tick.delay(user_id=effective_owner_id(request))
    return {"ok": True, "job_id": job.id}


@router.get("/status")
def status(request: Request) -> dict:
    """
    Local-dev visibility endpoint.

    Shows last start/finish/ok/error for orchestrator + scheduler + comment pipeline,
    as recorded in-process.
    """
    require_admin(request)
    return {"ok": True, "heartbeats": snapshot()}


# ---------------------------------------------------------------- v2 (Phase 1)
# The approval gate defaults to AUTONOMOUS (see backend/orchestrator/approval.py):
# runs do not pause unless the global flag or the agent's guardrails require it.
# Approve/reject on a run that is not awaiting approval returns 409.


@router.post("/run-v2")
def run_v2(payload: RunRequest, request: Request) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    with SessionLocal() as db:
        agent = db.get(Agent, payload.agent_id)
        if not agent or agent.user_id != owner_id:
            raise HTTPException(status_code=404, detail="Agent not found")
    try:
        result = run_cycle_v2(
            payload.agent_id,
            owner_id,
            draft_text=payload.draft_text,
            auto_approve=payload.auto_approve,
            require_approval=payload.require_approval,
            niche=payload.niche,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
    return {
        "thread_id": result["thread_id"],
        "run_id": result["run_id"],
        "status": result["status"],
        "state": result["state"],
    }


@router.get("/settings")
def get_orchestrator_settings(request: Request) -> dict:
    require_admin(request)
    return {"require_human_approval": get_global_require_human_approval()}


@router.post("/settings")
def update_orchestrator_settings(payload: OrchestratorSettingsRequest, request: Request) -> dict:
    require_admin(request)
    value = set_global_require_human_approval(payload.require_human_approval)
    return {"require_human_approval": value}


@router.get("/runs")
def list_runs(request: Request) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    with SessionLocal() as db:
        runs = (
            db.query(OrchestratorRun)
            .filter(OrchestratorRun.user_id == owner_id)
            .order_by(OrchestratorRun.id.desc())
            .limit(100)
            .all()
        )
        items = [_run_payload(r) for r in runs]
    return {"items": items}


@router.get("/runs/{thread_id}")
def get_run(thread_id: str, request: Request) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    return _run_payload(_owned_run(thread_id, owner_id))


@router.post("/runs/{thread_id}/approve")
def approve_run(thread_id: str, payload: DecisionRequest | None = None, request: Request = None) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    if payload is not None and payload.decision != "approved":
        raise HTTPException(status_code=422, detail="decision must be 'approved' for /approve")
    return _resume(thread_id, owner_id, "approved")


@router.post("/runs/{thread_id}/reject")
def reject_run(thread_id: str, payload: DecisionRequest | None = None, request: Request = None) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    if payload is not None and payload.decision != "rejected":
        raise HTTPException(status_code=422, detail="decision must be 'rejected' for /reject")
    return _resume(thread_id, owner_id, "rejected")
