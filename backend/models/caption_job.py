from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class CaptionJob(Base):
    """A transcription / caption-burn-in job (Phase 1 caption engine)."""

    __tablename__ = "caption_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    agent_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id"), index=True, nullable=True)
    source_path: Mapped[str] = mapped_column(Text, nullable=False)
    source_kind: Mapped[str] = mapped_column(String(20), default="video", nullable=False)  # audio|video
    # pending|running|done|burning|failed. "burning" (Wave 77) is the
    # counted-as-active state between a burn-in enqueue (done->burning,
    # or Wave 81 failed->burning when a usable transcript is retained)
    # and the worker finishing it (burning->done/failed); old rows never
    # carry it and old clients just see one more status string.
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    # Wave 77: worker claim token for the current burn. NULL while a
    # burn is queued; the worker CAS-claims by setting it, and its
    # completion/failure CAS must match it, so a stale-recovered burn's
    # late worker can never clobber a newer burn. Additive nullable
    # column — converge_missing_columns adds it to pre-Wave-77 tables.
    burn_claim_token: Mapped[str | None] = mapped_column(String(36), nullable=True)
    model: Mapped[str] = mapped_column(String(64), default="tiny", nullable=False)
    language: Mapped[str | None] = mapped_column(String(16), nullable=True)
    transcript_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    srt_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    output_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
