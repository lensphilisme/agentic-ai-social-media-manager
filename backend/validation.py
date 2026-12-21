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
- URL length/host (wave 11): every user-supplied URL is capped at
  ``MAX_URL_LENGTH`` chars with a real host (dotted or localhost), no
  embedded credentials, no whitespace/control/backslash smuggling —
  an invalid or huge URL is a plain 422, never a fetch hang or 500.
- Bool-as-int (wave 11): ``StrictBaseModel`` is the base for API
  request/response models. Pydantic's lax int accepts JSON ``true``
  as 1 (bool subclasses int), so ``{"agent_id": true}`` silently meant
  agent 1. A before-validator rejects booleans for int/float fields
  (including ``list[int]`` items and int ``Literal``s) while leaving
  every other lax conversion (``"5"``, ``5.0``) untouched, so legit
  clients are unaffected.
- Bool-in-dict (wave 12): the same check recurses into typed dicts —
  ``dict[str, int]`` values may not be ``true``/``false`` and
  ``dict[str, bool]`` values may not be ``0``/``1``. Untyped ``dict``
  fields stay free-form here; the schemas that know their keys
  (agent mixes/schedule/guardrails, template styles) validate those
  keys themselves.
- Abuse fuzz (wave 68): ``StrictBaseModel`` also rejects, iteratively
  (never recursively, so the check itself cannot be stack-overflowed),
  nesting deeper than ``MAX_INPUT_DEPTH``, C0/DEL control characters
  other than tab/newline/CR in any string (a stored NUL is a Postgres
  DataError at best and a poison row at worst), and non-finite floats
  (``NaN``/``Infinity`` are not JSON; stored, they poison every later
  JSON response that includes the row). URL hosts that are
  ``inet_aton`` spellings of an IP (``127.1``, ``0x7f.1``,
  ``0177.0.0.1``, ``2130706433.``) or internal suffixes
  (``.internal``/``.local``) are rejected at the door instead of
  relying on every downstream fetcher to re-check.
"""
from __future__ import annotations

import ipaddress
import math
import re
import types
import typing
from datetime import datetime, time, timedelta, timezone
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, model_validator

PAST_GRACE = timedelta(seconds=60)
SCHEDULED_PAST_MESSAGE = "Choose a scheduled time in the future."
MAX_URL_LENGTH = 2048
_URL_MESSAGE = "Enter a valid http(s) link (at most 2048 characters)."


def as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    try:
        return value.astimezone(timezone.utc)
    except OverflowError:
        # Wave 109: an aware bound at the representable edge
        # (9999-12-31T23:59-05:00, 0001-01-01T00:00+14:00) has no UTC
        # form. Surface it as the ValueError every caller already
        # handles (pydantic 422, route 400/422) instead of a 500.
        raise ValueError("That date is out of range.") from None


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


def _check_url_chars(url: str, message: str = _URL_MESSAGE) -> None:
    if (
        not url
        or len(url) > MAX_URL_LENGTH
        or "\\" in url
        or any(ord(c) <= 0x20 or ord(c) == 0x7F for c in url)
    ):
        raise ValueError(message)


_NUMERIC_HOST_PART = re.compile(r"^(0[xX][0-9a-fA-F]+|[0-9]+)$")


def host_is_ip_spelling(host: str) -> bool:
    """True when ``host`` is an inet_aton-style IP spelling.

    ``ipaddress`` only accepts canonical dotted quads / IPv6, but
    resolvers also accept ``127.1``, ``0x7f.1``, ``0177.0.0.1`` and
    ``2130706433`` — all loopback. Any host whose dot-separated parts
    are all decimal/octal/hex numbers is such a spelling, never a
    public DNS name (real TLDs are not all-numeric either).
    """
    parts = host.rstrip(".").split(".")
    return 1 <= len(parts) <= 4 and all(
        _NUMERIC_HOST_PART.match(part) for part in parts)


def host_is_internal_name(host: str) -> bool:
    host = host.rstrip(".").lower()
    return host.endswith((".internal", ".local", ".localhost"))


def validate_http_url(value: str) -> str:
    """A fetchable/linkable http(s) URL: scheme + real host + length cap.

    Raises ValueError (pydantic turns it into a 422). Embedded
    credentials (``https://user:pass@host``) are rejected: they are a
    phishing/confusion vector in rendered links and never needed for
    article/feed/media links. Single-label hosts other than localhost
    are rejected (not a public link; the SSRF guard downstream still
    decides what may actually be fetched).
    """
    url = (value or "").strip()
    _check_url_chars(url)
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        _port = parsed.port  # raises ValueError on a bogus port
    except ValueError:
        raise ValueError(_URL_MESSAGE) from None
    if (
        parsed.scheme not in {"http", "https"}
        or not host
        or parsed.username
        or parsed.password
        or ("." not in host and ":" not in host and host != "localhost")
        or host_is_internal_name(host)
    ):
        raise ValueError(_URL_MESSAGE)
    if host_is_ip_spelling(host):
        # Canonical public IPs are fine; private/reserved literals and
        # every non-canonical spelling (127.1, 0x7f.1, ...) are not.
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            raise ValueError(_URL_MESSAGE) from None
        if not ip.is_global or ip.is_multicast:
            raise ValueError(_URL_MESSAGE)
    else:
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            ip = None
        if ip is not None and (not ip.is_global or ip.is_multicast):
            raise ValueError(_URL_MESSAGE)
    return url


def validate_media_url(value: str) -> str:
    """A media reference: our own stored-media path or an http(s) URL.

    Uploads/template renders return ``/media-files/...``; anything else
    must be a valid http(s) link (see ``validate_http_url``). Other
    relative paths, ``javascript:``/``data:``/``file:`` and
    protocol-relative values are a 422, not a stored broken post.
    """
    url = (value or "").strip()
    _check_url_chars(
        url, "Enter a valid media link (at most 2048 characters).")
    if url.startswith("/media-files/"):
        # Wave 116: reject traversal at the schema boundary, not only
        # at each sink (private_key). %-encoded dots unquote first.
        from urllib.parse import unquote
        key = unquote(url[len("/media-files/"):].split("?", 1)[0])
        if (not key or key.startswith("/") or "//" in key or key.endswith("/")
                or any(part in {".", ".."} for part in key.split("/"))):
            raise ValueError(
                "Enter a valid media link (at most 2048 characters).")
        return url
    return validate_http_url(url)


def optional_http_url(value: str | None) -> str | None:
    """``validate_http_url`` for optional fields; blank means omitted."""
    if value is None or not str(value).strip():
        return None
    return validate_http_url(value)


def optional_media_url(value: str | None) -> str | None:
    """``validate_media_url`` for optional fields; blank means omitted."""
    if value is None or not str(value).strip():
        return None
    return validate_media_url(value)


def _scalar_categories(annotation: typing.Any) -> set[str]:
    """{"numeric"} / {"bool"} / both / neither for a scalar annotation
    (unions and Literals flattened; containers yield neither)."""
    if annotation in (int, float):
        return {"numeric"}
    if annotation is bool:
        return {"bool"}
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)
    if origin is typing.Literal:
        cats = set()
        for a in args:
            if isinstance(a, bool):
                cats.add("bool")
            elif isinstance(a, (int, float)):
                cats.add("numeric")
        return cats
    if origin is typing.Union or origin is types.UnionType:
        cats = set()
        for a in args:
            cats |= _scalar_categories(a)
        return cats
    if origin is not None and origin is typing.Annotated and args:
        return _scalar_categories(args[0])
    return set()


def _check_bool_mismatch(annotation: typing.Any, value: typing.Any,
                         name: str, *, in_dict: bool = False) -> None:
    """Reject bool-as-number / (inside dicts) number-as-bool for one
    value against its annotation, recursing into typed containers.

    Untyped ``dict``/``Any`` values are free-form and pass — schemas
    with known dict keys validate those keys themselves. Plain bool
    *fields* still accept 0/1 (lax compat); only bool values inside a
    typed dict are strict, where 0/1 was never a documented form.
    """
    origin = typing.get_origin(annotation)
    args = typing.get_args(annotation)
    if origin is not None and origin is typing.Annotated and args:
        _check_bool_mismatch(args[0], value, name, in_dict=in_dict)
        return
    if origin is typing.Union or origin is types.UnionType:
        if isinstance(value, (dict, list, tuple, set, frozenset)):
            matching = [
                a for a in args
                if (isinstance(value, dict)
                    and typing.get_origin(a) in (dict, typing.Mapping))
                or (isinstance(value, (list, tuple, set, frozenset))
                    and typing.get_origin(a) in (list, tuple, set, frozenset))
            ]
            if len(matching) == 1:
                _check_bool_mismatch(matching[0], value, name, in_dict=in_dict)
            return
        cats = _scalar_categories(annotation)
    elif origin in (dict, typing.Mapping):
        if isinstance(value, dict) and len(args) == 2:
            for k, v in value.items():
                _check_bool_mismatch(args[0], k, name, in_dict=True)
                _check_bool_mismatch(args[1], v, name, in_dict=True)
        return
    elif origin in (list, set, frozenset, tuple):
        if isinstance(value, (list, tuple, set, frozenset)) and args:
            if origin is tuple and len(args) > 1 and args[1] is not Ellipsis:
                for item_ann, item in zip(args, value):
                    _check_bool_mismatch(item_ann, item, name, in_dict=in_dict)
            else:
                for item in value:
                    _check_bool_mismatch(args[0], item, name, in_dict=in_dict)
        return
    else:
        cats = _scalar_categories(annotation)
    if isinstance(value, bool):
        if "numeric" in cats and "bool" not in cats:
            raise ValueError(f"{name} must be a number, not true/false")
    elif in_dict and isinstance(value, int):
        if "bool" in cats and "numeric" not in cats:
            raise ValueError(f"{name} must be true/false, not a number")


MAX_INPUT_DEPTH = 64
_FORBIDDEN_CONTROLS = frozenset(
    chr(c) for c in range(0x20) if chr(c) not in "\t\n\r") | {"\x7f"}


def check_input_abuse(data: typing.Any) -> None:
    """Iterative depth/control/non-finite scan of a request payload.

    Raises ValueError with a plain message. Iterative with an
    explicit stack: a recursive check on a 5000-deep body would
    itself RecursionError into a 500 (wave 68)."""
    stack: list[tuple[typing.Any, int]] = [(data, 0)]
    while stack:
        value, depth = stack.pop()
        if depth > MAX_INPUT_DEPTH:
            raise ValueError("That request is nested too deeply.")
        if isinstance(value, str):
            if not _FORBIDDEN_CONTROLS.isdisjoint(value):
                raise ValueError(
                    "Text contains control characters that cannot be stored.")
        elif isinstance(value, float):
            if not math.isfinite(value):
                raise ValueError("Numbers must be finite.")
        elif isinstance(value, dict):
            for key, item in value.items():
                if isinstance(key, str) and not _FORBIDDEN_CONTROLS.isdisjoint(key):
                    raise ValueError(
                        "Text contains control characters that cannot be stored.")
                stack.append((item, depth + 1))
        elif isinstance(value, (list, tuple, set, frozenset)):
            stack.extend((item, depth + 1) for item in value)


def json_depth(value: typing.Any) -> int:
    """Nesting depth of a JSON-like value, computed iteratively."""
    deepest = 0
    stack: list[tuple[typing.Any, int]] = [(value, 0)]
    while stack:
        item, depth = stack.pop()
        deepest = max(deepest, depth)
        if isinstance(item, dict):
            stack.extend((v, depth + 1) for v in item.values())
        elif isinstance(item, (list, tuple)):
            stack.extend((v, depth + 1) for v in item)
    return deepest


class StrictBaseModel(BaseModel):
    """BaseModel that rejects JSON booleans for numeric fields.

    Only dict input (a request body / explicit construction) is
    checked; attribute input (response models built from ORM rows) is
    server-side data and passes through. Nested models validate
    themselves when they also inherit this base.
    """

    @model_validator(mode="before")
    @classmethod
    def _reject_bool_as_number(cls, data: typing.Any) -> typing.Any:
        if not isinstance(data, dict):
            return data
        check_input_abuse(data)
        for name, field in cls.model_fields.items():
            for key in {name, field.alias} - {None}:
                if key in data:
                    _check_bool_mismatch(field.annotation, data[key], name)
        return data


def validate_posting_schedule(schedule: typing.Any) -> None:
    """The one posting_schedule policy (agent + influencer schemas).

    ``{"type": "custom"|"frequency"|"auto", "timezone": IANA,
    "times": ["HH:MM", ...] | "posts_per_day": 1..48}`` — anything
    else is a plain ValueError (422), incl. ``posts_per_day: true``
    (bool is an int subclass; wave 12). ``None``/``{}`` pass (unset).
    Extra keys (e.g. ``timezone_mode``) are left alone.
    """
    if schedule is None:
        return
    if not isinstance(schedule, dict):
        raise ValueError("posting_schedule must be an object")
    if not schedule:
        return
    if json_depth(schedule) > 8 or len(schedule) > 16:
        raise ValueError("posting_schedule is too large")
    # Extra keys are tolerated, but not unbounded values in them.
    import json as _json
    try:
        if len(_json.dumps(schedule)) > 8192:
            raise ValueError("posting_schedule is too large")
    except (TypeError, RecursionError):
        raise ValueError("posting_schedule must be JSON data") from None
    if not isinstance(schedule.get("type", "frequency"), str) \
            or schedule.get("type", "frequency") not in {"custom", "frequency", "auto"}:
        raise ValueError("Invalid schedule type")
    try:
        ZoneInfo(str(schedule.get("timezone", "UTC")))
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("Invalid schedule timezone") from None
    if schedule.get("type") == "custom":
        times = schedule.get("times")
        if not isinstance(times, list) or not 1 <= len(times) <= 48:
            raise ValueError("Custom schedules need 1 to 48 times")
        for raw in times:
            try:
                if not isinstance(raw, str) or len(raw) != 5 or raw[2] != ":":
                    raise ValueError()
                time(hour=int(raw[:2]), minute=int(raw[3:]))
            except (ValueError, TypeError):
                raise ValueError("Schedule times must use HH:MM") from None
        if len(set(times)) != len(times):
            raise ValueError("Schedule times must be unique")
    elif "posts_per_day" in schedule:
        n = schedule["posts_per_day"]
        if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 48:
            raise ValueError("posts_per_day must be between 1 and 48")


def unwrap_query_default(value):
    """FastAPI Query() defaults are objects when a route fn is called
    directly (tests/internal callers); unwrap to the declared default."""
    return getattr(value, "default", value)
