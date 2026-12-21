"""Scrub credential-shaped values out of log records (wave 19).

Uvicorn's access log prints the full request path + query string, so a
signed-media URL (``?expires=...&sig=<hmac>``), an invite link, or any
token accidentally placed in a query string would otherwise land in
platform logs verbatim and stay valid for its TTL. This filter rewrites
the rendered message of every record on the loggers it is installed on,
redacting known secret shapes while keeping the rest of the line
(method, path, status) useful.
"""
from __future__ import annotations

import logging
import re

_PATTERNS = (
    # query/form params carrying credentials
    (re.compile(r"(?i)\b(sig|signature|token|access_token|api[_-]?key|"
                r"password|secret|code|invite|authorization|cookie)"
                r"=([^&\s\"']+)"), r"\1=[redacted]"),
    # Authorization-style values anywhere in the line
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+"), "Bearer [redacted]"),
    (re.compile(r"\bagk_[A-Za-z0-9_-]+"), "agk_[redacted]"),
    # JWTs and Fernet ciphertexts
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
                r"(?:\.[A-Za-z0-9_-]+)?"), "[redacted-jwt]"),
    (re.compile(r"\bgAAAA[A-Za-z0-9_-]{20,}"), "[redacted-fernet]"),
)


def redact(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            return True
        cleaned = redact(message)
        if cleaned != message:
            record.msg = cleaned
            record.args = ()
        return True


def install_log_redaction() -> None:
    """Attach the filter to uvicorn + root loggers (idempotent).

    Safe to call again later (e.g. in lifespan) so handlers uvicorn
    adds after app import get the filter too."""
    filt = RedactingFilter()
    for name in ("uvicorn", "uvicorn.access", "uvicorn.error", ""):
        logger = logging.getLogger(name)
        if not any(isinstance(f, RedactingFilter) for f in logger.filters):
            logger.addFilter(filt)
        for handler in logger.handlers:
            if not any(isinstance(f, RedactingFilter)
                       for f in handler.filters):
                handler.addFilter(filt)
