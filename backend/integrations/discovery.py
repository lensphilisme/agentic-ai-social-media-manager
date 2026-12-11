"""Niche discovery: crawl the web (Crawlee) and clean article text (Trafilatura).

Sources: vendor/crawlee-python (Apache-2.0), vendor/trafilatura (Apache-2.0).
Rules: respect robots.txt / site ToS / rate limits; cap the number of pages;
never use this to scrape a platform's feed in violation of its ToS. The
output feeds the existing topic-discovery pipeline (topics are claimed by
agents, not auto-published).
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass


@dataclass
class DiscoveredPage:
    url: str
    title: str | None
    text: str
    source: str = "crawlee+trafilatura"


def extract_article(url: str, *, timeout: int = 30) -> DiscoveredPage:
    """Fetch one URL and return its clean article text via Trafilatura."""
    try:
        import trafilatura
    except ImportError as exc:  # pragma: no cover - install guard
        raise RuntimeError(
            "trafilatura is not installed (pip install trafilatura)"
        ) from exc
    downloaded = trafilatura.fetch_url(url)
    if not downloaded:
        raise RuntimeError(f"Could not fetch {url} (empty response or blocked)")
    text = trafilatura.extract(
        downloaded, include_comments=False, include_tables=False
    )
    if not text or not text.strip():
        raise RuntimeError(f"No article text extracted from {url}")
    return DiscoveredPage(url=url, title=None, text=text.strip())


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
    """Crawl up to ``max_requests`` pages with Crawlee and clean each with Trafilatura.

    Runs the async Crawlee crawler from sync code via asyncio.run. Each page's
    raw HTML is cleaned by Trafilatura so the LLM/topic pipeline gets article
    text, not navigation/ads/boilerplate.
    """
    if not urls:
        raise RuntimeError("crawl_urls needs at least one URL")
    if max_requests < 1 or max_requests > 100:
        raise RuntimeError("max_requests must be between 1 and 100")

    try:
        from crawlee.crawlers import BeautifulSoupCrawler
        from crawlee.crawlers import BeautifulSoupCrawlingContext
    except ImportError as exc:  # pragma: no cover - install guard
        raise RuntimeError(
            "crawlee is not installed (pip install 'crawlee[playwright]')"
        ) from exc

    collected: list[dict] = []
    crawler = BeautifulSoupCrawler(max_requests_per_crawl=max_requests)

    @crawler.router.default_handler
    async def _handler(context: BeautifulSoupCrawlingContext) -> None:
        html = str(context.soup) if context.soup is not None else ""
        collected.append({"url": str(context.request.url), "html": html})

    async def _run() -> None:
        await crawler.run(urls)

    asyncio.run(_run())

    pages: list[DiscoveredPage] = []
    for item in collected:
        try:
            text = extract_html(item["html"], url=item["url"])
        except RuntimeError:
            continue  # page had no extractable article text; skip it, don't fail the crawl
        pages.append(DiscoveredPage(url=item["url"], title=None, text=text))
    if not pages:
        raise RuntimeError("Crawl finished but no page yielded article text")
    return pages
