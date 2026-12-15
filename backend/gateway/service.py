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
- Queue depth, prompt size, and request lifetime are capped.
- Logs never contain prompts, responses, or secrets.
"""
from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from backend.models.gateway_request import GatewayRequest
from config.settings import settings

logger = logging.getLogger(__name__)

KINDS = {"text", "image", "video"}


class GatewayError(RuntimeError):
    """Provider-facing gateway failure (timeout, queue full, failed)."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def sweep_expired(db: Session) -> int:
    """Mark pending/processing rows past expiry as expired (lazy)."""
    now = _now()
    rows = (
        db.query(GatewayRequest)
        .filter(GatewayRequest.status.in_(["pending", "processing"]))
        .filter(GatewayRequest.expires_at.isnot(None))
        .filter(GatewayRequest.expires_at < now)
        .all()
    )
    for row in rows:
        row.status = "expired"
        row.error = row.error or "gateway request expired before an answer arrived"
        row.completed_at = now
    if rows:
        db.commit()
    return len(rows)


def pending_count(db: Session) -> int:
    sweep_expired(db)
    return (
        db.query(GatewayRequest)
        .filter(GatewayRequest.status == "pending")
        .count()
    )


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
        raise GatewayError(f"unknown gateway request kind: {kind}")
    prompt_chars = sum(len(str(v)) for v in prompt.values())
    if prompt_chars > settings.muse_gateway_max_prompt_chars:
        raise GatewayError(
            f"gateway prompt too large ({prompt_chars} chars, "
            f"cap {settings.muse_gateway_max_prompt_chars})"
        )
    sweep_expired(db)
    active = (
        db.query(GatewayRequest)
        .filter(GatewayRequest.status.in_(["pending", "processing"]))
        .count()
    )
    if active >= settings.muse_gateway_max_pending:
        raise GatewayError(
            f"gateway queue full ({active} active, cap "
            f"{settings.muse_gateway_max_pending}); retry later"
        )
    ttl = ttl_seconds or (settings.muse_gateway_timeout_s + 120)
    row = GatewayRequest(
        id=str(uuid.uuid4()),
        kind=kind,
        status="pending",
        user_id=user_id,
        prompt_json=prompt,
        params_json=params or {},
        expires_at=_now() + timedelta(seconds=ttl),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    logger.info("gateway request queued kind=%s id=%s", kind, row.id)
    return row


def claim(db: Session, *, limit: int = 5) -> list[GatewayRequest]:
    sweep_expired(db)
    limit = max(1, min(int(limit or 5), 20))
    rows = (
        db.query(GatewayRequest)
        .filter(GatewayRequest.status == "pending")
        .order_by(GatewayRequest.created_at.asc())
        .limit(limit)
        .all()
    )
    now = _now()
    for row in rows:
        row.status = "processing"
        row.claimed_at = now
    if rows:
        db.commit()
    return rows


def respond(
    db: Session,
    *,
    request_id: str,
    response_text: str | None = None,
    media_url: str | None = None,
) -> GatewayRequest | None:
    row = db.get(GatewayRequest, request_id)
    if row is None or row.status in {"done", "failed", "expired"}:
        return row
    row.status = "done"
    row.response_text = response_text
    row.media_url = media_url
    row.error = None
    row.completed_at = _now()
    db.commit()
    db.refresh(row)
    logger.info("gateway request done kind=%s id=%s", row.kind, row.id)
    return row


def fail(db: Session, *, request_id: str, error: str) -> GatewayRequest | None:
    row = db.get(GatewayRequest, request_id)
    if row is None or row.status in {"done", "failed", "expired"}:
        return row
    row.status = "failed"
    row.error = (error or "gateway request failed")[:2000]
    row.completed_at = _now()
    db.commit()
    db.refresh(row)
    return row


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
