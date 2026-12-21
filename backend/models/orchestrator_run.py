from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class OrchestratorRun(Base):
    """Durable record of one orchestrator v2 (LangGraph) cycle.

    The graph's own state lives in the LangGraph checkpointer (in-memory
    MemorySaver in Phase 1); this row is the queryable, tenant-scoped record
    the API and dashboard read, and the source of truth for run status.
    """

    __tablename__ = "orchestrator_runs"
    __table_args__ = (
        Index("idx_orchestrator_runs_agent", "agent_id", "id"),
        Index("idx_orchestrator_runs_user_agent_status",
              "user_id", "agent_id", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id"), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    thread_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    # pending|awaiting_approval|approved|rejected|published|held|failed|done
    judge_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    state_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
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
