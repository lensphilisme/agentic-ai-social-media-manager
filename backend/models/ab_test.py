"""A/B template-selection models (P3 learning loop).

``ABTest`` pairs two templates (caption templates, carousel cover-hook
formulas, or quote templates) for one niche/kind and records which one
measured better. ``ABTestResult`` holds one measured post per row — real
recorded rows only, never invented. A winner is declared only by
:func:`backend.orchestrator.ab_select.decide_ab_test` once both variants
have enough samples and the margin clears the threshold.

Rank-only: nothing here publishes anything or changes the approval gate.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.models.base import Base

# Template families an A/B test can compare. ``template`` is the generic
# kind (e.g. quote templates); the two concrete families are named.
AB_KINDS = ("caption_template", "carousel_cover", "template")

AB_STATUSES = ("awaiting_metrics", "decided")


class ABTest(Base):
    __tablename__ = "ab_tests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    agent_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    niche: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    topic: Mapped[str | None] = mapped_column(String(500), nullable=True)
    kind: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    template_a: Mapped[str] = mapped_column(String(128), nullable=False)
    template_b: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="awaiting_metrics", nullable=False)
    winner: Mapped[str | None] = mapped_column(String(128), nullable=True)
    winner_margin_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    samples_a: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    samples_b: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    results = relationship("ABTestResult", back_populates="ab_test", cascade="all, delete-orphan")


class ABTestResult(Base):
    __tablename__ = "ab_test_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    ab_test_id: Mapped[int] = mapped_column(ForeignKey("ab_tests.id"), index=True, nullable=False)
    template_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    post_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    impressions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    engagement_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    engagement_points: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    ab_test = relationship("ABTest", back_populates="results")
