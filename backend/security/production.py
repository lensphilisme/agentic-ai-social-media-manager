import re
from urllib.parse import urlsplit
from config.settings import settings

# Headers that must never be named as the trusted client-IP source:
# credentials/identity headers the proxy itself sets, and hop-by-hop
# or request-target headers whose value is not a client IP at all.
_FORBIDDEN_TRUSTED_IP_HEADERS = {
    "authorization", "cookie", "host", "content-length",
    "x-agentic-client", "x-agentic-signature", "x-agentic-timestamp",
    "x-agentic-signature-version", "x-agentic-nonce",
    "x-agentic-body-sha256",
    "x-cron-secret",
}


def validate_trusted_client_ip_header(value: str | None) -> str | None:
    """Validate the TRUSTED_CLIENT_IP_HEADER mirror setting.

    The value is only ever read by the Next.js proxy, which turns it
    into the HMAC-signed gateway identity used for rate limiting.
    It is safe ONLY when the HTTPS edge overwrites that header on
    every request and direct access to Next.js is blocked; naming a
    client-controlled header here would let callers mint fresh
    rate-limit buckets at will. We cannot verify the edge from here,
    so production startup at least rejects malformed names and
    credential/identity headers, and docs/DEPLOYMENT.md carries the
    deployment requirement. Returns the normalized name or None.
    """
    if value is None or not str(value).strip():
        return None
    name = str(value).strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", name):
        raise RuntimeError(
            "TRUSTED_CLIENT_IP_HEADER must be a single HTTP header name "
            "(letters, digits, hyphens), set identically on the frontend "
            "and backend, and only when the HTTPS edge overwrites it"
        )
    if name in _FORBIDDEN_TRUSTED_IP_HEADERS:
        raise RuntimeError(
            f"TRUSTED_CLIENT_IP_HEADER must not be {name!r}: it is not a "
            "client-IP header the edge overwrites"
        )
    return name


def validate_production():
    if settings.environment.lower() in {'local', 'development', 'test'}:
        return
    from cryptography.fernet import Fernet
    if not settings.token_encryption_key:
        raise RuntimeError('Production requires TOKEN_ENCRYPTION_KEY')
    Fernet(settings.token_encryption_key.encode())
    if settings.auth_cookie_secure is False:
        raise RuntimeError('Production requires secure session cookies')
    if not settings.proxy_shared_secret or len(settings.proxy_shared_secret) < 32:
        raise RuntimeError('Production requires a shared gateway secret of at least 32 characters')
    # Wave 19: the cron/gateway-internal secret is a bearer credential
    # for publish/generation triggers — a short one is brute-forceable
    # despite per-IP rate limits. Unset stays allowed (tick disabled).
    if settings.cron_secret and len(settings.cron_secret) < 32:
        raise RuntimeError('Production CRON_SECRET must be at least 32 characters')
    database = urlsplit(settings.database_url)
    if database.scheme.startswith('sqlite') or not database.password or database.password.lower() in {'postgres', 'password', 'admin', 'changeme'}:
        raise RuntimeError('Production requires PostgreSQL with non-default credentials')
    if settings.allow_legacy_plaintext_tokens:
        raise RuntimeError('Disable legacy plaintext token compatibility in production')
    if any(not value.strip().startswith('https://') for value in settings.cors_allow_origins.split(',') if value.strip()):
        raise RuntimeError('Production browser origins must use HTTPS')
    validate_trusted_client_ip_header(settings.trusted_client_ip_header)
    # Warn (never fail startup) when IG cross-posting is enabled but no
    # PUBLIC_BASE_URL/RENDER_EXTERNAL_URL resolves for signed media URLs.
    try:
        from backend.security.signed_media import log_public_base_url_warning_if_needed
        log_public_base_url_warning_if_needed()
    except Exception:
        pass
