"""Opus-style virality sub-scores as RANK-ONLY signals (P3 learning loop).

Four sub-scores — hook / flow / value / trend, each 0-100 or None — plus a
composite (mean of the available sub-scores). Every result carries the
label ``"ranking signal, not a prediction"``.

Mapping (each sub-score is derived ONLY from the deterministic judge result
in ``backend/orchestrator/judge.py`` or from caller-supplied data — nothing
is ever invented from the text alone):

- hook: ``checks["hook_score"]`` (0-25) scaled x4. No hook score in the
  judge result -> None. (``score_carousel`` results nest the base judge
  checks under ``base_*`` keys; those are read as a fallback.)
- flow: from the payoff data (``checks["max_payoff_gap_s"]`` /
  ``checks["max_no_punctuation_s"]``). With NO timing data flow is None —
  100 is never assumed for a draft that was never timed. With timing data:
  start at 100, subtract 10 per second of the largest dead stretch over
  3s, floored at 0. If the judge result carries no payoff data but the
  caller passes ``word_timings`` / ``transcript``, the dead stretch is
  computed from those via the judge's own ``_payoff_check``.
- value: from the swap-the-noun specifics count
  (``checks["swap_noun_specifics"]``) — 0 specifics -> 0, scaling 10
  points per specific, capped at 100 (~10 specifics). If the swap check
  was skipped (no topic), value is None.
- trend: from the caller-supplied ``trend_score`` (0-100, from
  discovery/trends data) ONLY. If none is supplied, None. A trend score
  is never invented from the text alone.

The composite is the mean of the available sub-scores (None when none are
available). It is a RANKING signal only: it orders drafts/clips for review,
it never predicts views, and it NEVER appears in any publish decision path
— the judge threshold (60) stays the ONLY publish gate.

Opus accuracy limits (read before quoting any sub-score)
--------------------------------------------------------
OpusClip's virality score is the model for this structure, and its limits
are this module's limits too (see ``docs/research/captions-editing.md``
§3.1 and ``docs/VIRAL-PLAYBOOK.md`` §5, "Opus-style virality scoring
(adopt with care)"):

- OpusClip claims scores >= 70 predict above-median performance ~75% of
  the time on talking-head content. That is OpusClip's own figure; the
  measurement method is NOT published, and no public calibration ties a
  score to real-world performance.
- Independent reviewers disagree with the vendor claim: treat the score
  as a ranking signal for a review queue, not a predictor of views.
- ~40% of generated clips get discarded in independent testing
  (DataStudios, via ScaleReach) — a high score does not mean a usable clip.
- Some 60-scored clips beat 85-scored ones (OpusClip's own admission).
- The score reads spoken-word signals, so visual-only / silent content
  scores poorly — OpusClip's own docs say to lower the threshold for
  non-talking content. Our hook/flow/value derivations are text/timing
  based and share that blind spot: a wordless clip can be viral with low
  sub-scores.
- The weighting between the four factors and the training data behind
  "Trend" are not published by OpusClip; our composite is an unweighted
  mean of what is available, not a calibrated model.

Never present a sub-score — or the composite — as a prediction of
virality. It ranks; it does not predict.
"""
from __future__ import annotations

# The label every sub-score result, API response, and UI string must carry.
SUBSCORE_LABEL = "ranking signal, not a prediction"

HOOK_MAX = 25  # judge hook_score scale; sub-score is hook_score * 4
FLOW_FREE_SECONDS = 3.0  # dead stretch up to this long costs nothing
FLOW_PENALTY_PER_SECOND = 10.0  # points lost per second over the free window
VALUE_POINTS_PER_SPECIFIC = 10  # specifics -> value, capped at 100
VALUE_SPECIFICS_FOR_MAX = 10


def _hook_from_checks(checks: dict) -> float | None:
    """Hook sub-score (0-100) from the judge hook dimension, or None."""
    raw = checks.get("hook_score", checks.get("base_hook_score"))
    if raw is None:
        return None
    try:
        return round(min(HOOK_MAX, max(0, float(raw))) * 4.0, 1)
    except (TypeError, ValueError):
        return None


def _flow_from_checks(checks: dict, *, word_timings=None, transcript=None) -> tuple[float | None, float | None]:
    """Flow sub-score (0-100) and largest dead stretch in seconds.

    Returns (None, None) with no timing data — 100 is never assumed for a
    draft that was never timed. With timing data: start at 100, subtract
    10 per second of the largest dead stretch over 3s, floored at 0. If
    the judge result carries no payoff data but the caller supplied
    timings, the judge's own payoff check is run on them.
    """
    gap = checks.get("max_payoff_gap_s", checks.get("base_max_payoff_gap_s"))
    no_punct = checks.get(
        "max_no_punctuation_s", checks.get("base_max_no_punctuation_s")
    )
    if gap is None and no_punct is None and (word_timings is not None or transcript is not None):
        # Fallback: the judge result has no payoff data but the caller
        # supplied timings — run the judge's own payoff check on them.
        try:
            from backend.orchestrator.judge import _payoff_check

            payoff = _payoff_check(word_timings, transcript)
        except Exception:
            return None, None
        if payoff.get("skipped"):
            return None, None
        gap = payoff.get("max_gap_s")
        no_punct = payoff.get("max_no_punctuation_s")
    candidates = [v for v in (gap, no_punct) if v is not None]
    if not candidates:
        return None, None
    try:
        dead = max(float(v) for v in candidates)
    except (TypeError, ValueError):
        return None, None
    over = max(0.0, dead - FLOW_FREE_SECONDS)
    return round(max(0.0, 100.0 - FLOW_PENALTY_PER_SECOND * over), 1), dead


def _value_from_checks(checks: dict) -> float | None:
    """Value sub-score (0-100) from swap-the-noun specifics, or None."""
    specifics = checks.get(
        "swap_noun_specifics", checks.get("base_swap_noun_specifics")
    )
    if specifics is None:
        return None
    try:
        count = int(specifics)
    except (TypeError, ValueError):
        return None
    return round(
        min(100.0, max(0, count) * VALUE_POINTS_PER_SPECIFIC), 1
    )


def _trend_from_supplied(trend_score) -> float | None:
    """Trend sub-score (0-100) from a caller-supplied score only."""
    if trend_score is None:
        return None
    try:
        return round(min(100.0, max(0.0, float(trend_score))), 1)
    except (TypeError, ValueError):
        return None


def compute_subscores(
    text: str,
    judge_result: dict,
    *,
    topic: str | None = None,
    word_timings=None,
    transcript=None,
    trend_score: float | None = None,
) -> dict:
    """Compute hook/flow/value/trend sub-scores from a judge result.

    ``text`` is accepted for call-site symmetry and future use; scoring
    reads ONLY ``judge_result["checks"]`` (plus the caller-supplied
    ``trend_score`` / timings) and never re-derives a score from the text,
    so sub-scores cannot drift from the judge that produced them.
    ``topic`` is recorded in the notes only when the swap check ran.

    Returns ``{"hook", "flow", "value", "trend", "composite", "label",
    "notes"}`` where each sub-score is 0-100 or None when not computable,
    ``composite`` is the mean of the available sub-scores (None if none),
    and ``label`` is always ``SUBSCORE_LABEL``.
    """
    checks = dict((judge_result or {}).get("checks") or {})
    hook = _hook_from_checks(checks)
    flow, dead = _flow_from_checks(checks, word_timings=word_timings, transcript=transcript)
    value = _value_from_checks(checks)
    trend = _trend_from_supplied(trend_score)

    notes: list[str] = []
    if hook is not None:
        raw = checks.get("hook_score", checks.get("base_hook_score"))
        notes.append(f"hook: judge hook {raw}/25 scaled x4 -> {hook}")
    else:
        notes.append("hook: no judge hook score — not computed")
    if flow is not None:
        notes.append(f"flow: largest dead stretch {dead:.1f}s -> {flow}")
    else:
        notes.append("flow: no timing data — not computed, never invented")
    if value is not None:
        specifics = checks.get(
            "swap_noun_specifics", checks.get("base_swap_noun_specifics")
        )
        notes.append(
            f"value: {specifics} concrete specific(s) after removing the "
            f"topic noun -> {value}"
        )
    else:
        notes.append("value: swap-the-noun check skipped (no topic) — not computed")
    if trend is not None:
        notes.append(f"trend: caller-supplied trend score {trend}")
    else:
        notes.append("trend: no trend data supplied — not computed, never invented")

    available = [v for v in (hook, flow, value, trend) if v is not None]
    composite = round(sum(available) / len(available), 1) if available else None
    if composite is not None:
        notes.append(
            f"composite: mean of {len(available)} available sub-score(s) — "
            f"{SUBSCORE_LABEL}"
        )
    else:
        notes.append(f"composite: no sub-score computable — {SUBSCORE_LABEL}")
    return {
        "hook": hook,
        "flow": flow,
        "value": value,
        "trend": trend,
        "composite": composite,
        "label": SUBSCORE_LABEL,
        "notes": notes,
    }
