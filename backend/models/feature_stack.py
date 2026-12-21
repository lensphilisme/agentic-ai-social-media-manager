"""Feature-stack tables: team roles, competitor tracking, DM automation.

Team model: a workspace is identified by its owner user id (all existing
tenant rows already key off ``user_id`` = owner). A TeamMember row grants
another signed-in user a role (admin/editor/viewer) in that workspace;
the owner themself needs no row (role ``owner`` is implicit). Invites are
single-use, expiring, stored only as a SHA-256 digest — the raw token is
shown once in the invite link and never persisted or emailed by us.

Competitor rows are owner-scoped. Snapshots store only what the official
Graph API actually returned; ``status`` records honest outcomes
(``ok`` / ``insufficient_data`` / ``blocked``) instead of invented numbers.

DmSendAttempt is the dedupe + outcome ledger for comment-to-DM sends:
one row per (agent, platform comment id) so a keyword comment can never
be DM'd twice, whatever the pipeline retries.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String,
    Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class TeamMember(Base):
    __tablename__ = "team_members"
    __table_args__ = (
        Index("idx_team_members_owner", "owner_id", "id"),
        Index("idx_team_members_member", "member_id", "id"),
        UniqueConstraint("owner_id", "member_id", name="uq_team_owner_member"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    member_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    # admin | editor | viewer (owner is implicit, never stored)
    role: Mapped[str] = mapped_column(String(20), default="viewer", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)


class TeamInvite(Base):
    __tablename__ = "team_invites"
    __table_args__ = (
        Index("idx_team_invites_owner_pending", "owner_id", "accepted_at", "revoked_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="viewer", nullable=False)
    # Optional intended recipient label (display only; acceptance is by
    # whoever is signed in when the link is opened — stated in the UI).
    invited_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    token_digest: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class CompetitorPage(Base):
    __tablename__ = "competitor_pages"
    __table_args__ = (
        Index("idx_competitor_pages_user", "user_id", "id"),
        Index("idx_competitor_pages_refresh", "last_checked_at"),
        UniqueConstraint("user_id", "platform", "platform_page_id",
                         name="uq_competitor_user_page"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    platform: Mapped[str] = mapped_column(String(20), default="facebook", nullable=False)
    # Numeric Graph id of the competitor Page (user-supplied; usernames are
    # not resolvable without extra permissions, so we never guess one).
    platform_page_id: Mapped[str] = mapped_column(String(64), nullable=False)
    label: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    # Last snapshot outcome, mirrored for list display.
    last_status: Mapped[str] = mapped_column(String(30), default="never_checked", nullable=False)
    last_status_detail: Mapped[str] = mapped_column(Text, default="", nullable=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class CompetitorSnapshot(Base):
    __tablename__ = "competitor_snapshots"
    __table_args__ = (
        Index("idx_competitor_snapshots_competitor", "competitor_id", "id"),
        Index("idx_competitor_snapshots_history", "competitor_id", "status", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    competitor_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("competitor_pages.id", ondelete="CASCADE"), index=True, nullable=False)
    # ok | insufficient_data | blocked | error
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="", nullable=False)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    fan_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    followers_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    talking_about_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Recent-post engagement sample when the API returned posts:
    # {posts_sampled, avg_likes, avg_comments, avg_shares, latest_post_at}
    engagement: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)


class DmSendAttempt(Base):
    __tablename__ = "dm_send_attempts"
    __table_args__ = (
        Index("idx_dm_attempts_agent", "agent_id", "id"),
        UniqueConstraint("agent_id", "platform_comment_id",
                         name="uq_dm_agent_comment"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    agent_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("agents.id", ondelete="CASCADE"), index=True, nullable=False)
    platform_comment_id: Mapped[str] = mapped_column(String(191), nullable=False)
    keyword: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    # sent | blocked | failed | skipped
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="", nullable=False)
    judge: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    platform_message_id: Mapped[str | None] = mapped_column(String(191), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)
