"""Trend signals — Google Trends via pytrends (ONE signal only, fragile).

Source: vendor/pytrends (licence unconfirmed — copyright notice only, no SPDX;
treat as fragile). It is an unofficial pseudo-API: no key, aggressively
rate-limited, and it can break when Google changes endpoints. It is NEVER the
sole trend source — combine it with RSS volume + Crawlee discovery and treat
a failure as "no signal", not as "no trend".
"""
from __future__ import annotations

import time


def rising_queries(keywords: list[str], *, timeframe: str = "today 3-m") -> dict:
    """Return rising related queries per keyword from Google Trends.

    Raises RuntimeError with a clear message when Trends is unavailable
    (rate-limited, blocked, or the endpoint changed) — the caller decides
    whether to fall back to other signals.
    """
    if not keywords:
        raise RuntimeError("rising_queries needs at least one keyword")
    try:
        from pytrends.request import TrendReq
    except ImportError as exc:  # pragma: no cover - install guard
        raise RuntimeError("pytrends is not installed (pip install pytrends)") from exc
    try:
        pytrends = TrendReq(hl="en-US", tz=360)
        out: dict[str, list[dict]] = {}
        for kw in keywords:
            pytrends.build_payload([kw], timeframe=timeframe)
            rising = pytrends.related_queries().get(kw, {}).get("rising")
            rows: list[dict] = []
            if rising is not None:
                for _, row in rising.iterrows():
                    rows.append(
                        {
                            "query": str(row.get("query", "")),
                            "value": str(row.get("value", "")),
                        }
                    )
            out[kw] = rows
        return {"ok": True, "source": "pytrends", "rising": out}
    except Exception as exc:
        raise RuntimeError(
            "Google Trends unavailable (rate-limited, blocked, or the "
            f"unofficial endpoint changed): {exc}"
        ) from exc


# Short-lived cache for trend_score_for_keywords: Trends data moves on a
# daily scale ("today 3-m"), and pytrends is aggressively rate-limited,
# so refetching on every orchestrator run would burn the quota and add
# seconds of network time per run. Successes AND failures are cached
# for _TREND_CACHE_TTL_S — a failed call (blocked / rate-limited /
# no network) is not retried for 5 minutes. The cache is in-process
# only; clear_trend_cache() exists for tests.
_TREND_CACHE: dict[tuple[tuple[str, ...], str], tuple[float, float | None]] = {}
_TREND_CACHE_TTL_S = 300.0


def clear_trend_cache() -> None:
    """Drop the trend-score cache (tests / ops only)."""
    _TREND_CACHE.clear()


def trend_score_for_keywords(keywords: list[str], *, timeframe: str = "today 3-m") -> float | None:
    """Turn pytrends ``interest_over_time`` into one 0-100 trend score.

    ONE fragile signal, labelled as such: pytrends is an unofficial,
    rate-limited pseudo-API (no key, breaks when Google changes
    endpoints) and it can return nothing. The score is the mean of the
    LATEST interest value (Google Trends 0-100 scale) across the given
    keywords — a current-interest snapshot, never a prediction of
    virality. Returns ``None`` (never a fallback number) when there are
    no keywords, the call fails, pytrends is missing, or the series
    carries no values. Callers must treat ``None`` as "no trend data"
    and must never let this helper fail their run — it swallows every
    error from the Trends call by design.

    Results are cached for 5 minutes per (keywords, timeframe) — Trends
    data is daily-scale and pytrends rate-limits hard, so a run must
    never pay a fresh network call (or a fresh failure) every time.
    """
    if not keywords:
        return None
    key = (tuple(keywords), timeframe)
    cached = _TREND_CACHE.get(key)
    if cached is not None and time.monotonic() - cached[0] < _TREND_CACHE_TTL_S:
        return cached[1]
    score: float | None = None
    try:
        result = interest_over_time(list(keywords), timeframe=timeframe)
        series = (result or {}).get("series") or {}
        latest: list[float] = []
        for values in series.values():
            if not values:
                continue
            try:
                latest.append(float(values[-1]))
            except (TypeError, ValueError):
                continue
        if latest:
            score = round(min(100.0, max(0.0, sum(latest) / len(latest))), 1)
    except Exception:
        score = None
    _TREND_CACHE[key] = (time.monotonic(), score)
    return score


def interest_over_time(keywords: list[str], *, timeframe: str = "today 3-m") -> dict:
    """Return interest-over-time series per keyword (0-100 scale)."""
    if not keywords:
        raise RuntimeError("interest_over_time needs at least one keyword")
    try:
        from pytrends.request import TrendReq
    except ImportError as exc:  # pragma: no cover - install guard
        raise RuntimeError("pytrends is not installed (pip install pytrends)") from exc
    try:
        pytrends = TrendReq(hl="en-US", tz=360)
        pytrends.build_payload(keywords, timeframe=timeframe)
        df = pytrends.interest_over_time()
        series = {
            col: [int(v) for v in df[col].tolist()]
            for col in df.columns
            if col != "isPartial"
        }
        return {"ok": True, "source": "pytrends", "series": series}
    except Exception as exc:
        raise RuntimeError(
            "Google Trends unavailable (rate-limited, blocked, or the "
            f"unofficial endpoint changed): {exc}"
        ) from exc
