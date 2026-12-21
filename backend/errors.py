"""Sanitized user-facing error messages (WAVE 2D P2).

Raw ``str(exc)`` leaked filesystem paths, provider response bodies and
occasionally credentials into API responses and persisted error rows.
``safe_error_message`` keeps short, plain, authored validation messages
(they are the useful ones) and replaces anything that looks like a
path, a JSON/provider body, a traceback, a URL with a query string, or
a secret with a stable fallback. The original is logged server-side
by type only.
"""
from __future__ import annotations

import logging
import re

logger = logging.getLogger(__name__)

_UNSAFE = re.compile(
    r"(/home/|/Users/|[A-Za-z]:\\|Traceback|File \"|https?://|"
    r"\b(Client|Server) Error\b|for url:|"
    r"(api[_-]?key|access[_-]?token|secret|password|bearer|authorization|cookie)\s*[:=]|"
    r"\bbearer\s+\S+|\bagk_[A-Za-z0-9_-]+|\beyJ[A-Za-z0-9_-]{10,}\."
    r"|\bgAAAA[A-Za-z0-9_-]{10,}|\bsig=[0-9a-f]{16,}|"
    r"^\s*[\[{]|<html|sqlalchemy|psycopg|sqlite3|OperationalError|IntegrityError)",
    re.IGNORECASE,
)


def safe_error_message(exc: BaseException | str, fallback: str) -> str:
    text = str(exc).strip()
    # HTTPException detail that is already a plain authored string.
    detail = getattr(exc, "detail", None)
    if isinstance(detail, str) and detail.strip():
        text = detail.strip()
    # Wave 36: structured provider errors carry authored plain copy
    # only (never upstream bodies) -- surface it verbatim so quota /
    # rate-limit / auth guidance reaches the user.
    user_message = getattr(exc, "user_message", None)
    if isinstance(user_message, str) and user_message.strip():
        return user_message.strip()[:300]
    if "requires login" in text.lower():
        return "That page requires login — only public posts can be reposted."
    if not text or len(text) > 240 or _UNSAFE.search(text) or "\n" in text:
        if not isinstance(exc, str):
            logger.warning("Sanitized error for user response: %s", type(exc).__name__)
        return fallback
    return text
