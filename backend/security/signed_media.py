"""Short-lived signed public URLs for private media files.

Instagram (and only fetchers like it) must download media from a public
URL; our media store is private and owner-checked. A signed URL grants
read access to exactly one file until it expires — the HMAC covers the
file key and expiry, so links cannot be altered to reach other files.

Requires ``PUBLIC_BASE_URL`` (the backend's public origin) to build the
absolute URL; without it ``signed_media_url`` returns None and callers
surface a clear configuration error instead of a broken link.
"""
from __future__ import annotations

import hashlib
import hmac
import time
from urllib.parse import quote, urlsplit

from config.settings import settings
from backend.security.media import private_key

DEFAULT_TTL_SECONDS = 3600


def _signing_key() -> bytes | None:
    for value in (
        getattr(settings, "token_encryption_key", None),
        getattr(settings, "proxy_shared_secret", None),
        getattr(settings, "cron_secret", None),
    ):
        if value and str(value).strip():
            return hashlib.sha256(f"signed-media:{value}".encode()).digest()
    return None


def _signature(key: str, expires: int, signing_key: bytes) -> str:
    return hmac.new(signing_key, f"{key}\n{expires}".encode(), hashlib.sha256).hexdigest()


def signed_media_url(url: str, *, ttl_seconds: int = DEFAULT_TTL_SECONDS) -> str | None:
    """Absolute signed URL for a private ``/media-files/...`` URL, or None
    when the deployment has no public base URL / signing secret."""
    key = private_key(url)
    base = (getattr(settings, "public_base_url", None) or "").strip().rstrip("/")
    signing_key = _signing_key()
    if not key or not base or signing_key is None:
        return None
    if urlsplit(base).scheme not in {"http", "https"}:
        return None
    expires = int(time.time()) + max(60, int(ttl_seconds))
    sig = _signature(key, expires, signing_key)
    return f"{base}/media-files/{quote(key)}?expires={expires}&sig={sig}"


def verify_signed_media(key: str, expires: str | int | None, sig: str | None) -> bool:
    signing_key = _signing_key()
    if signing_key is None or not key or not sig:
        return False
    try:
        expiry = int(expires)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False
    if expiry < int(time.time()):
        return False
    return hmac.compare_digest(sig, _signature(key, expiry, signing_key))
