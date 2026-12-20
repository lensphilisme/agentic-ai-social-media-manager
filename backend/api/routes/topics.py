from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from backend.errors import safe_error_message
from backend.validation import unwrap_query_default
from sqlalchemy.orm import Session

from backend.api.schemas.topic import (
    BulkDeleteTopicsRequest,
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
def list_sources(agent_id: int, db: Session = Depends(get_db)) -> list[TopicSourceResponse]:
    rows = db.query(TopicSource).filter(TopicSource.agent_id == agent_id).order_by(TopicSource.id.desc()).all()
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
        return {"ok": True, "inserted": 0}

    inserted = 0
    existing = {t.title for t in db.query(Topic).filter(Topic.agent_id == agent.id).all()}
    for title in topics:
        if title in existing:
            continue
        db.add(Topic(agent_id=agent.id, source_id=None, title=title, url=None, published_at=None, status="new"))
        inserted += 1
    if inserted:
        db.commit()
    return {"ok": True, "inserted": inserted}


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
