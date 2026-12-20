from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.models.base import Base


class Page(Base):
    __tablename__ = "pages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)

    platform: Mapped[str] = mapped_column(String(50), nullable=False)  # e.g. "facebook"
    page_id: Mapped[str] = mapped_column(String(128), nullable=False)  # platform page id
    access_token: Mapped[str] = mapped_column(Text, nullable=False)  # Fernet ciphertext
    page_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Instagram professional account linked to this Page, when Facebook Login
    # discovery found one (instagram_business_account). Null for Pages with
    # no linked Instagram account and for manual token connections.
    instagram_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    instagram_username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # App-scoped Facebook user id of the person who connected this Page via
    # Facebook Login (our Meta app's id for them, from GET /me). This is the
    # only key Meta's data-deletion callback sends (signed_request user_id),
    # so it must be persisted at connect time to map a deletion request to
    # the connection. Null for manual token connections: a pasted token may
    # belong to a different Meta app, whose app-scoped ids must never be
    # matched against our app's deletion requests. Cleared on disconnect
    # and on a data-deletion callback.
    facebook_user_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    credential_issue_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Optional per-Page caption language override (en|es|ht|...). NULL =
    # use the agent's caption_language. See backend/content_engine/language.py.
    caption_language: Mapped[str | None] = mapped_column(String(16), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    agents = relationship("Agent", back_populates="page")
    # Phase 2 — influencers (agents) that selected this page as a channel.
    influencers = relationship("Agent", secondary="agent_pages", back_populates="pages")

