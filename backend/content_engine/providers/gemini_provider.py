from __future__ import annotations

import json
from typing import Any

import requests

from backend import ai_cache, provider_resilience


class GeminiProvider:
    """
    Gemini text provider using the REST API (generateContent).

    We use `responseMimeType=application/json` so the model returns JSON text
    compatible with the platform's JSON-only LLM contract.
    """

    name = "gemini"

    def __init__(self, *, api_key: str, model: str) -> None:
        self._api_key = api_key
        self._model = model

    def generate_json(self, *, system_prompt: str, user_prompt: str, user_id: int | None = None) -> dict[str, Any]:
        if not self._api_key or not self._api_key.strip():
            raise provider_resilience.ProviderError(self.name, "config")

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self._model}:generateContent"
        headers = {"x-goog-api-key": self._api_key, "content-type": "application/json"}
        payload: dict[str, Any] = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                # Gemini docs recommend default temperature=1.0; keep it explicit.
                "temperature": 1.0,
            },
        }

        # Gemini 2.5+ caches repeated prefixes implicitly; an
        # explicit cached-content resource is used only when an
        # operator configured one (GEMINI_CACHED_CONTENT).
        cached_content = ai_cache.gemini_cached_content()
        if cached_content:
            payload["cachedContent"] = cached_content
            # The cached resource must carry the system instruction;
            # Gemini rejects system_instruction alongside cachedContent.
            payload.pop("system_instruction", None)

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

        text = None
        for cand in (data.get("candidates") or []):
            if not isinstance(cand, dict):
                continue
            content = cand.get("content") or {}
            if not isinstance(content, dict):
                continue
            for part in (content.get("parts") or []):
                if isinstance(part, dict) and part.get("text"):
                    text = str(part["text"])
                    break
            if text:
                break

        if not text:
            # Empty/blocked candidates: another provider may answer.
            raise provider_resilience.invalid_response(
                self.name, resp.status_code)

        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            raise provider_resilience.invalid_response(
                self.name, resp.status_code) from None
        if not isinstance(parsed, dict):
            raise provider_resilience.invalid_response(
                self.name, resp.status_code)
        return parsed

