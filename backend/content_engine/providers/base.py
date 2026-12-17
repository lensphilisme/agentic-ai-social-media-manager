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
                       user_id: int | None = None) -> dict[str, Any]:
    """Call a provider, passing user_id only if it accepts it.

    Keeps older/custom provider objects (two-argument generate_json)
    working instead of failing every generation with TypeError.
    """
    try:
        params = inspect.signature(provider.generate_json).parameters
    except (TypeError, ValueError):
        params = {}
    kwargs: dict[str, Any] = {}
    if "user_id" in params or any(
        p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()
    ):
        kwargs["user_id"] = user_id
    return provider.generate_json(
        system_prompt=system_prompt, user_prompt=user_prompt, **kwargs
    )
