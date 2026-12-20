"""Content series planner (Wave 6): an N-part series planned up front,
parts scheduled staggered (cadence apart) as ordinary scheduled posts.

Stored ``status`` is only the user's intent: ``planned`` | ``canceled``.
The displayed status (scheduled / in_progress / completed) is derived
from the parts' posts at read time in ``backend.series_planner`` so it
can never drift from what actually published. Same for part status:
a part with a ``post_id`` mirrors that post; without one it is planned.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.models.base import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ContentSeries(Base):
    __tablename__ = "content_series"
    __table_args__ = (Index("idx_content_series_user_status", "user_id", "status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    agent_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("agents.id", ondelete="SET NULL"), index=True, nullable=True)
    page_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("pages.id", ondelete="SET NULL"), index=True, nullable=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    brief: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="planned", nullable=False)
    part_count: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    cadence_hours: Mapped[int] = mapped_column(Integer, default=24, nullable=False)
    start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)

    parts = relationship("ContentSeriesPart", back_populates="series",
                         cascade="all, delete-orphan", order_by="ContentSeriesPart.part_number")


class ContentSeriesPart(Base):
    __tablename__ = "content_series_parts"
    __table_args__ = (
        UniqueConstraint("series_id", "part_number", name="uq_series_part_number"),
        Index("idx_series_parts_series_number", "series_id", "part_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    series_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("content_series.id", ondelete="CASCADE"), index=True, nullable=False)
    part_number: Mapped[int] = mapped_column(Integer, nullable=False)  # 1-based
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    body: Mapped[str] = mapped_column(Text, default="", nullable=False)
    scheduled_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    post_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("posts.id", ondelete="SET NULL"), index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)

    series = relationship("ContentSeries", back_populates="parts")
