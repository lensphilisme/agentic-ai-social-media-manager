from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.models.base import Base


class ChannelAsset(Base):
    """One adapted asset for one channel, produced by the orchestrator.

    The Phase 2 adapt step turns one approved draft into one asset per
    selected page, each in that channel's own form (text / quote_image /
    story). A row records which form, which template, and where the rendered
    media lives, so the dashboard can show per-influencer runs and their
    per-channel assets. Long-form series parts share a ``series_id`` and
    carry ``series_part`` / ``series_total``.
    """

    __tablename__ = "channel_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id"), index=True, nullable=False)
    post_id: Mapped[int | None] = mapped_column(ForeignKey("posts.id"), index=True, nullable=True)
    thread_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    platform: Mapped[str] = mapped_column(String(50), nullable=False)  # e.g. facebook
    page_id: Mapped[int] = mapped_column(ForeignKey("pages.id"), index=True, nullable=False)
    form: Mapped[str] = mapped_column(String(50), nullable=False)  # text|quote_image|story
    template_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    media_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    text: Mapped[str] = mapped_column(Text, default="", nullable=False)

    # Long-form series (NULL when the asset is not part of a series).
    series_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    series_part: Mapped[int | None] = mapped_column(Integer, nullable=True)
    series_total: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Source of the asset: "draft" (orchestrator draft) or "screenshot".
    source: Mapped[str] = mapped_column(String(50), default="draft", nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[str] = mapped_column(String(50), default="scheduled", nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    post = relationship("Post")
