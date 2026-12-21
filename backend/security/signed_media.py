"""Short-lived signed public URLs for private media files.

Instagram (and only fetchers like it) must download media from a public
URL; our media store is private and owner-checked. A signed URL grants
read access to exactly one file until it expires — the HMAC covers the
file key and expiry, so links cannot be altered to reach other files.

The absolute URL is built from ``PUBLIC_BASE_URL`` (the backend's
public origin), falling back to ``RENDER_EXTERNAL_URL`` which Render
injects automatically — so on Render this works with no extra setup,
and setting ``PUBLIC_BASE_URL=https://agentic-ai-backend-nffo.onrender.com``
explicitly is still recommended (custom domains, clarity). Without
either, ``signed_media_url`` returns None and callers surface a clear
configuration error instead of a broken link; /health and startup log
a warning when Instagram cross-posting is enabled in that state.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import time
from urllib.parse import quote

from config.settings import settings
from backend.security.media import private_key

DEFAULT_TTL_SECONDS = 3600

logger = logging.getLogger(__name__)

PUBLIC_BASE_URL_WARNING = (
    "PUBLIC_BASE_URL is not set and RENDER_EXTERNAL_URL is unavailable: "
    "Instagram video cross-posting cannot build signed media URLs. "
    "Set PUBLIC_BASE_URL to the backend's public URL "
    "(on Render: https://agentic-ai-backend-nffo.onrender.com)."
)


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
    base = settings.resolved_public_base_url()
    signing_key = _signing_key()
    if not key or not base or signing_key is None:
        return None
    # Cap TTL (wave 19): a caller asking for a year-long public link
    # gets 24h — signed links are bearer credentials for one file.
    if int(ttl_seconds) <= 0:
        return None  # a non-positive TTL must not mint a live link
    expires = int(time.time()) + max(60, min(int(ttl_seconds), 24 * 3600))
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
    now = int(time.time())
    if expiry < now or expiry > now + 25 * 3600:
        return False
    if not isinstance(sig, str) or len(sig) != 64:
        return False
    try:
        int(sig, 16)
    except ValueError:
        return False
    return hmac.compare_digest(sig, _signature(key, expiry, signing_key))


def instagram_crosspost_enabled() -> bool:
    """True when some Page has a linked Instagram account and some agent
    has cross-posting on (explicit toggle or guardrails opt-in) — the
    state where a missing public base URL breaks video cross-posts.
    Best-effort: any DB problem returns False (health already reports
    DB failure separately; never false-alarm)."""
    try:
        from sqlalchemy import select

        from backend.db.session import SessionLocal
        from backend.models.agent import Agent
        from backend.models.page import Page

        with SessionLocal() as db:
            has_ig_page = db.execute(
                select(Page.id).where(Page.instagram_id.is_not(None), Page.instagram_id != "").limit(1)
            ).first()
            if not has_ig_page:
                return False
            rows = db.execute(
                select(Agent.instagram_crosspost_enabled, Agent.guardrails).limit(500)
            ).all()
            return any(
                enabled is True or (isinstance(guardrails, dict) and guardrails.get("instagram_crosspost") is True)
                for enabled, guardrails in rows
            )
    except Exception:
        return False


def public_base_url_warning() -> str | None:
    """Warning text when IG cross-posting needs signed URLs but no
    public base URL resolves; None otherwise. Never fails health."""
    if settings.resolved_public_base_url():
        return None
    if not instagram_crosspost_enabled():
        return None
    return PUBLIC_BASE_URL_WARNING


def log_public_base_url_warning_if_needed() -> str | None:
    warning = public_base_url_warning()
    if warning:
        logger.warning(warning)
    return warning
