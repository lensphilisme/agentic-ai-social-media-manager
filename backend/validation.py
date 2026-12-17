"""Shared request validation (WAVE 2D P2).

One policy everywhere, so no route invents its own:
- ``scheduled_time``: naive values are read as UTC (the frontend sends
  UTC ISO strings; a naive value is a client that dropped the offset,
  not a local time we could guess). A time in the past is rejected —
  with a 60-second grace for clock skew / form-fill delay — instead of
  silently becoming due-immediately on some routes and a 400 on others.
  Comparing a naive value against an aware ``now`` used to raise
  TypeError and surface as a 500.
- Pagination: ``limit`` 1..200, ``offset`` 0..100000 unless a route
  documents a tighter cap; out-of-range is a 422, never a negative SQL
  LIMIT (unbounded on SQLite, an error on Postgres).
- Engagement target URLs: http(s) with a host only — never
  ``javascript:``/``data:``/``file:`` values that later render as links.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

PAST_GRACE = timedelta(seconds=60)
SCHEDULED_PAST_MESSAGE = "Choose a scheduled time in the future."


def as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def validate_scheduled_time(value: datetime | None, *, now: datetime | None = None) -> datetime | None:
    """Normalize to aware UTC and enforce the one past policy.

    Raises ValueError (pydantic turns it into a 422; service callers
    convert it to their 400). ``None`` passes through.
    """
    value = as_utc(value)
    if value is None:
        return None
    if value < (now or datetime.now(timezone.utc)) - PAST_GRACE:
        raise ValueError(SCHEDULED_PAST_MESSAGE)
    return value


def validate_pagination(limit: int, offset: int = 0, *, max_limit: int = 200) -> tuple[int, int]:
    if not 1 <= limit <= max_limit or not 0 <= offset <= 100000:
        raise ValueError("Invalid pagination")
    return limit, offset


def validate_http_url(value: str) -> str:
    url = (value or "").strip()
    try:
        parsed = urlsplit(url)
    except ValueError:
        raise ValueError("Enter a valid http(s) link.") from None
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or any(c.isspace() for c in url):
        raise ValueError("Enter a valid http(s) link.")
    return url


def unwrap_query_default(value):
    """FastAPI Query() defaults are objects when a route fn is called
    directly (tests/internal callers); unwrap to the declared default."""
    return getattr(value, "default", value)
