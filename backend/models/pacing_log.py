"""Audit log for per-niche pacing changes (P3 learning loop).

Every measured or manual change to a :class:`NichePacing` row writes
one row here, with the before/after values and the reason — so a
damped update can always be traced back to the measurement (or the
human) that caused it. Seed rows are NOT logged (seeding is the
initial table fill, not a change).
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class PacingLog(Base):
    __tablename__ = "pacing_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    niche: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    field: Mapped[str] = mapped_column(String(64), nullable=False)
    old_value: Mapped[str] = mapped_column(Text, nullable=False)
    new_value: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
