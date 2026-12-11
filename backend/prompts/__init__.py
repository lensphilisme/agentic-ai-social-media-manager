"""Human-voice prompt pack: versioned files the content engine loads.

Import the loader from here, e.g.::

    from backend.prompts.loader import compose_system_prompt
"""
from backend.prompts.loader import (
    DEFAULT_PLATFORM,
    DEFAULT_TONE,
    KNOWN_PLATFORMS,
    KNOWN_TONES,
    PACK_DIR,
    PACK_VERSION,
    banned_patterns,
    compose_system_prompt,
    find_banned,
    load_pack,
    pack_versions,
    resolve_platform,
    resolve_tone,
    scan_text,
)

__all__ = [
    "PACK_DIR",
    "PACK_VERSION",
    "DEFAULT_PLATFORM",
    "DEFAULT_TONE",
    "KNOWN_PLATFORMS",
    "KNOWN_TONES",
    "load_pack",
    "pack_versions",
    "banned_patterns",
    "find_banned",
    "scan_text",
    "resolve_platform",
    "resolve_tone",
    "compose_system_prompt",
]
