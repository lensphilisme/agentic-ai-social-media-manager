"""Per-user AI provider settings: resolution, masking, connection tests.

Precedence (content engine + carousel AI paths):
1. The agent owner's saved provider (Account -> AI provider). A saved key
   is used only for the provider it was saved for, and an explicit key
   provider never silently falls back to another provider's env key.
2. ``provider='env'`` or no saved row: the server environment default
   (``AI_PROVIDER`` + env keys, with the existing fallback chain).
3. ``provider='muse'``: the live Muse gateway first, then env keys --
   the same semantics ``AI_PROVIDER=muse`` has always had.

Keys are Fernet-encrypted at rest via ``backend.security.crypto`` and are
never returned, logged, or embedded in error messages.
"""
from __future__ import annotations

import logging
import time
from typing import Any

import requests
from sqlalchemy.orm import Session

from backend.content_engine.providers.anthropic_provider import AnthropicProvider
from backend.content_engine.providers.base import LLMProvider
from backend.content_engine.providers.fallback_provider import FallbackProvider
from backend.content_engine.providers.gemini_provider import GeminiProvider
from backend.content_engine.providers.groq_provider import GroqProvider
from backend.content_engine.providers.muse_provider import MuseGatewayProvider
from backend.content_engine.providers.openai_provider import OpenAIProvider
from backend.models.user_ai_setting import UserAiSetting
from backend.security.crypto import decrypt_token, encrypt_token
from config.settings import settings

logger = logging.getLogger(__name__)

PROVIDERS = ("env", "muse", "gemini", "groq", "openai", "anthropic")
KEY_PROVIDERS = ("gemini", "groq", "openai", "anthropic")

PROVIDER_LABELS = {
    "env": "Server default",
    "muse": "Muse gateway",
    "gemini": "Gemini",
    "groq": "Groq",
    "openai": "OpenAI",
    "anthropic": "Anthropic",
}

_ENV_KEY_ATTR = {
    "gemini": "gemini_api_key",
    "groq": "groq_api_key",
    "openai": "openai_api_key",
    "anthropic": "anthropic_api_key",
}
_ENV_KEY_NAME = {
    "gemini": "GEMINI_API_KEY",
    "groq": "GROQ_API_KEY",
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
}


def env_key(provider: str) -> str | None:
    attr = _ENV_KEY_ATTR.get(provider)
    value = getattr(settings, attr, None) if attr else None
    return value.strip() if isinstance(value, str) and value.strip() else None


def _make_provider(provider: str, api_key: str) -> LLMProvider:
    if provider == "gemini":
        return GeminiProvider(api_key=api_key, model=settings.gemini_text_model)
    if provider == "groq":
        return GroqProvider(api_key=api_key, model=settings.groq_text_model)
    if provider == "openai":
        return OpenAIProvider(api_key=api_key, model=settings.openai_text_model)
    if provider == "anthropic":
        return AnthropicProvider(api_key=api_key, model=settings.anthropic_text_model)
    raise RuntimeError(f"Unknown AI provider: {provider}")


def build_env_provider() -> LLMProvider:
    """The server-environment default chain (pre-existing behavior)."""
    provider = (settings.ai_provider or "").lower().strip()
    providers: list[LLMProvider] = []

    def add(name: str) -> None:
        key = env_key(name)
        if key:
            providers.append(_make_provider(name, key))

    if provider == "muse":
        providers.append(MuseGatewayProvider())
        for name in ("gemini", "groq", "openai", "anthropic"):
            add(name)
    elif provider in KEY_PROVIDERS:
        add(provider)
        for name in ("gemini", "groq", "openai", "anthropic"):
            if name != provider:
                add(name)
    else:
        raise RuntimeError(
            "AI_PROVIDER must be 'openai', 'anthropic', 'gemini', 'groq', or 'muse'"
        )
    if not providers:
        raise RuntimeError(
            "No AI providers configured. Set AI_PROVIDER=muse (live gateway) or one of: "
            "OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY, GROQ_API_KEY -- "
            "or save your own key in Account -> AI provider."
        )
    return providers[0] if len(providers) == 1 else FallbackProvider(providers)


def get_setting(db: Session, user_id: int) -> UserAiSetting | None:
    return db.query(UserAiSetting).filter(UserAiSetting.user_id == user_id).first()


def masked_key(row: UserAiSetting | None) -> str | None:
    if row is None or not row.api_key_encrypted:
        return None
    last4 = (row.api_key_last4 or "").strip()
    return f"••••••••{last4}" if last4 else "••••••••"


def public_setting(row: UserAiSetting | None) -> dict[str, Any]:
    """API-safe view: masked key only, never ciphertext or plaintext."""
    provider = row.provider if row and row.provider in PROVIDERS else "env"
    has_key = bool(row and row.api_key_encrypted)
    return {
        "provider": provider,
        "has_saved_key": has_key,
        "saved_key_masked": masked_key(row),
        "saved_key_provider": row.api_key_provider if has_key else None,
        # The saved key only takes effect for its own provider.
        "saved_key_active": bool(has_key and row.api_key_provider == provider),
        "env_provider": (settings.ai_provider or "openai").lower().strip(),
        "env_keys_configured": {name: bool(env_key(name)) for name in KEY_PROVIDERS},
        "updated_at": row.updated_at.isoformat() if row and row.updated_at else None,
    }


def validate_api_key(value: Any) -> str:
    """Validate a user-supplied key without ever echoing it in errors."""
    if not isinstance(value, str):
        raise ValueError("Paste the API key as text.")
    key = value.strip()
    if not 8 <= len(key) <= 512 or any(ch.isspace() for ch in key):
        raise ValueError(
            "That does not look like an API key (8-512 characters, no spaces). "
            "Copy the full key and try again."
        )
    return key


def save_setting(
    db: Session, user_id: int, *, provider: str, api_key: str | None
) -> UserAiSetting:
    if provider not in PROVIDERS:
        raise ValueError("Choose a supported AI provider.")
    if api_key is not None and provider not in KEY_PROVIDERS:
        raise ValueError(
            f"{PROVIDER_LABELS[provider]} does not use an API key. "
            "Pick Gemini, Groq, OpenAI, or Anthropic to save a key."
        )
    row = get_setting(db, user_id)
    if row is None:
        row = UserAiSetting(user_id=user_id)
        db.add(row)
    row.provider = provider
    if api_key is not None:
        # Encrypt first: a missing TOKEN_ENCRYPTION_KEY must fail the save
        # rather than ever storing plaintext.
        row.api_key_encrypted = encrypt_token(api_key)
        row.api_key_provider = provider
        row.api_key_last4 = api_key[-4:]
    db.commit()
    db.refresh(row)
    return row


def clear_saved_key(db: Session, user_id: int) -> UserAiSetting | None:
    row = get_setting(db, user_id)
    if row is not None:
        row.api_key_encrypted = None
        row.api_key_provider = None
        row.api_key_last4 = None
        db.commit()
        db.refresh(row)
    return row


def provider_configured(db: Session, user_id: int) -> bool:
    """True when generation can run for this user (saved key, muse, or env).

    Used by agent activation so a bring-your-own-key user is not blocked
    just because the server has no env keys.
    """
    row = get_setting(db, user_id)
    provider = row.provider if row and row.provider in PROVIDERS else "env"
    if provider == "muse":
        return True
    if provider in KEY_PROVIDERS:
        return bool(
            (row and row.api_key_encrypted and row.api_key_provider == provider)
            or env_key(provider)
        )
    if (settings.ai_provider or "").lower().strip() == "muse":
        return True
    return any(env_key(name) for name in KEY_PROVIDERS)


def _decrypt_saved_key(row: UserAiSetting) -> str:
    try:
        return decrypt_token(row.api_key_encrypted or "")
    except RuntimeError:
        raise RuntimeError(
            "Your saved AI key could not be decrypted on this server. "
            "Clear it in Account -> AI provider and save it again."
        ) from None


def build_provider_for_user(user_id: int | None, *, session_factory=None) -> LLMProvider:
    """Resolve the provider for an agent owner (env fallback when unset)."""
    if not user_id:
        return build_env_provider()
    if session_factory is None:
        from backend.db.session import SessionLocal

        session_factory = SessionLocal
    with session_factory() as db:
        row = get_setting(db, int(user_id))
        if row is None or row.provider == "env" or row.provider not in PROVIDERS:
            return build_env_provider()
        provider = row.provider
        if provider == "muse":
            providers: list[LLMProvider] = [MuseGatewayProvider()]
            for name in ("gemini", "groq", "openai", "anthropic"):
                key = env_key(name)
                if key:
                    providers.append(_make_provider(name, key))
            return providers[0] if len(providers) == 1 else FallbackProvider(providers)
        if row.api_key_encrypted and row.api_key_provider == provider:
            return _make_provider(provider, _decrypt_saved_key(row))
        key = env_key(provider)
        if key:
            return _make_provider(provider, key)
        raise RuntimeError(
            f"No API key saved for {PROVIDER_LABELS[provider]} and no "
            f"{_ENV_KEY_NAME[provider]} on the server. Save your own key in "
            "Account -> AI provider, or choose the server default."
        )


def describe_chain(db: Session, user_id: int) -> dict[str, Any]:
    """The provider chain generation will actually use, UI-safe.

    Names/labels/sources/timeouts only -- never keys. Mirrors
    build_provider_for_user's precedence so the account page can
    state the fallback order honestly ("Muse gateway first, then
    Gemini if it cannot answer") instead of implying one provider.
    """
    from backend import provider_resilience

    row = get_setting(db, user_id)
    selection = row.provider if row and row.provider in PROVIDERS else "env"

    def entry(name: str, source: str) -> dict[str, Any]:
        return {
            "provider": name,
            "label": PROVIDER_LABELS[name],
            "source": source,  # gateway | saved_key | env_key | none
            "timeout_s": (None if name == "muse" else
                          provider_resilience.provider_timeout(name)[1]),
            "cooldown_remaining_s": int(
                provider_resilience.cooldown_remaining(name)) or None,
        }

    def env_chain(first: str | None) -> list[dict[str, Any]]:
        chain = [entry("muse", "gateway")] if first == "muse" else []
        names = [n for n in KEY_PROVIDERS if env_key(n)]
        if first in KEY_PROVIDERS:
            names = ([first] if first in names else []) + [
                n for n in names if n != first]
        return chain + [entry(n, "env_key") for n in names]

    if selection == "muse":
        chain = env_chain("muse")
    elif selection in KEY_PROVIDERS:
        if row and row.api_key_encrypted and row.api_key_provider == selection:
            chain = [entry(selection, "saved_key")]
        elif env_key(selection):
            chain = [entry(selection, "env_key")]
        else:
            chain = [entry(selection, "none")]
    else:
        env_provider = (settings.ai_provider or "").lower().strip()
        # Invalid AI_PROVIDER: build_env_provider raises, so no chain
        # is ready -- say so instead of listing stray env keys.
        chain = (env_chain(env_provider) if env_provider in PROVIDERS
                 else [])
    configured = bool(chain) and chain[0]["source"] != "none"
    if not configured:
        note = ("No AI provider is ready yet. Save your own key below, "
                "or choose the Muse gateway.")
    elif len(chain) > 1:
        note = ("If " + chain[0]["label"] + " cannot answer (quota, "
                "rate limit, timeout, or an unusable reply), the next "
                "provider in this list is tried automatically. A "
                "rejected key is reported instead of falling through.")
    else:
        note = ("Only " + chain[0]["label"] + " will be tried. If it "
                "cannot answer, generation stops with the reason.")
    return {
        "selection": selection,
        "configured": configured,
        "chain": chain,
        "fallback": len(chain) > 1,
        "chain_budget_s": provider_resilience.chain_budget_s(),
        "note": note,
    }


# ---------------------------------------------------------------------------
# Test connection: a real, lightweight, no-generation provider check.
# Only the status class is reported; upstream bodies are never surfaced.
# ---------------------------------------------------------------------------

def _test_request(provider: str, api_key: str) -> tuple[str, dict[str, str]]:
    if provider == "gemini":
        return (
            "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1",
            {"x-goog-api-key": api_key},
        )
    if provider == "groq":
        return "https://api.groq.com/openai/v1/models", {"Authorization": f"Bearer {api_key}"}
    if provider == "openai":
        return "https://api.openai.com/v1/models", {"Authorization": f"Bearer {api_key}"}
    if provider == "anthropic":
        return (
            "https://api.anthropic.com/v1/models",
            {"x-api-key": api_key, "anthropic-version": "2023-06-01"},
        )
    raise ValueError("Choose a supported AI provider.")


def test_provider_connection(provider: str, api_key: str | None) -> dict[str, Any]:
    """Check a key against the provider's models endpoint (no generation)."""
    label = PROVIDER_LABELS.get(provider, provider)
    if provider == "muse":
        return {
            "ok": True,
            "provider": provider,
            "detail": (
                "Muse gateway needs no API key. Generation queues to your "
                "personal agent, so a live answer also needs that agent online."
            ),
        }
    if provider not in KEY_PROVIDERS:
        return {"ok": False, "provider": provider, "detail": "Choose a provider to test."}
    if not api_key:
        return {
            "ok": False,
            "provider": provider,
            "detail": f"No key to test for {label}. Paste a key or save one first.",
        }
    from backend import provider_resilience

    url, headers = _test_request(provider, api_key)
    started = time.monotonic()
    connect_s, _read_s = provider_resilience.provider_timeout(provider)
    try:
        # Lightweight models check: cap the read wait at 10s even if
        # generation timeouts are tuned longer.
        resp = requests.get(url, headers=headers,
                            timeout=(connect_s, 10.0))
    except requests.Timeout:
        logger.info("ai-settings test provider=%s result=timeout", provider)
        return {"ok": False, "provider": provider, "kind": "timeout",
                "retryable": True,
                "detail": f"{label} did not answer in time. Try again in a moment."}
    except requests.RequestException:
        logger.info("ai-settings test provider=%s result=connection_error", provider)
        return {"ok": False, "provider": provider, "kind": "connection",
                "retryable": True,
                "detail": f"Could not reach {label}. Check the connection and try again."}
    latency_ms = int((time.monotonic() - started) * 1000)
    logger.info("ai-settings test provider=%s status=%s", provider, resp.status_code)
    if resp.status_code < 400:
        return {"ok": True, "provider": provider, "latency_ms": latency_ms,
                "detail": f"{label} accepted the key."}
    if resp.status_code in (401, 403):
        detail = f"{label} rejected the key. Check that you copied the full key."
    elif resp.status_code == 429:
        detail = f"{label} rate-limited the check. The key may still be valid; try again shortly."
    elif resp.status_code >= 500:
        detail = f"{label} returned a server error ({resp.status_code}). Try again later."
    else:
        detail = f"{label} answered with status {resp.status_code}; the key was not accepted."
    classified = provider_resilience.classify_http(
        provider, resp.status_code, None, getattr(resp, "headers", None))
    return {"ok": False, "provider": provider, "latency_ms": latency_ms,
            "detail": detail, "kind": classified.kind,
            "retryable": classified.retryable,
            "retry_after_s": classified.retry_after_s}


def resolve_test_target(
    db: Session, user_id: int, *, provider: str | None, api_key: str | None
) -> tuple[str, str | None]:
    """Pick what Test connection checks: typed key > saved key > env key.

    With no provider in the request, the user's saved selection is tested;
    ``env`` tests the server default provider with its env key.
    """
    row = get_setting(db, user_id)
    selected = provider or (row.provider if row else "env")
    if selected == "env":
        selected = (settings.ai_provider or "openai").lower().strip()
        if selected in KEY_PROVIDERS:
            return selected, api_key or env_key(selected)
        return selected, None
    if selected == "muse":
        return "muse", None
    if api_key:
        return selected, api_key
    if row and row.api_key_encrypted and row.api_key_provider == selected:
        return selected, _decrypt_saved_key(row)
    return selected, env_key(selected)
