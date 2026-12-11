from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class AiVideoJob(Base):
    """A background AI-video generation job (proposal 1).

    Mirrors the CaptionJob pattern (``backend/models/caption_job.py``):
    a durable row the Studio enqueues and polls, so a 12-clip video
    (15–30 min on a hosted engine's queue) does not hold one HTTP
    request open. Status is ``pending`` | ``running`` | ``done`` |
    ``failed``; ``progress`` is coarse (10 = started, 50 = rendering,
    100 = done) because the render itself is one long service call.
    ``request_json`` holds the exact render request (prompt, template,
    captions mode, page, A/B test); ``result_json`` holds the service
    result (video path, clip records, cost, draft-post id) on success.
    """

    __tablename__ = "ai_video_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    agent_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id"), index=True, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)  # pending|running|done|failed
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), default="fal", nullable=False)
    video_template: Mapped[str | None] = mapped_column(String(64), nullable=True)
    prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    captions_mode: Mapped[str | None] = mapped_column(String(16), nullable=True)
    page_id: Mapped[int | None] = mapped_column(ForeignKey("pages.id"), index=True, nullable=True)
    request_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    video_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    post_id: Mapped[int | None] = mapped_column(ForeignKey("posts.id"), index=True, nullable=True)
    estimated_cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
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
