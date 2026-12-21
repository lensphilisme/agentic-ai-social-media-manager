from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class AgentActionLog(Base):
    __tablename__ = "agent_action_logs"
    __table_args__ = (
        Index("idx_agent_action_logs_agent_created", "agent_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id"), index=True, nullable=False)

    action_type: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    target_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Wave 3B audit detail: internal comment id + JSON-safe reason/verdict.
    comment_id: Mapped[int | None] = mapped_column(ForeignKey("comments.id"), index=True, nullable=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

