"""SubScore — persisted Opus-style virality sub-scores (P3 learning loop).

One row per scored subject (a draft, or later a clip). The four sub-scores
and the composite are RANK-ONLY signals: every row carries the label
"ranking signal, not a prediction", and sub-scores never appear in any
publish decision path — the judge threshold (60) stays the ONLY publish
gate. See ``backend/orchestrator/subscores.py`` for the mapping and the
Opus accuracy limits.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base
from backend.orchestrator.subscores import SUBSCORE_LABEL


class SubScore(Base):
    __tablename__ = "sub_scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    subject_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    subject_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    agent_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    niche: Mapped[str | None] = mapped_column(String(255), nullable=True)

    hook: Mapped[float | None] = mapped_column(Float, nullable=True)
    flow: Mapped[float | None] = mapped_column(Float, nullable=True)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    trend: Mapped[float | None] = mapped_column(Float, nullable=True)
    composite: Mapped[float | None] = mapped_column(Float, nullable=True)

    # Always "ranking signal, not a prediction" — sub-scores rank, they
    # never predict virality and never gate publishing.
    label: Mapped[str] = mapped_column(String(64), default=SUBSCORE_LABEL, nullable=False)
    source: Mapped[str] = mapped_column(String(20), default="judge", nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)


def subscore_to_dict(row: SubScore) -> dict:
    """Serialize a SubScore row (label included in every response)."""
    return {
        "id": int(row.id),
        "subject_type": str(row.subject_type),
        "subject_id": int(row.subject_id),
        "agent_id": int(row.agent_id) if row.agent_id is not None else None,
        "niche": row.niche,
        "hook": row.hook,
        "flow": row.flow,
        "value": row.value,
        "trend": row.trend,
        "composite": row.composite,
        "label": row.label or SUBSCORE_LABEL,
        "source": row.source,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
