"""Wave 8: scoped API keys + outgoing webhooks (service layer).

Security design
---------------
API keys: ``agk_<prefix>_<secret>``. Only SHA-256(whole key) is stored;
the plaintext is returned once at creation and never again. A key is
bound to one workspace (its creator/owner) with a capped workspace role
(viewer/editor/admin — never owner) and read/write scopes. Verification
is constant-time on the hash. Keys cannot manage account settings, API
keys, or webhooks (no persistence/escalation from a leaked key), and are
rate-limited per key.

Webhooks: none exist by default; an endpoint is created explicitly and
starts disabled unless the creator enables it. URLs must be public
HTTPS (validated with the same DNS-pinned ``public_destination`` check
as ``safe_get``, re-validated at delivery time inside ``safe_post`` —
so DNS rebinding to a private address is blocked at send). Deliveries
are HMAC-SHA256 signed (``X-Agentic-Signature: sha256=<hex>`` over
``<timestamp>.<body>``, timestamp in ``X-Agentic-Timestamp`` for replay
windows), redirects are not followed, response bodies are bounded and
discarded, and retries are bounded with exponential backoff. The
signing secret is Fernet-encrypted at rest and shown once at creation.
Payloads carry ids/snippets only — never tokens or credentials.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.models.external_access import ApiKey, WebhookDelivery, WebhookEndpoint

logger = logging.getLogger(__name__)

API_KEY_PREFIX = "agk_"
SCOPES = ("read", "write")
KEY_ROLES = ("viewer", "editor", "admin")
MAX_API_KEYS_PER_USER = 20
MAX_WEBHOOKS_PER_USER = 10

EVENT_TYPES = ("post.published", "post.failed", "approval.needed", "quota")
MAX_DELIVERY_ATTEMPTS = 5
# Delay before attempt n+1 (seconds): 1m, 5m, 25m, ~2h. Bounded total.
_BACKOFF_SECONDS = (60, 300, 1500, 7200)
DELIVERY_TIMEOUT_SECONDS = 10


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


# ---------------------------------------------------------------- API keys

def create_api_key(db: Session, *, user_id: int, name: str,
                   scopes: list[str], role: str = "viewer",
                   expires_at: datetime | None = None) -> tuple[ApiKey, str]:
    """Create a key; returns (row, plaintext-once)."""
    name = " ".join((name or "").split())[:120]
    if not name:
        raise ValueError("Give the key a name so you can recognise it later.")
    if isinstance(scopes, str):
        scopes = [scopes]
    clean_scopes = sorted({s for s in (scopes or []) if s in SCOPES})
    if not clean_scopes:
        raise ValueError("Pick at least one scope: read and/or write.")
    if role not in KEY_ROLES:
        raise ValueError("Role must be viewer, editor, or admin.")
    if expires_at is not None and _aware(expires_at) <= _now():
        raise ValueError("Expiry must be in the future.")
    if expires_at is not None and _aware(expires_at) > _now() + timedelta(days=3650):
        raise ValueError("Expiry must be within 10 years.")
    active = (db.query(ApiKey)
              .filter(ApiKey.user_id == user_id, ApiKey.revoked_at.is_(None))
              .count())
    if active >= MAX_API_KEYS_PER_USER:
        raise ValueError(f"At most {MAX_API_KEYS_PER_USER} active API keys per account.")
    prefix = secrets.token_hex(6)
    plaintext = f"{API_KEY_PREFIX}{prefix}_{secrets.token_urlsafe(32)}"
    row = ApiKey(
        user_id=user_id, name=name, prefix=prefix,
        key_hash=hashlib.sha256(plaintext.encode()).hexdigest(),
        scopes=clean_scopes, role=role, expires_at=expires_at)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row, plaintext


def api_key_dict(row: ApiKey) -> dict:
    """Public shape — never the hash, never the plaintext."""
    return {
        "id": row.id, "name": row.name, "prefix": f"{API_KEY_PREFIX}{row.prefix}_…",
        # Normalise corrupt/legacy stored shapes instead of echoing
        # e.g. a bare string as a list of characters.
        "scopes": [s for s in (row.scopes if isinstance(
            row.scopes, (list, tuple, set)) else []) if s in SCOPES],
        "role": row.role if row.role in KEY_ROLES else "viewer",
        "created_at": _aware(row.created_at).isoformat() if row.created_at else None,
        "expires_at": _aware(row.expires_at).isoformat() if row.expires_at else None,
        "last_used_at": _aware(row.last_used_at).isoformat() if row.last_used_at else None,
        "revoked": row.revoked_at is not None,
    }


def verify_api_key(db: Session, presented: str) -> ApiKey | None:
    """Resolve a presented key to its row, or None (revoked/expired/bad)."""
    if not presented or len(presented) > 256 or not presented.startswith(API_KEY_PREFIX):
        return None
    rest = presented[len(API_KEY_PREFIX):]
    prefix, sep, _secret = rest.partition("_")
    if not sep or not prefix:
        return None
    digest = hashlib.sha256(presented.encode()).hexdigest()
    candidates = (db.query(ApiKey)
                  .filter(ApiKey.prefix == prefix, ApiKey.revoked_at.is_(None))
                  .limit(5).all())
    for row in candidates:
        if not hmac.compare_digest(row.key_hash, digest):
            continue
        if row.expires_at is not None and _aware(row.expires_at) <= _now():
            return None
        return row
    return None


def touch_api_key(db: Session, row: ApiKey) -> None:
    """Record last use, throttled so hot keys don't write every request."""
    last = _aware(row.last_used_at)
    if last is not None and (_now() - last) < timedelta(seconds=60):
        return
    row.last_used_at = _now()
    try:
        db.commit()
    except Exception:  # last-used bookkeeping must never fail a request
        db.rollback()


_key_limiter = None


def api_key_rate_ok(key_id: int) -> bool:
    """Per-key fixed-window limit (120/min), Redis-backed in production."""
    global _key_limiter
    if _key_limiter is None:
        from backend.security.rate_limit import FixedWindowRateLimiter
        from config.settings import settings

        shared = (settings.environment.lower() not in {"local", "development", "test"}
                  and not settings.celery_always_eager)
        _key_limiter = FixedWindowRateLimiter(
            max_per_minute=120,
            redis_url=settings.redis_url if shared else None,
            namespace="api-key")
    return _key_limiter.allow(f"key:{key_id}")


# ---------------------------------------------------------------- webhooks

def validate_webhook_url(url: str) -> str:
    """Public HTTPS only; DNS checked now and again at delivery."""
    from backend.security.http import public_destination

    cleaned = (url or "").strip()
    if not cleaned or len(cleaned) > 2048:
        raise ValueError("Enter a webhook URL (https, up to 2048 characters).")
    if urlsplit(cleaned).scheme != "https":
        raise ValueError("Webhook URLs must use https so signed payloads stay private in transit.")
    try:
        public_destination(cleaned)
    except RuntimeError as exc:
        raise ValueError(str(exc)) from exc
    return cleaned


def create_webhook(db: Session, *, user_id: int, url: str,
                   event_types: list[str], enabled: bool = False) -> tuple[WebhookEndpoint, str]:
    """Create an endpoint; returns (row, signing-secret-once)."""
    from backend.security.crypto import encrypt_token

    cleaned_url = validate_webhook_url(url)
    events = sorted({e for e in (event_types or []) if e in EVENT_TYPES})
    if not events:
        raise ValueError("Pick at least one event type.")
    count = db.query(WebhookEndpoint).filter(WebhookEndpoint.user_id == user_id).count()
    if count >= MAX_WEBHOOKS_PER_USER:
        raise ValueError(f"At most {MAX_WEBHOOKS_PER_USER} webhooks per account.")
    secret = "whsec_" + secrets.token_urlsafe(32)
    row = WebhookEndpoint(
        user_id=user_id, url=cleaned_url,
        secret_encrypted=encrypt_token(secret),
        event_types=events, enabled=bool(enabled))
    db.add(row)
    db.commit()
    db.refresh(row)
    return row, secret


def webhook_dict(row: WebhookEndpoint) -> dict:
    """Public shape — never the signing secret (shown once at creation)."""
    return {
        "id": row.id, "url": row.url, "event_types": list(row.event_types or []),
        "enabled": bool(row.enabled),
        "created_at": _aware(row.created_at).isoformat() if row.created_at else None,
    }


def delivery_dict(row: WebhookDelivery) -> dict:
    return {
        "id": row.id, "endpoint_id": row.endpoint_id,
        "event_type": row.event_type, "event_id": row.event_id,
        "status": row.status, "attempts": row.attempts,
        "last_status_code": row.last_status_code, "last_error": row.last_error,
        "created_at": _aware(row.created_at).isoformat() if row.created_at else None,
        "delivered_at": _aware(row.delivered_at).isoformat() if row.delivered_at else None,
        "next_attempt_at": (_aware(row.next_attempt_at).isoformat()
                            if row.next_attempt_at else None),
    }


def sign_payload(secret: str, timestamp: int, body: bytes) -> str:
    mac = hmac.new(secret.encode(), f"{timestamp}.".encode() + body, hashlib.sha256)
    return "sha256=" + mac.hexdigest()


def emit_event(db: Session, *, user_id: int, event_type: str,
               event_id: str, data: dict) -> int:
    """Queue deliveries for enabled endpoints subscribed to the event.

    Idempotent per (endpoint, event_id). Commits; returns rows created.
    Best-effort by contract of callers — emission must never break the
    action that produced the event, so callers wrap in try/except.
    """
    if event_type not in EVENT_TYPES:
        raise ValueError(f"Unknown webhook event type: {event_type}")
    # Wave 18: payloads are ids/snippets by contract; an unbounded
    # data dict would bloat every delivery row and retry body.
    try:
        if len(json.dumps(data, default=str)) > 32768:
            data = {"truncated": True,
                    "note": "event data exceeded the 32 KiB webhook cap"}
    except (TypeError, ValueError):
        data = {"truncated": True, "note": "event data was not JSON-safe"}
    endpoints = (db.query(WebhookEndpoint)
                 .filter(WebhookEndpoint.user_id == user_id,
                         WebhookEndpoint.enabled.is_(True))
                 .limit(MAX_WEBHOOKS_PER_USER).all())
    created = 0
    for endpoint in endpoints:
        if event_type not in (endpoint.event_types or []):
            continue
        exists = (db.query(WebhookDelivery.id)
                  .filter(WebhookDelivery.endpoint_id == endpoint.id,
                          WebhookDelivery.event_id == event_id).first())
        if exists:
            continue
        db.add(WebhookDelivery(
            endpoint_id=endpoint.id, user_id=user_id, event_type=event_type,
            event_id=event_id,
            payload={"event": event_type, "event_id": event_id,
                     "created_at": _now().isoformat(), "data": data},
            status="pending", attempts=0, next_attempt_at=_now()))
        created += 1
    if created:
        try:
            db.commit()
        except IntegrityError:  # concurrent emit of the same event
            db.rollback()
            return 0
    return created


def emit_event_best_effort(*, user_id: int, event_type: str,
                           event_id: str, data: dict) -> None:
    """Emit from code paths that must not fail because of webhooks."""
    try:
        from backend.db.session import SessionLocal

        with SessionLocal() as db:
            emit_event(db, user_id=user_id, event_type=event_type,
                       event_id=event_id, data=data)
    except Exception:
        logger.exception("webhook emit failed for %s", event_type)


def attempt_delivery(db: Session, delivery: WebhookDelivery, *,
                     post=None, now: datetime | None = None) -> WebhookDelivery:
    """One signed delivery attempt; schedules bounded backoff on failure.

    ``post`` is injectable for tests; production uses SSRF-safe
    ``safe_post`` (DNS-pinned, no redirects, bounded response).
    """
    from backend.security.crypto import decrypt_token

    now = _aware(now) or _now()
    if delivery.status != "pending":
        # Wave 18: terminal rows must never redeliver — a direct call
        # (or a stale in-memory row) previously re-POSTed delivered/
        # failed events, breaking receiver-side idempotency promises.
        return delivery
    # Claim with a lease before the POST: concurrent cron ticks both
    # selected the same due row and both delivered it. The CAS moves
    # next_attempt_at 15 minutes out; only the winner proceeds, and a
    # crash mid-POST leaves it due again after the lease (at-least-
    # once, receivers dedupe on X-Agentic-Event-Id). Wave 59: the CAS
    # must also match the exact next_attempt_at the caller observed —
    # attempts/status do not change on claim, so without it a second
    # tick holding a stale snapshot matched the same predicate after
    # the winner committed its lease and delivered a duplicate.
    # Matching the observed value (not due-ness) keeps the direct
    # manual-retry contract: a fresh caller may attempt before the
    # backoff elapses, a stale one may not.
    observed_next = _aware(delivery.next_attempt_at)
    claimed = (db.query(WebhookDelivery)
               .filter(WebhookDelivery.id == delivery.id,
                       WebhookDelivery.status == "pending",
                       WebhookDelivery.attempts == int(delivery.attempts or 0),
                       WebhookDelivery.next_attempt_at.is_(None)
                       if observed_next is None
                       else WebhookDelivery.next_attempt_at == observed_next)
               .update({WebhookDelivery.next_attempt_at: now + timedelta(minutes=15)},
                       synchronize_session=False))
    if not claimed:
        db.rollback()
        db.refresh(delivery)
        return delivery
    db.commit()
    db.refresh(delivery)
    endpoint = db.get(WebhookEndpoint, delivery.endpoint_id)
    if endpoint is not None and endpoint.user_id != delivery.user_id:
        # Wave 19: a delivery must never be sent to an endpoint owned
        # by a different tenant (corrupt/reassigned row defence).
        delivery.status = "failed"
        delivery.last_error = "endpoint ownership mismatch"
        delivery.next_attempt_at = None
        db.commit()
        return delivery
    if endpoint is None or not endpoint.enabled:
        delivery.status = "failed"
        delivery.last_error = "endpoint deleted or disabled"
        delivery.next_attempt_at = None
        db.commit()
        return delivery
    body = json.dumps(delivery.payload or {}, separators=(",", ":"),
                      sort_keys=True).encode()
    timestamp = int(time.time())
    try:
        secret = decrypt_token(endpoint.secret_encrypted)
    except Exception:
        delivery.status = "failed"
        delivery.last_error = "signing secret cannot be decrypted on this server"
        delivery.next_attempt_at = None
        db.commit()
        return delivery
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "AgenticSocialMediaManager-Webhooks/1.0",
        "X-Agentic-Event": delivery.event_type,
        "X-Agentic-Event-Id": delivery.event_id,
        "X-Agentic-Timestamp": str(timestamp),
        "X-Agentic-Signature": sign_payload(secret, timestamp, body),
    }
    delivery.attempts = int(delivery.attempts or 0) + 1
    try:
        if post is None:
            from backend.security.http import safe_post

            response = safe_post(endpoint.url, body=body, headers=headers,
                                 timeout=DELIVERY_TIMEOUT_SECONDS)
        else:
            response = post(endpoint.url, body=body, headers=headers,
                            timeout=DELIVERY_TIMEOUT_SECONDS)
        delivery.last_status_code = int(response.status_code)
        if 200 <= response.status_code < 300:
            delivery.status = "delivered"
            delivery.delivered_at = now
            delivery.next_attempt_at = None
            delivery.last_error = None
        else:
            # 3xx included: redirects are not followed (see safe_post).
            delivery.last_error = f"receiver returned HTTP {response.status_code}"
            _schedule_retry(delivery, now)
    except Exception as exc:  # DNS/SSRF block, timeout, connection error
        delivery.last_status_code = None
        # Scrub: transport errors can embed the webhook URL (which may
        # carry a query-string secret) — never persist it verbatim.
        from backend.errors import safe_error_message

        delivery.last_error = safe_error_message(
            exc, f"delivery failed ({type(exc).__name__})")[:500]
        _schedule_retry(delivery, now)
    db.commit()
    return delivery


def _schedule_retry(delivery: WebhookDelivery, now: datetime) -> None:
    if delivery.attempts >= MAX_DELIVERY_ATTEMPTS:
        delivery.status = "failed"
        delivery.next_attempt_at = None
    else:
        delivery.status = "pending"
        delay = _BACKOFF_SECONDS[min(delivery.attempts - 1, len(_BACKOFF_SECONDS) - 1)]
        delivery.next_attempt_at = now + timedelta(seconds=delay)


def process_due_deliveries(db: Session, *, limit: int = 20, post=None,
                           now: datetime | None = None) -> dict:
    """Attempt due pending deliveries (cron tick). Bounded per run."""
    now = _aware(now) or _now()
    cap = max(1, min(int(limit), 100))
    # Wave 18 fairness: oldest-first alone let one user's failing
    # endpoint backlog fill every batch. Bounded candidate window,
    # then round-robin across users (due order kept per user).
    candidates = (db.query(WebhookDelivery)
           .filter(WebhookDelivery.status == "pending",
                   WebhookDelivery.next_attempt_at.isnot(None),
                   WebhookDelivery.next_attempt_at <= now)
           .order_by(WebhookDelivery.next_attempt_at.asc(), WebhookDelivery.id.asc())
           .limit(cap * 10).all())
    by_user: dict[int, list] = {}
    for row in candidates:
        by_user.setdefault(row.user_id, []).append(row)
    due: list = []
    queues = list(by_user.values())
    while queues and len(due) < cap:
        for queue in list(queues):
            if len(due) >= cap:
                break
            due.append(queue.pop(0))
            if not queue:
                queues.remove(queue)
    delivered = failed = retried = 0
    for delivery in due:
        attempt_delivery(db, delivery, post=post, now=now)
        if delivery.status == "delivered":
            delivered += 1
        elif delivery.status == "failed":
            failed += 1
        else:
            retried += 1
    return {"attempted": len(due), "delivered": delivered,
            "failed": failed, "retried": retried}
