from __future__ import annotations

import logging
import time
from typing import Any, Callable

from backend import provider_resilience
from backend.content_engine.providers.base import LLMProvider, call_generate_json

logger = logging.getLogger(__name__)


def _should_fallback(err: BaseException) -> bool:
    """Kept for existing callers/tests; policy lives in
    backend.provider_resilience (structured kinds first, expanded
    legacy substring policy for gateway/custom providers)."""
    return provider_resilience.should_fallback(err)


class FallbackProvider(LLMProvider):
    """
    Tries multiple providers in order (Wave 36 resilience):

    - Falls through on transient/quota/model/unusable-output failures
      (structured ``ProviderError.retryable`` or the legacy policy);
      auth and bad-request failures surface immediately so a wrong
      key is fixed instead of silently spending another account.
    - A provider that just failed transiently moves to the END of the
      next chain for its cooldown window (quota/Retry-After aware).
      Nothing is dropped: if every provider is cooling down, the
      original order runs, so recovery is never locked out.
    - A total chain budget (``AI_PROVIDER_CHAIN_BUDGET_S``, default
      600s) stops STARTING another attempt once spent, instead of
      muse-timeout + every HTTP timeout stacking unboundedly. The
      first attempt always runs.
    - When every provider fails, the LAST error is raised; its
      message is plain copy (see provider_resilience), and the
      attempt trail (provider + kind only, never prompt/body) is
      logged for diagnosis.
    """

    name = "fallback"

    def __init__(self, providers: list[LLMProvider], *,
                 budget_s: float | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._providers = list(providers)
        self._budget_s = budget_s
        self._clock = clock

    @property
    def provider_names(self) -> list[str]:
        """Chain order as configured (names only; UI-safe)."""
        return [p.name for p in self._providers
                if isinstance(getattr(p, "name", None), str)]

    def _ordered(self) -> list[LLMProvider]:
        names = [getattr(p, "name", None) for p in self._providers]
        if not all(isinstance(n, str) for n in names):
            return list(self._providers)
        order = provider_resilience.order_by_cooldown(
            list(names), now=self._clock())  # type: ignore[arg-type]
        by_name: dict[str, list[LLMProvider]] = {}
        for provider in self._providers:
            by_name.setdefault(provider.name, []).append(provider)
        return [by_name[name].pop(0) for name in order]

    def generate_json(self, *, system_prompt: str, user_prompt: str, user_id: int | None = None, cache_purpose: str | None = None, template_key: str | None = None, skill_hash: str | None = None) -> dict[str, Any]:
        budget = (provider_resilience.chain_budget_s()
                  if self._budget_s is None else max(0.0, self._budget_s))
        started = self._clock()
        last: BaseException | None = None
        trail: list[str] = []
        for index, provider in enumerate(self._ordered()):
            if index and self._clock() - started >= budget:
                logger.warning(
                    "provider chain budget spent (%.0fs) after %s; "
                    "not starting %s", budget, ",".join(trail),
                    getattr(provider, "name", "?"))
                break
            try:
                return call_generate_json(provider, system_prompt=system_prompt, user_prompt=user_prompt, user_id=user_id, cache_purpose=cache_purpose, template_key=template_key, skill_hash=skill_hash)
            except Exception as e:  # noqa: BLE001 - policy decides below
                last = e
                trail.append(
                    f"{getattr(provider, 'name', '?')}:"
                    f"{provider_resilience.kind_of(e)}")
                if not _should_fallback(e):
                    raise
        if last is not None:
            if len(trail) > 1:
                logger.warning("all providers failed: %s", " -> ".join(trail))
            raise last
        raise RuntimeError("No providers configured")
