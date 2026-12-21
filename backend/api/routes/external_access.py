"""Wave 8 API: API keys (account, owner-only) + webhooks (notifications).

Plaintext keys / signing secrets appear exactly once, in the create
response. List/get never return them (or hashes/ciphertext). Webhook
management needs workspace admin+ (router role guard); API-key
management sits under /account (owner-only). API-key-authenticated
requests are refused on both surfaces in ``security.auth``.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from typing import Annotated

from pydantic import Field
from backend.validation import StrictBaseModel
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from backend.db.session import get_db
from backend.external_access import (
    EVENT_TYPES, api_key_dict, attempt_delivery, create_api_key,
    create_webhook, delivery_dict, emit_event, validate_webhook_url,
    webhook_dict,
)
from backend.models.external_access import ApiKey, WebhookDelivery, WebhookEndpoint
from backend.security.audit import record_security_event
from backend.security.auth import require_user
from backend.security.roles import effective_owner_id
from backend.validation import unwrap_query_default

api_keys_router = APIRouter()
webhooks_router = APIRouter()


class ApiKeyCreate(StrictBaseModel):
    name: str = Field(min_length=1, max_length=120)
    scopes: list[Annotated[str, Field(max_length=32)]] = Field(default_factory=lambda: ["read"], max_length=4)
    role: str = Field(default="viewer", max_length=16)
    expires_in_days: int | None = Field(default=None, ge=1, le=3650)


class WebhookCreate(StrictBaseModel):
    url: str = Field(min_length=1, max_length=2048)
    event_types: list[Annotated[str, Field(max_length=48)]] = Field(default_factory=list, max_length=8)
    enabled: bool = False


class WebhookPatch(StrictBaseModel):
    url: str | None = Field(default=None, max_length=2048)
    event_types: list[Annotated[str, Field(max_length=48)]] | None = Field(default=None, max_length=8)
    enabled: bool | None = None


def _owner(request: Request) -> int:
    user = require_user(request)
    return effective_owner_id(request, user.id)


def _actor(request: Request) -> int:
    return require_user(request).id


# ---------------------------------------------------------------- API keys

@api_keys_router.get("")
def list_api_keys(request: Request,
                  db: Session = Depends(get_db),
                  limit: int = Query(50, ge=1, le=200),
                  offset: int = Query(0, ge=0, le=100000)) -> dict:
    limit, offset = unwrap_query_default(limit), unwrap_query_default(offset)
    owner_id = _owner(request)
    rows_q = (db.query(ApiKey).filter(ApiKey.user_id == owner_id)
              .order_by(ApiKey.id.desc()))
    total = rows_q.count()
    rows = rows_q.offset(offset).limit(limit).all()
    return {"items": [api_key_dict(r) for r in rows],
            "total": total, "limit": limit, "offset": offset}


@api_keys_router.post("", status_code=201)
def create_api_key_endpoint(payload: ApiKeyCreate, request: Request,
                            db: Session = Depends(get_db)) -> dict:
    owner_id = _owner(request)
    expires_at = None
    if payload.expires_in_days:
        from datetime import timedelta

        expires_at = datetime.now(timezone.utc) + timedelta(days=payload.expires_in_days)
    try:
        row, plaintext = create_api_key(
            db, user_id=owner_id, name=payload.name, scopes=payload.scopes,
            role=payload.role, expires_at=expires_at)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    # Audit (wave 14): key creation is a credential mint — record who,
    # never the key/prefix secret material beyond the row id.
    record_security_event(
        db, owner_id=owner_id, actor_id=_actor(request),
        event_type="api_key_created",
        detail=f"key={row.id} role={row.role} scopes={','.join(row.scopes or [])}")
    db.commit()
    return {**api_key_dict(row), "api_key": plaintext,
            "warning": "Copy this key now — it is shown only once and cannot be recovered."}


@api_keys_router.delete("/{key_id}")
def revoke_api_key(key_id: int, request: Request,
                   db: Session = Depends(get_db)) -> dict:
    owner_id = _owner(request)
    row = (db.query(ApiKey)
           .filter(ApiKey.id == key_id, ApiKey.user_id == owner_id).first())
    if row is None:
        raise HTTPException(404, "API key not found")
    if row.revoked_at is None:
        row.revoked_at = datetime.now(timezone.utc)
        record_security_event(
            db, owner_id=owner_id, actor_id=_actor(request),
            event_type="api_key_revoked", detail=f"key={row.id}")
        db.commit()
    return {"ok": True, "revoked": True}


@api_keys_router.post("/{key_id}/rotate", status_code=201)
def rotate_api_key(key_id: int, request: Request,
                   db: Session = Depends(get_db)) -> dict:
    """Wave 31: one-click rotation — mint a replacement with the same
    name/scopes/role (and the same remaining lifetime, if the old key
    had an expiry) and revoke the old key in the same transaction, so
    a leaked or expiring key never needs a manual create+revoke dance
    with a window where both or neither work."""
    owner_id = _owner(request)
    row = (db.query(ApiKey)
           .filter(ApiKey.id == key_id, ApiKey.user_id == owner_id).first())
    if row is None:
        raise HTTPException(404, "API key not found")
    if row.revoked_at is not None:
        raise HTTPException(409, "That key is already revoked — create a new one instead")
    expires_at = None
    if row.expires_at is not None:
        old_expiry = row.expires_at
        if old_expiry.tzinfo is None:
            old_expiry = old_expiry.replace(tzinfo=timezone.utc)
        remaining = old_expiry - datetime.now(timezone.utc)
        if remaining.total_seconds() <= 0:
            raise HTTPException(409, "That key has expired — create a new one instead")
        # Same remaining lifetime from now, so rotation never silently
        # extends a key beyond the window its owner chose.
        expires_at = datetime.now(timezone.utc) + remaining
    # Revoke-then-mint inside create_api_key's commit: flushing the
    # revocation first means rotation still works at the active-key
    # cap, and a failed mint rolls the revocation back.
    row.revoked_at = datetime.now(timezone.utc)
    db.flush()
    try:
        new_row, plaintext = create_api_key(
            db, user_id=owner_id, name=row.name, scopes=list(row.scopes or []),
            role=row.role, expires_at=expires_at)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc
    record_security_event(
        db, owner_id=owner_id, actor_id=_actor(request),
        event_type="api_key_rotated",
        detail=f"old={row.id} new={new_row.id} role={new_row.role}")
    db.commit()
    return {**api_key_dict(new_row), "api_key": plaintext,
            "rotated_from": row.id,
            "warning": "Copy this key now — it is shown only once. The old key has been revoked."}


# ---------------------------------------------------------------- webhooks

@webhooks_router.get("")
def list_webhooks(request: Request,
                  db: Session = Depends(get_db),
                  limit: int = Query(50, ge=1, le=200),
                  offset: int = Query(0, ge=0, le=100000)) -> dict:
    limit, offset = unwrap_query_default(limit), unwrap_query_default(offset)
    owner_id = _owner(request)
    rows_q = (db.query(WebhookEndpoint).filter(WebhookEndpoint.user_id == owner_id)
              .order_by(WebhookEndpoint.id.desc()))
    total = rows_q.count()
    rows = rows_q.offset(offset).limit(limit).all()
    return {"items": [webhook_dict(r) for r in rows],
            "event_types": list(EVENT_TYPES),
            "total": total, "limit": limit, "offset": offset}


@webhooks_router.post("", status_code=201)
def create_webhook_endpoint(payload: WebhookCreate, request: Request,
                            db: Session = Depends(get_db)) -> dict:
    owner_id = _owner(request)
    try:
        row, secret = create_webhook(
            db, user_id=owner_id, url=payload.url,
            event_types=payload.event_types, enabled=payload.enabled)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except RuntimeError as exc:  # encryption key not configured
        raise HTTPException(503, "Webhook secrets cannot be stored on this server yet.") from exc
    record_security_event(
        db, owner_id=owner_id, actor_id=_actor(request),
        event_type="webhook_created",
        detail=f"webhook={row.id} enabled={bool(row.enabled)}")
    db.commit()
    return {**webhook_dict(row), "signing_secret": secret,
            "warning": "Copy this signing secret now — it is shown only once."}


def _owned_webhook(db: Session, owner_id: int, webhook_id: int) -> WebhookEndpoint:
    row = (db.query(WebhookEndpoint)
           .filter(WebhookEndpoint.id == webhook_id,
                   WebhookEndpoint.user_id == owner_id).first())
    if row is None:
        raise HTTPException(404, "Webhook not found")
    return row


@webhooks_router.patch("/{webhook_id}")
def patch_webhook(webhook_id: int, payload: WebhookPatch, request: Request,
                  db: Session = Depends(get_db)) -> dict:
    owner_id = _owner(request)
    row = _owned_webhook(db, owner_id, webhook_id)
    try:
        if payload.url is not None:
            row.url = validate_webhook_url(payload.url)
        if payload.event_types is not None:
            events = sorted({e for e in payload.event_types if e in EVENT_TYPES})
            if not events:
                raise ValueError("Pick at least one event type.")
            row.event_types = events
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc
    if payload.enabled is not None:
        row.enabled = bool(payload.enabled)
    record_security_event(
        db, owner_id=owner_id, actor_id=_actor(request),
        event_type="webhook_updated",
        detail=f"webhook={row.id} enabled={bool(row.enabled)}")
    db.commit()
    db.refresh(row)
    return webhook_dict(row)


@webhooks_router.delete("/{webhook_id}")
def delete_webhook(webhook_id: int, request: Request,
                   db: Session = Depends(get_db)) -> dict:
    owner_id = _owner(request)
    row = _owned_webhook(db, owner_id, webhook_id)
    record_security_event(
        db, owner_id=owner_id, actor_id=_actor(request),
        event_type="webhook_deleted", detail=f"webhook={row.id}")
    db.query(WebhookDelivery).filter(
        WebhookDelivery.endpoint_id == row.id).delete(synchronize_session=False)
    db.delete(row)
    db.commit()
    return {"ok": True, "deleted": True}


@webhooks_router.post("/{webhook_id}/test")
def test_webhook(webhook_id: int, request: Request,
                 db: Session = Depends(get_db)) -> dict:
    """Send one signed test delivery now (endpoint must be enabled)."""
    owner_id = _owner(request)
    row = _owned_webhook(db, owner_id, webhook_id)
    if not row.enabled:
        raise HTTPException(409, "Enable the webhook before sending a test.")
    event_type = (row.event_types or ["post.published"])[0]
    event_id = f"test:{row.id}:{int(datetime.now(timezone.utc).timestamp())}"
    emit_event(db, user_id=owner_id, event_type=event_type, event_id=event_id,
               data={"test": True, "message": "Test delivery from Agentic AI Social Media Manager."})
    delivery = (db.query(WebhookDelivery)
                .filter(WebhookDelivery.endpoint_id == row.id,
                        WebhookDelivery.event_id == event_id).first())
    if delivery is None:  # pragma: no cover - emit just created it
        raise HTTPException(500, "Test delivery could not be queued")
    attempt_delivery(db, delivery)
    return {"delivery": delivery_dict(delivery)}


@webhooks_router.get("/deliveries")
def list_deliveries(request: Request, limit: int = 50, offset: int = 0,
                    status: str = "", event_type: str = "",
                    endpoint_id: int | None = None, q: str = "",
                    db: Session = Depends(get_db)) -> dict:
    """Wave 37 delivery-log search: the log was latest-20-only with no
    way to find the one failed delivery a receiver is asking about."""
    owner_id = _owner(request)
    if not 1 <= limit <= 200 or not 0 <= offset <= 100000:
        raise HTTPException(422, "Invalid pagination")
    base = db.query(WebhookDelivery).filter(WebhookDelivery.user_id == owner_id)
    if endpoint_id is not None:
        base = base.filter(WebhookDelivery.endpoint_id == endpoint_id)
    if event_type.strip():
        base = base.filter(WebhookDelivery.event_type == event_type.strip()[:48])
    term = " ".join((q or "").split())[:120]
    if term:
        pattern = "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        base = base.filter(or_(
            WebhookDelivery.event_type.ilike(pattern, escape="\\"),
            WebhookDelivery.event_id.ilike(pattern, escape="\\"),
            WebhookDelivery.last_error.ilike(pattern, escape="\\"),
            WebhookDelivery.status.ilike(pattern, escape="\\")))
    status_counts = {value: count for value, count in base.with_entities(
        WebhookDelivery.status, func.count(WebhookDelivery.id))
        .group_by(WebhookDelivery.status).all()}
    query = base
    if status.strip() in ("pending", "delivered", "failed"):
        query = query.filter(WebhookDelivery.status == status.strip())
    total = query.count()
    rows = (query.order_by(WebhookDelivery.id.desc())
            .offset(offset).limit(limit).all())
    return {"items": [delivery_dict(r) for r in rows], "total": total,
            "offset": offset, "limit": limit, "status_counts": status_counts}


@webhooks_router.post("/deliveries/{delivery_id}/retry")
def retry_delivery(delivery_id: int, request: Request,
                   db: Session = Depends(get_db)) -> dict:
    """Wave 37: retry one delivery now.

    Failed (retries exhausted / endpoint was disabled) gets a fresh
    bounded attempt budget; pending attempts immediately instead of
    waiting out its backoff. Delivered refuses — receivers dedupe on
    the event id, but a silent re-send is never what "retry" means.
    The endpoint must currently be enabled.
    """
    owner_id = _owner(request)
    row = (db.query(WebhookDelivery)
           .filter(WebhookDelivery.id == delivery_id,
                   WebhookDelivery.user_id == owner_id).first())
    if row is None:
        raise HTTPException(404, "Delivery not found")
    if row.status == "delivered":
        raise HTTPException(409, "This delivery already succeeded; send a test instead")
    endpoint = db.get(WebhookEndpoint, row.endpoint_id)
    if endpoint is None or endpoint.user_id != owner_id:
        raise HTTPException(409, "The webhook for this delivery no longer exists")
    if not endpoint.enabled:
        raise HTTPException(409, "Enable the webhook before retrying its deliveries")
    if row.status == "failed":
        row.status = "pending"
        row.attempts = 0
        row.next_attempt_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(row)
    attempt_delivery(db, row)
    return {"delivery": delivery_dict(row)}
