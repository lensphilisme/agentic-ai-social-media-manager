"""User-owned workspace preferences (Wave 3D).

Caption style presets are named, reusable caption-style overrides owned by
one user (not tied to an influencer), and the onboarding state persists
checklist progress + dismissal per user. Both tables are tenant-scoped in
``backend/security/tenant.py`` and every route also filters by ``user_id``
explicitly, so another user's rows are invisible (404, never 403-leaked).
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class CaptionStylePreset(Base):
    """A named caption-style override a user saved from the caption editor.

    ``override`` is a validated ``CaptionStyleOverride`` dict (see
    ``backend/captions/style_override.py``). The editor saves the absolute
    look (font, colours, size, gradients) so applying the preset on a
    different template reproduces the same style instead of only the
    fields that differed from the template it was saved on.
    """

    __tablename__ = "caption_style_presets"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_caption_preset_user_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    override: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class OnboardingState(Base):
    """Persisted onboarding checklist progress for one user.

    ``completed_steps`` is a snapshot of the step keys that were complete
    the last time progress was computed from live data (pages, agents,
    templates, posts, schedule) — the live data stays the source of
    truth, the snapshot is what makes progress durable/reportable.
    ``dismissed`` hides the checklist until the user re-opens it from
    Account settings.
    """

    __tablename__ = "onboarding_states"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True,
        nullable=False,
    )
    completed_steps: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    dismissed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    dismissed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
