from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class Notification(Base):
    """One in-app notification for one user (WAVE 3C).

    Rows are materialised from existing events (post outcomes, Instagram
    cross-post failures, comments awaiting a reply, quota usage, Page
    credential issues) by ``backend.notifications.sync_notifications``.
    ``source_key`` is stable per underlying event, so re-syncing never
    duplicates a notification and a read one never resurrects; a genuinely
    new occurrence (new timestamp in the key) creates a fresh row.
    """

    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "source_key", name="uq_notification_user_source"),
        Index("idx_notifications_user_event", "user_id", "event_at"),
        Index("idx_notifications_user_read", "user_id", "read_at"),
        # Wave 44: kind/severity facet counts group by these per user.
        Index("idx_notifications_user_kind_severity",
              "user_id", "kind", "severity"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    # publish_success | publish_failed | instagram_crosspost_failed |
    # comment_needs_reply | quota | token_issue
    kind: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default="info", nullable=False)  # info|warning|error
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, default="", nullable=False)
    href: Mapped[str] = mapped_column(String(255), default="/dashboard", nullable=False)
    source_key: Mapped[str] = mapped_column(String(255), nullable=False)
    # When the underlying event happened (not when we materialised the row).
    event_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
