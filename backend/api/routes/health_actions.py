"""Wave 28 dashboard/agent-health speed actions.

Two bulk endpoints so the dashboard and agent list stop being
link-only / one-card-at-a-time:

- ``POST /agents/bulk`` — pause / start / clone many owned agents in
  one call, per-item results (one bad agent never rolls back the
  rest). Start re-checks exactly what the single-agent PATCH checks
  (usable Facebook Page, daily text limit, configured AI provider),
  reported per item instead of failing the batch. Clones start
  paused via the existing clone helper.
- ``POST /operations/alerts/acknowledge-all`` — acknowledge a batch
  of alert ids the client already fetched (dashboard "dismiss these
  alerts"). Ids are re-validated against the caller's live alert
  sources, so a foreign/stale id is reported, never stored blind.

Both are owner-scoped through the session like their single-item
counterparts; foreign ids read exactly like missing ones.
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import Field
from sqlalchemy import select, union_all
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.db.session import get_db
from backend.models.agent import Agent
from backend.models.operations import AlertAcknowledgement
from backend.models.user import User
from backend.page_selection import selected_pages
from backend.security.auth import require_user
from backend.security.roles import effective_owner_id
from backend.validation import StrictBaseModel

agents_router = APIRouter()
operations_router = APIRouter()

MAX_BULK_AGENTS = 50
MAX_BULK_ALERTS = 100


class AgentBulkRequest(StrictBaseModel):
    action: Literal["pause", "start", "clone"]
    agent_ids: list[int] = Field(min_length=1, max_length=MAX_BULK_AGENTS)


class AcknowledgeAllRequest(StrictBaseModel):
    alert_ids: list[str] = Field(min_length=1, max_length=MAX_BULK_ALERTS)


def _start_blocker(db: Session, agent: Agent) -> str | None:
    """Same gate as PATCH status=active, as a per-item message."""
    owner = db.get(User, agent.user_id)
    usable = [p for p in selected_pages(db, agent)
              if p.platform == "facebook" and not p.credential_issue_at]
    if not owner or owner.daily_text_limit <= 0 or not usable:
        return ("Complete Page connection and daily generation limits "
                "before starting")
    from backend.user_ai import provider_configured

    if not provider_configured(db, agent.user_id):
        return ("Configure a text generation provider before starting "
                "the agent (Account -> AI provider)")
    return None


@agents_router.post("/bulk")
def bulk_agents(payload: AgentBulkRequest, request: Request,
                db: Session = Depends(get_db)) -> dict:
    owner_id = effective_owner_id(request, require_user(request).id)
    # Dedupe, keep the caller's order (clone naming follows it).
    ids = list(dict.fromkeys(int(i) for i in payload.agent_ids))
    results: list[dict] = []
    for agent_id in ids:
        agent = db.get(Agent, agent_id)
        if agent is None or agent.user_id != owner_id:
            results.append({"id": agent_id, "ok": False,
                            "error": "Agent not found"})
            continue
        try:
            if payload.action == "clone":
                from backend.agent_clone import clone_agent

                clone = clone_agent(db, agent)
                db.commit()
                results.append({"id": agent_id, "ok": True,
                                "new_id": clone.id, "name": clone.name,
                                "status": clone.status})
                continue
            if payload.action == "start" and agent.status != "active":
                blocker = _start_blocker(db, agent)
                if blocker:
                    results.append({"id": agent_id, "ok": False,
                                    "name": agent.name, "error": blocker})
                    continue
            agent.status = "active" if payload.action == "start" else "paused"
            db.commit()
            results.append({"id": agent_id, "ok": True, "name": agent.name,
                            "status": agent.status})
        except Exception:  # per-item isolation: never lose the batch
            db.rollback()
            results.append({"id": agent_id, "ok": False, "name": agent.name,
                            "error": "That agent could not be updated. Try again."})
    ok = sum(1 for r in results if r["ok"])
    return {"ok": ok == len(results), "action": payload.action,
            "succeeded": ok, "failed": len(results) - ok,
            "results": results}


@operations_router.post("/alerts/acknowledge-all")
def acknowledge_all(payload: AcknowledgeAllRequest, request: Request,
                    db: Session = Depends(get_db)) -> dict:
    from backend.api.routes.operations import _alert_sources

    owner_id = effective_owner_id(request, require_user(request).id)
    ids = [i for i in dict.fromkeys(payload.alert_ids) if i and len(i) <= 160]
    events = union_all(*_alert_sources(owner_id)).subquery()
    live = set(db.execute(
        select(events.c.id).where(events.c.id.in_(ids))).scalars()) if ids else set()
    already = set(db.execute(
        select(AlertAcknowledgement.alert_key).where(
            AlertAcknowledgement.user_id == owner_id,
            AlertAcknowledgement.alert_key.in_(ids))).scalars()) if ids else set()
    acknowledged = 0
    for alert_id in ids:
        if alert_id not in live or alert_id in already:
            continue
        db.add(AlertAcknowledgement(user_id=owner_id, alert_key=alert_id))
        acknowledged += 1
    if acknowledged:
        try:
            db.commit()
        except IntegrityError:
            # A concurrent acknowledge won some rows; they are done either way.
            db.rollback()
            acknowledged = 0
    return {"ok": True, "acknowledged": acknowledged,
            "already_acknowledged": len(already & live),
            "not_found": [i for i in ids if i not in live]}
