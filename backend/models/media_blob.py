"""Durable media bytes stored in the application database.

Free-tier deployment shape: the Render web service disk is ephemeral
(media written to local disk is lost on every redeploy/restart), while
the Neon Postgres database persists. Storing media as ``bytea`` rows
here makes generated/uploaded media survive redeploys with no new
account, bucket, or paid service — at the cost of database space, which
is why the storage layer enforces per-file / per-owner / total caps
(see ``backend/media_engine/storage/db.py`` and ``MEDIA_DB_MAX_*``).

One row per storage key (the same key local/S3 storage use, e.g.
``agent_1/2026.../clip.mp4``), so ``/media-files/<key>`` URLs keep
working unchanged whichever backend holds the bytes.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import BigInteger, DateTime, Index, Integer, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class MediaBlob(Base):
    __tablename__ = "media_blobs"
    __table_args__ = (
        Index("idx_media_blobs_owner", "owner_user_id"),
        Index("idx_media_blobs_sha256", "sha256"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Storage key, unique: the path after /media-files/.
    key: Mapped[str] = mapped_column(String(1024), nullable=False, unique=True, index=True)
    # Derived from the key (user_<id>/..., agent_<id>/... via the agent
    # row, gateway/... via the gateway row); NULL when not derivable.
    # Used for per-owner quota and as an extra ownership signal when
    # serving; the key-pattern owner gate remains authoritative.
    owner_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    content_type: Mapped[str] = mapped_column(String(255), nullable=False, default="application/octet-stream")
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
