from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Any

import requests
from backend.security.http import safe_get

from config.settings import settings


@dataclass(frozen=True)
class FacebookManagedPage:
    page_id: str
    name: str | None
    page_access_token: str | None
    # Instagram professional account linked to the Page, when discovery asked
    # for it (Facebook Login flow) and one is linked.
    instagram_id: str | None = None
    instagram_username: str | None = None


def graph_version() -> str:
    version = (getattr(settings, "facebook_graph_api_version", None) or "v23.0").strip()
    if not version.startswith("v"):
        version = f"v{version}"
    return version


def _graph_base() -> str:
    return f"https://graph.facebook.com/{graph_version()}"


def list_managed_pages(
    *, user_access_token: str, limit: int = 100, include_instagram: bool = False
) -> list[FacebookManagedPage]:
    """
    Discover Facebook Pages a user can manage using a user access token.

    Note: This requires the token to have the right permissions (commonly pages_show_list)
    and for the user to actually have a Page role.

    With include_instagram, each Page also carries its linked Instagram
    professional account (id + username) when one exists; this needs the
    instagram_basic permission on the user token. The manual token flow
    leaves it off and behaves exactly as before.
    """
    if not user_access_token or not user_access_token.strip():
        raise RuntimeError("user_access_token is required")

    url = f"{_graph_base()}/me/accounts"
    fields = "id,name,access_token"
    if include_instagram:
        fields += ",instagram_business_account{id,username}"
    params: dict[str, Any] = {
        "fields": fields,
        "limit": limit,
    }

    pages: list[FacebookManagedPage] = []
    after: str | None = None
    deadline = time.monotonic() + 45
    seen_cursors: set[str] = set()
    from urllib.parse import urlencode
    for _ in range(20):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RuntimeError('Facebook Page discovery timed out. Try again shortly.')
        if after:
            params["after"] = after
        try:
            resp = safe_get(f'{url}?{urlencode(params)}', headers={'Authorization': f'Bearer {user_access_token.strip()}'},
                            allowed_hosts={'graph.facebook.com'}, max_bytes=2 * 1024 * 1024, timeout=remaining)
        except (requests.RequestException, RuntimeError):
            raise RuntimeError('Could not reach Facebook Page discovery. Check the connection and try again.') from None
        try:
            data = resp.json()
        except ValueError:
            raise RuntimeError('Facebook returned an invalid Page discovery response.') from None

        if not isinstance(data, dict) or resp.status_code >= 400 or data.get('error'):
            raise RuntimeError('Facebook rejected Page discovery. Check the user token and Page permissions.')

        for item in data.get("data", []) or []:
            if not isinstance(item, dict) or not str(item.get('id', '')).isdigit():
                continue
            instagram = item.get("instagram_business_account")
            instagram_id = instagram_username = None
            if isinstance(instagram, dict):
                raw_id = instagram.get("id")
                if raw_id is not None and str(raw_id).strip():
                    instagram_id = str(raw_id).strip()[:128]
                raw_username = instagram.get("username")
                if isinstance(raw_username, str) and raw_username.strip():
                    instagram_username = raw_username.strip()[:255]
            name = item.get("name")
            token = item.get("access_token")
            pages.append(
                FacebookManagedPage(
                    page_id=str(item.get("id") or ""),
                    name=name if isinstance(name, str) else None,
                    page_access_token=token if isinstance(token, str) and token else None,
                    instagram_id=instagram_id,
                    instagram_username=instagram_username,
                )
            )

        paging = data.get("paging") or {}
        cursors = paging.get("cursors") or {}
        after = cursors.get("after") if paging.get('next') else None
        if not isinstance(after, str) or not after or after in seen_cursors:
            break
        seen_cursors.add(after)

    # Filter out any malformed entries.
    pages = [p for p in pages if p.page_id]
    return pages



def fetch_app_scoped_user_id(*, user_access_token: str) -> str | None:
    """GET /me?fields=id with a user token: the app-scoped Facebook user id
    for the Meta app that issued the token.

    This id is what Meta's data-deletion callback later sends as
    ``user_id`` in its signed_request, so Facebook Login persists it on each
    connected Page. Returns None on any failure (caller decides whether
    that is fatal); the token is sent as a header, never in the URL.
    """
    if not user_access_token or not user_access_token.strip():
        return None
    try:
        resp = safe_get(
            f"{_graph_base()}/me?fields=id",
            headers={"Authorization": f"Bearer {user_access_token.strip()}"},
            allowed_hosts={"graph.facebook.com"},
            max_bytes=64 * 1024,
            timeout=30,
        )
        data = resp.json()
    except (requests.RequestException, RuntimeError, ValueError):
        return None
    if resp.status_code >= 400 or not isinstance(data, dict) or data.get("error"):
        return None
    raw = data.get("id")
    value = str(raw).strip() if raw is not None else ""
    return value[:128] if value.isdigit() else None
