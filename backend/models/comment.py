from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    DateTime, Float, ForeignKey, Index, Integer, String, Text, text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.models.base import Base


class Comment(Base):
    __tablename__ = "comments"
    __table_args__ = (
        Index("idx_comments_reply_status_replied", "reply_status", "replied_at"),
        Index("idx_comments_post_reply_status", "post_id", "reply_status"),
        Index("idx_comments_like_count", "like_count"),
        # Wave 44: top-comments orders by (like_count desc, id desc).
        Index("idx_comments_like_id", "like_count", "id"),
        # Wave 94: one row per platform comment per post. post_id is
        # the scope: it transitively pins page + account + tenant, so
        # two tenants who connected the same Page (each with their
        # own Post row for the same platform post) keep separate
        # comment rows, while concurrent polls of the same post can
        # no longer insert duplicates. Mirrored best-effort in
        # backend/db/migrate.py UNIQUE_INDEXES (legacy duplicates
        # skip the index with a warning instead of bricking boot).
        Index("uq_comments_post_comment_id", "post_id", "comment_id",
              unique=True),
        # Wave 109: single-pin is the stated contract (pin route
        # unpins the rest, pin_top_n is pinned to 1) but nothing
        # enforced it — two concurrent pins could both land. One
        # pinned comment per post, enforced by the DB. Mirrored
        # best-effort in backend/db/migrate.py UNIQUE_INDEXES
        # (legacy multi-pin rows skip the index with a warning
        # instead of bricking boot).
        Index("uq_comments_one_pinned_per_post", "post_id", unique=True,
              postgresql_where=text("pinned"),
              sqlite_where=text("pinned")),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id"), index=True, nullable=False)

    comment_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)  # platform comment id
    # If this is a reply to another comment, store the parent platform comment id.
    parent_comment_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    author: Mapped[str | None] = mapped_column(String(255), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)

    # Legacy: stores the category (positive/question/criticism/spam).
    # Wave 3B adds the explicit pair below; readers should prefer
    # stored_category()/stored_sentiment() which handle legacy rows.
    sentiment: Mapped[str | None] = mapped_column(String(50), nullable=True)
    category: Mapped[str | None] = mapped_column(String(50), index=True, nullable=True)
    sentiment_label: Mapped[str | None] = mapped_column(String(50), index=True, nullable=True)
    classification_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    reply_status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False)
    like_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    pinned: Mapped[bool] = mapped_column(default=False, nullable=False)
    suggested_reply: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_reply: Mapped[str | None] = mapped_column(Text, nullable=True)
    # When we publish a reply, store the platform id of the reply comment so we can delete/repost later.
    platform_reply_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    replied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reply_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reply_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    post = relationship("Post", back_populates="comments")
