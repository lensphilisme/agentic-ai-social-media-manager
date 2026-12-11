from __future__ import annotations

from sqlalchemy import Column, ForeignKey, Integer, Table

from backend.models.base import Base

# Many-to-many: an influencer (Agent) feeds the pages the user selected for
# it. The Agent.page_id column stays as the legacy "primary page" for
# backward compatibility with the original one-page-per-agent code; the
# agent_pages association is the source of truth for Phase 2 adaptation
# (one asset per selected page, each in that channel's own form).
agent_pages = Table(
    "agent_pages",
    Base.metadata,
    Column("agent_id", Integer, ForeignKey("agents.id", ondelete="CASCADE"), primary_key=True),
    Column("page_id", Integer, ForeignKey("pages.id", ondelete="CASCADE"), primary_key=True),
)
