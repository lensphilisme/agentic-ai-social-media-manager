from __future__ import annotations

import inspect
from abc import ABC, abstractmethod
from typing import Any


class LLMProvider(ABC):
    name: str

    @abstractmethod
    def generate_json(self, *, system_prompt: str, user_prompt: str, user_id: int | None = None) -> dict[str, Any]:
        """
        Generate a JSON object (already parsed into a dict).

        ``user_id`` is the owning account when known; only the Muse
        gateway provider uses it (queue ownership/caps).
        """


def call_generate_json(provider: Any, *, system_prompt: str, user_prompt: str,
                       user_id: int | None = None,
                       cache_purpose: str | None = None,
                       template_key: str | None = None,
                       skill_hash: str | None = None,
                       skill_block: Any = None) -> dict[str, Any]:
    """Call a provider, passing user_id only if it accepts it.

    Keeps older/custom provider objects (two-argument generate_json)
    working instead of failing every generation with TypeError.

    Skill enforcement: when ``skill_block`` is given (every engine
    path passes one), the system prompt must already carry that
    skill's marker or the call is refused before any provider --
    Muse gateway, Gemini, Groq, OpenAI, Anthropic -- sees it.
    """
    if skill_block is not None:
        from backend.skill_injection import require_skill

        require_skill(system_prompt, skill_block)
    try:
        params = inspect.signature(provider.generate_json).parameters
    except (TypeError, ValueError):
        params = {}
    kwargs: dict[str, Any] = {}
    accepts_kwargs = any(
        p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()
    )
    # Optional cache identity (purpose/template/skill version): only
    # providers that understand it (Muse gateway, fallback chain)
    # receive it; direct API providers ignore it and rely on their
    # prompt-cache hints instead.
    for name, value in (("user_id", user_id),
                        ("cache_purpose", cache_purpose),
                        ("template_key", template_key),
                        ("skill_hash", skill_hash)):
        if name in params or accepts_kwargs:
            kwargs[name] = value
    # Wave 36: attempt metrics/cooldown at the one choke point every
    # provider sits behind (single BYOK provider included, not just
    # chains). The chain itself ("fallback") is not recorded -- its
    # per-provider attempts are, via FallbackProvider's own calls here.
    # Recording is best-effort and never masks the real result/error.
    import time as _time

    from backend import provider_resilience

    provider_name = getattr(provider, "name", None)
    started = _time.monotonic()
    try:
        result = provider.generate_json(
            system_prompt=system_prompt, user_prompt=user_prompt, **kwargs
        )
    except BaseException as exc:
        try:
            provider_resilience.record_attempt(
                provider_name if isinstance(provider_name, str) else "",
                ok=False, latency_s=_time.monotonic() - started, err=exc)
        except Exception:  # noqa: BLE001
            pass
        raise
    try:
        provider_resilience.record_attempt(
            provider_name if isinstance(provider_name, str) else "",
            ok=True, latency_s=_time.monotonic() - started)
    except Exception:  # noqa: BLE001
        pass
    return result
