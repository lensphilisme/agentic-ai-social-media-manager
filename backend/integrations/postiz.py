"""Postiz sidecar client — HTTP ONLY. AGPL-3.0: never import or copy its code.

Postiz (vendor/postiz-app) runs as a separate service (see
docker-compose.postiz.yml + POSTIZ.md). This module is a thin HTTP client
for its public API (`/public/v1`): schedule/publish a post, list posts,
upload media. It is DISABLED unless POSTIZ_ENABLED=true AND a base URL +
API key are configured. No new platform is enabled by default.
"""
from __future__ import annotations

import httpx

from config.settings import settings


def _config() -> tuple[str, str]:
    if not settings.postiz_enabled:
        raise RuntimeError(
            "Postiz is disabled: set POSTIZ_ENABLED=true, POSTIZ_BASE_URL "
            "(e.g. http://127.0.0.1:4007) and POSTIZ_API_KEY to use the sidecar."
        )
    if not settings.postiz_base_url or not settings.postiz_api_key:
        raise RuntimeError(
            "Postiz is not configured: set POSTIZ_BASE_URL and POSTIZ_API_KEY."
        )
    return settings.postiz_base_url.rstrip("/"), settings.postiz_api_key


def _headers(api_key: str) -> dict[str, str]:
    # Postiz reads the raw API key from the Authorization header (not Bearer).
    return {"Authorization": api_key, "Content-Type": "application/json"}


def schedule_post(
    *,
    integration_id: str,
    value: list[dict],
    date: str | None = None,
    draft: bool = False,
) -> dict:
    """Create (schedule or publish-now) a post via the Postiz sidecar.

    ``value`` is Postiz's per-integration post payload (see POSTIZ.md for the
    shape — confirm against the running instance's Swagger docs). Omit
    ``date`` to publish immediately; otherwise ``date`` is an ISO timestamp.
    """
    base, api_key = _config()
    body: dict = {
        "posts": [{"integration": {"id": integration_id}, "value": value}],
        "type": "draft" if draft else "post",
    }
    if date:
        body["date"] = date
    try:
        resp = httpx.post(
            f"{base}/api/public/v1/posts", json=body, headers=_headers(api_key),
            timeout=30,
        )
    except Exception as exc:
        raise RuntimeError(f"Postiz sidecar unreachable at {base}: {exc}") from exc
    if resp.status_code not in (200, 201):
        raise RuntimeError(
            f"Postiz schedule failed ({resp.status_code}): {resp.text[:500]}"
        )
    return {"ok": True, "platform": "postiz-sidecar", "response": resp.json()}


def list_posts() -> dict:
    base, api_key = _config()
    try:
        resp = httpx.get(
            f"{base}/api/public/v1/posts", headers=_headers(api_key), timeout=30
        )
    except Exception as exc:
        raise RuntimeError(f"Postiz sidecar unreachable at {base}: {exc}") from exc
    if resp.status_code != 200:
        raise RuntimeError(
            f"Postiz list failed ({resp.status_code}): {resp.text[:500]}"
        )
    return {"ok": True, "posts": resp.json()}


def is_connected() -> dict:
    base, api_key = _config()
    try:
        resp = httpx.get(
            f"{base}/api/public/v1/is-connected",
            headers=_headers(api_key), timeout=15,
        )
    except Exception as exc:
        raise RuntimeError(f"Postiz sidecar unreachable at {base}: {exc}") from exc
    if resp.status_code != 200:
        raise RuntimeError(
            f"Postiz is-connected check failed ({resp.status_code}): {resp.text[:300]}"
        )
    return {"ok": True, "connected": resp.json()}
