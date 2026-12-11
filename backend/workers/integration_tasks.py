"""Celery tasks for Phase 2 integrations (discovery + trends).

Queue: "content". Discovery crawls are capped (max 10 pages by default) and
run in a worker, never in the request path. Results are returned as the task
result; persisting discovered topics into the topic pipeline is the caller's
job (topics.service), not this task's.
"""
from __future__ import annotations

from backend.integrations import discovery, trends
from backend.workers.celery_app import celery_app


@celery_app.task(name="integrations.crawl_urls")
def crawl_urls_task(urls: list[str], *, max_requests: int = 10) -> dict:
    try:
        pages = discovery.crawl_urls(urls, max_requests=max_requests)
        return {
            "ok": True,
            "pages": [
                {"url": p.url, "text": p.text[:2000]} for p in pages
            ],
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


@celery_app.task(name="integrations.trends")
def trends_task(keywords: list[str]) -> dict:
    try:
        return trends.rising_queries(keywords)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
