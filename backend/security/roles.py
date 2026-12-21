"""Team roles + permission enforcement.

A workspace is its owner's user id. The owner implicitly has role
``owner``; other users get a stored role via invite acceptance
(``backend/models/feature_stack.py``).

Acting in someone else's workspace: the client sends
``X-Workspace-Owner-Id: <owner id>``. ``get_db`` then scopes the tenant
session to the owner (so all existing tenant filtering keeps working)
after ``enforce_workspace_role`` (router-level dependency, runs on every
API route) has checked the actor's role against the request:

- viewer: read-only — every mutating method is 403.
- editor: may create/edit content, agents, schedules, comments; may NOT
  connect/disconnect Pages, change account/security/AI settings, or
  manage the team.
- admin: everything editor can, plus Pages and team management; may NOT
  touch the owner's account/security settings or remove/demote the owner
  (owner is implicit, so there is nothing to remove).
- owner: everything.

Without the header (or header == own id) behaviour is exactly as before:
you are the owner of your own workspace. A header naming a workspace you
are not a member of is 403 — never a silent fall-back to your own data.
"""
from __future__ import annotations

from fastapi import HTTPException, Request

ROLES = ("owner", "admin", "editor", "viewer")
INVITABLE_ROLES = ("admin", "editor", "viewer")
_RANK = {role: i for i, role in enumerate(reversed(ROLES))}  # viewer=0..owner=3

WORKSPACE_HEADER = "x-workspace-owner-id"

# Path fragments (after /api) that need at least admin, and owner-only ones.
# /dm-automation (wave 19): the DM safety toggle is admin+, like Pages/
# team — an editor must not switch on automated DMs for the owner.
_ADMIN_PATHS = ("/pages", "/team", "/notifications/webhooks",
                "/dm-automation")
_OWNER_ONLY_PATHS = ("/account",)
# Sensitive workspace data movement (Wave 5 fuzz): a full export is a
# backup exfiltration surface and import overwrites agents/settings —
# both admin+, even though export is a GET and import sits under the
# otherwise editor-friendly /workspace prefix. Viewer/editor are 403.
_ADMIN_EXACT_PATHS = ("/workspace/export", "/workspace/import",
                      "/operations/export.csv")
# Read-only computations behind a POST (Wave 7 role-matrix audit):
# caption A/B compare mutates nothing and makes no AI call — it only
# scores the caller's own caption text — so a viewer may use it.
# Exact path + POST only; every other viewer mutation stays 403.
# (Hashtag suggest is NOT here: it can spend an AI call.)
_VIEWER_READONLY_POST_PATHS = ("/workspace/caption-ab",)


def role_at_least(role: str | None, minimum: str) -> bool:
    return _RANK.get(role or "", -1) >= _RANK[minimum]


def can(role: str | None, action: str) -> bool:
    """Permission matrix, shared by routes and the UI payload."""
    matrix = {
        "view": "viewer",
        "edit_content": "editor",
        "manage_agents": "editor",
        "manage_pages": "admin",
        "manage_team": "admin",
        "manage_account": "owner",
    }
    return role_at_least(role, matrix[action])


def permissions_for(role: str | None) -> dict[str, bool]:
    return {a: can(role, a) for a in
            ("view", "edit_content", "manage_agents", "manage_pages",
             "manage_team", "manage_account")}


def workspace_owner_id(request: Request, user_id: int) -> int:
    """Owner id the request acts on (own id unless header says otherwise)."""
    raw = (getattr(request, "headers", None) or {}).get(WORKSPACE_HEADER)
    if raw is None or str(raw).strip() == "":
        return user_id
    try:
        owner_id = int(str(raw).strip())
    except ValueError:
        raise HTTPException(400, "Invalid workspace header") from None
    if owner_id <= 0 or owner_id > 2**63 - 1:
        # Fail closed like a non-numeric header: silently falling back
        # to the actor's own workspace would act on the wrong tenant's
        # data instead of surfacing the bad header.
        raise HTTPException(400, "Invalid workspace header")
    return owner_id


def role_for(db, *, actor_id: int, owner_id: int) -> str | None:
    """Actor's role in owner's workspace, or None if not a member."""
    if actor_id == owner_id:
        return "owner"
    from backend.models.feature_stack import TeamMember

    row = (db.query(TeamMember)
           .filter(TeamMember.owner_id == owner_id,
                   TeamMember.member_id == actor_id)
           .one_or_none())
    return row.role if row and row.role in INVITABLE_ROLES else None


def resolve_workspace(request: Request) -> tuple[int, str]:
    """(owner_id, actor_role) for this request; 403 if not a member.

    Cached on request.state so get_db and the router guard agree.
    Uses its own short unscoped session: membership rows are, by design,
    visible to both owner and member, so they are not tenant-filtered.
    """
    cached = getattr(request.state, "workspace", None)
    if cached is not None:
        return cached
    from backend.db.session import SessionLocal
    from backend.security.auth import require_user

    user = require_user(request)
    owner_id = workspace_owner_id(request, user.id)
    if owner_id == user.id:
        result = (owner_id, "owner")
    else:
        with SessionLocal() as db:
            role = role_for(db, actor_id=user.id, owner_id=owner_id)
        if role is None:
            raise HTTPException(403, "You are not a member of that workspace")
        result = (owner_id, role)
    request.state.workspace = result
    return result


def effective_owner_id(request: Request, actor_id: int | None = None) -> int:
    """Workspace owner id this request acts on — THE id route handlers
    must use for ownership checks, quota, and row creation.

    ``get_db`` already tenant-scopes its session to the owner, but a
    handler that compares ``row.user_id == require_user(request).id``
    (or charges quota to the actor, or opens an unscoped
    ``SessionLocal`` filtered by the actor) silently acts on the
    *editor's* empty workspace instead of the owner's — 404s and
    wrong-quota charges. Every workspace-data handler therefore
    resolves ``owner_id = effective_owner_id(request, user.id)`` and
    uses that everywhere it previously used ``user.id``. Actor-only
    surfaces (account/security, team membership, invite acceptance)
    keep using the actor id.

    No workspace header (or header == own id) returns the actor id
    without re-authenticating, so behaviour for solo users — and for
    direct handler calls in tests that stub ``require_user`` — is
    exactly as before. A header naming someone else goes through
    ``resolve_workspace`` (membership-checked, 403 for non-members;
    in production the router guard has already cached it).
    """
    cached = getattr(getattr(request, "state", None), "workspace", None)
    if cached is not None:
        return int(cached[0])
    if actor_id is None:
        from backend.security.auth import require_user

        actor_id = require_user(request).id
    owner_id = workspace_owner_id(request, actor_id)
    if owner_id == actor_id:
        return actor_id
    return resolve_workspace(request)[0]


def effective_owner_user(db, request: Request, user):
    """Owner's User row for handlers whose service layer takes a user
    object (job creation, workspace export/import/onboarding). Solo
    requests return the actor unchanged — no extra query."""
    owner_id = effective_owner_id(request, user.id)
    if owner_id == user.id:
        return user
    from backend.models.user import User

    owner = db.get(User, owner_id)
    if owner is None:  # membership existed, owner row gone: fail closed
        raise HTTPException(404, "Workspace owner not found")
    return owner



def normalize_route_path(raw_path: str | None) -> str:
    """Canonical route-ish path for authorization prefix checks.

    Wave 19 fuzz variants that must not slip past a prefix/exact check
    if any proxy/router layer normalises them into the real route:
    duplicate slashes, dot segments, backslashes, percent-encoded
    separators/dots (incl. double-encoding), ``;params`` segments, and
    a trailing slash on exact paths (``/workspace/export/``).
    Mount prefixes (``/api``, ``/api/backend``) are stripped only on a
    path boundary, repeatedly, so ``/apiary/pages`` is not mangled and
    ``/api/api/pages`` still matches the ``/pages`` guard.
    """
    import posixpath
    import re as _re
    from urllib.parse import unquote

    path = str(raw_path or "/")
    for _ in range(3):
        decoded = unquote(path)
        if decoded == path:
            break
        path = decoded
    path = path.replace("\\", "/")
    path = _re.sub(r";[^/]*", "", path)
    path = posixpath.normpath(_re.sub(r"/+", "/", path or "/"))
    if not path.startswith("/"):
        path = "/" + path
    while True:
        stripped = False
        for marker in ("/api/backend", "/api"):
            if path == marker:
                path = "/"
                stripped = True
                break
            if path.startswith(marker + "/"):
                path = path[len(marker):]
                stripped = True
                break
        if not stripped:
            break
    if len(path) > 1:
        path = path.rstrip("/") or "/"
    return path


def enforce_workspace_role(request: Request) -> None:
    """Router-level guard: role check for every (mutating) API route."""
    _owner_id, role = resolve_workspace(request)
    if role == "owner":
        return
    suffix = normalize_route_path(request.url.path)
    def _under(prefix: str) -> bool:
        # Boundary-aware: "/pages" must not match a future "/pagesXYZ",
        # and "/account" must not match "/accounting".
        return suffix == prefix or suffix.startswith(prefix + "/")

    if any(_under(p) for p in _OWNER_ONLY_PATHS):
        raise HTTPException(403, "Only the workspace owner can access account settings")
    if suffix in _ADMIN_EXACT_PATHS and not role_at_least(role, "admin"):
        raise HTTPException(
            403, "Workspace export/import needs an admin or the owner")
    # Wave 67 tenant fuzz: webhook reads were open to viewer/editor
    # members — the list exposes endpoint URLs, which are often
    # credential-bearing (secret path segments), plus delivery
    # history. Webhooks are an admin surface (mutations already were;
    # API keys are refused outright), so reads need admin+ too.
    if _under("/notifications/webhooks") and not role_at_least(role, "admin"):
        raise HTTPException(
            403, "Webhooks need an admin or the owner")
    mutating = request.method not in {"GET", "HEAD", "OPTIONS"}
    if not mutating:
        return
    if (role == "viewer" and request.method == "POST"
            and suffix in _VIEWER_READONLY_POST_PATHS):
        return
    if role == "viewer":
        raise HTTPException(403, "Viewers have read-only access to this workspace")
    if role == "editor" and any(_under(p) for p in _ADMIN_PATHS):
        raise HTTPException(
            403, "Editors cannot connect Pages or manage the team — ask an admin or the owner")
