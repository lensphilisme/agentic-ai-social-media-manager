from __future__ import annotations

import json
from typing import Any

from backend import provider_resilience
from backend.content_engine.providers.base import LLMProvider
from backend.db.session import SessionLocal
from backend.gateway import service as gateway


class MuseGatewayProvider(LLMProvider):
    """Text provider backed by the user's personal agent (Muse).

    Enqueues the prompt in the gateway queue and waits for Muse to
    answer via the internal claim/respond endpoints. Latency is
    seconds-to-minutes (an agent wake-up), not milliseconds; on
    timeout/failure it raises RuntimeError so FallbackProvider can
    fall through to Gemini/OpenAI/Anthropic when configured.
    """

    name = "muse"

    def generate_json(self, *, system_prompt: str, user_prompt: str, user_id: int | None = None, cache_purpose: str | None = None, template_key: str | None = None, skill_hash: str | None = None) -> dict[str, Any]:
        db = SessionLocal()
        try:
            row = gateway.enqueue(
                db,
                kind="text",
                prompt={"system_prompt": system_prompt, "user_prompt": user_prompt},
                # Cacheable purposes (script/scene-spec/...) let the
                # gateway dedupe recent identical work and seed the
                # generation cache on respond; no purpose = creative
                # call, never replayed after completion.
                params={
                    "response_format": "json",
                    **({"purpose": cache_purpose} if cache_purpose else {}),
                    **({"template_key": template_key} if template_key else {}),
                    **({"skill_hash": skill_hash} if skill_hash else {}),
                },
                # Text rows carry their owner: per-user queue cap and
                # strict status ownership apply to generation too.
                user_id=user_id,
            )
            done = gateway.wait_for_result(db, request_id=row.id)
        except gateway.GatewayError as exc:
            # Structured kind for the fallback chain/metrics, keeping
            # the gateway's authored plain copy verbatim (incl. the
            # "(timeout)" marker legacy callers match on).
            if isinstance(exc, gateway.GatewayQueueFull):
                kind = "rate_limit"
            elif "(timeout)" in str(exc):
                kind = "timeout"
            else:
                kind = "unavailable"
            raise provider_resilience.ProviderError(
                self.name, kind, message=str(exc)) from exc
        finally:
            db.close()

        text = (done.response_text or "").strip()
        if not text:
            # Honest error (wave 101): an empty answer is an invalid
            # response, not a timeout -- the "(timeout)" marker made
            # the fallback chain/metrics treat it as a transient
            # wait expiry that never happened.
            raise provider_resilience.ProviderError(
                self.name, "invalid_response",
                message=gateway.USER_MESSAGES["failed"])
        # Muse is instructed to return a JSON object; tolerate code fences.
        if text.startswith("```"):
            text = text.strip("`")
            if text.lower().startswith("json"):
                text = text[4:]
            text = text.strip()
        try:
            parsed = json.loads(text)
        except ValueError as exc:
            # Never echo the raw answer: it can carry prompt content.
            raise provider_resilience.ProviderError(
                self.name, "invalid_response",
                message=gateway.USER_MESSAGES["failed"]) from exc
        if not isinstance(parsed, dict):
            raise provider_resilience.ProviderError(
                self.name, "invalid_response",
                message=gateway.USER_MESSAGES["failed"])
        return parsed
