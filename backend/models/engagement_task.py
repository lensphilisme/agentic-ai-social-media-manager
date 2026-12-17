from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class EngagementTask(Base):
    """
    Human-in-the-loop engagement queue.

    We deliberately store *suggestions* (URL + proposed action + drafted comment) and let the user
    execute actions in the UI. This avoids brittle and policy-risky browser automation for actions
    like follow/unfollow/like/comment on third-party content.
    """

    __tablename__ = "engagement_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id"), index=True, nullable=False)

    platform: Mapped[str] = mapped_column(String(50), default="facebook", nullable=False)
    action_type: Mapped[str] = mapped_column(String(50), nullable=False)  # like|comment|follow|share|group_post
    target_url: Mapped[str] = mapped_column(Text, nullable=False)
    target_label: Mapped[str | None] = mapped_column(String(255), nullable=True)

    status: Mapped[str] = mapped_column(String(50), default="proposed", nullable=False)  # proposed|approved|done|skipped|failed
    # Wave 3B queue polish: 0=low 1=normal 2=high 3=urgent (higher first),
    # plus user-reported error/retry state for the manual execution step.
    priority: Mapped[int] = mapped_column(Integer, default=1, index=True, nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    suggested_text: Mapped[str | None] = mapped_column(Text, nullable=True)  # suggested comment/caption
    approved_text: Mapped[str | None] = mapped_column(Text, nullable=True)  # user-edited final text

    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

