from __future__ import annotations

import json
from typing import Any

import requests

from backend import ai_cache, provider_resilience
from backend.content_engine.providers.base import LLMProvider


class AnthropicProvider(LLMProvider):
    """
    Minimal Anthropic (Claude) provider using the Messages API over HTTPS.

    We request JSON-only output and then parse the resulting text into a dict.
    """

    name = "anthropic"

    def __init__(self, *, api_key: str, model: str) -> None:
        self._api_key = api_key
        self._model = model

    def generate_json(self, *, system_prompt: str, user_prompt: str, user_id: int | None = None) -> dict[str, Any]:
        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "x-api-key": self._api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload = {
            "model": self._model,
            "max_tokens": 900,
            # Long skill/template system prompts get an ephemeral
            # cache_control breakpoint (prompt-cache read pricing);
            # short prompts pass through as a plain string.
            "system": ai_cache.anthropic_system(system_prompt),
            "messages": [{"role": "user", "content": user_prompt}],
            # Best-effort JSON steering; Claude can still sometimes wrap with text.
            "temperature": 0.6,
        }

        resp = requests.post(url, headers=headers, json=payload,
                             timeout=provider_resilience.provider_timeout(self.name))
        try:
            data = resp.json()
        except ValueError:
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
            raise provider_resilience.classify_http(
                self.name, resp.status_code, data,
                getattr(resp, "headers", None))

        out_text = None
        for item in data.get("content", []) or []:
            if isinstance(item, dict) and item.get("type") == "text" and item.get("text"):
                out_text = item["text"]
                break

        if not out_text or not isinstance(out_text, str):
            raise provider_resilience.invalid_response(
                self.name, resp.status_code)

        # Try strict parse, then best-effort extract first JSON object.
        try:
            parsed = json.loads(out_text)
        except json.JSONDecodeError:
            start = out_text.find("{")
            end = out_text.rfind("}")
            if start >= 0 and end > start:
                try:
                    parsed = json.loads(out_text[start : end + 1])
                except json.JSONDecodeError:
                    raise provider_resilience.invalid_response(
                        self.name, resp.status_code) from None
            else:
                raise provider_resilience.invalid_response(
                    self.name, resp.status_code) from None
        if not isinstance(parsed, dict):
            raise provider_resilience.invalid_response(
                self.name, resp.status_code)
        return parsed

