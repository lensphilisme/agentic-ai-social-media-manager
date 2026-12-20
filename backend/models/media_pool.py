"""User media pools for pool-fed motion templates (wave 4).

Two pools per user, both fed ONLY by the user's own uploads:

- ``product`` — product screenshots/photos for ``product-video``.
  AI art never stands in for the user's product.
- ``footage`` — real clips for ``raw_footage_topic_video`` (one
  side of the comparison each). AI art never stands in for footage.

Bytes live in the durable media storage (``media_blobs`` in
production) under ``manual_uploads/user_<id>/media-pools/...`` so
the existing owner gate (``backend/security/media.py``) and the
DB-storage owner derivation apply unchanged. This row is the
ownership-scoped index: list/count/pick/delete go through it, and
the autonomous rotation reads counts from it. ``last_used_at`` /
``use_count`` drive least-recently-used rotation so autonomous
posts cycle through the pool instead of repeating one item.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger, DateTime, Float, ForeignKey, Index, Integer, String,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class MediaPoolItem(Base):
    __tablename__ = "media_pool_items"
    __table_args__ = (
        Index("idx_media_pool_user_kind", "user_id", "pool_kind"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=False)
    # "product" | "footage"
    pool_kind: Mapped[str] = mapped_column(
        String(32), index=True, nullable=False)
    label: Mapped[str] = mapped_column(
        String(160), default="", nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(
        String(128), nullable=False, default="application/octet-stream")
    size_bytes: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0)
    # Storage key (path after /media-files/) + served URL.
    storage_key: Mapped[str] = mapped_column(
        String(1024), nullable=False, unique=True)
    media_url: Mapped[str] = mapped_column(String(1200), nullable=False)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(
        Float, nullable=True)
    use_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0)
    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc), nullable=False)
