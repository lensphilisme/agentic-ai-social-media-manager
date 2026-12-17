from __future__ import annotations

import json
from typing import Any

import requests

from backend.content_engine.providers.base import LLMProvider


class GroqProvider(LLMProvider):
    """Groq text provider (OpenAI-compatible chat completions).

    Groq's free tier makes this the no-cost bring-your-own-key option.
    JSON mode keeps the platform's JSON-only LLM contract. Error messages
    carry the status code only -- never the key or the upstream body.
    """

    name = "groq"

    def __init__(self, *, api_key: str, model: str) -> None:
        self._api_key = api_key
        self._model = model

    def generate_json(self, *, system_prompt: str, user_prompt: str, user_id: int | None = None) -> dict[str, Any]:
        if not self._api_key or not self._api_key.strip():
            raise RuntimeError("GROQ_API_KEY is required when using Groq")
        resp = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self._model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "response_format": {"type": "json_object"},
                "temperature": 0.7,
            },
            timeout=60,
        )
        if resp.status_code >= 400:
            raise RuntimeError(f"Groq error: {resp.status_code}")
        try:
            data = resp.json()
        except ValueError:
            raise RuntimeError(f"Groq non-JSON response: {resp.status_code}") from None
        choices = data.get("choices") or []
        text = ""
        if choices and isinstance(choices[0], dict):
            text = str((choices[0].get("message") or {}).get("content") or "")
        if not text:
            raise RuntimeError("Groq: missing text in response")
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Groq returned invalid JSON: {exc}") from None
        if not isinstance(parsed, dict):
            raise RuntimeError("Groq response was not a JSON object")
        return parsed
