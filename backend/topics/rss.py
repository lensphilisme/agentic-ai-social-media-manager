from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import feedparser
from sqlalchemy.orm import Session

from backend.models.topic import Topic
from backend.models.topic_source import TopicSource
from backend.security.http import safe_get


class FeedIngestError(RuntimeError):
    """The feed fetched but is not a usable RSS/Atom document."""


_TRACKING_PARAMS = {
    "fbclid", "gclid", "dclid", "gbraid", "wbraid", "msclkid", "twclid",
    "mc_cid", "mc_eid", "igshid", "_hsenc", "_hsmi", "vero_id", "oly_anon_id",
    "oly_enc_id", "rb_clickid", "s_cid", "ref_src", "ref_url",
}
_UNRESERVED = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")


def _norm_path(path: str) -> str:
    """Decode percent-encoded unreserved chars, upper-case the rest."""
    def repl(m):
        ch = chr(int(m.group(1), 16))
        return ch if ch in _UNRESERVED else "%" + m.group(1).upper()
    return re.sub(r"%([0-9a-fA-F]{2})", repl, path or "/")


def _link_key(link: str | None) -> str | None:
    """Dedupe key for an entry link.

    Wave 92 soak: the same story syndicated across feeds arrived as
    http vs https, www vs bare host, reordered query params and
    percent-encoding variants, and was inserted once per spelling.
    Scheme (http/https), a leading ``www.``, tracking params,
    fragments, default ports and query order are not story identity;
    path case and non-tracking params are.
    """
    if not link:
        return None
    try:
        parts = urlsplit(link.strip())
    except ValueError:
        return link.strip().lower()
    if not parts.netloc:
        return link.strip().lower()
    query = urlencode(sorted(
        (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_")
        and k.lower() not in _TRACKING_PARAMS
    ))
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    try:
        port = parts.port
    except ValueError:
        port = None
    if port and port not in {80, 443}:
        host = f"{host}:{port}"
    path = _norm_path(parts.path).rstrip("/") or "/"
    return urlunsplit(("", host, path, query, ""))


def _title_key(title: str) -> str:
    """Title dedupe key: case/whitespace (incl. NBSP) variants are one."""
    return " ".join(str(title or "").split()).casefold()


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


def _ingest_rss_for_source(*, db: Session, source: TopicSource, max_items: int = 30) -> int:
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
    # Wave 92: discovery is only for URLs that are not feeds at all.
    # A valid-but-empty (quiet/starved) feed used to trigger a full
    # discovery scan on every ingest and, worse, had its stored URL
    # silently rewritten to a different feed that had entries.
    _feed_title = ""
    try:
        _feed_title = str(getattr(parsed.feed, "title", "") or "").strip()
    except Exception:
        _feed_title = ""
    if not entries and (getattr(parsed, "bozo", False) or not _feed_title):
        try:
            from backend.topics.discovery import discover_feeds, pick_best_feed  # lazy import
            from backend.topics.urls import feed_url_key, normalize_feed_url

            _normalized, found = discover_feeds(url, max_candidates=6)
            best = pick_best_feed(found)
            if best:
                # A candidate scraped from page HTML is untrusted input:
                # it must pass the same validation as a pasted feed URL
                # before it is fetched or persisted as the source URL.
                try:
                    best = normalize_feed_url(best)
                except Exception:
                    best = None
            if best and feed_url_key(best) != feed_url_key(url):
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
        existing_titles.add(_title_key(title_value or ""))

    # Wave 18: clamp the batch, and scan PAST already-known entries —
    # slicing the first max_items first meant a feed whose newest 30
    # were all known never reached item 31 (starvation), while a
    # negative max_items sliced from the end. Scan is bounded too.
    try:
        max_items = max(1, min(int(max_items), 100))
    except (TypeError, ValueError):
        max_items = 30
    inserted = 0
    for e in (entries or [])[:500]:
        if inserted >= max_items:
            break
        title = str(getattr(e, "title", "") or "").strip()[:500]
        link = str(getattr(e, "link", "") or "").strip()[:2048] or None
        if not link:
            # Some feeds carry the permalink only as guid/id.
            guid = str(getattr(e, "id", "") or "").strip()[:2048]
            if guid.lower().startswith(("http://", "https://")):
                link = guid
        if link and urlsplit(link).scheme.lower() not in {"http", "https"}:
            link = None  # never store javascript:/data: topic links
        if not title:
            continue
        link_key = _link_key(link)
        title_key = _title_key(title)
        if link_key and link_key in existing_links:
            continue
        if not link_key and title_key in existing_titles:
            continue

        published_at = _parse_dt(e if isinstance(e, dict) else getattr(e, "__dict__", {}))
        if published_at is not None and published_at > datetime.now(timezone.utc) + timedelta(days=1):
            published_at = None  # bogus future dates poison recency ranking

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


# Wave 95: a feed that asks us to back off (429/503 Retry-After) gets
# honored, but a hostile/broken header must not park a feed forever.
MAX_RETRY_AFTER = timedelta(days=7)


def parse_retry_after(value, now: datetime) -> timedelta | None:
    """Parse a Retry-After header (delay-seconds or HTTP-date).

    Returns a positive wait capped at MAX_RETRY_AFTER, or None for
    absent/garbage/zero/negative/past values (caller keeps its own
    backoff ladder then).
    """
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if re.fullmatch(r"\+?\d+", text):
        # Clamp by digit count first: int() of a megabyte of digits is
        # itself a DoS, and timedelta overflows long before that.
        if len(text.lstrip("+")) > 7:
            return MAX_RETRY_AFTER
        seconds = int(text)
        if seconds <= 0:
            return None
        return min(timedelta(seconds=seconds), MAX_RETRY_AFTER)
    try:
        when = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None
    if when is None:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    wait = when - now
    if wait <= timedelta(0):
        return None
    return min(wait, MAX_RETRY_AFTER)


def retry_after_from_error(exc: Exception, now: datetime) -> timedelta | None:
    """Retry-After from an HTTP error (or anything wrapping one)."""
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        headers = getattr(getattr(current, "response", None), "headers", None)
        if headers is not None:
            try:
                value = headers.get("Retry-After")
            except AttributeError:
                value = None
            if value is None and hasattr(headers, "items"):
                for key, val in headers.items():
                    if str(key).lower() == "retry-after":
                        value = val
                        break
            wait = parse_retry_after(value, now)
            if wait is not None:
                return wait
        current = current.__cause__ or current.__context__
    return None


def feed_error_message(exc: Exception) -> str:
    """Plain, actionable feed error — never a raw HTTP exception/URL."""
    text = str(exc)
    if "403" in text:
        return "This feed blocked our reader (403). Try the publisher's RSS link or another source."
    if "404" in text:
        return "This feed was not found (404). Check the RSS link."
    if "402" in text:
        return "This feed requires payment or sign-in (402), so it cannot be read automatically."
    if "429" in text:
        return "This feed is rate-limiting readers (429). It will be retried later."
    if "deadline exceeded" in text.lower() or "timed out" in text.lower() \
            or "timeout" in text.lower():
        return "This feed took too long to respond and timed out. It will be retried later."
    if any(code in text for code in ("500", "502", "503", "504")):
        return "This feed's server returned an error. It will be retried later."
    if isinstance(exc, FeedIngestError):
        return text
    return "That feed could not be fetched. Check the link and try again."


def ingest_rss_for_source(*, db: Session, source: TopicSource, max_items: int = 30,
                          force: bool = False) -> int:
    """Ingest with persistent health/backoff.

    Automatic ticks skip a feed until ``next_retry_at``; a manual ingest
    (``force=True``) retries immediately. Five consecutive failures
    auto-disable the source so dead feeds stop eating the cron budget;
    the user can re-enable it from Topics.
    """
    # Wave 18: a disabled/unconfigured source is not a success — the
    # old path reset its failure count and stamped last_success_at,
    # hiding exactly the dead feeds auto-disable exists to surface.
    if not source.enabled or not str((source.config or {}).get("url") or "").strip():
        return 0
    now = datetime.now(timezone.utc)
    retry_at = getattr(source, "next_retry_at", None)
    if retry_at is not None and retry_at.tzinfo is None:
        retry_at = retry_at.replace(tzinfo=timezone.utc)
    if not force and retry_at is not None and retry_at > now:
        return 0
    try:
        inserted = _ingest_rss_for_source(db=db, source=source, max_items=max_items)
    except Exception as exc:
        db.rollback()
        failures = int(getattr(source, "consecutive_failures", 0) or 0) + 1
        source.consecutive_failures = failures
        source.last_error = feed_error_message(exc)
        ladder = timedelta(minutes=min(15 * (2 ** (failures - 1)), 24 * 60))
        # Wave 95: honor Retry-After when the feed asks for a longer
        # wait than our ladder; it never shortens the ladder.
        retry_after = retry_after_from_error(exc, now)
        source.next_retry_at = now + max(ladder, retry_after or ladder)
        if failures >= 5:
            source.enabled = False
        db.add(source)
        db.commit()
        raise
    source.last_success_at = now
    source.last_error = None
    source.consecutive_failures = 0
    source.next_retry_at = None
    db.add(source)
    db.commit()
    return inserted
