from __future__ import annotations

from typing import Any
import requests

from backend.content_engine.providers.base import LLMProvider, call_generate_json


def _should_fallback(err: RuntimeError) -> bool:
    msg = str(err).lower()
    # Common transient / quota / model availability classes.
    return any(
        k in msg
        for k in [
            "insufficient_quota",
            "rate limit",
            "429",
            "temporarily",
            "timeout",
            "gateway",
            "model error",
            "model_not_found",
            "invalid_model",
        ]
    )


class FallbackProvider(LLMProvider):
    """
    Tries multiple providers in order.

    We only fall back on errors that look like quota/rate/model availability problems.
    """

    name = "fallback"

    def __init__(self, providers: list[LLMProvider]) -> None:
        self._providers = providers

    def generate_json(self, *, system_prompt: str, user_prompt: str, user_id: int | None = None, cache_purpose: str | None = None, template_key: str | None = None, skill_hash: str | None = None) -> dict[str, Any]:
        last: Exception | None = None
        for p in self._providers:
            try:
                return call_generate_json(p, system_prompt=system_prompt, user_prompt=user_prompt, user_id=user_id, cache_purpose=cache_purpose, template_key=template_key, skill_hash=skill_hash)
            except (RuntimeError, requests.Timeout, requests.ConnectionError) as e:
                last = e
                if isinstance(e, (requests.Timeout, requests.ConnectionError)) or _should_fallback(e):
                    continue
                raise
        if last:
            raise last
        raise RuntimeError("No providers configured")

