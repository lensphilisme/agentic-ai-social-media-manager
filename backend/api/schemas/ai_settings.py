from __future__ import annotations

from typing import Any, Literal

from pydantic import ConfigDict
from backend.validation import StrictBaseModel

AiProvider = Literal["env", "muse", "gemini", "groq", "openai", "anthropic"]


class AiSettingsUpdate(StrictBaseModel):
    """Save the caller's provider choice, optionally with a new key.

    ``api_key`` is intentionally untyped here: it is validated manually in
    the route so a validation error can never echo the submitted key back
    in a 422 response body. Omit it (or send null/empty) to keep any
    already-saved key.
    """

    model_config = ConfigDict(extra="forbid")

    provider: AiProvider
    api_key: Any = None


class AiSettingsTest(StrictBaseModel):
    """Test connection: typed provider/key win, else saved, else env."""

    model_config = ConfigDict(extra="forbid")

    provider: AiProvider | None = None
    api_key: Any = None


class AiSettingsOut(StrictBaseModel):
    provider: str
    has_saved_key: bool
    saved_key_masked: str | None
    saved_key_provider: str | None
    saved_key_active: bool
    env_provider: str
    env_keys_configured: dict[str, bool]
    updated_at: str | None


class AiSettingsTestOut(StrictBaseModel):
    ok: bool
    provider: str
    detail: str
    latency_ms: int | None = None
    # Wave 36: structured failure class for UI copy/retry guidance.
    kind: str | None = None
    retryable: bool | None = None
    retry_after_s: int | None = None
