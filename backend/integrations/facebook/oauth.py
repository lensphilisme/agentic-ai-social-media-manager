"""Facebook Login OAuth for connecting Pages (and their linked Instagram).

Flow, driven by the authenticated API routes in backend/api/routes/pages.py:

1. ``authorization_url(user_id)`` builds the Facebook Login dialog URL with a
   signed, expiring ``state`` bound to the signed-in account.
2. The browser returns to the frontend callback with ``code`` + ``state``;
   the frontend posts both back to the API (no unauthenticated callback
   route exists).
3. ``complete_login`` verifies the state, exchanges the code for a
   short-lived user token, exchanges that for a long-lived user token, and
   discovers every managed Page (with its linked Instagram account). Page
   access tokens stay server-side in ``pending_connections`` behind an
   opaque, single-use handle; only Page ids/names and Instagram ids/
   usernames are returned to the browser.
4. ``pending_connections.consume`` hands the selected Pages to the connect
   route, which stores them encrypted exactly like the manual flow.

The long-lived user token itself is never stored: Page tokens derived from
a long-lived user token do not expire, so only the Page tokens are kept.
The one user-level datum kept is the app-scoped Facebook user id (GET /me),
stored on each connected Page: Meta's data-deletion callback identifies
the person by exactly that id, so without it a deletion request could not
be mapped to the connection it must delete.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from dataclasses import dataclass
from urllib.parse import urlencode

import requests

from backend.integrations.facebook.graph import (
    FacebookManagedPage,
    fetch_app_scoped_user_id,
    graph_version,
    list_managed_pages,
)
from backend.security.http import safe_get
from config.settings import settings

# Permissions requested at Facebook Login. Each maps to a real call this
# system makes with the resulting Page token (see
# backend/integrations/facebook/service.py); nothing broader is asked for,
# and business_management is deliberately NOT requested.
#
# - pages_show_list: /me/accounts discovery of the Pages the user manages.
# - pages_read_engagement: reading Page posts/comments/insights
#   (get_page_posts, get_post_comments, get_post_insights).
# - pages_manage_posts: publishing to /{page-id}/feed and /{page-id}/photos,
#   including unpublished photo uploads and /{page-id}/photo_stories.
# - pages_manage_engagement: replying to comments via /{object-id}/comments.
# - instagram_basic: reading the Page's linked Instagram professional
#   account (instagram_business_account{id,username}) during discovery.
# - instagram_content_publish: publishing media to that linked Instagram
#   account.
FACEBOOK_LOGIN_SCOPES: tuple[str, ...] = (
    "pages_show_list",
    "pages_read_engagement",
    "pages_manage_posts",
    "pages_manage_engagement",
    "instagram_basic",
    "instagram_content_publish",
)

STATE_TTL_SECONDS = 10 * 60
HANDLE_TTL_SECONDS = 10 * 60
# Upper bound on parked discovery results; each holds Page tokens in memory,
# so evict the soonest-to-expire entries rather than growing without limit.
_MAX_PENDING_CONNECTIONS = 1000


class FacebookOAuthError(RuntimeError):
    """A Facebook Login failure whose message is safe to show the user.

    Messages are fixed strings: Graph error payloads, codes, tokens, and the
    app secret are never interpolated into them.
    """


class InvalidOAuthState(FacebookOAuthError):
    """State signature, expiry, or account binding did not verify."""


class UnknownConnectionHandle(FacebookOAuthError):
    """Handle is unknown, expired, already used, or another account's."""


def is_configured() -> bool:
    return bool(
        (getattr(settings, "meta_app_id", None) or "").strip()
        and (getattr(settings, "meta_app_secret", None) or "").strip()
        and (getattr(settings, "meta_oauth_redirect_uri", None) or "").strip()
    )


def _app_id() -> str:
    return (getattr(settings, "meta_app_id", None) or "").strip()


def _app_secret() -> str:
    return (getattr(settings, "meta_app_secret", None) or "").strip()


def _redirect_uri() -> str:
    return (getattr(settings, "meta_oauth_redirect_uri", None) or "").strip()


# ---------------------------------------------------------------------------
# Signed state
# ---------------------------------------------------------------------------
# The state is an HMAC-signed payload binding the flow to one account with a
# 10-minute expiry and a random nonce. The signing key is derived (SHA-256,
# domain-separated) from existing server-only secret material, preferring
# meta_app_secret: it is the OAuth client secret, it never leaves the
# backend, and rotating it invalidates outstanding states, which is the
# desired behaviour. token_encryption_key / proxy_shared_secret are only
# fallbacks so state signing still works in a deployment that somehow has
# the app id but keeps the secret elsewhere; the routes refuse to start or
# complete a login at all unless both META_APP_ID and META_APP_SECRET are
# set, so in practice meta_app_secret is the key material.


def _signing_key() -> bytes:
    for value in (
        _app_secret(),
        (getattr(settings, "token_encryption_key", None) or "").strip(),
        (getattr(settings, "proxy_shared_secret", None) or "").strip(),
    ):
        if value:
            return hashlib.sha256(
                b"facebook-login-oauth-state-v1\x00" + value.encode("utf-8")
            ).digest()
    raise FacebookOAuthError("Facebook Login is not configured")


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def create_state(user_id: int, *, now: float | None = None) -> str:
    issued = time.time() if now is None else now
    payload = {
        "uid": user_id,
        "exp": int(issued) + STATE_TTL_SECONDS,
        "nonce": secrets.token_urlsafe(16),
    }
    body = _b64encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    signature = hmac.new(_signing_key(), body.encode("ascii"), hashlib.sha256).digest()
    return f"{body}.{_b64encode(signature)}"


def verify_state(state: str, user_id: int, *, now: float | None = None) -> None:
    """Raise InvalidOAuthState unless the state is ours, fresh, and the
    given account's. Every failure raises the same message so the response
    does not reveal which check failed."""
    invalid = InvalidOAuthState("Invalid or expired Facebook Login state. Start again.")
    try:
        body, signature = state.split(".", 1)
        expected = hmac.new(
            _signing_key(), body.encode("ascii"), hashlib.sha256
        ).digest()
        if not hmac.compare_digest(_b64decode(signature), expected):
            raise invalid
        payload = json.loads(_b64decode(body))
    except InvalidOAuthState:
        raise
    except (ValueError, TypeError, UnicodeDecodeError):
        raise invalid from None
    current = time.time() if now is None else now
    if (
        not isinstance(payload, dict)
        or payload.get("uid") != user_id
        or not isinstance(payload.get("exp"), int)
        or payload["exp"] <= current
        or not isinstance(payload.get("nonce"), str)
        or not payload["nonce"]
    ):
        raise invalid


def authorization_url(user_id: int) -> str:
    params = {
        "client_id": _app_id(),
        "redirect_uri": _redirect_uri(),
        "state": create_state(user_id),
        "scope": ",".join(FACEBOOK_LOGIN_SCOPES),
        "response_type": "code",
    }
    return f"https://www.facebook.com/{graph_version()}/dialog/oauth?{urlencode(params)}"


# ---------------------------------------------------------------------------
# Code exchange + discovery
# ---------------------------------------------------------------------------


def _graph_token(params: dict[str, str]) -> str:
    """One GET to /oauth/access_token; returns the access_token or raises a
    generic FacebookOAuthError. The request URL carries the app secret and
    tokens, so it (and Graph's error payload) is never surfaced."""
    url = f"https://graph.facebook.com/{graph_version()}/oauth/access_token?{urlencode(params)}"
    try:
        resp = safe_get(
            url,
            allowed_hosts={"graph.facebook.com"},
            max_bytes=64 * 1024,
            timeout=30,
        )
    except (requests.RequestException, RuntimeError):
        raise FacebookOAuthError(
            "Could not reach Facebook to finish connecting. Try again shortly."
        ) from None
    try:
        data = resp.json()
    except ValueError:
        data = None
    token = data.get("access_token") if isinstance(data, dict) else None
    if resp.status_code >= 400 or not isinstance(token, str) or not token.strip():
        raise FacebookOAuthError(
            "Facebook rejected the login. Start Facebook Login again."
        )
    return token.strip()


def exchange_code_for_long_lived_token(code: str) -> str:
    short_lived = _graph_token(
        {
            "client_id": _app_id(),
            "redirect_uri": _redirect_uri(),
            "client_secret": _app_secret(),
            "code": code,
        }
    )
    # Page tokens minted from a short-lived user token expire with it; the
    # fb_exchange_token upgrade is what makes the stored Page tokens
    # long-lived, so a failure here fails the whole login rather than
    # silently storing tokens that die within hours.
    return _graph_token(
        {
            "grant_type": "fb_exchange_token",
            "client_id": _app_id(),
            "client_secret": _app_secret(),
            "fb_exchange_token": short_lived,
        }
    )


@dataclass(frozen=True)
class CompletedLogin:
    pages: list[FacebookManagedPage]
    # App-scoped Facebook user id of the person who just logged in; stored
    # on each Page they connect so a Meta data-deletion callback for this
    # person can find (and delete) the connection.
    facebook_user_id: str


def complete_login_with_user_id(code: str) -> CompletedLogin:
    """Exchange the code, identify the person, discover connectable Pages.

    Pages without an access token (the user lacks the needed Page role or
    permission) are dropped: they could be listed but never connected.
    Fails closed when the app-scoped user id cannot be read: connecting
    Pages we could never map to a data-deletion request is exactly the
    gap the callback prerequisite exists to close.
    """
    long_lived = exchange_code_for_long_lived_token(code)
    facebook_user_id = fetch_app_scoped_user_id(user_access_token=long_lived)
    if not facebook_user_id:
        raise FacebookOAuthError(
            "Could not confirm your Facebook account. Try connecting again."
        )
    try:
        discovered = list_managed_pages(
            user_access_token=long_lived, include_instagram=True
        )
    except RuntimeError:
        raise FacebookOAuthError(
            "Could not discover your Facebook Pages. Try connecting again."
        ) from None
    return CompletedLogin(
        pages=[page for page in discovered if page.page_access_token],
        facebook_user_id=facebook_user_id,
    )


def complete_login(code: str) -> list[FacebookManagedPage]:
    return complete_login_with_user_id(code).pages


# ---------------------------------------------------------------------------
# Pending-connection handle store
# ---------------------------------------------------------------------------
# Discovered Page tokens wait here, keyed by an opaque handle, until the
# user picks which Pages to connect. In-memory is deliberate: the backend
# runs as a single instance, the TTL is 10 minutes, and the alternative
# (sending tokens to the browser, or persisting unselected tokens to the
# database) is strictly worse. The trade-off is that a backend restart, or
# scaling to multiple instances without a shared store, invalidates
# outstanding handles and the user simply starts Facebook Login again.
# Handles are bound to the account that completed the login and are
# single-use: a successful connect consumes the handle.


@dataclass
class _PendingConnection:
    user_id: int
    expires_at: float  # time.monotonic() deadline
    pages: tuple[FacebookManagedPage, ...]
    facebook_user_id: str | None = None


class PendingConnectionStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: dict[str, _PendingConnection] = {}

    def _prune(self, now: float) -> None:
        expired = [h for h, e in self._entries.items() if e.expires_at <= now]
        for handle in expired:
            del self._entries[handle]
        while len(self._entries) >= _MAX_PENDING_CONNECTIONS:
            oldest = min(self._entries, key=lambda h: self._entries[h].expires_at)
            del self._entries[oldest]

    def put(
        self,
        user_id: int,
        pages: list[FacebookManagedPage],
        facebook_user_id: str | None = None,
    ) -> str:
        handle = secrets.token_urlsafe(32)
        with self._lock:
            self._prune(time.monotonic())
            self._entries[handle] = _PendingConnection(
                user_id=user_id,
                expires_at=time.monotonic() + HANDLE_TTL_SECONDS,
                pages=tuple(pages),
                facebook_user_id=facebook_user_id,
            )
        return handle

    def consume(
        self, handle: str, user_id: int, page_ids: list[str] | None
    ) -> tuple[list[FacebookManagedPage], str | None]:
        """Return (selected Pages, app-scoped Facebook user id) — all Pages
        when page_ids is None — and burn the handle. Unknown, expired,
        already-used, and
        another account's handles all raise the same error, and a foreign
        attempt does not burn the owner's handle."""
        unknown = UnknownConnectionHandle(
            "This connection session has expired. Start Facebook Login again."
        )
        with self._lock:
            entry = self._entries.get(handle)
            if entry is None:
                raise unknown
            if entry.expires_at <= time.monotonic():
                del self._entries[handle]
                raise unknown
            if entry.user_id != user_id:
                raise unknown
            del self._entries[handle]
        if page_ids is None:
            return list(entry.pages), entry.facebook_user_id
        selected = {page_id.strip() for page_id in page_ids}
        return (
            [page for page in entry.pages if page.page_id in selected],
            entry.facebook_user_id,
        )

    def purge_facebook_user(self, facebook_user_id: str) -> int:
        """Drop parked discoveries for a person whose data Meta asked us
        to delete, so their Page tokens cannot be connected afterwards."""
        with self._lock:
            doomed = [
                h for h, e in self._entries.items()
                if e.facebook_user_id == facebook_user_id
            ]
            for handle in doomed:
                del self._entries[handle]
        return len(doomed)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


pending_connections = PendingConnectionStore()
