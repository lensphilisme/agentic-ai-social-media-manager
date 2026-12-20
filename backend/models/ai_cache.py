"""Durable AI generation / visual-asset cache rows (token saving).

One row per cache key (sha256 of the canonical request). ``namespace``
is ``generation`` (cached text/JSON result in ``value_json``) or
``visual`` (cached beat-visual prompt -> existing media in
``media_url``). Rows carry their own TTL (``expires_at``); expiry is
enforced on read and pruned opportunistically on write, so no cron
is needed. ``prompt_chars`` + ``hit_count`` are the durable savings
accounting (estimated tokens saved ~= hit_count * prompt_chars / 4);
the prompt itself is never stored here.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class AiCacheEntry(Base):
    __tablename__ = "ai_cache_entries"
    __table_args__ = (
        Index("idx_ai_cache_namespace", "namespace"),
        Index("idx_ai_cache_expires", "expires_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cache_key: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True)
    namespace: Mapped[str] = mapped_column(
        String(32), nullable=False, default="generation")
    # Cached JSON result (generation namespace); NULL for visual rows.
    value_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Existing media to reuse (visual namespace): /media-files/... or URL.
    media_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Skill/template version hash folded into the key; kept for audit
    # and bulk invalidation when a skill changes.
    skill_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    prompt_chars: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    hit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    last_hit_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
