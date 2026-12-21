"""AI provider resilience: structured errors, fallback policy, timeouts.

Wave 36. Before this module the fallback chain decided by substring
matching on raw provider error text, and three of the four HTTP
providers embedded the upstream response body (or the model's raw
output) in the RuntimeError they raised -- text that can echo prompt
content and ended up in job errors and logs. Classification also
missed whole failure classes: a 503 "overloaded", Gemini's
RESOURCE_EXHAUSTED quota, or a model returning invalid JSON killed
the generation even when the next provider in the chain was healthy.

Contract:
- ``ProviderError`` is a RuntimeError (existing callers keep working)
  carrying ``provider`` / ``kind`` / ``status`` / ``retryable`` /
  ``retry_after_s`` and a plain-language ``user_message``. Its string
  form is that message only: never an upstream body, never model
  output, never a key. Error *codes* from upstream are used for
  classification internally and are not echoed either.
- ``retryable`` means "the next provider in the chain may succeed":
  quota, rate limit, timeout, connection, 5xx, model unavailable,
  and unusable model output. Auth and bad-request failures are NOT
  retried on another provider -- a wrong key or a malformed request
  must surface so it gets fixed, not silently spend another account.
- Timeouts are (connect, read) tuples, env-tunable without a settings
  change (same pattern as backend.ai_cache): ``AI_PROVIDER_TIMEOUT_S``
  (read, per-provider default 60s, Gemini 90s),
  ``AI_PROVIDER_CONNECT_TIMEOUT_S`` (default 10s),
  ``AI_TIMEOUT_<PROVIDER>_S`` per-provider read override,
  ``AI_PROVIDER_CHAIN_BUDGET_S`` (default 600s total across a chain),
  ``AI_PROVIDER_COOLDOWN_S`` (default 60s; quota/Retry-After longer).
- In-process attempt metrics + cooldown registry: a provider that
  just failed transiently is moved to the END of the next chain
  (never dropped -- if everything is cooling down the original order
  runs, so a recovered provider is never locked out). Metrics are
  counts/kinds/latency only; no prompts, no keys, no user ids.
"""
from __future__ import annotations

import logging
import os
import re
import threading
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

logger = logging.getLogger(__name__)

PROVIDER_LABELS = {
    "muse": "Muse gateway",
    "gemini": "Gemini",
    "groq": "Groq",
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "stability": "Stability",
}
KNOWN_PROVIDERS = frozenset(PROVIDER_LABELS)

# kind -> (fallback-eligible, plain copy template)
_KIND_COPY: dict[str, tuple[bool, str]] = {
    "auth": (False,
             "{label} rejected the API key. Check the key in "
             "Account → AI provider and try again."),
    "quota": (True,
              "{label} has no quota left for this key. Check its "
              "billing/limits, wait for the quota window to reset, or "
              "choose another provider in Account → AI provider."),
    "rate_limit": (True,
                   "{label} is rate-limiting requests right now (429). "
                   "Wait a moment and try again."),
    "timeout": (True,
                "{label} did not answer in time (timeout). "
                "Try again in a moment."),
    "connection": (True,
                   "Could not reach {label}. Check the connection and "
                   "try again."),
    "unavailable": (True,
                    "{label} is temporarily unavailable. "
                    "Try again in a few minutes."),
    "model_unavailable": (True,
                          "The configured {label} model is not "
                          "available to this key (model error). Choose "
                          "another model/provider, or try again later."),
    "invalid_response": (True,
                         "{label} returned an unusable answer. "
                         "Try again — a fresh attempt usually works."),
    "bad_request": (False,
                    "{label} refused that request. Shorten or reword "
                    "it and try again."),
    "config": (False,
               "{label} is not configured on this server. Save your "
               "own key in Account → AI provider, or choose the "
               "server default."),
    "unknown": (False,
                "{label} could not finish that request. "
                "Try again in a moment."),
}
FALLBACK_KINDS = frozenset(k for k, (ok, _c) in _KIND_COPY.items() if ok)


class ProviderError(RuntimeError):
    """Structured, user-safe provider failure (see module docstring)."""

    def __init__(self, provider: str, kind: str, *,
                 status: int | None = None,
                 retry_after_s: int | None = None,
                 detail: str | None = None,
                 message: str | None = None) -> None:
        self.provider = provider if provider in KNOWN_PROVIDERS else "unknown"
        self.kind = kind if kind in _KIND_COPY else "unknown"
        self.status = status
        self.retry_after_s = retry_after_s
        label = PROVIDER_LABELS.get(self.provider, "The AI provider")
        # ``message`` is an authored plain-language override (the Muse
        # gateway's queue copy); never upstream/model text.
        self.user_message = message or _KIND_COPY[self.kind][1].format(label=label)
        if detail:
            # Authored, plain detail only (e.g. a model name the user
            # configured) -- callers must never pass upstream text.
            self.user_message = f"{self.user_message} ({detail})"
        super().__init__(self.user_message)

    @property
    def retryable(self) -> bool:
        return self.kind in FALLBACK_KINDS

    def public(self) -> dict[str, Any]:
        """UI-safe dict: kind/copy/retry guidance, nothing upstream."""
        return {
            "provider": self.provider,
            "kind": self.kind,
            "status": self.status,
            "retryable": self.retryable,
            "retry_after_s": self.retry_after_s,
            "message": self.user_message,
        }


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, "") or default)
    except ValueError:
        return default


def provider_timeout(provider: str) -> tuple[float, float]:
    """(connect, read) seconds for one HTTP provider attempt.

    A single scalar timeout in requests bounds each read gap, not the
    whole call, and a hung connect could pin a worker for the full
    read budget; the tuple bounds both. Clamped so a typo'd env value
    cannot disable the bound or make every call fail instantly.
    """
    default_read = 90.0 if provider == "gemini" else 60.0
    read = _env_float(f"AI_TIMEOUT_{provider.upper()}_S",
                      _env_float("AI_PROVIDER_TIMEOUT_S", default_read))
    connect = _env_float("AI_PROVIDER_CONNECT_TIMEOUT_S", 10.0)
    read = min(300.0, max(5.0, read))
    connect = min(30.0, max(1.0, connect), read)
    return (connect, read)


def chain_budget_s() -> float:
    """Total wall-clock budget for one fallback chain (all attempts)."""
    return min(1800.0, max(30.0, _env_float("AI_PROVIDER_CHAIN_BUDGET_S", 600.0)))


def cooldown_s(kind: str, retry_after_s: int | None = None) -> float:
    if retry_after_s:
        return float(min(900, max(5, retry_after_s)))
    base = _env_float("AI_PROVIDER_COOLDOWN_S", 60.0)
    if kind == "quota":
        base = max(base, 300.0)  # quota windows do not reset in a minute
    return min(900.0, max(0.0, base))


def parse_retry_after(headers: Any, *, now: datetime | None = None) -> int | None:
    """Retry-After as seconds (delta or HTTP-date), capped; None if absent."""
    if headers is None:
        return None
    try:
        raw = headers.get("Retry-After") or headers.get("retry-after")
    except Exception:  # noqa: BLE001 - headers are best-effort
        return None
    if raw is None:
        return None
    raw = str(raw).strip()
    if raw.isdigit():
        return min(3600, int(raw))
    try:
        when = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        return None
    if when is None:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    delta = int((when - (now or datetime.now(timezone.utc))).total_seconds())
    return min(3600, delta) if delta > 0 else None


_CODE_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
_QUOTA_HINTS = ("insufficient_quota", "resource_exhausted", "quota",
                "billing", "credit", "exceeded your current")
_MODEL_HINTS = ("model_not_found", "invalid_model", "model not found",
                "does not exist", "no such model", "not available for",
                "model is not supported", "unsupported model")
_AUTH_HINTS = ("api key not valid", "invalid api key", "invalid_api_key",
               "authentication", "unauthorized", "permission denied",
               "permission_denied", "api_key_invalid")


def _error_hints(data: Any) -> str:
    """Lowercased code/message text for CLASSIFICATION ONLY.

    Never stored on the exception or logged: upstream messages can
    echo request content.
    """
    parts: list[str] = []
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            for key in ("code", "type", "status", "message"):
                value = err.get(key)
                if isinstance(value, (str, int)):
                    parts.append(str(value))
        elif isinstance(err, str):
            parts.append(err)
        for key in ("code", "status", "message", "detail"):
            value = data.get(key)
            if isinstance(value, (str, int)):
                parts.append(str(value))
    return " ".join(parts).lower()[:2000]


def classify_http(provider: str, status: int, data: Any = None,
                  headers: Any = None) -> ProviderError:
    """Map an upstream HTTP failure to a structured ProviderError."""
    hints = _error_hints(data)
    retry_after = parse_retry_after(headers)
    if status in (401, 403) or any(h in hints for h in _AUTH_HINTS):
        # OpenAI answers 403/404 for a model the key cannot access;
        # that is model availability, not a bad key (the OpenAI
        # provider's model-fallback loop relies on this split).
        if status == 403 and any(h in hints for h in _MODEL_HINTS):
            kind = "model_unavailable"
        else:
            kind = "auth"
    elif status == 429:
        kind = "quota" if any(h in hints for h in _QUOTA_HINTS) else "rate_limit"
    elif any(h in hints for h in _QUOTA_HINTS) and status in (400, 402):
        kind = "quota"  # e.g. billing/quota refusal phrased as 400/402
    elif status == 404 or any(h in hints for h in _MODEL_HINTS):
        kind = "model_unavailable"
    elif status in (408, 504):
        kind = "timeout"
    elif status >= 500 or status in (409, 425):
        kind = "unavailable"
    elif status >= 400:
        kind = "bad_request"
    else:
        kind = "unknown"
    return ProviderError(provider, kind, status=int(status),
                         retry_after_s=retry_after)


def response_error(provider: str, status: int, data: Any = None,
                   headers: Any = None) -> ProviderError:
    """Error for a failed/unusable HTTP response (body never echoed):
    HTTP failures classify by status/kind, a 2xx with an unusable
    body is invalid_response."""
    if status >= 400:
        return classify_http(provider, status, data, headers)
    return invalid_response(provider, status)


def invalid_response(provider: str, status: int | None = None) -> ProviderError:
    """Non-JSON body / invalid JSON / empty / wrong-shape model output."""
    return ProviderError(provider, "invalid_response", status=status)


# Legacy substring policy, expanded. Order matters: auth/bad-request
# markers win over transient ones so "401 ... temporarily" style
# composite messages still surface the fixable problem.
_LEGACY_NO_FALLBACK = (
    "auth error", "401", "api key not valid", "invalid api key",
    "invalid_api_key", "permission denied", "content policy",
    "safety", "blocked",
)
_LEGACY_FALLBACK = (
    "insufficient_quota", "resource_exhausted", "quota", "rate limit",
    "rate_limit", "429", "temporarily", "timeout", "timed out",
    "gateway", "model error", "model_not_found", "invalid_model",
    "overloaded", "service unavailable", "unavailable", "500", "502",
    "503", "504", "invalid json", "non-json", "missing text",
    "no output", "empty response", "not a json object",
    "connection", "reset by peer", "eof occurred", "try again",
)


def should_fallback(err: BaseException) -> bool:
    """May the next provider in the chain succeed after ``err``?"""
    if isinstance(err, ProviderError):
        return err.retryable
    # requests exceptions without importing requests at module scope
    # for every consumer: match by class name in its hierarchy.
    names = {cls.__name__ for cls in type(err).__mro__}
    if names & {"Timeout", "ConnectTimeout", "ReadTimeout",
                "ConnectionError", "ChunkedEncodingError"}:
        return True
    if "RequestException" in names:
        return True  # transport failure; another provider may answer
    msg = str(err).lower()
    if any(k in msg for k in _LEGACY_NO_FALLBACK):
        return False
    return any(k in msg for k in _LEGACY_FALLBACK)


def kind_of(err: BaseException) -> str:
    """Best-effort failure kind for metrics/copy (never the raw text)."""
    if isinstance(err, ProviderError):
        return err.kind
    names = {cls.__name__ for cls in type(err).__mro__}
    if names & {"Timeout", "ConnectTimeout", "ReadTimeout"}:
        return "timeout"
    if names & {"ConnectionError", "ChunkedEncodingError", "RequestException"}:
        return "connection"
    msg = str(err).lower()
    if "safety" in msg or "content policy" in msg or "blocked" in msg:
        return "bad_request"
    if any(k in msg for k in _LEGACY_NO_FALLBACK):
        return "auth"
    if "quota" in msg or "resource_exhausted" in msg:
        return "quota"
    if "429" in msg or "rate limit" in msg:
        return "rate_limit"
    if "timeout" in msg or "timed out" in msg:
        return "timeout"
    if "model" in msg and ("not found" in msg or "error" in msg):
        return "model_unavailable"
    if "invalid json" in msg or "non-json" in msg:
        return "invalid_response"
    if any(k in msg for k in _LEGACY_FALLBACK):
        return "unavailable"
    return "unknown"


def user_copy(provider: str, err: BaseException) -> str:
    """Plain copy for any provider failure (structured or legacy)."""
    if isinstance(err, ProviderError):
        return err.user_message
    return ProviderError(provider, kind_of(err)).user_message


# ---------------------------------------------------------------------------
# Attempt metrics + cooldown registry (in-process, counts only)
# ---------------------------------------------------------------------------
_lock = threading.Lock()
_metrics: dict[str, dict[str, Any]] = {}
_cooldown_until: dict[str, float] = {}


def _bucket(provider: str) -> dict[str, Any]:
    return _metrics.setdefault(provider, {
        "attempts": 0, "successes": 0, "failures": 0,
        "failures_by_kind": {}, "total_latency_ms": 0,
        "last_kind": None, "last_at": None,
    })


def record_attempt(provider: str, *, ok: bool, latency_s: float,
                   err: BaseException | None = None,
                   now: float | None = None) -> None:
    """Record one attempt; transient failures start a cooldown.

    Unknown/mock provider names are ignored so test doubles and
    custom objects never pollute the registry or reorder real chains.
    """
    if provider not in KNOWN_PROVIDERS:
        return
    moment = time.monotonic() if now is None else now
    with _lock:
        bucket = _bucket(provider)
        bucket["attempts"] += 1
        bucket["total_latency_ms"] += max(0, int(latency_s * 1000))
        bucket["last_at"] = datetime.now(timezone.utc).isoformat()
        if ok:
            bucket["successes"] += 1
            bucket["last_kind"] = None
            _cooldown_until.pop(provider, None)
        else:
            kind = kind_of(err) if err is not None else "unknown"
            bucket["failures"] += 1
            bucket["failures_by_kind"][kind] = (
                bucket["failures_by_kind"].get(kind, 0) + 1)
            bucket["last_kind"] = kind
            if kind in FALLBACK_KINDS:
                retry_after = (err.retry_after_s
                               if isinstance(err, ProviderError) else None)
                wait = cooldown_s(kind, retry_after)
                if wait > 0:
                    # Wave 83: a later, shorter failure (the chain
                    # still tries a cooling provider last) must never
                    # shorten an existing longer backoff -- a 900s
                    # quota Retry-After was being cut to 30s by the
                    # next rate-limit failure.
                    _cooldown_until[provider] = max(
                        _cooldown_until.get(provider, 0.0), moment + wait)


def cooldown_remaining(provider: str, *, now: float | None = None) -> float:
    moment = time.monotonic() if now is None else now
    with _lock:
        return max(0.0, _cooldown_until.get(provider, 0.0) - moment)


def order_by_cooldown(names: list[str], *,
                      now: float | None = None) -> list[str]:
    """Available providers first (original order), cooling ones last
    (soonest recovery first). Nothing is ever dropped."""
    moment = time.monotonic() if now is None else now
    with _lock:
        until = dict(_cooldown_until)
    available = [n for n in names if until.get(n, 0.0) <= moment]
    cooling = sorted((n for n in names if until.get(n, 0.0) > moment),
                     key=lambda n: until[n])
    return available + cooling


def metrics_snapshot(*, now: float | None = None) -> dict[str, Any]:
    """Per-provider attempts/success rate/latency/cooldown for UI data.

    Process-local (labelled as such): a restart resets it, and other
    workers have their own. Rates are None with zero attempts --
    "no data" must not render as 0% success.
    """
    moment = time.monotonic() if now is None else now
    with _lock:
        snapshot = {name: {**bucket,
                           "failures_by_kind": dict(bucket["failures_by_kind"])}
                    for name, bucket in _metrics.items()}
        until = dict(_cooldown_until)
    providers: dict[str, Any] = {}
    for name in sorted(KNOWN_PROVIDERS):
        bucket = snapshot.get(name) or {
            "attempts": 0, "successes": 0, "failures": 0,
            "failures_by_kind": {}, "total_latency_ms": 0,
            "last_kind": None, "last_at": None}
        attempts = bucket["attempts"]
        providers[name] = {
            "label": PROVIDER_LABELS[name],
            "attempts": attempts,
            "successes": bucket["successes"],
            "failures": bucket["failures"],
            "success_rate": (round(bucket["successes"] / attempts, 4)
                             if attempts else None),
            "avg_latency_ms": (int(bucket["total_latency_ms"] / attempts)
                               if attempts else None),
            "failures_by_kind": bucket["failures_by_kind"],
            "last_failure_kind": bucket["last_kind"],
            "last_attempt_at": bucket["last_at"],
            "cooldown_remaining_s": int(max(
                0.0, until.get(name, 0.0) - moment)) or None,
            "timeout_s": (provider_timeout(name)[1]
                          if name not in ("muse", "stability") else None),
        }
    return {"scope": "this_process", "providers": providers,
            "chain_budget_s": chain_budget_s()}


def reset_metrics() -> None:  # tests
    with _lock:
        _metrics.clear()
        _cooldown_until.clear()
