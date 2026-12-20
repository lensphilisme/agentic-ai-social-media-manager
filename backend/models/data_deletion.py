from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class DataDeletionRequest(Base):
    """One Meta data-deletion callback, for the confirmation-code status URL.

    The raw app-scoped Facebook user id is deliberately NOT stored here: the
    callback exists to delete that person's data, so only a SHA-256 hash is
    kept (enough to correlate repeat requests in an audit) alongside the
    opaque confirmation code Meta/user can poll. ``detail`` holds deletion
    counts only — no ids, tokens, or content.

    ``request_key_hash`` is hash(app-scoped id, issued_at) and unique: it
    makes an exact replay of a signed_request (Meta retry or captured
    copy) return this row's confirmation code without deleting again.
    Nullable only for rows recorded before the column existed.
    """

    __tablename__ = "data_deletion_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    confirmation_code: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    facebook_user_id_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    request_key_hash: Mapped[str | None] = mapped_column(String(64), unique=True, index=True, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)
    detail: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
