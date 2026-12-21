from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from backend.errors import safe_error_message
from backend.validation import unwrap_query_default
from sqlalchemy.orm import Session

from backend.api.schemas.topic import (
    BulkDeleteTopicsRequest,
    BulkSourceActionRequest,
    BulkTopicIdsRequest,
    OpmlImportRequest,
    TopicStatusRequest,
    BulkRssSourceResult,
    BulkRssSourcesRequest,
    BulkRssSourcesResponse,
    DiscoverRssCandidate,
    DiscoverRssRequest,
    DiscoverRssResponse,
    SeedTopicsRequest,
    TopicResponse,
    TopicSourceCreateRequest,
    TopicSourceResponse,
    TopicSourceUpdateRequest,
)
from backend.db.session import get_db
from backend.models.agent import Agent
from backend.models.topic import Topic
from backend.models.topic_source import TopicSource
from backend.topics.rss import feed_error_message, ingest_rss_for_source
from backend.topics.urls import FeedUrlError, feed_url_key, normalize_feed_url

router = APIRouter()

def _safe_discover_best_rss_url(raw_url: str, *, max_candidates: int) -> tuple[str, str | None, list]:
    """
    Best-effort RSS/Atom discovery.

    This must never prevent creating a source; discovery is a convenience.
    We import the discovery module lazily so missing optional deps don't break route imports.
    """
    raw = str(raw_url or "").strip()
    if not raw:
        return "", None, []
    try:
        from backend.topics.discovery import discover_feeds, pick_best_feed  # lazy import
    except Exception:
        return raw, None, []
    try:
        normalized, found = discover_feeds(raw, max_candidates=max_candidates)
        best = pick_best_feed(found)
        return normalized, best, list(found)
    except Exception:
        return raw, None, []


def _source_response(src: TopicSource) -> TopicSourceResponse:
    return TopicSourceResponse(
        id=src.id, agent_id=src.agent_id, kind=src.kind,
        config=src.config or {}, enabled=bool(src.enabled),
        created_at=src.created_at,
        last_success_at=getattr(src, "last_success_at", None),
        last_error=getattr(src, "last_error", None),
        consecutive_failures=int(getattr(src, "consecutive_failures", 0) or 0),
        next_retry_at=getattr(src, "next_retry_at", None),
    )


def _existing_rss_keys(db: Session, agent_id: int) -> dict[str, TopicSource]:
    rows = (
        db.query(TopicSource)
        .filter(TopicSource.agent_id == agent_id, TopicSource.kind == "rss")
        .all()
    )
    return {feed_url_key(str((r.config or {}).get("url") or "")): r for r in rows}


@router.post("/sources", response_model=TopicSourceResponse)
def create_source(payload: TopicSourceCreateRequest, db: Session = Depends(get_db)) -> TopicSourceResponse:
    agent = db.get(Agent, payload.agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    if payload.kind not in ["seed", "rss"]:
        raise HTTPException(status_code=400, detail="kind must be 'seed' or 'rss'")

    cfg = dict(payload.config or {})
    if payload.kind == "rss":
        # Validate + dedupe: an invalid feed URL is a 400 the user can fix,
        # and re-adding a feed the agent already has returns that source
        # instead of piling up duplicate rows that ingest twice.
        try:
            cfg["url"] = normalize_feed_url(str(cfg.get("url") or ""))
        except FeedUrlError as exc:
            raise HTTPException(status_code=400, detail=safe_error_message(exc, "That request could not be completed. Check the details and try again.")) from exc
        existing = _existing_rss_keys(db, payload.agent_id).get(feed_url_key(cfg["url"]))
        if existing is not None:
            return _source_response(existing)

    src = TopicSource(agent_id=payload.agent_id, kind=payload.kind, config=cfg, enabled=bool(payload.enabled))
    db.add(src)
    db.commit()
    db.refresh(src)
    return _source_response(src)


@router.post("/sources/bulk", response_model=BulkRssSourcesResponse)
def create_rss_sources_bulk(payload: BulkRssSourcesRequest, db: Session = Depends(get_db)) -> BulkRssSourcesResponse:
    """Add many RSS feeds at once (paste a list, one URL per line in the UI).

    Every input gets its own result — created, duplicate (already stored
    or repeated in this batch), or error with the reason — so one bad
    line never blocks the rest and nothing is silently dropped.
    """
    agent = db.get(Agent, payload.agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    known = _existing_rss_keys(db, payload.agent_id)
    results: list[BulkRssSourceResult] = []
    created = duplicates = errors = 0
    for raw in payload.urls:
        input_url = str(raw or "").strip()
        if not input_url:
            continue
        try:
            url = normalize_feed_url(input_url)
        except FeedUrlError as exc:
            errors += 1
            results.append(BulkRssSourceResult(input_url=input_url, status="error", error=safe_error_message(exc, "That feed could not be added. Check the link and try again.")))
            continue
        key = feed_url_key(url)
        if key in known:
            duplicates += 1
            results.append(BulkRssSourceResult(
                input_url=input_url, status="duplicate", url=url,
                source_id=known[key].id,
                error="This feed is already added for this agent",
            ))
            continue
        src = TopicSource(agent_id=payload.agent_id, kind="rss",
                          config={"url": url}, enabled=bool(payload.enabled))
        db.add(src)
        db.flush()  # id available for the result + later in-batch dedupe
        known[key] = src
        created += 1
        results.append(BulkRssSourceResult(
            input_url=input_url, status="created", url=url, source_id=src.id))
    if created:
        db.commit()
    return BulkRssSourcesResponse(
        ok=errors == 0, created=created, duplicates=duplicates,
        errors=errors, results=results,
    )


@router.post("/rss/discover", response_model=DiscoverRssResponse)
def discover_rss(payload: DiscoverRssRequest) -> DiscoverRssResponse:
    """
    Given a URL (site/section/feed), attempt to discover working RSS/Atom feed URLs.

    This endpoint is used by the UI to turn links like:
    - /feed, /rss.xml, /atom, /feeds/posts/default
    - or a normal webpage URL
    into an actual feed URL that `feedparser` can ingest.
    """
    normalized, best, found = _safe_discover_best_rss_url(payload.url, max_candidates=10)
    return DiscoverRssResponse(
        input_url=normalized,
        best_url=best,
        candidates=[
            DiscoverRssCandidate(url=getattr(c, "url", ""), entries=int(getattr(c, "entries", 0) or 0), title=getattr(c, "title", None))
            for c in (found or [])
        ],
    )


@router.get("/sources", response_model=list[TopicSourceResponse])
def list_sources(agent_id: int,                 db: Session = Depends(get_db),
 limit: int = Query(200, ge=1, le=500),
 offset: int = Query(0, ge=0, le=100000)) -> list[TopicSourceResponse]:
    limit, offset = unwrap_query_default(limit), unwrap_query_default(offset)
    rows = (db.query(TopicSource).filter(TopicSource.agent_id == agent_id)
            .order_by(TopicSource.id.desc()).offset(offset).limit(limit).all())
    return [_source_response(s) for s in rows]


@router.patch("/sources/{source_id}", response_model=TopicSourceResponse)
def update_source(source_id: int, payload: TopicSourceUpdateRequest, agent_id: int | None = None, db: Session = Depends(get_db)) -> TopicSourceResponse:
    q = db.query(TopicSource).filter(TopicSource.id == source_id)
    if agent_id is not None:
        q = q.filter(TopicSource.agent_id == agent_id)
    row = q.first()
    if not row:
        raise HTTPException(status_code=404, detail="Source not found")
    row.enabled = bool(payload.enabled)
    if row.enabled:
        # Re-enabling is the user's explicit retry: clear backoff/failures.
        row.consecutive_failures = 0
        row.next_retry_at = None
        row.last_error = None
    db.commit()
    db.refresh(row)
    return _source_response(row)


@router.delete("/sources/{source_id}")
def delete_source(source_id: int, agent_id: int | None = None, db: Session = Depends(get_db)) -> dict:
    """
    Delete a topic source (RSS or seed). Optionally scope by agent_id.

    Note: deleting the source does not delete already-ingested topics.
    """
    q = db.query(TopicSource).filter(TopicSource.id == source_id)
    if agent_id is not None:
        q = q.filter(TopicSource.agent_id == agent_id)
    row = q.first()
    if not row:
        raise HTTPException(status_code=404, detail="Source not found")
    db.delete(row)
    db.commit()
    return {"ok": True, "deleted": 1}


@router.post("/seed")
def seed_topics(payload: SeedTopicsRequest, db: Session = Depends(get_db)) -> dict:
    agent = db.get(Agent, payload.agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    topics = [str(t).strip() for t in (payload.topics or []) if str(t).strip()]
    if not topics:
        return {"ok": True, "inserted": 0, "skipped_duplicates": 0}

    inserted = 0
    existing = {t.title for t in db.query(Topic).filter(Topic.agent_id == agent.id).all()}
    for title in topics:
        if title in existing:
            continue
        db.add(Topic(agent_id=agent.id, source_id=None, title=title, url=None, published_at=None, status="new"))
        inserted += 1
    if inserted:
        db.commit()
    return {"ok": True, "inserted": inserted,
            "skipped_duplicates": len(topics) - inserted}


@router.get("", response_model=list[TopicResponse])
def list_topics(agent_id: int, status: str | None = None, limit: int = Query(100, ge=1, le=300), offset: int = Query(0, ge=0, le=100000), db: Session = Depends(get_db)) -> list[TopicResponse]:
    limit, offset = unwrap_query_default(limit), unwrap_query_default(offset)
    q = db.query(Topic).filter(Topic.agent_id == agent_id)
    if status:
        q = q.filter(Topic.status == status)
    rows = q.order_by(Topic.published_at.desc().nullslast(), Topic.id.desc()).offset(offset).limit(limit).all()
    return [
        TopicResponse(
            id=t.id,
            agent_id=t.agent_id,
            source_id=t.source_id,
            title=t.title,
            url=t.url,
            status=t.status,
            published_at=t.published_at,
            created_at=t.created_at,
        )
        for t in rows
    ]


@router.post("/ingest/rss")
def ingest_rss(agent_id: int | None = None, db: Session = Depends(get_db)) -> dict:
    """Ingest every enabled RSS source, one result per feed.

    A dead or malformed feed is reported in ``results`` and never stops
    the feeds after it (previously the first bad feed raised and the
    whole ingest — including healthy feeds — was lost).
    """
    q = db.query(TopicSource).filter(TopicSource.kind == "rss").filter(TopicSource.enabled == True)  # noqa: E712
    if agent_id is not None:
        q = q.filter(TopicSource.agent_id == agent_id)
    sources = q.order_by(TopicSource.id).all()

    total = 0
    results = []
    for s in sources:
        url = str((s.config or {}).get("url") or "")
        try:
            inserted = ingest_rss_for_source(db=db, source=s, max_items=40, force=True)
        except Exception as exc:  # per-feed error state, keep going
            db.rollback()
            results.append({"source_id": s.id, "url": url, "ok": False,
                            "inserted": 0, "error": _feed_error_message(exc)})
            continue
        total += inserted
        results.append({"source_id": s.id, "url": url, "ok": True,
                        "inserted": inserted, "error": None})
    failed = sum(1 for r in results if not r["ok"])
    return {"ok": failed == 0, "sources": len(sources), "inserted": total,
            "failed": failed, "results": results}


def _feed_error_message(exc: Exception) -> str:
    return feed_error_message(exc)


@router.get("/trends")
def topic_trends_endpoint(agent_id: int, window_days: int = Query(7, ge=1, le=90),
                          limit: int = Query(20, ge=1, le=50),
                          db: Session = Depends(get_db)) -> dict:
    """Keyword clusters + trend scores over this agent's ingested topics.

    Recency decay + source diversity over the stored corpus only —
    nothing is fetched, and old topics are counted as excluded.
    """
    window_days, limit = unwrap_query_default(window_days), unwrap_query_default(limit)
    if db.get(Agent, agent_id) is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    from backend.wave5_features import topic_trends

    return topic_trends(db, agent_id=agent_id,
                        window_days=window_days, limit=limit)


@router.delete("/{topic_id}")
def delete_topic(topic_id: int, agent_id: int | None = None, db: Session = Depends(get_db)) -> dict:
    """
    Delete a single topic.

    `agent_id` is optional but recommended by clients to avoid deleting across agents.
    """
    q = db.query(Topic).filter(Topic.id == topic_id)
    if agent_id is not None:
        q = q.filter(Topic.agent_id == agent_id)
    row = q.first()
    if not row:
        raise HTTPException(status_code=404, detail="Topic not found")
    db.delete(row)
    db.commit()
    return {"ok": True, "deleted": 1}


@router.post("/bulk-delete")
def bulk_delete_topics(payload: BulkDeleteTopicsRequest, db: Session = Depends(get_db)) -> dict:
    """
    Bulk delete topics for an agent.

    This is used by the Topics UI for "delete selected".
    """
    ids = [int(x) for x in (payload.topic_ids or []) if int(x) > 0]
    if not ids:
        return {"ok": True, "deleted": 0}

    deleted = (
        db.query(Topic)
        .filter(Topic.agent_id == payload.agent_id)
        .filter(Topic.id.in_(ids))
        .delete(synchronize_session=False)
    )
    db.commit()
    return {"ok": True, "deleted": int(deleted or 0)}


# ---------------------------------------------------------------------------
# Wave 33: feed health actions, OPML import, topic -> post/idea one click
# ---------------------------------------------------------------------------

def _source_state(src: TopicSource, now) -> str:
    if not src.enabled:
        return "disabled"
    # Wave 95: a seed source is a manual topic list, never fetched —
    # reporting it never_fetched made every seeded agent look broken.
    if str(getattr(src, "kind", "") or "") != "rss":
        return "seed"
    if int(src.consecutive_failures or 0) > 0 or src.last_error:
        return "failing"
    last = src.last_success_at
    if last is None:
        return "never_fetched"
    if last.tzinfo is None:
        from datetime import timezone as _tz
        last = last.replace(tzinfo=_tz.utc)
    # Wave 95: a last_success_at in the future is bad data (clock skew
    # or a corrupt write), not health — flag it past a small tolerance
    # instead of letting (now - last).days < 0 read healthy forever.
    from datetime import timedelta as _td
    if last > now + _td(minutes=15):
        return "clock_skew"
    return "stale" if (now - last).days >= 7 else "healthy"


@router.get("/sources/health")
def sources_health(agent_id: int, db: Session = Depends(get_db)) -> dict:
    """Per-feed health + topic yield so dead feeds are fixable in place."""
    from datetime import datetime, timezone

    from sqlalchemy import func

    if db.get(Agent, agent_id) is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    now = datetime.now(timezone.utc)
    counts = dict(
        db.query(Topic.source_id, func.count(Topic.id))
        .filter(Topic.agent_id == agent_id, Topic.source_id.isnot(None))
        .group_by(Topic.source_id).all())
    new_counts = dict(
        db.query(Topic.source_id, func.count(Topic.id))
        .filter(Topic.agent_id == agent_id, Topic.source_id.isnot(None),
                Topic.status == "new")
        .group_by(Topic.source_id).all())
    # Wave 92: the summary used to describe only the first 500 rows
    # while claiming to be the total (506 feeds reported total=500).
    # Summary now covers every source; the per-source list stays
    # capped and says so via listed/truncated.
    all_rows = (db.query(TopicSource).filter(TopicSource.agent_id == agent_id)
                .order_by(TopicSource.id.desc()).all())
    rows = all_rows[:500]
    summary = {"total": len(all_rows), "healthy": 0, "failing": 0, "disabled": 0,
               "never_fetched": 0, "stale": 0}
    for src in all_rows:
        # seed/clock_skew keys appear only when present, so existing
        # consumers see the exact old summary shape otherwise.
        state = _source_state(src, now)
        summary[state] = summary.get(state, 0) + 1
    sources = []
    for src in rows:
        state = _source_state(src, now)
        sources.append({
            "source_id": src.id, "kind": src.kind, "state": state,
            "url": str((src.config or {}).get("url") or ""),
            "enabled": bool(src.enabled),
            "topic_count": int(counts.get(src.id, 0)),
            "new_topic_count": int(new_counts.get(src.id, 0)),
            "last_success_at": src.last_success_at.isoformat() if src.last_success_at else None,
            "last_error": src.last_error,
            "consecutive_failures": int(src.consecutive_failures or 0),
            "next_retry_at": src.next_retry_at.isoformat() if src.next_retry_at else None,
        })
    return {"ok": True, "agent_id": agent_id, "summary": summary,
            "listed": len(sources), "truncated": len(all_rows) > len(rows),
            "sources": sources}


@router.post("/sources/bulk-action")
def bulk_source_action(payload: BulkSourceActionRequest,
                       db: Session = Depends(get_db)) -> dict:
    """Enable/disable/delete/retry many feeds; one result per feed.

    Retry is the explicit user fix: it re-enables an auto-disabled feed,
    clears backoff, and fetches now — a failing feed reports its own
    error and never blocks the rest.
    """
    if payload.action not in ("enable", "disable", "delete", "retry"):
        raise HTTPException(status_code=400,
                            detail="action must be enable, disable, delete, or retry")
    if db.get(Agent, payload.agent_id) is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    ids = list(dict.fromkeys(int(i) for i in payload.source_ids if int(i) > 0))[:100]
    results = []
    for source_id in ids:
        src = (db.query(TopicSource)
               .filter(TopicSource.id == source_id,
                       TopicSource.agent_id == payload.agent_id).first())
        if src is None:
            results.append({"source_id": source_id, "ok": False,
                            "error": "Source not found for this agent"})
            continue
        url = str((src.config or {}).get("url") or "")
        if payload.action == "delete":
            db.delete(src); db.commit()
            results.append({"source_id": source_id, "ok": True, "url": url})
        elif payload.action in ("enable", "disable"):
            src.enabled = payload.action == "enable"
            if src.enabled:
                src.consecutive_failures = 0
                src.next_retry_at = None
                src.last_error = None
            db.commit()
            results.append({"source_id": source_id, "ok": True, "url": url,
                            "enabled": bool(src.enabled)})
        else:  # retry
            if src.kind != "rss" or not url:
                results.append({"source_id": source_id, "ok": False, "url": url,
                                "error": "Only RSS feeds can be fetched"})
                continue
            src.enabled = True
            src.consecutive_failures = 0
            src.next_retry_at = None
            src.last_error = None
            db.commit()
            try:
                inserted = ingest_rss_for_source(db=db, source=src,
                                                 max_items=40, force=True)
                results.append({"source_id": source_id, "ok": True, "url": url,
                                "inserted": inserted})
            except Exception as exc:
                db.rollback()
                results.append({"source_id": source_id, "ok": False, "url": url,
                                "inserted": 0, "error": _feed_error_message(exc)})
    failed = sum(1 for r in results if not r["ok"])
    return {"ok": failed == 0, "action": payload.action,
            "succeeded": len(results) - failed, "failed": failed,
            "results": results}


@router.post("/sources/import-opml", response_model=BulkRssSourcesResponse)
def import_opml(payload: OpmlImportRequest,
                db: Session = Depends(get_db)) -> BulkRssSourcesResponse:
    """Import feeds from an OPML export (Feedly/Inoreader/browser).

    Only ``xmlUrl`` outlines are read; the URLs then go through the same
    validation/dedupe/per-feed reporting as paste-many bulk add.
    """
    import xml.etree.ElementTree as ET

    text = (payload.opml or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="That OPML file is empty")
    # Wave 68: OPML never needs DTD entities; refuse them outright
    # instead of relying on the XML parser's expansion limits
    # (entity-expansion / billion-laughs class).
    if "<!ENTITY" in text.upper():
        raise HTTPException(
            status_code=400,
            detail="That OPML file uses XML entities, which are not "
                   "accepted. Export a plain OPML file and try again.")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise HTTPException(
            status_code=400,
            detail="That file is not valid OPML/XML. Export OPML from your "
                   "feed reader and try again.") from exc
    urls = []
    for el in root.iter():
        xml_url = (el.attrib.get("xmlUrl") or el.attrib.get("xmlurl") or "").strip()
        if xml_url:
            urls.append(xml_url)
    if not urls:
        raise HTTPException(
            status_code=400,
            detail="No feed URLs (xmlUrl) found in that OPML file")
    merged = BulkRssSourcesResponse()
    # Wave 92: feeds past the 500 cap used to vanish silently with
    # ok=True — the user believed the whole file imported. The excess
    # is now counted as errors with an explicit result row.
    excess = len(urls) - 500
    for i in range(0, min(len(urls), 500), 100):
        part = create_rss_sources_bulk(
            BulkRssSourcesRequest(agent_id=payload.agent_id,
                                  urls=urls[i:i + 100],
                                  enabled=payload.enabled), db=db)
        merged.created += part.created
        merged.duplicates += part.duplicates
        merged.errors += part.errors
        merged.results.extend(part.results)
    if excess > 0:
        merged.errors += excess
        merged.results.append(BulkRssSourceResult(
            input_url=f"({excess} more feed{'s' if excess != 1 else ''})",
            status="error",
            error="OPML import is limited to 500 feeds at a time — "
                  "split the file and import the rest"))
    merged.ok = merged.errors == 0
    return merged


def _owned_topic(db: Session, topic_id: int, agent_id: int | None):
    q = db.query(Topic).filter(Topic.id == topic_id)
    if agent_id is not None:
        q = q.filter(Topic.agent_id == agent_id)
    topic = q.first()
    if topic is None:
        raise HTTPException(status_code=404, detail="Topic not found")
    agent = db.get(Agent, topic.agent_id)
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    return topic, agent


@router.post("/{topic_id}/draft-post")
def topic_to_draft_post(topic_id: int, agent_id: int | None = None,
                        db: Session = Depends(get_db)) -> dict:
    """One click: topic -> draft post in Studio (never published).

    Idempotency-keyed per topic, so a double click / retry returns the
    same draft instead of piling up duplicates. The topic is marked
    used so the autonomous picker does not reuse it.
    """
    from backend.models.page import Page

    topic, agent = _owned_topic(db, topic_id, agent_id)
    page = (db.query(Page)
            .filter(Page.id == agent.page_id, Page.user_id == agent.user_id)
            .first())
    if page is None:
        raise HTTPException(status_code=404, detail="Agent's page not found")
    from backend.manual.service import create_posts_for_pages

    content = topic.title.strip()
    if topic.url:
        content = f"{content}\n\n{topic.url}"
    posts = create_posts_for_pages(
        db, agent=agent, pages=[page], content=content[:10000],
        content_type="text_post",
        content_json={"kind": "topic_draft", "source_topic_id": topic.id,
                      "source_url": topic.url},
        idempotency_key=f"topic-{topic.id}-draft")
    topic.status = "used"
    topic.claimed_at = None
    db.commit()
    return {"ok": True, "post_id": posts[0].id, "href": "/studio",
            "topic_id": topic.id, "topic_status": topic.status,
            "note": "Draft post saved in Studio — review it before publishing."}


def _save_topic_as_idea(db: Session, topic: Topic, agent: Agent) -> tuple[dict, bool]:
    from backend import wave4
    from backend.models.wave4 import ContentIdea

    existing = (db.query(ContentIdea)
                .filter(ContentIdea.user_id == agent.user_id,
                        ContentIdea.agent_id == agent.id,
                        ContentIdea.title == topic.title.strip()[:300],
                        ContentIdea.status == "active").first())
    if existing is not None:
        return wave4.idea_public(existing), True
    row = wave4.create_idea(
        db, user_id=agent.user_id, title=topic.title.strip()[:300],
        body="", source_type="rss" if topic.url else "text",
        source_url=topic.url, tags=[], niche="", agent_id=agent.id)
    return wave4.idea_public(row), False


@router.post("/{topic_id}/save-idea")
def topic_to_idea(topic_id: int, agent_id: int | None = None,
                  db: Session = Depends(get_db)) -> dict:
    topic, agent = _owned_topic(db, topic_id, agent_id)
    idea, duplicate = _save_topic_as_idea(db, topic, agent)
    return {"ok": True, "idea": idea, "duplicate": duplicate, "href": "/ideas"}


@router.post("/bulk-save-ideas")
def bulk_topics_to_ideas(payload: BulkTopicIdsRequest,
                         db: Session = Depends(get_db)) -> dict:
    agent = db.get(Agent, payload.agent_id)
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    ids = list(dict.fromkeys(int(i) for i in payload.topic_ids if int(i) > 0))[:100]
    results, saved, duplicates = [], 0, 0
    for topic_id in ids:
        topic = (db.query(Topic)
                 .filter(Topic.id == topic_id,
                         Topic.agent_id == payload.agent_id).first())
        if topic is None:
            results.append({"topic_id": topic_id, "ok": False,
                            "error": "Topic not found for this agent"})
            continue
        idea, duplicate = _save_topic_as_idea(db, topic, agent)
        duplicates += int(duplicate)
        saved += int(not duplicate)
        results.append({"topic_id": topic_id, "ok": True,
                        "idea_id": idea["id"], "duplicate": duplicate})
    failed = sum(1 for r in results if not r["ok"])
    return {"ok": failed == 0, "saved": saved, "duplicates": duplicates,
            "failed": failed, "results": results, "href": "/ideas"}


@router.post("/{topic_id}/status")
def set_topic_status(topic_id: int, payload: TopicStatusRequest,
                     db: Session = Depends(get_db)) -> dict:
    """Skip a topic (picker ignores it) or restore it to new."""
    if payload.status not in ("new", "skipped"):
        raise HTTPException(status_code=400,
                            detail="status must be new or skipped")
    topic, _agent = _owned_topic(db, topic_id, payload.agent_id)
    if topic.status == "claimed":
        raise HTTPException(status_code=409,
                            detail="That topic is being used right now — try again shortly")
    topic.status = payload.status
    topic.claimed_at = None
    db.commit()
    return {"ok": True, "topic_id": topic.id, "status": topic.status}
