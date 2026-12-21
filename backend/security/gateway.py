"""Accept gateway identity only with a fresh HMAC from the frontend.

Wave 22 — HMAC v2 (body-binding) with a backward-compat window:

- **v1** (legacy): ``HMAC(stamp \\n METHOD \\n path \\n identity)``.
  Binds method/path/identity/freshness but NOT the request body, so
  a captured signature could be replayed for 30 s with a substituted
  body. Still accepted while ``GATEWAY_HMAC_REQUIRE_V2`` is off, so
  an old frontend keeps working against a new backend (and the new
  frontend can be rolled back with ``PROXY_HMAC_VERSION=1``).
- **v2**: ``HMAC("v2" \\n stamp \\n METHOD \\n path \\n identity \\n
  nonce \\n sha256(body))`` with headers ``x-agentic-signature-
  version: 2``, ``x-agentic-nonce`` and ``x-agentic-body-sha256``.
  The body hash is recomputed over the exact bytes received; a
  tampered/substituted body fails. The random nonce is single-use
  (bounded in-process replay cache, TTL just past the freshness
  window), so an exact replay inside the 30 s window also fails on
  the instance that saw the original. Multi-instance caveat: the
  cache is per-process, so a replay landing on a *different*
  instance within 30 s is not caught by the nonce — body-binding
  still holds there. (Single free Render instance today.)

Downgrade rule: if the version header says ``2``, ONLY v2 is tried —
a v2 request whose body was tampered with cannot fall back to a v1
check. Unknown versions fail closed. Once every signer emits v2,
set ``GATEWAY_HMAC_REQUIRE_V2=true`` on the backend to close the
compat window and reject v1 outright.

Uvicorn must run with --no-proxy-headers; raw forwarding headers are
ignored.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import threading
import time

from config.settings import settings

_FRESHNESS_S = 30
_NONCE_TTL_S = 90  # > freshness + clock slack; entries die after
_NONCE_CACHE_MAX = 8192
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
_NONCE_SHAPE = re.compile(r"[A-Za-z0-9_-]{16,64}\Z")

_nonce_lock = threading.Lock()
_seen_nonces: dict[str, float] = {}


def body_sha256(body: bytes) -> str:
    return hashlib.sha256(body or b"").hexdigest()


def _claim_nonce(nonce: str, now: float) -> bool:
    """True if this nonce is new (and now recorded); False on replay.

    Bounded: expired entries are swept when the cache is full, and
    if it is still full of live nonces the new request is refused
    rather than growing memory without bound (fail closed — at
    8192 live nonces/90 s the gateway is far past any real fan-out,
    and the caller can simply retry with a fresh nonce).
    """
    with _nonce_lock:
        if nonce in _seen_nonces:
            return False
        if len(_seen_nonces) >= _NONCE_CACHE_MAX:
            expired = [k for k, exp in _seen_nonces.items() if exp <= now]
            for key in expired:
                del _seen_nonces[key]
            if len(_seen_nonces) >= _NONCE_CACHE_MAX:
                return False
        _seen_nonces[nonce] = now + _NONCE_TTL_S
        return True


def _fresh_stamp(request) -> tuple[str, str, str] | None:
    """(stamp, identity, signature) if present and fresh, else None."""
    stamp = request.headers.get('x-agentic-timestamp', '')
    identity = request.headers.get('x-agentic-client', '')
    signature = request.headers.get('x-agentic-signature', '')
    try:
        if abs(time.time() - int(stamp)) > _FRESHNESS_S \
                or not identity or len(identity) > 200 or not signature:
            return None
    except (TypeError, ValueError):
        return None
    return stamp, identity, signature


def wants_v2(request) -> bool:
    """True when the signer declared v2 (middleware must read the
    body before verification so the hash can be recomputed)."""
    return request.headers.get('x-agentic-signature-version', '') == '2'


def v2_precheck(request) -> bool:
    """Cheap shape/freshness gate BEFORE the middleware reads a v2
    body: a stale or malformed v2 header must not be able to force
    a 16 MiB pre-auth body read. Signature itself is verified after
    the read, over the recomputed hash."""
    if not wants_v2(request) or _fresh_stamp(request) is None:
        return False
    return bool(_NONCE_SHAPE.fullmatch(
        request.headers.get('x-agentic-nonce', ''))
        and _HEX64.fullmatch(
            request.headers.get('x-agentic-body-sha256', '')))


def verified_client(request, body: bytes | None = None) -> str | None:
    """Gateway identity for a validly signed request, else None.

    ``body`` is the exact request body bytes (``b""`` for bodyless
    methods). It is required for v2: a v2 request verified without
    its body fails closed instead of silently skipping the binding.
    """
    secret = settings.proxy_shared_secret
    if not secret:
        return None
    parsed = _fresh_stamp(request)
    if parsed is None:
        return None
    stamp, identity, signature = parsed
    path = request.url.path + ('?' + request.url.query if request.url.query else '')
    version = request.headers.get('x-agentic-signature-version', '')

    if version == '2':
        nonce = request.headers.get('x-agentic-nonce', '')
        claimed_hash = request.headers.get('x-agentic-body-sha256', '')
        if body is None or not _NONCE_SHAPE.fullmatch(nonce) \
                or not _HEX64.fullmatch(claimed_hash):
            return None
        # Recompute over the bytes actually received — never trust
        # the header hash alone (that would bind nothing).
        if not hmac.compare_digest(body_sha256(body).encode(),
                                   claimed_hash.encode()):
            return None
        payload = '\n'.join(
            ('v2', stamp, request.method.upper(), path, identity,
             nonce, claimed_hash))
        expected = hmac.new(
            secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
        # Bytes compare: compare_digest(str, str) raises TypeError
        # on non-ASCII input, turning a forged signature header
        # into a 500 instead of a clean rejection (wave 101).
        if not hmac.compare_digest(expected.encode(),
                                   signature.encode("utf-8", "replace")):
            return None
        # Claim the nonce only after the signature proves the signer
        # minted it, so forged requests cannot burn legit nonces.
        if not _claim_nonce(nonce, time.time()):
            return None
        return identity

    if version not in ('', '1'):
        return None  # unknown version: fail closed, never guess
    if getattr(settings, 'gateway_hmac_require_v2', False):
        return None  # compat window closed by the operator
    payload = '\n'.join((stamp, request.method, path, identity))
    expected = hmac.new(
        secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return identity if hmac.compare_digest(
        expected.encode(), signature.encode("utf-8", "replace")) else None
