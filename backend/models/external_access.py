"""Wave 8 external access: scoped API keys + outgoing webhooks.

API keys are stored only as a SHA-256 hash (the plaintext is shown once
at creation). Webhook signing secrets must be recoverable to sign, so
they are Fernet-encrypted at rest like Page tokens — never plaintext,
never returned by the API after creation.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (Boolean, DateTime, ForeignKey, Index, Integer, JSON,
                        String, Text, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ApiKey(Base):
    """One scoped key for external automation, bound to one workspace.

    ``user_id`` is the workspace owner the key acts on; ``role`` caps what
    it may do inside that workspace (viewer/editor/admin — never owner,
    never account management). ``scopes`` is a JSON list drawn from
    {"read", "write"}.
    """

    __tablename__ = "api_keys"
    __table_args__ = (
        Index("idx_api_keys_user", "user_id"),
        Index("idx_api_keys_prefix", "prefix"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    # Public lookup part of the key ("agk_<prefix>_<secret>"); not secret.
    prefix: Mapped[str] = mapped_column(String(32), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    scopes: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    role: Mapped[str] = mapped_column(String(16), default="viewer", nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False)


class WebhookEndpoint(Base):
    """One user-configured outgoing webhook. None exist by default."""

    __tablename__ = "webhook_endpoints"
    __table_args__ = (Index("idx_webhook_endpoints_user", "user_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    # Fernet ciphertext of the HMAC signing secret.
    secret_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    event_types: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False)


class WebhookDelivery(Base):
    """One delivery attempt log row per (endpoint, event).

    ``event_id`` is stable per underlying event, so re-emitting the same
    event never creates a second delivery for an endpoint. Retries update
    this row (attempts / next_attempt_at) instead of spawning new ones.
    """

    __tablename__ = "webhook_deliveries"
    __table_args__ = (
        UniqueConstraint("endpoint_id", "event_id",
                         name="uq_webhook_delivery_endpoint_event"),
        Index("idx_webhook_deliveries_user_created", "user_id", "created_at"),
        Index("idx_webhook_deliveries_due", "status", "next_attempt_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    endpoint_id: Mapped[int] = mapped_column(
        ForeignKey("webhook_endpoints.id", ondelete="CASCADE"),
        index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    event_type: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    # pending | delivered | failed (failed = retries exhausted)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    last_status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False)
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
