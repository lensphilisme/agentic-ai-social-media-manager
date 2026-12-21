from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
from datetime import datetime, timezone
from urllib.parse import urlsplit

from fastapi import HTTPException, Request

from backend.models.auth_session import AuthSession
from backend.models.user import User
from config.settings import settings

COOKIE_NAME = "agentic_session"
_ITERATIONS = 600_000


def hash_password(password: str) -> str:
    if not 12 <= len(password) <= 1024:
        raise ValueError("Password must contain 12 to 1024 characters")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITERATIONS)
    return f"pbkdf2_sha256${_ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, iterations, salt, expected = encoded.split("$")
        if scheme != "pbkdf2_sha256" or not 100_000 <= int(iterations) <= 2_000_000 or len(password) > 1024:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt, validate=True), int(iterations))
        return hmac.compare_digest(actual, base64.b64decode(expected, validate=True))
    except (ValueError, TypeError):
        return False


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def request_token(request: Request) -> str | None:
    # Wave 19: the auth scheme is case-insensitive (RFC 9110) and may be
    # separated by any whitespace run. Previously "bearer agk_..." was
    # not recognised as an API key at all and silently fell through to
    # the cookie session — a scope/identity confusion for clients that
    # also carry a cookie. A present-but-empty Bearer credential stays
    # fail-closed ("") instead of falling back to another credential.
    authorization = request.headers.get("authorization") or ""
    match = re.match(r"\s*bearer(?:\s+(.*))?\s*$", authorization,
                     re.IGNORECASE | re.DOTALL)
    if match:
        return (match.group(1) or "").strip()
    api_key = request.headers.get("x-api-key") or ""
    if api_key.strip():
        return api_key.strip()
    return request.cookies.get(COOKIE_NAME)


def check_origin(request: Request) -> None:
    """Reject cookie-authenticated cross-origin writes, including login CSRF."""
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    origin = request.headers.get("origin")
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "Cross-site requests are not allowed")
    if not origin:
        return  # Non-browser API clients use bearer tokens or explicit cookies.
    allowed = {o.strip().rstrip("/") for o in settings.cors_allow_origins.split(",") if o.strip()}
    allowed.add(str(request.base_url).rstrip("/"))
    if origin.rstrip("/") not in allowed:
        raise HTTPException(403, "Origin is not allowed")


def _require_api_key_user(request: Request, token: str) -> User:
    """Wave 8 scoped API key auth (Bearer agk_… or X-Api-Key).

    The key acts on its owner's workspace with its capped role, so the
    existing tenant scoping + workspace-role guard apply unchanged.
    Scopes gate read vs write; account/API-key/webhook/team management
    is always refused so a leaked key cannot persist or escalate.
    """
    from backend.db.session import SessionLocal
    from backend.external_access import api_key_rate_ok, touch_api_key, verify_api_key
    from backend.security.roles import workspace_owner_id

    with SessionLocal() as db:
        row = verify_api_key(db, token)
        if row is None:
            raise HTTPException(401, "API key is invalid, expired, or revoked",
                                headers={"WWW-Authenticate": "Bearer"})
        # Wave 18: normalise like roles.enforce_workspace_role —
        # "//team", "/api/./team" and friends slipped past the raw
        # prefix checks while a normalising proxy/router could still
        # route them. Also block surfaces a leaked key must never
        # reach regardless of role/scope: full workspace export/import
        # (backup exfiltration / overwrite), operations CSV export,
        # and the DM-automation safety toggle.
        from backend.security.roles import normalize_route_path

        path = normalize_route_path(request.url.path)

        def _under(prefix: str) -> bool:
            return path == prefix or path.startswith(prefix + "/")

        if (_under("/account") or _under("/team")
                or _under("/notifications/webhooks")
                or _under("/dm-automation")
                or path in {"/workspace/export", "/workspace/import",
                            "/operations/export.csv"}):
            raise HTTPException(
                403, "API keys cannot manage account settings, API keys, webhooks, or the team")
        # Wave 19: never trust stored role/scopes blindly — a corrupt or
        # legacy row with role="owner" (creation forbids it) or scopes
        # stored as a bare string must fail closed, not escalate.
        from backend.external_access import KEY_ROLES, SCOPES

        if row.role not in KEY_ROLES:
            raise HTTPException(403, "This API key has an invalid role; revoke and recreate it")
        raw_scopes = row.scopes if isinstance(row.scopes, (list, tuple, set)) else []
        scopes = {s for s in raw_scopes if s in SCOPES}
        needed = "read" if request.method in {"GET", "HEAD", "OPTIONS"} else "write"
        if needed not in scopes:
            raise HTTPException(403, f"This API key does not have the '{needed}' scope")
        if workspace_owner_id(request, row.user_id) != row.user_id:
            raise HTTPException(403, "This API key is bound to a different workspace")
        if not api_key_rate_ok(row.id):
            raise HTTPException(429, "API key rate limit exceeded; wait a minute")
        user = db.get(User, row.user_id)
        if user is None:
            raise HTTPException(401, "API key account no longer exists")
        touch_api_key(db, row)
        db.expunge(user)
        request.state.workspace = (row.user_id, row.role)
        request.state.api_key_id = row.id
        request.state.auth_via = "api_key"
    request.state.user = user
    return user


def require_user(request: Request) -> User:
    cached = getattr(request.state, "user", None)
    if cached is not None:
        return cached
    presented = request_token(request)
    if presented and presented.startswith("agk_"):
        # Bearer API key: not cookie auth, so no CSRF origin check.
        return _require_api_key_user(request, presented)
    check_origin(request)
    token = request_token(request)
    if not token or len(token) > 256:
        raise HTTPException(401, "Sign in required", headers={"WWW-Authenticate": "Bearer"})
    from backend.db.session import SessionLocal

    with SessionLocal() as db:
        session = db.get(AuthSession, token_digest(token))
        now = datetime.now(timezone.utc)
        expiry = session.expires_at if session else None
        if expiry and expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        user = db.get(User, session.user_id) if session and expiry and expiry > now else None
        if not user:
            raise HTTPException(401, "Session expired or invalid", headers={"WWW-Authenticate": "Bearer"})
        db.expunge(user)
    request.state.user = user
    return user


def require_admin(request: Request) -> User:
    user = require_user(request)
    if getattr(request.state, "auth_via", None) == "api_key":
        raise HTTPException(403, "API keys cannot use administrator routes")
    if user.plan != "admin":
        raise HTTPException(403, "Administrator access required")
    return user
