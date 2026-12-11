"""Comment-keyword action (P2).

One row maps a comment keyword (e.g. GUIDE) to what the influencer
sends when someone comments it: a public reply and a DM payload.
``post_id`` scopes the mapping to one post when set; NULL means the
keyword is live for every post of that influencer.

The mapping itself is only plumbing. The ACTUAL auto-reply sending
stays gated behind the existing engagement/permissions model (see
``backend/engagement/keyword_actions.py``): without a Facebook Page
with messages access it fails loudly and never pretends to reply.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class KeywordAction(Base):
    __tablename__ = "keyword_actions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id"), index=True, nullable=False)
    keyword: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    # What to do when the keyword is commented: "dm_guide" (public reply
    # + DM the asset) is the only action today; the field exists so new
    # actions can be added without a schema change.
    action: Mapped[str] = mapped_column(String(50), default="dm_guide", nullable=False)
    # Public reply shown under the comment, e.g. "Sent! Check your DMs."
    reply_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # DM payload: the link/asset text sent in the private message.
    dm_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    post_id: Mapped[int | None] = mapped_column(
        ForeignKey("posts.id"), index=True, nullable=True
    )
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
