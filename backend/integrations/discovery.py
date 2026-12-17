"""Niche discovery: fetch pages and clean article text (Trafilatura).

Sources: vendor/trafilatura (Apache-2.0).
Rules: respect robots.txt / site ToS / rate limits; cap the number of pages;
never use this to scrape a platform's feed in violation of its ToS. The
output feeds the existing topic-discovery pipeline (topics are claimed by
agents, not auto-published).

SSRF (WAVE 2A): every fetch goes through
``backend.security.http.safe_get`` / ``public_destination`` — Trafilatura's
own ``fetch_url`` and Crawlee's fetcher resolve and follow redirects
themselves, so neither may touch a user URL. Crawlee is therefore no
longer used to fetch here (it never followed links in this module; it
only fetched the given URLs, which safe_get now does with DNS pinning,
per-hop public-destination validation, and a size cap).
"""
from __future__ import annotations

from dataclasses import dataclass

from backend.security.http import public_destination, safe_get

MAX_PAGE_BYTES = 5 * 1024 * 1024
# safe_get messages that mean "destination is not public" — these must
# fail the whole crawl loudly, never be skipped as a dead page.
_BLOCKED_MARKERS = ("Private, loopback", "Only public HTTP",
                    "not an approved provider")


@dataclass
class DiscoveredPage:
    url: str
    title: str | None
    text: str
    source: str = "safe_get+trafilatura"


def _is_blocked(exc: Exception) -> bool:
    return any(marker in str(exc) for marker in _BLOCKED_MARKERS)


def extract_article(url: str, *, timeout: int = 30) -> DiscoveredPage:
    """Fetch one URL (SSRF-safe) and return its clean article text."""
    try:
        response = safe_get(url, max_bytes=MAX_PAGE_BYTES, timeout=timeout)
        response.raise_for_status()
    except Exception as exc:
        raise RuntimeError(f"Could not fetch {url}: {exc}") from exc
    html = response.content.decode(getattr(response, "encoding", None) or "utf-8", errors="replace")
    if not html.strip():
        raise RuntimeError(f"Could not fetch {url} (empty response or blocked)")
    return DiscoveredPage(url=url, title=None, text=extract_html(html, url=url))


def extract_html(html: str, *, url: str = "") -> str:
    """Clean already-fetched HTML to article text (pure Trafilatura)."""
    try:
        import trafilatura
    except ImportError as exc:  # pragma: no cover - install guard
        raise RuntimeError(
            "trafilatura is not installed (pip install trafilatura)"
        ) from exc
    text = trafilatura.extract(html, include_comments=False, include_tables=False)
    if not text or not text.strip():
        raise RuntimeError(f"No article text extracted from {url or 'provided HTML'}")
    return text.strip()


def crawl_urls(urls: list[str], *, max_requests: int = 10) -> list[DiscoveredPage]:
    """Fetch up to ``max_requests`` of ``urls`` and clean each with Trafilatura.

    All destinations are validated public before any fetch; a private
    URL, or a redirect to one, rejects the whole crawl. Ordinary fetch
    failures and pages with no article text are skipped, as before.
    """
    if not urls:
        raise RuntimeError("crawl_urls needs at least one URL")
    if max_requests < 1 or max_requests > 100:
        raise RuntimeError("max_requests must be between 1 and 100")

    targets = list(dict.fromkeys(urls))[:max_requests]
    for url in targets:
        try:
            public_destination(url)
        except RuntimeError as exc:
            raise RuntimeError(f"Refusing to crawl non-public URL {url}: {exc}") from exc

    pages: list[DiscoveredPage] = []
    for url in targets:
        try:
            response = safe_get(url, max_bytes=MAX_PAGE_BYTES, timeout=30)
            response.raise_for_status()
        except Exception as exc:
            if _is_blocked(exc):
                raise RuntimeError(
                    f"Refusing to crawl {url}: redirect or destination "
                    f"is not public ({exc})"
                ) from exc
            continue  # dead page; skip it, don't fail the crawl
        html = response.content.decode(
            getattr(response, "encoding", None) or "utf-8", errors="replace")
        try:
            text = extract_html(html, url=url)
        except RuntimeError:
            continue  # page had no extractable article text; skip it
        pages.append(DiscoveredPage(url=url, title=None, text=text))
    if not pages:
        raise RuntimeError("Crawl finished but no page yielded article text")
    return pages
