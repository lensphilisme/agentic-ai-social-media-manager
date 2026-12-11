"""Per-niche pacing parameters (P3 learning loop).

One row per niche. The judge's payoff threshold, the caption template,
the cover-hook formula and the chapter/segment rhythm are per-niche
parameters, NOT global rules — see docs/research/GAP-FILL-REPORT.md
("Payoff timing is niche-shaped, not universal"; Kurzgesagt withholds
its payoff to the final third; Zack D. runs ~30s chapters, not 2-5 min).

Values here are *tuning*, never publication gates: nothing in this
table can publish a post or change the approval setting. Measured
updates move a value at most 10% toward the measurement per call
(see :func:`backend.orchestrator.pacing.apply_measured_update`).
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class NichePacing(Base):
    __tablename__ = "niche_pacing"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    # Lowercase niche key, e.g. "finance", "history", "comedy". Unique:
    # one pacing row per niche; unknown niches fall back to
    # GLOBAL_DEFAULTS in backend/orchestrator/pacing.py.
    niche: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    # Max seconds between payoffs for this niche (judge payoff threshold).
    payoff_interval_s: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    # Target seconds per chapter/segment for this niche.
    chapter_rhythm_s: Mapped[float] = mapped_column(Float, default=120.0, nullable=False)
    # P0 caption template key (backend/captions/ass_templates.py).
    caption_template_key: Mapped[str] = mapped_column(
        String(64), default="hormozi_observed", nullable=False
    )
    # P2 cover-hook formula key (backend/orchestrator/carousel_hooks.py
    # HOOK_FORMULAS, e.g. "numbered", "question", "contrarian").
    hook_style: Mapped[str] = mapped_column(String(64), default="numbered", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    # "seed" | "measured" | "manual" — where the current values came from.
    source: Mapped[str] = mapped_column(String(16), default="seed", nullable=False)
