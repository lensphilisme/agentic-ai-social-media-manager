"""Wave 8 API: API keys (account, owner-only) + webhooks (notifications).

Plaintext keys / signing secrets appear exactly once, in the create
response. List/get never return them (or hashes/ciphertext). Webhook
management needs workspace admin+ (router role guard); API-key
management sits under /account (owner-only). API-key-authenticated
requests are refused on both surfaces in ``security.auth``.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field
from backend.validation import StrictBaseModel
from sqlalchemy.orm import Session

from backend.db.session import get_db
from backend.external_access import (
    EVENT_TYPES, api_key_dict, attempt_delivery, create_api_key,
    create_webhook, delivery_dict, emit_event, validate_webhook_url,
    webhook_dict,
)
from backend.models.external_access import ApiKey, WebhookDelivery, WebhookEndpoint
from backend.security.auth import require_user
from backend.security.roles import effective_owner_id

api_keys_router = APIRouter()
webhooks_router = APIRouter()


class ApiKeyCreate(StrictBaseModel):
    name: str = Field(min_length=1, max_length=120)
    scopes: list[str] = Field(default_factory=lambda: ["read"], max_length=4)
    role: str = "viewer"
    expires_in_days: int | None = Field(default=None, ge=1, le=3650)


class WebhookCreate(StrictBaseModel):
    url: str = Field(min_length=1, max_length=2048)
    event_types: list[str] = Field(default_factory=list, max_length=8)
    enabled: bool = False


class WebhookPatch(StrictBaseModel):
    url: str | None = Field(default=None, max_length=2048)
    event_types: list[str] | None = Field(default=None, max_length=8)
    enabled: bool | None = None


def _owner(request: Request) -> int:
    user = require_user(request)
    return effective_owner_id(request, user.id)


# ---------------------------------------------------------------- API keys

@api_keys_router.get("")
def list_api_keys(request: Request, db: Session = Depends(get_db)) -> dict:
    owner_id = _owner(request)
    rows = (db.query(ApiKey).filter(ApiKey.user_id == owner_id)
            .order_by(ApiKey.id.desc()).limit(50).all())
    return {"items": [api_key_dict(r) for r in rows]}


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
        db.commit()
    return {"ok": True, "revoked": True}


# ---------------------------------------------------------------- webhooks

@webhooks_router.get("")
def list_webhooks(request: Request, db: Session = Depends(get_db)) -> dict:
    owner_id = _owner(request)
    rows = (db.query(WebhookEndpoint).filter(WebhookEndpoint.user_id == owner_id)
            .order_by(WebhookEndpoint.id.desc()).limit(50).all())
    return {"items": [webhook_dict(r) for r in rows], "event_types": list(EVENT_TYPES)}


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
    db.commit()
    db.refresh(row)
    return webhook_dict(row)


@webhooks_router.delete("/{webhook_id}")
def delete_webhook(webhook_id: int, request: Request,
                   db: Session = Depends(get_db)) -> dict:
    owner_id = _owner(request)
    row = _owned_webhook(db, owner_id, webhook_id)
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
                    db: Session = Depends(get_db)) -> dict:
    owner_id = _owner(request)
    if not 1 <= limit <= 200 or not 0 <= offset <= 100000:
        raise HTTPException(422, "Invalid pagination")
    rows = (db.query(WebhookDelivery)
            .filter(WebhookDelivery.user_id == owner_id)
            .order_by(WebhookDelivery.id.desc())
            .offset(offset).limit(limit).all())
    return {"items": [delivery_dict(r) for r in rows]}
