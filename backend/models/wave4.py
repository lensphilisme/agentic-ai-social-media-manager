"""Wave 4 user-owned rows: template styles, template preferences, ideas.

All three are tenant-scoped in ``backend/security/tenant.py`` and every
route also filters by ``user_id`` explicitly, so another user's rows are
invisible (404, never 403-leaked) — same contract as Wave 3D workspace.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class UserTemplateStyle(Base):
    """A named style a user saved/duplicated from a registry template.

    ``base_template_id`` must be a phase2 registry template (the only
    registry whose renderer accepts per-render colours/watermark).
    ``style`` holds validated overrides: background/text_color/accent
    hex colours, watermark_text/enabled/position, preview_text.
    Picker id is ``user_style:<id>:<base_template_id>`` so the adapt
    step can resolve the form without a DB lookup; colours are resolved
    ownership-checked at render time.
    """

    __tablename__ = "user_template_styles"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_user_style_user_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    base_template_id: Mapped[str] = mapped_column(String(128), nullable=False)
    style: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)


class TemplatePreference(Base):
    """Per-user favourite / recently-used marker for any picker template."""

    __tablename__ = "template_preferences"
    __table_args__ = (UniqueConstraint("user_id", "template_key", name="uq_template_pref_user_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    template_key: Mapped[str] = mapped_column(String(192), nullable=False)
    is_favorite: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    use_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)


class ContentIdea(Base):
    """One captured idea on the board.

    ``source_type``: text | link | voice_note | rss | viral.
    Voice notes store a transcript placeholder (typed/pasted transcript);
    no audio is uploaded or transcribed here. ``status``:
    active | archived | converted. Conversion records what it became
    (``converted_kind``: draft_post | carousel | topic, ``converted_id``).
    """

    __tablename__ = "content_ideas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    agent_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("agents.id", ondelete="SET NULL"), index=True, nullable=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), default="text", nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    transcript: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    niche: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    converted_kind: Mapped[str | None] = mapped_column(String(32), nullable=True)
    converted_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)
