from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.models.base import Base


class Post(Base):
    __tablename__ = "posts"
    # Wave 6 perf: scheduler/calendar/dashboard/analytics all filter by
    # status + time (and page/agent + status); single-column FK indexes
    # left those as scans. Mirrored in backend/db/migrate.py.
    __table_args__ = (
        Index("idx_posts_status_scheduled", "post_status", "scheduled_time"),
        Index("idx_posts_status_published", "post_status", "published_time"),
        Index("idx_posts_page_status_scheduled", "page_id", "post_status", "scheduled_time"),
        Index("idx_posts_agent_status_scheduled", "agent_id", "post_status", "scheduled_time"),
        # Wave 44: status-filtered list ordered by id desc (posts list),
        # and the dashboard conditional counts (agent + status + both
        # times + approved) as an index-only scan.
        Index("idx_posts_status_id", "post_status", "id"),
        Index("idx_posts_agent_status_times", "agent_id", "post_status",
              "published_time", "scheduled_time", "approved"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id"), index=True, nullable=False)
    page_id: Mapped[int] = mapped_column(ForeignKey("pages.id"), index=True, nullable=False)

    content: Mapped[str] = mapped_column(Text, nullable=False)
    media_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    media_urls: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    generation_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    request_key: Mapped[str | None] = mapped_column(String(192), unique=True, nullable=True)
    request_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    publish_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    content_type: Mapped[str] = mapped_column(String(50), default="text", nullable=False)

    platform_post_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # Instagram cross-post outcome, persisted on the Post (not just logs):
    # media id + status (published|failed|skipped) + caption truncation flag.
    instagram_media_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    instagram_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    instagram_caption_truncated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    post_status: Mapped[str] = mapped_column(String(50), default="draft", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    scheduled_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Row birth time (item 4): draft-retention cleanup needs an age.
    # Nullable — rows predating the column have unknown age and are
    # never treated as abandoned on age alone.
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=True
    )

    engagement_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    engagement_points: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # P3 learning loop: which template rendered this post (caption template
    # key, "carousel_cover:<hook formula>", or quote template key) and the
    # A/B test it belongs to, if any. Nullable: older posts predate this.
    # Structured draft payload (carousel slides/caption/topic) so an edited
    # draft is saved exactly as reviewed and published without regeneration.
    content_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Per-post Story cross-post choice: True/False overrides the agent
    # default (story_enabled + story_share_all_posts); None = agent default.
    story_share: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    template_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    ab_test_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Wave 4 evergreen recycling (default OFF): a published post marked
    # evergreen is re-scheduled as a fresh variant after its cooldown,
    # up to evergreen_max_recycles times. Variants point back via
    # evergreen_source_id; the source tracks count/last time so dedupe
    # and the cap survive restarts. See backend/evergreen.py.
    evergreen: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    evergreen_cooldown_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    evergreen_max_recycles: Mapped[int] = mapped_column(Integer, default=6, nullable=False)
    evergreen_recycle_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    evergreen_last_recycled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    evergreen_vary_caption: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    evergreen_source_id: Mapped[int | None] = mapped_column(ForeignKey("posts.id"), index=True, nullable=True)

    agent = relationship("Agent", back_populates="posts")
    comments = relationship("Comment", back_populates="post")
    analytics = relationship("Analytics", back_populates="post")
