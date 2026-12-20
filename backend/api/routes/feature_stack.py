"""Feature-stack routes: team roles, competitor tracking, DM automation.

Mounted at /team, /competitors, /dm-automation. Role enforcement for
mutating routes is the router-level guard in backend/security/roles.py;
these handlers additionally check the specific permission they need.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field
from backend.validation import StrictBaseModel
from sqlalchemy.orm import Session

from backend.db.session import get_db
from backend.models.agent import Agent
from backend.models.feature_stack import (
    CompetitorPage, CompetitorSnapshot, DmSendAttempt, TeamInvite, TeamMember,
)
from backend.models.page import Page
from backend.models.user import User
from backend.security.auth import require_user
from backend.security.roles import (
    INVITABLE_ROLES, can, permissions_for, resolve_workspace, role_for,
)

team_router = APIRouter()
competitors_router = APIRouter()
dm_router = APIRouter()

INVITE_TTL_DAYS = 7


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


# ---------------------------------------------------------------------------
# Team
# ---------------------------------------------------------------------------

class InviteRequest(StrictBaseModel):
    role: str = "viewer"
    invited_email: str | None = Field(default=None, max_length=255)


class AcceptRequest(StrictBaseModel):
    token: str = Field(min_length=10, max_length=256)


class RoleRequest(StrictBaseModel):
    role: str


def _member_dict(db: Session, row: TeamMember) -> dict:
    user = db.get(User, row.member_id)
    return {"member_id": row.member_id, "email": user.email if user else None,
            "role": row.role, "permissions": permissions_for(row.role),
            "joined_at": row.created_at.isoformat() if row.created_at else None}


@team_router.get("")
def team_overview(request: Request, db: Session = Depends(get_db)) -> dict:
    """Current workspace: your role, members, pending invites, workspaces
    you belong to (for the switcher)."""
    user = require_user(request)
    owner_id, role = resolve_workspace(request)
    owner = db.get(User, owner_id)
    members = (db.query(TeamMember).filter(TeamMember.owner_id == owner_id)
               .order_by(TeamMember.id.asc()).all())
    invites = []
    if can(role, "manage_team"):
        rows = (db.query(TeamInvite)
                .filter(TeamInvite.owner_id == owner_id,
                        TeamInvite.accepted_at.is_(None),
                        TeamInvite.revoked_at.is_(None))
                .order_by(TeamInvite.id.desc()).all())
        invites = [{"id": r.id, "role": r.role, "invited_email": r.invited_email,
                    "expires_at": _aware(r.expires_at).isoformat(),
                    "expired": _aware(r.expires_at) < _now()} for r in rows]
    memberships = (db.query(TeamMember).filter(TeamMember.member_id == user.id)
                   .order_by(TeamMember.id.asc()).all())
    workspaces = [{"owner_id": user.id, "owner_email": user.email, "role": "owner"}]
    for m in memberships:
        o = db.get(User, m.owner_id)
        workspaces.append({"owner_id": m.owner_id,
                           "owner_email": o.email if o else None, "role": m.role})
    return {
        "workspace_owner_id": owner_id,
        "workspace_owner_email": owner.email if owner else None,
        "your_role": role,
        "your_permissions": permissions_for(role),
        "members": [_member_dict(db, m) for m in members],
        "pending_invites": invites,
        "workspaces": workspaces,
    }


@team_router.post("/invites")
def create_invite(payload: InviteRequest, request: Request,
                  db: Session = Depends(get_db)) -> dict:
    """Create a single-use invite link. No email is sent by us — share the
    link yourself. The raw token is returned once and never stored."""
    owner_id, role = resolve_workspace(request)
    if not can(role, "manage_team"):
        raise HTTPException(403, "Only an admin or the owner can invite team members")
    if payload.role not in INVITABLE_ROLES:
        raise HTTPException(422, f"role must be one of {list(INVITABLE_ROLES)}")
    token = secrets.token_urlsafe(32)
    invite = TeamInvite(
        owner_id=owner_id, role=payload.role,
        invited_email=(payload.invited_email or "").strip() or None,
        token_digest=hashlib.sha256(token.encode()).hexdigest(),
        expires_at=_now() + timedelta(days=INVITE_TTL_DAYS))
    db.add(invite)
    db.commit()
    db.refresh(invite)
    return {"id": invite.id, "role": invite.role,
            "invite_path": f"/team?invite={token}",
            "expires_at": _aware(invite.expires_at).isoformat(),
            "note": "Share this link yourself — no email was sent. Anyone "
                    "signed in who opens it joins with this role, once."}


@team_router.post("/invites/accept")
def accept_invite(payload: AcceptRequest, request: Request,
                  db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    digest = hashlib.sha256(payload.token.strip().encode()).hexdigest()
    invite = db.query(TeamInvite).filter(TeamInvite.token_digest == digest).one_or_none()
    if invite is None or invite.revoked_at is not None:
        raise HTTPException(404, "That invite link is not valid")
    if invite.accepted_at is not None:
        raise HTTPException(409, "That invite was already used")
    if _aware(invite.expires_at) < _now():
        raise HTTPException(410, "That invite link has expired — ask for a new one")
    if invite.owner_id == user.id:
        raise HTTPException(400, "You already own this workspace")
    existing = (db.query(TeamMember)
                .filter(TeamMember.owner_id == invite.owner_id,
                        TeamMember.member_id == user.id).one_or_none())
    if existing is None:
        existing = TeamMember(owner_id=invite.owner_id, member_id=user.id, role=invite.role)
        db.add(existing)
    else:
        existing.role = invite.role
    invite.accepted_by = user.id
    invite.accepted_at = _now()
    db.commit()
    owner = db.get(User, invite.owner_id)
    return {"ok": True, "workspace_owner_id": invite.owner_id,
            "workspace_owner_email": owner.email if owner else None,
            "role": invite.role}


@team_router.delete("/invites/{invite_id}")
def revoke_invite(invite_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    owner_id, role = resolve_workspace(request)
    if not can(role, "manage_team"):
        raise HTTPException(403, "Only an admin or the owner can manage invites")
    invite = db.get(TeamInvite, invite_id)
    if invite is None or invite.owner_id != owner_id:
        raise HTTPException(404, "Invite not found")
    invite.revoked_at = _now()
    db.commit()
    return {"ok": True}


@team_router.patch("/members/{member_id}")
def change_role(member_id: int, payload: RoleRequest, request: Request,
                db: Session = Depends(get_db)) -> dict:
    owner_id, role = resolve_workspace(request)
    if not can(role, "manage_team"):
        raise HTTPException(403, "Only an admin or the owner can change roles")
    if payload.role not in INVITABLE_ROLES:
        raise HTTPException(422, f"role must be one of {list(INVITABLE_ROLES)}")
    row = (db.query(TeamMember)
           .filter(TeamMember.owner_id == owner_id, TeamMember.member_id == member_id)
           .one_or_none())
    if row is None:
        raise HTTPException(404, "Team member not found")
    row.role = payload.role
    db.commit()
    return {"ok": True, "member": _member_dict(db, row)}


@team_router.delete("/members/{member_id}")
def remove_member(member_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id, role = resolve_workspace(request)
    # Admins/owner remove others; a member may always remove themself.
    if not can(role, "manage_team") and member_id != user.id:
        raise HTTPException(403, "Only an admin or the owner can remove members")
    row = (db.query(TeamMember)
           .filter(TeamMember.owner_id == owner_id, TeamMember.member_id == member_id)
           .one_or_none())
    if row is None:
        raise HTTPException(404, "Team member not found")
    db.delete(row)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Competitors
# ---------------------------------------------------------------------------

class CompetitorRequest(StrictBaseModel):
    platform_page_id: str = Field(pattern=r"^\d{1,32}$")
    label: str = Field(default="", max_length=255)


@competitors_router.get("")
def list_competitors(request: Request, db: Session = Depends(get_db)) -> dict:
    from backend.analytics.competitors import competitor_to_dict

    owner_id, _role = resolve_workspace(request)
    rows = (db.query(CompetitorPage).filter(CompetitorPage.user_id == owner_id)
            .order_by(CompetitorPage.id.asc()).all())
    # Own Pages for side-by-side comparison (only real stored metrics).
    from backend.models.page_metric import PageMetric

    own = []
    for page in db.query(Page).filter(Page.user_id == owner_id).all():
        metric = (db.query(PageMetric).filter(PageMetric.page_id == page.id)
                  .order_by(PageMetric.id.desc()).first())
        own.append({"page_id": page.id, "label": page.page_name or page.page_id,
                    "fan_count": getattr(metric, "fan_count", None),
                    "followers_count": getattr(metric, "followers_count", None)})
    return {"competitors": [competitor_to_dict(db, r) for r in rows], "own_pages": own}


@competitors_router.post("")
def add_competitor(payload: CompetitorRequest, request: Request,
                   db: Session = Depends(get_db)) -> dict:
    from backend.analytics.competitors import competitor_to_dict, snapshot_competitor

    owner_id, _role = resolve_workspace(request)
    existing = (db.query(CompetitorPage)
                .filter(CompetitorPage.user_id == owner_id,
                        CompetitorPage.platform == "facebook",
                        CompetitorPage.platform_page_id == payload.platform_page_id)
                .one_or_none())
    if existing is not None:
        return {"competitor": competitor_to_dict(db, existing), "already_tracked": True}
    row = CompetitorPage(user_id=owner_id, platform="facebook",
                         platform_page_id=payload.platform_page_id,
                         label=payload.label.strip())
    db.add(row)
    db.commit()
    db.refresh(row)
    snapshot_competitor(db, row)  # first check now; periodic after that
    return {"competitor": competitor_to_dict(db, row), "already_tracked": False}


@competitors_router.post("/{competitor_id}/refresh")
def refresh_competitor(competitor_id: int, request: Request,
                       db: Session = Depends(get_db)) -> dict:
    from backend.analytics.competitors import competitor_to_dict, snapshot_competitor

    owner_id, _role = resolve_workspace(request)
    row = db.get(CompetitorPage, competitor_id)
    if row is None or row.user_id != owner_id:
        raise HTTPException(404, "Competitor not found")
    snapshot_competitor(db, row)
    return {"competitor": competitor_to_dict(db, row)}


@competitors_router.delete("/{competitor_id}")
def delete_competitor(competitor_id: int, request: Request,
                      db: Session = Depends(get_db)) -> dict:
    owner_id, _role = resolve_workspace(request)
    row = db.get(CompetitorPage, competitor_id)
    if row is None or row.user_id != owner_id:
        raise HTTPException(404, "Competitor not found")
    db.query(CompetitorSnapshot).filter(
        CompetitorSnapshot.competitor_id == row.id).delete()
    db.delete(row)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# DM automation
# ---------------------------------------------------------------------------

class DmToggleRequest(StrictBaseModel):
    enabled: bool


def _owned_agent(db: Session, agent_id: int, owner_id: int) -> Agent:
    agent = db.get(Agent, agent_id)
    if agent is None or agent.user_id != owner_id:
        raise HTTPException(404, "Agent not found")
    return agent


@dm_router.get("/agents/{agent_id}")
def dm_status(agent_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    """Toggle state + live capability check + recent attempt ledger."""
    from backend.engagement.dm_automation import check_capability
    from backend.engagement.keyword_actions import list_keyword_actions, keyword_action_to_dict

    owner_id, _role = resolve_workspace(request)
    agent = _owned_agent(db, agent_id, owner_id)
    pages = list(agent.pages or [])
    if not pages and agent.page_id:
        page = db.get(Page, agent.page_id)
        pages = [page] if page else []
    capability = (check_capability(pages[0]) if pages else
                  {"capable": False, "permission": None,
                   "reason": "No Page selected for this agent."})
    attempts = (db.query(DmSendAttempt)
                .filter(DmSendAttempt.agent_id == agent.id)
                .order_by(DmSendAttempt.id.desc()).limit(20).all())
    return {
        "agent_id": agent.id,
        "enabled": bool(getattr(agent, "dm_automation_enabled", False)),
        "capability": capability,
        "keywords": [keyword_action_to_dict(r)
                     for r in list_keyword_actions(db, agent_id=agent.id)],
        "attempts": [{"id": a.id, "keyword": a.keyword, "status": a.status,
                      "detail": a.detail,
                      "created_at": a.created_at.isoformat() if a.created_at else None}
                     for a in attempts],
    }


@dm_router.patch("/agents/{agent_id}")
def dm_toggle(agent_id: int, payload: DmToggleRequest, request: Request,
              db: Session = Depends(get_db)) -> dict:
    owner_id, _role = resolve_workspace(request)
    agent = _owned_agent(db, agent_id, owner_id)
    agent.dm_automation_enabled = bool(payload.enabled)
    db.commit()
    return {"ok": True, "agent_id": agent.id, "enabled": agent.dm_automation_enabled,
            "note": "Even when ON, a DM sends only if the Page token "
                    "verifiably carries a messaging permission and the "
                    "self-judge passes. Blocked attempts are logged, "
                    "never faked."}
