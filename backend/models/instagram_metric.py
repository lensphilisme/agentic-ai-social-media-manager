from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.models.base import Base


class InstagramMetric(Base):
    """One measured Instagram media-insights snapshot (Wave 6).

    Written ONLY after a successful ``/{ig-media-id}/insights`` read,
    which requires the ``instagram_manage_insights`` permission (see
    ``backend/analytics/instagram_insights.py``). Every metric column is
    nullable on purpose: a metric Meta did not return stays NULL
    (unmeasured), never 0. A stored 0 is a real measured zero.
    """

    __tablename__ = "instagram_metrics"
    # Wave 44: latest-snapshot-per-post window (weekly report).
    __table_args__ = (
        Index("idx_instagram_metrics_post_timestamp",
              "post_id", "timestamp", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id"), index=True, nullable=False)
    page_id: Mapped[int] = mapped_column(ForeignKey("pages.id"), index=True, nullable=False)
    instagram_media_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)

    reach: Mapped[int | None] = mapped_column(Integer, nullable=True)
    likes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comments: Mapped[int | None] = mapped_column(Integer, nullable=True)
    shares: Mapped[int | None] = mapped_column(Integer, nullable=True)
    saved: Mapped[int | None] = mapped_column(Integer, nullable=True)

    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    post = relationship("Post")
    page = relationship("Page")
