"""Per-niche pacing table (P3 learning loop).

Payoff timing and chapter rhythm are per-niche parameters, NOT
universal rules (docs/research/GAP-FILL-REPORT.md, gap-5 finding 3-4:
Kurzgesagt withholds its payoff to the final third; Zack D. runs 19
chapters in ~10 min, ~30s each). This module owns the table:

- :data:`GLOBAL_DEFAULTS` — the fallback for any niche with no row.
- :func:`get_pacing` — niche row, or the defaults when there is none.
- :func:`seed_pacing_table` — research-grounded seeds (see SEEDS below).
- :func:`apply_measured_update` — DAMPED measured updates only: a
  stored value moves at most 10% toward a measurement per call, inside
  sane bounds, and every change is written to ``PacingLog``.
- :func:`find_measured_pacing_signal` — looks for a real measured
  payoff/chapter signal in the DB for an agent. There is none today:
  Analytics rows carry likes/comments/shares/impressions and an
  engagement rate — no retention, watch-time or payoff-timing fields —
  so this returns no signal and the caller must NOT update pacing.
  Never fabricate a measurement.

Pacing ranks/tunes only. It never publishes and never changes the
approval setting (admin-toggleable, default autonomous).
"""
from __future__ import annotations

from datetime import datetime, timezone

from backend.models.niche_pacing import NichePacing
from backend.models.pacing_log import PacingLog

# Global fallback for any niche with no row. Explicit and clean: callers
# always get a complete dict, never a partial row or a KeyError.
GLOBAL_DEFAULTS: dict = {
    "payoff_interval_s": 5.0,
    "chapter_rhythm_s": 120.0,
    "caption_template_key": "hormozi_observed",
    "hook_style": "numbered",
}

# Sane bounds for damped measured updates (apply_measured_update).
BOUNDS: dict[str, tuple[float, float]] = {
    "payoff_interval_s": (2.0, 180.0),
    "chapter_rhythm_s": (15.0, 600.0),
}

# Damping factor: a measured update moves the stored value at most this
# fraction of the gap toward the measurement, per call.
DAMPING = 0.10
# A move smaller than this is noise, not an update (no log row written).
MIN_MOVE = 0.01

# ---------------------------------------------------------------------------
# SEEDS — each row documents its research source.
#
# | niche        | payoff | chapter | template         | hook       | source |
# |--------------|--------|---------|------------------|------------|--------|
# | documentary  | 180.0  | 300.0   | karaoke_fill     | question   | GAP-FILL-REPORT gap-5: Kurzgesagt withholds payoff to the final third; science long-form 7-15 min (faceless-youtube §9.1); continuous animation, scale shift every 60-90s (faceless-youtube §7.1). Karaoke fill suits stories >30s (captions-editing §1.1). |
# | history      | 180.0  | 300.0   | karaoke_fill     | question   | Same Kurzgesagt/documentary evidence; history animated explainer 16-30 min, documentary 1-7h (faceless-youtube §9.1); mystery/long holds deliberate (faceless-youtube §7.1). |
# | what-if      | 4.0    | 30.0    | bold_pop         | question   | GAP-FILL-REPORT gap-5: Zack D. 19 chapters in ~10 min, ~30s each; what-if long-form 8-12 min (faceless-youtube §9.1); cuts every 2-3s, same grammar as Shorts (faceless-youtube §7.1). Bold outline suits moving/busy backgrounds (captions-editing §1.1). |
# | comedy       | 3.0    | 45.0    | bold_pop         | contrarian | captions-editing §2.5: comedy 10-20 cuts/min, punch-then-breath, 1-2s visual change; jump cuts every 1-2s = hyper-energetic (Datafield). |
# | motivation   | 3.0    | 45.0    | hormozi_observed | numbered   | captions-editing §2.5: motivation/Hormozi-style 1-3s jump cuts, trim all silences; Hormozi template is the dominant business/motivation shape (§1.2 S1) — P5 watched default is hormozi_observed (white bold lowercase, yellow only for money/quotes), not the all-caps classic. |
# | finance      | 4.0    | 90.0    | hormozi_observed | numbered   | captions-editing §2.5: finance/business 2-4 cuts/min, 4-6s visual change; finance explainer 8-15 min (faceless-youtube §9.1); keyword-colour highlight suits money/business advice (§1.1) — watched hormozi_observed keeps the keyword highlight, lowercase. |
# | education    | 4.0    | 90.0    | karaoke_fill     | question   | captions-editing §2.5: education/explainer 3-5 cuts/min, 3-5s visual change, concept-visual sync; karaoke fill suits tutorials/stories >30s (§1.1). |
# | news         | 3.5    | 60.0    | boxed            | question   | captions-editing §2.5: news/commentary 3-5s visual change, evidence shots 4-10s; boxed suits news-style (§1.1). |
# | general      | 5.0    | 120.0   | hormozi_observed | numbered   | Global defaults (no niche evidence either way). |
# ---------------------------------------------------------------------------
SEEDS: list[dict] = [
    {
        "niche": "documentary", "payoff_interval_s": 180.0, "chapter_rhythm_s": 300.0,
        "caption_template_key": "karaoke_fill", "hook_style": "question",
    },
    {
        "niche": "history", "payoff_interval_s": 180.0, "chapter_rhythm_s": 300.0,
        "caption_template_key": "karaoke_fill", "hook_style": "question",
    },
    {
        "niche": "what-if", "payoff_interval_s": 4.0, "chapter_rhythm_s": 30.0,
        "caption_template_key": "bold_pop", "hook_style": "question",
    },
    {
        "niche": "comedy", "payoff_interval_s": 3.0, "chapter_rhythm_s": 45.0,
        "caption_template_key": "bold_pop", "hook_style": "contrarian",
    },
    {
        "niche": "motivation", "payoff_interval_s": 3.0, "chapter_rhythm_s": 45.0,
        "caption_template_key": "hormozi_observed", "hook_style": "numbered",
    },
    {
        "niche": "finance", "payoff_interval_s": 4.0, "chapter_rhythm_s": 90.0,
        "caption_template_key": "hormozi_observed", "hook_style": "numbered",
    },
    {
        "niche": "education", "payoff_interval_s": 4.0, "chapter_rhythm_s": 90.0,
        "caption_template_key": "karaoke_fill", "hook_style": "question",
    },
    {
        "niche": "news", "payoff_interval_s": 3.5, "chapter_rhythm_s": 60.0,
        "caption_template_key": "boxed", "hook_style": "question",
    },
    {
        "niche": "general", "payoff_interval_s": 5.0, "chapter_rhythm_s": 120.0,
        "caption_template_key": "hormozi_observed", "hook_style": "numbered",
    },
]

# Numeric fields that a measured update may move (damped). Categorical
# fields (caption_template_key, hook_style) are set by seed/manual edit
# only — a measurement cannot "average" a template name.
DAMPED_FIELDS = ("payoff_interval_s", "chapter_rhythm_s")


def _norm_niche(niche: str | None) -> str:
    return (niche or "").strip().lower() or "general"


def _row_to_dict(row: NichePacing) -> dict:
    return {
        "niche": row.niche,
        "payoff_interval_s": float(row.payoff_interval_s),
        "chapter_rhythm_s": float(row.chapter_rhythm_s),
        "caption_template_key": row.caption_template_key,
        "hook_style": row.hook_style,
        "source": row.source,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def get_pacing(db, niche: str | None) -> dict:
    """Return the niche's pacing dict, or GLOBAL_DEFAULTS when no row exists.

    The fallback is explicit: the returned dict always carries every
    key, plus ``"source": "default"`` so callers can tell a default
    from a stored row. Never raises for an unknown niche.
    """
    key = _norm_niche(niche)
    row = db.query(NichePacing).filter(NichePacing.niche == key).one_or_none()
    if row is None:
        return {**GLOBAL_DEFAULTS, "niche": key, "source": "default", "updated_at": None}
    return _row_to_dict(row)


def seed_pacing_table(db) -> list[str]:
    """Insert any missing seed rows (idempotent). Returns niches seeded.

    Existing rows are never overwritten — a measured/manual tune is
    not clobbered by re-seeding. Seed creation is not logged in
    PacingLog (it is the initial fill, not a change).
    """
    seeded: list[str] = []
    for seed in SEEDS:
        existing = (
            db.query(NichePacing)
            .filter(NichePacing.niche == seed["niche"])
            .one_or_none()
        )
        if existing is None:
            db.add(NichePacing(**seed, source="seed"))
            seeded.append(seed["niche"])
    if seeded:
        db.commit()
    return seeded


def apply_measured_update(db, niche: str | None, field: str, measured_value, *, reason: str) -> dict | None:
    """Move one numeric pacing value at most 10% toward a measurement.

    Returns ``{"niche", "field", "old_value", "new_value",
    "measured_value", "source": "measured"}`` on an update, or None
    when no update was warranted: unknown/categorical field, a
    non-numeric or non-finite measurement, or a move smaller than
    ``MIN_MOVE`` (including a measurement equal to the stored value).
    The new value is clamped to :data:`BOUNDS`; every real change
    writes a PacingLog row with before/after values. Never a wild swing:
    a second identical call moves again by at most 10% of the
    *remaining* gap.
    """
    if field not in DAMPED_FIELDS:
        return None
    try:
        measured = float(measured_value)
    except (TypeError, ValueError):
        return None
    if measured != measured or measured in (float("inf"), float("-inf")):
        return None
    if not (reason or "").strip():
        return None
    key = _norm_niche(niche)
    row = db.query(NichePacing).filter(NichePacing.niche == key).one_or_none()
    if row is None:
        # No row yet: create the seed/default baseline first (source
        # "seed", unlogged), then damp from that baseline.
        seed = next((s for s in SEEDS if s["niche"] == key), None)
        base = dict(seed) if seed else {"niche": key, **GLOBAL_DEFAULTS}
        row = NichePacing(**base, source="seed")
        db.add(row)
        db.flush()
    old = float(getattr(row, field))
    lo, hi = BOUNDS[field]
    new = old + DAMPING * (measured - old)
    new = min(hi, max(lo, new))
    if abs(new - old) < MIN_MOVE:
        db.rollback()
        return None
    db.add(PacingLog(
        niche=key, field=field,
        old_value=str(old), new_value=str(round(new, 4)),
        reason=(reason or "").strip(),
    ))
    setattr(row, field, round(new, 4))
    row.source = "measured"
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {
        "niche": key, "field": field, "old_value": old,
        "new_value": round(new, 4), "measured_value": measured,
        "source": "measured",
    }


def find_measured_pacing_signal(db, agent_id: int) -> dict:
    """Look for a real measured payoff/chapter signal for an agent.

    Returns ``{"measured": None, "analytics_rows": N, "reason": ...}``.
    There is no such signal in the DB today: Analytics rows carry
    likes/comments/shares/impressions/engagement_rate — no retention,
    watch-time, word-timing or payoff-interval fields — and Post rows
    carry no timing either. So ``measured`` is always None for now and
    callers must NOT call :func:`apply_measured_update` on this basis.
    The row count is reported so the caller can say honestly whether
    any analytics existed at all, instead of inventing a measurement.
    """
    from backend.models.analytics import Analytics
    from backend.models.post import Post

    count = (
        db.query(Analytics)
        .join(Post, Analytics.post_id == Post.id)
        .filter(Post.agent_id == agent_id)
        .count()
    )
    return {
        "measured": None,
        "analytics_rows": count,
        "reason": (
            f"{count} analytics row(s) joined to posts, but Analytics "
            "carries no payoff/chapter timing (no retention, watch-time "
            "or word timings) — no measured pacing signal exists, so no "
            "pacing update is warranted."
        ),
    }
