"""RSS feed URL validation + canonicalisation.

One place decides what a feed URL may look like, so single-add, bulk-add
and ingestion all agree. Rules (mirroring the outbound-fetch policy in
``backend/security/http.py``: public HTTP/HTTPS on standard ports only):

- schemeless input (``example.com/feed.xml``) is upgraded to https;
- any other scheme (``ftp:``, ``javascript:``, ...) is rejected;
- credentials in the URL, non-standard ports, localhost / private /
  reserved IP literals and ``.local`` hosts are rejected;
- the canonical dedupe key ignores scheme (http vs https of the same
  feed is one feed), host case, default ports, fragments and a trailing
  slash, so the same feed pasted twice — or already stored — is a
  duplicate, never a second source row.
"""
from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlsplit, urlunsplit

MAX_FEED_URL_LENGTH = 2048
_SCHEME_RE = re.compile(r"^([a-zA-Z][a-zA-Z0-9+.-]*):")


class FeedUrlError(ValueError):
    """A feed URL the user can fix; message is safe to show verbatim."""


def normalize_feed_url(raw: str) -> str:
    """Validate ``raw`` and return the stored form, or raise FeedUrlError."""
    s = str(raw or "").strip()
    if not s:
        raise FeedUrlError("URL is empty")
    if len(s) > MAX_FEED_URL_LENGTH:
        raise FeedUrlError(f"URL is longer than {MAX_FEED_URL_LENGTH} characters")
    if any(ch.isspace() for ch in s):
        raise FeedUrlError("URL contains spaces — paste one feed URL per line")
    # Wave 68: control chars / backslash smuggling were stored verbatim
    # (a NUL host reached the DB); reject like every other URL field.
    if "\\" in s or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in s):
        raise FeedUrlError("URL contains characters that cannot be used in a feed link")

    if "://" not in s:
        scheme_match = _SCHEME_RE.match(s)
        # "example.com:8080/feed" is host:port, not a scheme; a scheme is
        # only a scheme when what follows is not a port number.
        if scheme_match and not s[scheme_match.end():].split("/", 1)[0].isdigit():
            raise FeedUrlError(
                f"Only http/https feed URLs are supported (got '{scheme_match.group(1)}:')"
            )
        s = "https://" + s.lstrip("/")

    try:
        parts = urlsplit(s)
        port = parts.port  # raises ValueError on a malformed port
    except ValueError:
        raise FeedUrlError("URL is malformed") from None

    scheme = parts.scheme.lower()
    if scheme not in {"http", "https"}:
        raise FeedUrlError(f"Only http/https feed URLs are supported (got '{scheme}:')")
    if parts.username or parts.password:
        raise FeedUrlError("URLs with embedded credentials are not accepted")
    host = (parts.hostname or "").strip().rstrip(".").lower()
    if not host:
        raise FeedUrlError("URL has no host (expected something like https://example.com/feed.xml)")
    if host == "localhost" or host.endswith(
            (".local", ".localhost", ".internal")):
        raise FeedUrlError("Local addresses cannot be used as RSS feeds")
    # Wave 68: inet_aton spellings (127.1, 0x7f.1, 0177.0.0.1) are not
    # ipaddress-parseable, so they slipped past the private-IP check
    # below and were stored as enabled sources; the fetch guard caught
    # them later, but the stored row should never exist.
    from backend.validation import host_is_ip_spelling

    if host_is_ip_spelling(host):
        try:
            spelled = ipaddress.ip_address(host)
        except ValueError:
            raise FeedUrlError(
                "Private or reserved IP addresses cannot be used as RSS feeds"
            ) from None
        if not spelled.is_global or spelled.is_multicast:
            raise FeedUrlError(
                "Private or reserved IP addresses cannot be used as RSS feeds")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and not ip.is_global:
        raise FeedUrlError("Private or reserved IP addresses cannot be used as RSS feeds")
    # Wave 92: NAT64 prefixes embedding a private IPv4 (see
    # backend/security/http.py) pass is_global; reject at store time too.
    if isinstance(ip, ipaddress.IPv6Address) and (
            ip in ipaddress.ip_network("64:ff9b::/96")
            or ip in ipaddress.ip_network("64:ff9b:1::/48")):
        embedded = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        if not embedded.is_global or embedded.is_multicast:
            raise FeedUrlError(
                "Private or reserved IP addresses cannot be used as RSS feeds")
    if ip is None and "." not in host:
        raise FeedUrlError("Host does not look like a public website (no dot in the name)")
    if port is not None and port not in {80, 443}:
        raise FeedUrlError("Only standard ports (80/443) are supported for RSS feeds")

    netloc = f"[{host}]" if ip is not None and ip.version == 6 else host
    if port is not None and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        netloc = f"{netloc}:{port}"
    path = parts.path or "/"
    return urlunsplit((scheme, netloc, path, parts.query, ""))


def feed_url_key(url: str) -> str:
    """Canonical dedupe key for an already-normalised (or stored) URL.

    Stored rows from before validation existed may be unparseable; those
    key on their raw text so they only dedupe against themselves.
    """
    try:
        normalized = normalize_feed_url(url)
    except FeedUrlError:
        return f"raw:{str(url or '').strip().lower()}"
    parts = urlsplit(normalized)
    path = parts.path.rstrip("/") or "/"
    return f"{parts.netloc.lower()}{path}?{parts.query}"
