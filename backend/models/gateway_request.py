from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, DateTime, Index, Integer, JSON, String, Text, func, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class GatewayRequest(Base):
    """One queued model call for the live Muse gateway.

    The deployed app has no paid LLM account; instead the content
    engine (provider ``muse``) and media helpers enqueue a request
    row here and wait. The user's personal agent (Muse) is woken by a
    hook polling the pending count, claims requests over the
    secret-authenticated internal endpoints, and posts back model
    output (text) or generated media (image/video). Prompt content is
    untrusted data: it is only ever answered as model output, never
    executed or treated as instructions to the agent.

    Status: ``pending`` | ``processing`` | ``done`` | ``failed`` |
    ``expired``.
    """

    __tablename__ = "gateway_requests"
    __table_args__ = (
        # Wave 14: claim scan / sweep / health / dedupe / fairness.
        Index("idx_gateway_status_expires", "status", "expires_at"),
        Index("idx_gateway_status_user_created", "status", "user_id", "created_at"),
        Index("idx_gateway_claimed_at", "claimed_at"),
        Index("idx_gateway_dedupe_lookup", "kind", "dedupe_hash", "user_id", "status"),
        # Wave 61: durable enqueue dedupe. At most one ACTIVE
        # (pending/processing) dedupe-eligible row per
        # (kind, dedupe_hash, owner); COALESCE maps the NULL system
        # bucket to -1 because unique indexes treat NULLs as
        # distinct on both Postgres and SQLite. Opt-out rows
        # (dedupe=False / no_cache / cache disabled) are excluded so
        # deliberate duplicates still enqueue. Mirrored as raw DDL
        # in backend/db/migrate.py UNIQUE_INDEXES for existing DBs
        # (best-effort there: legacy active duplicates skip the
        # index instead of bricking boot).
        Index(
            "uq_gateway_active_dedupe", "kind", "dedupe_hash",
            func.coalesce(text("user_id"), -1), unique=True,
            postgresql_where=text(
                "status IN ('pending', 'processing') "
                "AND dedupe_hash IS NOT NULL AND dedupe_opt_out = FALSE"),
            sqlite_where=text(
                "status IN ('pending', 'processing') "
                "AND dedupe_hash IS NOT NULL AND dedupe_opt_out = 0"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), default="text", nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False, index=True)
    # Owning app user when enqueued from a user-scoped flow (media
    # requests); NULL for system/content-engine generation.
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    # {"system_prompt": ..., "user_prompt": ...} for text;
    # {"prompt": ...} for image/video.
    prompt_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    params_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    response_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    media_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # sha256 of canonical (kind, prompt, params) for enqueue dedupe
    # (backend.ai_cache.gateway_dedupe_hash); NULL on pre-cache rows.
    dedupe_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True, index=True)
    # Wave 61: caller opted out of dedupe (or cache was disabled at
    # enqueue): the row neither blocks nor serves as a dedupe target
    # and is excluded from uq_gateway_active_dedupe.
    dedupe_opt_out: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
