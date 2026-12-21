"""Caption/post language resolution (EN / ES / HT at minimum).

One setting per agent (``agents.caption_language``, default ``en``) with
an optional per-Page override (``pages.caption_language``; NULL = inherit
the agent's). Resolution order: Page override > agent > ``en``.

The resolved language drives:
- generation: a hard prompt directive (``language_directive``) composed
  into every content-engine prompt, so captions/bodies/replies are
  written in that language (hashtags stay as configured);
- caption burn: the Whisper transcription language hint for CaptionJobs
  tied to an agent (``backend/captions/service.py``), so burned-in
  subtitles are transcribed in the right language instead of auto-detect
  guessing. Burned text itself is the transcript — we never machine-
  translate a transcript and pretend it is what was said.
"""
from __future__ import annotations

# code -> (English name, native name, whisper code)
LANGUAGES: dict[str, dict[str, str]] = {
    "en": {"name": "English", "native": "English", "whisper": "en"},
    "es": {"name": "Spanish", "native": "Español", "whisper": "es"},
    "ht": {"name": "Haitian Creole", "native": "Kreyòl ayisyen", "whisper": "ht"},
    "fr": {"name": "French", "native": "Français", "whisper": "fr"},
    "pt": {"name": "Portuguese", "native": "Português", "whisper": "pt"},
}
DEFAULT_LANGUAGE = "en"


def normalize_language(value) -> str:
    """Coerce a stored/submitted value to a supported code (default en)."""
    code = str(value or "").strip().lower().replace("_", "-").split("-")[0]
    return code if code in LANGUAGES else DEFAULT_LANGUAGE


def validate_language(value) -> str:
    """Strict variant for API input: unknown codes are a client error."""
    code = str(value or "").strip().lower().replace("_", "-").split("-")[0]
    if code not in LANGUAGES:
        raise ValueError(
            f"caption_language must be one of {sorted(LANGUAGES)}")
    return code


def resolve_language(agent=None, page=None) -> str:
    """Page override wins over the agent setting; both fall back to en."""
    page_lang = getattr(page, "caption_language", None) if page is not None else None
    if page_lang:
        return normalize_language(page_lang)
    agent_lang = getattr(agent, "caption_language", None) if agent is not None else None
    return normalize_language(agent_lang)


def resolve_expected_language(explicit=None, agent=None, page=None):
    """Expected language for a judge/QA gate (Wave 82).

    Explicit request language wins (strictly validated — an unknown
    code is a client error, never silently coerced); else the Page
    override / agent ``caption_language``; else ``None`` = no language
    context, so the gate stays off rather than assuming English for a
    caller that never named an agent or a language.
    """
    if explicit is not None and str(explicit).strip():
        return validate_language(explicit)
    if agent is not None or page is not None:
        return resolve_language(agent, page)
    return None


def language_directive(code: str) -> str:
    """Prompt block forcing generated copy into the resolved language."""
    code = normalize_language(code)
    info = LANGUAGES[code]
    if code == "en":
        return ("Language: write the caption/body/reply in English. "
                "Hashtags stay exactly as configured.")
    extra = ""
    if code == "ht":
        extra = (" Use natural Haitian Creole (Kreyòl) spelling as spoken "
                 "in Haiti — not French, and not word-for-word translated "
                 "English.")
    return (
        f"Language: write ALL generated copy (caption, body, hook, slide "
        f"text, on-screen text, reply) in {info['name']} ({info['native']}). "
        f"Do not mix in English sentences.{extra} Hashtags and proper "
        f"names stay as configured; image_prompt fields stay in English "
        f"(they are instructions to an image model, not audience copy)."
    )


def whisper_language(code: str) -> str:
    return LANGUAGES[normalize_language(code)]["whisper"]


def language_options() -> list[dict]:
    return [{"code": c, "name": v["name"], "native": v["native"]}
            for c, v in LANGUAGES.items()]
