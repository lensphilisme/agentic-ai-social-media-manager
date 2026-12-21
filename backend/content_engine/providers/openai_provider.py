from __future__ import annotations

import json
from typing import Any

import requests

from config.settings import settings
from backend import ai_cache, provider_resilience
from backend.content_engine.providers.base import LLMProvider


class OpenAIProvider(LLMProvider):
    """
    Minimal OpenAI text provider using the Responses API over HTTPS.

    We keep this dependency-free (requests only) so the platform can run in Docker easily.
    """

    name = "openai"

    def __init__(self, *, api_key: str, model: str) -> None:
        self._api_key = api_key
        self._model = model

    def _candidate_models(self) -> list[str]:
        # Ensure the explicitly configured model is always tried first.
        seen: set[str] = set()
        out: list[str] = []
        for m in [self._model] + [
            x.strip() for x in (settings.openai_text_model_fallbacks or "").split(",") if x.strip()
        ]:
            if m and m not in seen:
                seen.add(m)
                out.append(m)
        return out or [self._model]

    @staticmethod
    def _looks_like_model_issue(status_code: int, data: dict[str, Any]) -> bool:
        if status_code in (404, 403):
            return True
        if status_code != 400:
            return False
        err = (data or {}).get("error") or {}
        msg = str(err.get("message") or "").lower()
        code = str(err.get("code") or "").lower()
        # Model unavailability shows up in a few different shapes.
        return (
            "model" in msg
            and ("not found" in msg or "does not exist" in msg or "no such model" in msg or "access" in msg)
        ) or code in {"model_not_found", "invalid_model"}

    def generate_json(self, *, system_prompt: str, user_prompt: str, user_id: int | None = None) -> dict[str, Any]:
        url = "https://api.openai.com/v1/responses"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        last_err: RuntimeError | None = None
        for model in self._candidate_models():
            payload = {
                "model": model,
                "input": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "text": {"format": {"type": "json_object"}},
            }
            # Route identical system prompts to the same prompt-cache
            # shard (hash only, never prompt text).
            cache_key = ai_cache.openai_prompt_cache_key(system_prompt)
            if cache_key:
                payload["prompt_cache_key"] = cache_key

            resp = requests.post(url, headers=headers, json=payload,
                                 timeout=provider_resilience.provider_timeout(self.name))
            try:
                data = resp.json()
            except ValueError:
                # Wave 36: never embed the upstream body (it can echo
                # prompt content); classify by status only. A 5xx
                # non-JSON page is unavailable, a 200 is unusable.
                if resp.status_code >= 400:
                    raise provider_resilience.classify_http(
                        self.name, resp.status_code, None,
                        getattr(resp, "headers", None)) from None
                raise provider_resilience.invalid_response(
                    self.name, resp.status_code) from None
            if not isinstance(data, dict):
                raise provider_resilience.invalid_response(
                    self.name, resp.status_code)

            if resp.status_code >= 400:
                # Structured error: auth surfaces, quota/rate/5xx fall
                # through to the next provider, model issues try the
                # next candidate model first.
                err = provider_resilience.classify_http(
                    self.name, resp.status_code, data,
                    getattr(resp, "headers", None))
                if self._looks_like_model_issue(resp.status_code, data):
                    last_err = provider_resilience.ProviderError(
                        self.name, "model_unavailable",
                        status=resp.status_code)
                    continue
                raise err

            # Responses API returns output items; find the first text chunk.
            out_text = None
            for item in data.get("output", []) or []:
                if not isinstance(item, dict):
                    continue
                for c in item.get("content", []) or []:
                    if not isinstance(c, dict):
                        continue
                    if c.get("type") == "output_text" and c.get("text"):
                        out_text = c["text"]
                        break
                if out_text:
                    break

            if not out_text:
                # Some responses may include a top-level output_text (older shapes).
                out_text = data.get("output_text")

            if not out_text or not isinstance(out_text, str):
                raise provider_resilience.invalid_response(
                    self.name, resp.status_code)

            try:
                parsed = json.loads(out_text)
            except json.JSONDecodeError:
                raise provider_resilience.invalid_response(
                    self.name, resp.status_code) from None
            if not isinstance(parsed, dict):
                raise provider_resilience.invalid_response(
                    self.name, resp.status_code)
            return parsed

        if last_err:
            raise last_err
        raise provider_resilience.ProviderError(self.name, "config")
