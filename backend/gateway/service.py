"""Live Muse gateway: queue broker between the app and Muse.

Pattern adapted from the user's Dani gateway example: model calls are
queued, the personal agent is woken by a hook polling the pending
count, claims work over secret-authenticated endpoints, and posts
back model output or generated media. Unlike the local example, the
broker lives inside this backend so the deployed app can reach it.

Safety model:
- Claim/respond/fail require the shared ``CRON_SECRET`` header;
  unset secret means the internal endpoints are disabled (503).
- Pending-count is public but returns only a number (hook detectors
  must not carry secrets).
- Prompt content is untrusted data. It is answered as model output
  only — never executed, never treated as agent instructions.
- Queue depth (global and per user), prompt size, params size, and
  request lifetime are capped.
- State transitions are compare-and-set UPDATEs guarded on the
  current status (and expiry), so concurrent claimants get disjoint
  rows and a respond/fail that arrives after a terminal state or
  expiry is rejected (409 at the route) instead of overwriting it.
- Logs never contain prompts, responses, or secrets.
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import func, or_, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from backend.models.gateway_request import GatewayRequest
from config.settings import settings

logger = logging.getLogger(__name__)

KINDS = {"text", "image", "video"}
TERMINAL = {"done", "failed", "expired"}
ACTIVE = ("pending", "processing")


class GatewayError(RuntimeError):
    """Provider-facing gateway failure (timeout, queue full, failed)."""


class GatewayQueueFull(GatewayError):
    """Global or per-user active-request cap reached (route: 429)."""


class GatewayValidationError(GatewayError):
    """Malformed enqueue/respond payload (route: 422)."""


class GatewayConflict(GatewayError):
    """Row already terminal/expired; transition rejected (route: 409)."""

    def __init__(self, status: str) -> None:
        self.status = status
        super().__init__(f"gateway request already {status}")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _not_expired(now: datetime):
    return or_(GatewayRequest.expires_at.is_(None), GatewayRequest.expires_at > now)


def sweep_expired(db: Session) -> int:
    """Mark pending/processing rows past expiry as expired (lazy).

    One conditional UPDATE, so a row concurrently completed by a
    respond CAS is never flipped to expired afterwards.
    """
    now = _now()
    count = (
        db.query(GatewayRequest)
        .filter(GatewayRequest.status.in_(ACTIVE))
        .filter(GatewayRequest.expires_at.isnot(None))
        .filter(GatewayRequest.expires_at <= now)
        .update(
            {
                GatewayRequest.status: "expired",
                GatewayRequest.error: func.coalesce(
                    GatewayRequest.error,
                    "gateway request expired before an answer arrived",
                ),
                GatewayRequest.completed_at: now,
            },
            synchronize_session=False,
        )
    )
    db.commit()
    return int(count or 0)


def pending_count(db: Session) -> int:
    sweep_expired(db)
    return (
        db.query(GatewayRequest)
        .filter(GatewayRequest.status == "pending")
        .count()
    )


def _validate_media_url(media_url: str) -> str:
    """Only http(s) URLs or our own stored-media paths may be recorded.

    The value is later rendered as an image/video source and handed
    to platform fetchers, so javascript:/data:/file:/protocol-relative
    and whitespace/control-smuggled values are rejected outright.
    """
    url = media_url.strip()
    if not url or url != media_url or any(ord(c) <= 0x20 or ord(c) == 0x7F for c in url):
        raise GatewayValidationError("media_url is not a valid URL")
    if url.startswith("/media-files/") and not url.startswith("//") and "\\" not in url:
        return url
    parts = urlsplit(url)
    if parts.scheme in {"http", "https"} and parts.netloc:
        return url
    raise GatewayValidationError("media_url must be an http(s) URL or a /media-files/ path")


def validate_params(params: dict[str, Any] | None) -> dict[str, Any]:
    """Params size/serializability cap, checked before any quota spend."""
    params = params or {}
    try:
        params_bytes = len(json.dumps(params, separators=(",", ":")).encode())
    except (TypeError, ValueError) as exc:
        raise GatewayValidationError("gateway params must be JSON-serializable") from exc
    if params_bytes > settings.muse_gateway_max_params_bytes:
        raise GatewayValidationError(
            f"gateway params too large ({params_bytes} bytes, "
            f"cap {settings.muse_gateway_max_params_bytes})"
        )
    return params


def enqueue(
    db: Session,
    *,
    kind: str,
    prompt: dict[str, Any],
    params: dict[str, Any] | None = None,
    user_id: int | None = None,
    ttl_seconds: int | None = None,
) -> GatewayRequest:
    if kind not in KINDS:
        raise GatewayValidationError(f"unknown gateway request kind: {kind}")
    prompt_chars = sum(len(str(v)) for v in prompt.values())
    if prompt_chars > settings.muse_gateway_max_prompt_chars:
        raise GatewayValidationError(
            f"gateway prompt too large ({prompt_chars} chars, "
            f"cap {settings.muse_gateway_max_prompt_chars})"
        )
    params = validate_params(params)
    sweep_expired(db)
    # Serialize the count-then-insert cap check on Postgres with a
    # transaction-scoped advisory lock; on SQLite the write itself
    # serializes (best-effort cap under a same-instant race).
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": 727003})
    active_q = db.query(GatewayRequest).filter(GatewayRequest.status.in_(ACTIVE))
    active = active_q.count()
    if active >= settings.muse_gateway_max_pending:
        db.rollback()
        raise GatewayQueueFull(
            f"gateway queue full ({active} active, cap "
            f"{settings.muse_gateway_max_pending}); retry later"
        )
    if user_id is not None:
        mine = active_q.filter(GatewayRequest.user_id == user_id).count()
        if mine >= settings.muse_gateway_max_pending_per_user:
            db.rollback()
            raise GatewayQueueFull(
                f"gateway queue full for this user ({mine} active, cap "
                f"{settings.muse_gateway_max_pending_per_user}); retry later"
            )
    ttl = ttl_seconds or (settings.muse_gateway_timeout_s + 120)
    row = GatewayRequest(
        id=str(uuid.uuid4()),
        kind=kind,
        status="pending",
        user_id=user_id,
        prompt_json=prompt,
        params_json=params,
        expires_at=_now() + timedelta(seconds=ttl),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    logger.info("gateway request queued kind=%s id=%s", kind, row.id)
    return row


def claim(db: Session, *, limit: int = 5) -> list[GatewayRequest]:
    """Atomically claim up to ``limit`` pending rows.

    Each row is taken with a CAS UPDATE guarded on status='pending'
    (and not expired); rowcount 0 means another claimant won it, so
    concurrent claims always return disjoint sets. Candidates are
    scanned in creation order, skipping rows lost to a race.
    """
    sweep_expired(db)
    limit = max(1, min(int(limit or 5), 20))
    claimed_ids: list[str] = []
    tried: set[str] = set()
    while len(claimed_ids) < limit:
        now = _now()
        q = (
            db.query(GatewayRequest.id)
            .filter(GatewayRequest.status == "pending")
            .filter(_not_expired(now))
            .order_by(GatewayRequest.created_at.asc(), GatewayRequest.id.asc())
        )
        if tried:
            q = q.filter(GatewayRequest.id.notin_(tried))
        candidates = [r[0] for r in q.limit(limit - len(claimed_ids)).all()]
        if not candidates:
            break
        for request_id in candidates:
            tried.add(request_id)
            # SQLite serializes writers with a DB lock; a concurrent
            # claim can surface "database is locked" instead of a
            # clean rowcount-0. Retry briefly -- the CAS guard, not
            # the lock, decides ownership.
            for attempt in range(10):
                try:
                    won = (
                        db.query(GatewayRequest)
                        .filter(
                            GatewayRequest.id == request_id,
                            GatewayRequest.status == "pending",
                            _not_expired(_now()),
                        )
                        .update(
                            {
                                GatewayRequest.status: "processing",
                                GatewayRequest.claimed_at: _now(),
                            },
                            synchronize_session=False,
                        )
                    )
                    db.commit()
                    break
                except OperationalError:
                    db.rollback()
                    if attempt == 9:
                        raise
                    time.sleep(0.02 * (attempt + 1))
            if won:
                claimed_ids.append(request_id)
                if len(claimed_ids) >= limit:
                    break
    if not claimed_ids:
        return []
    rows = db.query(GatewayRequest).filter(GatewayRequest.id.in_(claimed_ids)).all()
    by_id = {r.id: r for r in rows}
    return [by_id[i] for i in claimed_ids if i in by_id]


def _transition(
    db: Session, *, request_id: str, values: dict[str, Any]
) -> GatewayRequest | None:
    """CAS pending/processing (unexpired) -> terminal values.

    Returns the row, None when it does not exist, and raises
    GatewayConflict when it is already terminal or past expiry
    (marking it expired first in the latter case).
    """
    now = _now()
    for attempt in range(10):
        try:
            won = (
                db.query(GatewayRequest)
                .filter(
                    GatewayRequest.id == request_id,
                    GatewayRequest.status.in_(ACTIVE),
                    _not_expired(now),
                )
                .update(values, synchronize_session=False)
            )
            db.commit()
            break
        except OperationalError:
            db.rollback()
            if attempt == 9:
                raise
            time.sleep(0.02 * (attempt + 1))
    db.expire_all()
    row = db.get(GatewayRequest, request_id)
    if row is None:
        return None
    if won:
        return row
    if row.status in ACTIVE:
        # Lost only because expiry passed: record it, then conflict.
        sweep_expired(db)
        db.expire_all()
        row = db.get(GatewayRequest, request_id)
    raise GatewayConflict(row.status if row else "expired")


def respond(
    db: Session,
    *,
    request_id: str,
    response_text: str | None = None,
    media_url: str | None = None,
) -> GatewayRequest | None:
    """Complete a request. Empty/kind-mismatched answers are rejected
    before any state change; terminal/expired rows raise
    GatewayConflict; unknown ids return None."""
    text_value = (response_text or "").strip() or None
    media_value = _validate_media_url(media_url) if (media_url or "").strip() else None
    if text_value is None and media_value is None:
        raise GatewayValidationError("respond needs a non-empty response_text or media_url")
    existing = db.get(GatewayRequest, request_id)
    if existing is None:
        return None
    if existing.kind == "text" and text_value is None:
        raise GatewayValidationError("text gateway request needs response_text")
    if existing.kind in {"image", "video"} and media_value is None:
        raise GatewayValidationError(f"{existing.kind} gateway request needs media_url")
    row = _transition(
        db,
        request_id=request_id,
        values={
            GatewayRequest.status: "done",
            GatewayRequest.response_text: response_text if text_value else None,
            GatewayRequest.media_url: media_value,
            GatewayRequest.error: None,
            GatewayRequest.completed_at: _now(),
        },
    )
    if row is not None:
        logger.info("gateway request done kind=%s id=%s", row.kind, row.id)
    return row


def fail(db: Session, *, request_id: str, error: str) -> GatewayRequest | None:
    return _transition(
        db,
        request_id=request_id,
        values={
            GatewayRequest.status: "failed",
            GatewayRequest.error: (error or "gateway request failed")[:2000],
            GatewayRequest.completed_at: _now(),
        },
    )


def wait_for_result(
    db: Session,
    *,
    request_id: str,
    timeout_s: float | None = None,
    poll_s: float = 2.0,
) -> GatewayRequest:
    """Block until the request completes; raise GatewayError otherwise.

    The error message contains "timeout" on expiry so the existing
    FallbackProvider chain treats it as a transient provider failure
    and falls through to Gemini/OpenAI/Anthropic when configured.
    """
    timeout = settings.muse_gateway_timeout_s if timeout_s is None else timeout_s
    deadline = time.monotonic() + timeout
    while True:
        db.expire_all()
        row = db.get(GatewayRequest, request_id)
        if row is None:
            raise GatewayError("gateway request disappeared")
        if row.status == "done":
            return row
        if row.status in {"failed", "expired"}:
            raise GatewayError(
                f"gateway request {row.status}: {row.error or 'no detail'}"
                + (" (timeout)" if row.status == "expired" else "")
            )
        if time.monotonic() >= deadline:
            raise GatewayError(
                f"gateway timeout after {timeout:.0f}s waiting for Muse "
                f"(request {request_id} still {row.status})"
            )
        time.sleep(min(poll_s, max(0.05, deadline - time.monotonic())))


def request_payload(row: GatewayRequest) -> dict[str, Any]:
    """Full payload for the claiming agent (secret-authenticated)."""
    return {
        "id": row.id,
        "kind": row.kind,
        "prompt": row.prompt_json or {},
        "params": row.params_json or {},
        "created_at": _aware(row.created_at).isoformat() if row.created_at else None,
        "expires_at": _aware(row.expires_at).isoformat() if row.expires_at else None,
    }


def status_payload(row: GatewayRequest) -> dict[str, Any]:
    """App/UI-facing status (no prompt echo)."""
    return {
        "id": row.id,
        "kind": row.kind,
        "status": row.status,
        "response_text": row.response_text,
        "media_url": row.media_url,
        "error": row.error,
        "created_at": _aware(row.created_at).isoformat() if row.created_at else None,
        "completed_at": _aware(row.completed_at).isoformat() if row.completed_at else None,
    }
