from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import feedparser
from sqlalchemy.orm import Session

from backend.models.topic import Topic
from backend.models.topic_source import TopicSource
from backend.security.http import safe_get


class FeedIngestError(RuntimeError):
    """The feed fetched but is not a usable RSS/Atom document."""


def _link_key(link: str | None) -> str | None:
    """Dedupe key for an entry link: tracking params/fragments stripped."""
    if not link:
        return None
    try:
        parts = urlsplit(link.strip())
    except ValueError:
        return link.strip().lower()
    if not parts.netloc:
        return link.strip().lower()
    query = urlencode([
        (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid"}
    ])
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(),
                       parts.path.rstrip("/") or "/", query, ""))


def fetch_feed(url: str):
    response = safe_get(url, timeout=15, max_bytes=2 * 1024 * 1024)
    response.raise_for_status()
    return feedparser.parse(response.content)


def _parse_dt(entry: dict) -> datetime | None:
    # feedparser may provide published_parsed (time.struct_time)
    t = entry.get("published_parsed") or entry.get("updated_parsed")
    if not t:
        return None
    try:
        return datetime(*t[:6], tzinfo=timezone.utc)
    except Exception:
        return None


def ingest_rss_for_source(*, db: Session, source: TopicSource, max_items: int = 30) -> int:
    """
    Fetch an RSS/Atom feed and insert new topics for the agent.

    Deduping is done by URL when present, otherwise by title.
    """
    if not source.enabled:
        return 0
    url = str((source.config or {}).get("url") or "").strip()
    if not url:
        return 0

    parsed = fetch_feed(url)
    entries = list(parsed.entries or [])

    # If the stored URL is a normal webpage (or an invalid feed), try one-time discovery as a fallback.
    # This helps when a user pastes something like `https://example.com/news` or `.../rss` that redirects.
    if not entries:
        try:
            from backend.topics.discovery import discover_feeds, pick_best_feed  # lazy import

            _normalized, found = discover_feeds(url, max_candidates=6)
            best = pick_best_feed(found)
            if best and best != url:
                parsed2 = fetch_feed(best)
                entries2 = list(parsed2.entries or [])
                if entries2:
                    parsed = parsed2
                    entries = entries2
                    # Persist the working feed URL for next ingests.
                    cfg = dict(source.config or {})
                    cfg["url"] = best
                    source.config = cfg
                    db.add(source)
                    db.commit()
        except Exception:
            # Discovery is best-effort; ingestion should not crash because of it.
            pass

    if not entries:
        # A page that is not a feed (or a malformed one) must surface as a
        # per-feed error, not silently ingest zero topics forever. A valid
        # but currently-empty feed has feed metadata and stays ok.
        feed_title = ""
        try:
            feed_title = str(getattr(parsed.feed, "title", "") or "").strip()
        except Exception:
            feed_title = ""
        if getattr(parsed, "bozo", False) or not feed_title:
            raise FeedIngestError(
                "That URL did not return a valid RSS/Atom feed — "
                "check it points at the feed itself, not a web page"
            )

    # Preload what the agent already has once, then dedupe in memory:
    # same story from two feeds (or twice in one feed, tracking params
    # and all) is inserted once.
    existing_links: set[str] = set()
    existing_titles: set[str] = set()
    for url_value, title_value in (
        db.query(Topic.url, Topic.title).filter(Topic.agent_id == source.agent_id).all()
    ):
        key = _link_key(url_value)
        if key:
            existing_links.add(key)
        existing_titles.add((title_value or "").strip().lower())

    inserted = 0
    for e in (entries or [])[:max_items]:
        title = str(getattr(e, "title", "") or "").strip()
        link = str(getattr(e, "link", "") or "").strip() or None
        if not title:
            continue
        link_key = _link_key(link)
        title_key = title.lower()
        if link_key and link_key in existing_links:
            continue
        if not link_key and title_key in existing_titles:
            continue

        published_at = _parse_dt(e if isinstance(e, dict) else getattr(e, "__dict__", {}))

        db.add(
            Topic(
                agent_id=source.agent_id,
                source_id=source.id,
                title=title,
                url=link,
                published_at=published_at,
                status="new",
                created_at=datetime.now(timezone.utc),
            )
        )
        if link_key:
            existing_links.add(link_key)
        existing_titles.add(title_key)
        inserted += 1

    if inserted:
        db.commit()
    return inserted
