"""A/B template selection by measured performance (P3 learning loop).

Rank/recommend only: this module never publishes anything and never
changes the approval gate. Every decision comes from real recorded
``ABTestResult`` rows; with zero rows the answer is always the fallback
template. A winner needs BOTH variants to have at least
``min_samples_per_variant`` measured posts AND a mean-engagement margin
of at least ``min_margin_pct`` percent over the loser.

Template keys this module understands (the registries selection picks
from — see the task's template sources):
- caption templates (P0): ``hormozi_classic``, ``hormozi_current``,
  ``bold_pop``, ``karaoke_fill``, ``single_word``, ``clean_lower``,
  ``boxed``, ``classic_line`` (``backend/captions/ass_templates.py``).
- carousel cover formulas (P2): ``carousel_cover:<formula>`` where
  ``<formula>`` is a key of ``HOOK_FORMULAS`` in
  ``backend/orchestrator/carousel_hooks.py`` (``numbered``,
  ``contrarian``, ``question``, ``save_promise``, ``stop_doing``,
  ``numbered_pain``).
- quote templates: keys of ``QUOTE_TEMPLATES`` in
  ``backend/media_engine/quote_templates.py``.
"""
from __future__ import annotations

from datetime import datetime, timezone
from statistics import mean

from sqlalchemy.orm import Session

from backend.models.ab_test import ABTest, ABTestResult
from backend.models.analytics import Analytics
from backend.models.post import Post

DEFAULT_MIN_SAMPLES_PER_VARIANT = 3
DEFAULT_MIN_MARGIN_PCT = 10.0


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _margin_pct(winner_mean: float, loser_mean: float) -> float:
    """Relative margin of the winner over the loser, in percent.

    A loser mean of 0 with a positive winner mean is a total win
    (100%); both zero is no margin at all.
    """
    if loser_mean <= 0:
        return 100.0 if winner_mean > 0 else 0.0
    return (winner_mean - loser_mean) / loser_mean * 100.0


def _per_template_means(db: Session, ab_test_id: int) -> dict[str, dict]:
    """{template_key: {samples, mean_engagement_rate}} from recorded rows."""
    rows = db.query(ABTestResult).filter(ABTestResult.ab_test_id == ab_test_id).all()
    grouped: dict[str, list[float]] = {}
    for row in rows:
        grouped.setdefault(row.template_key, []).append(float(row.engagement_rate))
    return {
        key: {"samples": len(values), "mean_engagement_rate": mean(values)}
        for key, values in grouped.items()
    }


def _latest_test(db: Session, *, niche: str, kind: str) -> ABTest | None:
    return (
        db.query(ABTest)
        .filter(ABTest.niche == niche, ABTest.kind == kind)
        .order_by(ABTest.created_at.desc(), ABTest.id.desc())
        .first()
    )


def _evaluate(
    means: dict[str, dict], *, template_a: str, template_b: str,
    min_samples_per_variant: int, min_margin_pct: float,
) -> dict | None:
    """Return the winner evaluation, or None if the winner rule is not met.

    The winner needs >= ``min_samples_per_variant`` measured posts for
    EACH variant and a margin >= ``min_margin_pct`` over the loser.
    """
    a = means.get(template_a)
    b = means.get(template_b)
    if a is None or b is None:
        return None
    if a["samples"] < min_samples_per_variant or b["samples"] < min_samples_per_variant:
        return None
    if a["mean_engagement_rate"] >= b["mean_engagement_rate"]:
        winner, loser = template_a, template_b
        winner_mean, loser_mean = a["mean_engagement_rate"], b["mean_engagement_rate"]
        winner_samples = a["samples"]
    else:
        winner, loser = template_b, template_a
        winner_mean, loser_mean = b["mean_engagement_rate"], a["mean_engagement_rate"]
        winner_samples = b["samples"]
    margin = _margin_pct(winner_mean, loser_mean)
    if margin < min_margin_pct:
        return None
    return {
        "winner": winner,
        "loser": loser,
        "winner_mean": winner_mean,
        "loser_mean": loser_mean,
        "winner_samples": winner_samples,
        "margin_pct": margin,
    }


def choose_template(
    db: Session,
    *,
    niche: str,
    kind: str,
    candidates: list[str],
    default: str,
    min_samples_per_variant: int = DEFAULT_MIN_SAMPLES_PER_VARIANT,
    min_margin_pct: float = DEFAULT_MIN_MARGIN_PCT,
) -> dict:
    """Pick a template for (niche, kind) from measured performance.

    Returns ``{template_key, reason, status, evidence}``. With no test,
    no recorded rows, too few samples, or too small a margin, the answer
    is ``default`` with status ``"awaiting_metrics"`` — metrics are never
    invented. A qualifying winner returns status ``"decided"`` with the
    reason ``"chosen because it outperformed {other} by {margin}% on
    {n} posts"``. This function only reads; :func:`decide_ab_test` is
    what flips a test's stored status.
    """
    evidence: dict = {
        "niche": niche,
        "kind": kind,
        "ab_test_id": None,
        "samples_a": 0,
        "samples_b": 0,
        "mean_a": None,
        "mean_b": None,
        "margin_pct": None,
        "min_samples_per_variant": min_samples_per_variant,
        "min_margin_pct": min_margin_pct,
    }
    fallback = {
        "template_key": default,
        "reason": f"no measured data yet — using default {default}",
        "status": "awaiting_metrics",
        "evidence": evidence,
    }

    test = _latest_test(db, niche=niche, kind=kind)
    if test is None:
        return fallback
    if test.template_a not in candidates or test.template_b not in candidates:
        # The open test compares different templates than the caller asked
        # about: no measured data for THESE candidates.
        evidence["ab_test_id"] = test.id
        return fallback

    means = _per_template_means(db, test.id)
    evidence["ab_test_id"] = test.id
    evidence["samples_a"] = means.get(test.template_a, {}).get("samples", 0)
    evidence["samples_b"] = means.get(test.template_b, {}).get("samples", 0)
    evidence["mean_a"] = means.get(test.template_a, {}).get("mean_engagement_rate")
    evidence["mean_b"] = means.get(test.template_b, {}).get("mean_engagement_rate")

    # A test already decided keeps its recorded winner.
    if test.status == "decided" and test.winner in (test.template_a, test.template_b):
        winner = test.winner
        loser = test.template_b if winner == test.template_a else test.template_a
        winner_samples = evidence["samples_a"] if winner == test.template_a else evidence["samples_b"]
        margin = test.winner_margin_pct
        evidence["margin_pct"] = margin
        margin_str = f"{margin:g}" if margin is not None else "?"
        return {
            "template_key": winner,
            "reason": (
                f"chosen because it outperformed {loser} by {margin_str}% "
                f"on {winner_samples} posts"
            ),
            "status": "decided",
            "evidence": evidence,
        }

    evaluation = _evaluate(
        means,
        template_a=test.template_a,
        template_b=test.template_b,
        min_samples_per_variant=min_samples_per_variant,
        min_margin_pct=min_margin_pct,
    )
    if evaluation is None:
        return fallback
    evidence["margin_pct"] = evaluation["margin_pct"]
    return {
        "template_key": evaluation["winner"],
        "reason": (
            f"chosen because it outperformed {evaluation['loser']} by "
            f"{evaluation['margin_pct']:g}% on {evaluation['winner_samples']} posts"
        ),
        "status": "decided",
        "evidence": evidence,
    }


def record_variant_result(
    db: Session,
    *,
    ab_test_id: int,
    template_key: str,
    post_id: int | None,
    impressions: int,
    engagement_rate: float,
    engagement_points: int,
) -> ABTestResult:
    """Append one measured result row and refresh the test's sample counts."""
    test = db.get(ABTest, ab_test_id)
    if test is None:
        raise ValueError(f"Unknown ABTest id {ab_test_id}")
    row = ABTestResult(
        ab_test_id=ab_test_id,
        template_key=template_key,
        post_id=post_id,
        impressions=int(impressions),
        engagement_rate=float(engagement_rate),
        engagement_points=int(engagement_points),
    )
    db.add(row)
    db.flush()
    _refresh_sample_counts(db, test)
    db.commit()
    db.refresh(row)
    return row


def _refresh_sample_counts(db: Session, test: ABTest) -> None:
    # Flush first: callers may have just added result rows on a session
    # with autoflush disabled; counts must see them.
    db.flush()
    means = _per_template_means(db, test.id)
    test.samples_a = int(means.get(test.template_a, {}).get("samples", 0))
    test.samples_b = int(means.get(test.template_b, {}).get("samples", 0))
    db.flush()


def decide_ab_test(
    db: Session,
    ab_test_id: int,
    *,
    min_samples_per_variant: int = DEFAULT_MIN_SAMPLES_PER_VARIANT,
    min_margin_pct: float = DEFAULT_MIN_MARGIN_PCT,
) -> dict:
    """Evaluate the winner rule for a test and flip it to decided if met.

    Returns ``{id, status, winner, winner_margin_pct, ...}``. If the rule
    is not met the test stays ``"awaiting_metrics"`` with no winner — a
    winner is never declared on thin data.
    """
    test = db.get(ABTest, ab_test_id)
    if test is None:
        raise ValueError(f"Unknown ABTest id {ab_test_id}")
    means = _per_template_means(db, test.id)
    _refresh_sample_counts(db, test)
    evaluation = _evaluate(
        means,
        template_a=test.template_a,
        template_b=test.template_b,
        min_samples_per_variant=min_samples_per_variant,
        min_margin_pct=min_margin_pct,
    )
    if evaluation is None:
        db.commit()
        return {
            "id": test.id,
            "status": test.status,
            "winner": test.winner,
            "winner_margin_pct": test.winner_margin_pct,
            "samples_a": test.samples_a,
            "samples_b": test.samples_b,
        }
    test.status = "decided"
    test.winner = evaluation["winner"]
    test.winner_margin_pct = float(evaluation["margin_pct"])
    test.decided_at = _utcnow()
    db.commit()
    db.refresh(test)
    return {
        "id": test.id,
        "status": test.status,
        "winner": test.winner,
        "winner_margin_pct": test.winner_margin_pct,
        "samples_a": test.samples_a,
        "samples_b": test.samples_b,
    }


def record_post_template(
    db: Session, post: Post, template_key: str, ab_test_id: int | None = None
) -> Post:
    """Stamp a published Post with the template that rendered it.

    One-line call site for flows that already have a Post: the manual
    carousel endpoint stamps ``carousel_cover:<hook formula>`` after
    ``create_posts_for_pages``. No-op for an empty key.
    """
    if not template_key:
        return post
    post.template_key = template_key
    if ab_test_id is not None:
        post.ab_test_id = ab_test_id
    db.add(post)
    db.commit()
    db.refresh(post)
    return post


def sync_ab_results_from_analytics(db: Session) -> dict:
    """Upsert ABTestResult rows from recorded Analytics rows.

    Only posts carrying BOTH a ``template_key`` and an ``ab_test_id`` are
    considered, and only when a real Analytics row exists for the post
    (latest snapshot wins). A post with no Analytics row creates nothing
    — no metrics are ever fabricated. Existing rows for a post are
    updated in place so a re-sync does not double-count. Returns counts.
    """
    posts = (
        db.query(Post)
        .filter(Post.template_key.isnot(None), Post.ab_test_id.isnot(None))
        .all()
    )
    created = 0
    updated = 0
    skipped_no_metrics = 0
    for post in posts:
        test = db.get(ABTest, int(post.ab_test_id))  # type: ignore[arg-type]
        if test is None:
            skipped_no_metrics += 1
            continue
        latest = (
            db.query(Analytics)
            .filter(Analytics.post_id == post.id)
            .order_by(Analytics.timestamp.desc(), Analytics.id.desc())
            .first()
        )
        if latest is None:
            skipped_no_metrics += 1
            continue
        existing = (
            db.query(ABTestResult)
            .filter(
                ABTestResult.ab_test_id == test.id,
                ABTestResult.post_id == post.id,
            )
            .first()
        )
        if existing is None:
            db.add(
                ABTestResult(
                    ab_test_id=test.id,
                    template_key=str(post.template_key),
                    post_id=post.id,
                    impressions=int(latest.impressions),
                    engagement_rate=float(latest.engagement_rate),
                    engagement_points=int(latest.engagement_points),
                )
            )
            created += 1
        else:
            existing.template_key = str(post.template_key)
            existing.impressions = int(latest.impressions)
            existing.engagement_rate = float(latest.engagement_rate)
            existing.engagement_points = int(latest.engagement_points)
            updated += 1
        _refresh_sample_counts(db, test)
    db.commit()
    return {
        "posts_considered": len(posts),
        "results_created": created,
        "results_updated": updated,
        "posts_skipped_no_metrics": skipped_no_metrics,
    }
