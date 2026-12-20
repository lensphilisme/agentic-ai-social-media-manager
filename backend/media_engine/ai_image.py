"""Phase 2 — AI image generation gate (optional, when-needed only).

User rule (2026-11-29 01:22 EST correction): AI image generation STAYS as
an optional tool for other post types (illustration / background art), only
when needed. It is NEVER used for quote-with-text posts — those are ALWAYS
template PNGs from ``backend/media_engine/providers/phase2_templates.py``.

Three hard gates, checked in order — every failure raises a clear error,
never a fake image:
1. ``settings.ai_image_enabled`` must be True (default False).
2. ``kind`` must not be a quote kind (``quote`` / ``quote_image`` /
   ``quote_with_text``).
3. An image-provider key must be configured (OpenAI first, then Gemini).
"""
from __future__ import annotations

from config.settings import settings

QUOTE_KINDS = {"quote", "quote_image", "quote_with_text", "quote-card", "quote_card"}


def _provider():
    """Return a (provider, size-arg-style) pair, or raise if no key is set."""
    if settings.openai_api_key:
        from backend.media_engine.providers.openai_images import OpenAIImagesProvider

        return OpenAIImagesProvider(api_key=settings.openai_api_key, model=settings.openai_image_model)
    if settings.gemini_api_key:
        from backend.media_engine.providers.gemini_images import GeminiNativeImageProvider

        return GeminiNativeImageProvider(api_key=settings.gemini_api_key)
    raise RuntimeError(
        "AI image generation needs an image-provider key: set OPENAI_API_KEY "
        "or GEMINI_API_KEY (and enable it with AI_IMAGE_ENABLED=true)"
    )


def generate_ai_image(*, kind: str, prompt: str, size: str = "1024x1024") -> bytes:
    """Generate an AI image for a non-quote post type. Returns PNG/JPEG bytes.

    Raises:
        RuntimeError — AI images disabled, or no provider key configured.
        ValueError — the kind is a quote kind (quotes always use templates),
            or the prompt is empty.
    """
    if not settings.ai_image_enabled:
        raise RuntimeError(
            "AI image generation is disabled (AI_IMAGE_ENABLED=false). "
            "Enable it in settings to use AI images for non-quote posts."
        )
    if (kind or "").strip().lower() in QUOTE_KINDS:
        raise ValueError(
            f"Quote-with-text posts ({kind!r}) always use template PNGs — "
            "AI image generation is never used for quotes."
        )
    if not (prompt or "").strip():
        raise ValueError("AI image generation requires a prompt")
    # Skill injection: the image skill governs every AI image call,
    # whichever provider (OpenAI/Gemini) answers.
    from backend.skill_injection import inject_into_prompt

    prompt, _block = inject_into_prompt(prompt, family="image", compact=True)
    provider = _provider()
    # OpenAI's provider takes size="1024x1024"; Gemini's takes a tuple.
    if provider.__class__.__name__ == "OpenAIImagesProvider":
        return provider.generate(prompt=prompt.strip(), size=size)
    w, h = (int(v) for v in size.lower().split("x"))
    return provider.generate(prompt=prompt.strip(), size=(w, h))
