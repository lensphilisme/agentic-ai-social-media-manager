"""Instagram media insights — real code path, honest about the gate.

Reading insights for a cross-posted Instagram media object is
``GET /{ig-media-id}/insights?metric=reach,likes,comments,shares,saved``
with the Page access token, and it requires the
``instagram_manage_insights`` permission. Facebook Login does NOT request
that permission today (scopes in ``backend/integrations/facebook/oauth.py``:
pages_show_list, pages_read_engagement, pages_manage_posts,
pages_manage_engagement, instagram_basic, instagram_content_publish), and
it needs Meta App Review before non-test users can grant it
(see docs/META_APP_REVIEW.md).

Until a Page token actually carries that permission every Instagram
number is UNMEASURED and must be labelled that way — never shown as zero
engagement. ``check_capability`` verifies the permission live via
``GET /me/permissions`` (never assumed, same contract as comment-to-DM
in backend/engagement/dm_automation.py) and ``fetch_media_insights`` is
the real fetch, unit-tested with a mocked Graph transport. Wave 6 added
the store (``instagram_metrics``, nullable metric columns) and the
collector hook (``collector.collect_instagram_metrics``): snapshots are
persisted only after a capability check passes and a fetch succeeds, so
surfaces report real numbers only for posts with a stored snapshot and
keep the unmeasured block otherwise.
"""
from __future__ import annotations

import requests

from backend.integrations.facebook.graph import graph_version
from backend.security.crypto import decrypt_token

PERMISSION = "instagram_manage_insights"

UNMEASURED_REASON = (
    "Instagram engagement is not measured yet: reading Instagram insights "
    "needs the 'instagram_manage_insights' permission, which Facebook "
    "Login does not request today and which requires Meta App Review. "
    "Cross-posted Instagram posts are counted, but no Instagram likes, "
    "comments or reach are shown — nothing here is estimated."
)

# Metrics valid for feed media insights; a metric Meta does not return is
# reported as None (unmeasured), never as 0.
METRICS = ("reach", "likes", "comments", "shares", "saved")


def _graph_url(path: str) -> str:
    return f"https://graph.facebook.com/{graph_version()}/{path.lstrip('/')}"


def _get(transport, path: str, params: dict):
    fn = transport or (lambda method, u, **kw: requests.request(method, u, timeout=30, **kw))
    resp = fn("GET", _graph_url(path), params=params)
    try:
        data = resp.json()
    except Exception:
        data = {}
    return resp.status_code, data if isinstance(data, dict) else {}


def check_capability(page, *, transport=None) -> dict:
    """Can this Page token read Instagram insights? Verified, never assumed."""
    if not getattr(page, "instagram_id", None):
        return {"capable": False, "permission": PERMISSION,
                "reason": "No Instagram professional account is linked to this Page."}
    if not (getattr(page, "access_token", "") or "").strip():
        return {"capable": False, "permission": PERMISSION,
                "reason": "No Page access token stored — reconnect the Page first."}
    try:
        token = decrypt_token(page.access_token)
    except Exception:
        return {"capable": False, "permission": PERMISSION,
                "reason": "Stored Page token cannot be read on this server "
                          "(encryption key missing/rotated). Instagram stays unmeasured."}
    try:
        status, data = _get(transport, "me/permissions", {"access_token": token})
    except Exception:
        return {"capable": False, "permission": PERMISSION,
                "reason": "Could not verify the Instagram insights permission "
                          "with Meta (network/API error). Instagram stays unmeasured."}
    granted = {str(d.get("permission")) for d in (data.get("data") or [])
               if isinstance(d, dict) and d.get("status") == "granted"} \
        if status < 400 else set()
    if PERMISSION in granted:
        return {"capable": True, "permission": PERMISSION,
                "reason": f"Page token carries '{PERMISSION}'."}
    return {"capable": False, "permission": PERMISSION, "reason": UNMEASURED_REASON}


def fetch_media_insights(page, media_id: str, *, transport=None) -> dict:
    """One official insights fetch for one Instagram media object.

    Returns {metric: int|None for METRICS, "measured": True}. A metric
    Meta omits stays None. Raises RuntimeError (Graph code only, never a
    payload/token) when Meta rejects the call — e.g. permission missing.
    """
    token = decrypt_token(page.access_token)
    status, data = _get(transport, f"{media_id}/insights", {
        "metric": ",".join(METRICS), "access_token": token})
    if status >= 400 or data.get("error"):
        code = ((data.get("error") or {}).get("code")
                if isinstance(data.get("error"), dict) else None)
        raise RuntimeError(
            f"Meta rejected the Instagram insights read (Graph error code {code}). "
            f"It needs the '{PERMISSION}' permission (Meta App Review).")
    out: dict = {metric: None for metric in METRICS}
    for item in data.get("data") or []:
        if not isinstance(item, dict) or item.get("name") not in out:
            continue
        values = item.get("values")
        first = values[0] if isinstance(values, list) and values else None
        value = first.get("value") if isinstance(first, dict) else None
        if type(value) is int and value >= 0:
            out[item["name"]] = value
    out["measured"] = True
    return out


def measurement_status(*, crossposted: int) -> dict:
    """The honest Instagram block for analytics surfaces today.

    ``crossposted`` is a real count of posts with a published Instagram
    counterpart; engagement itself is unmeasured (see module docstring),
    so there are deliberately no numeric engagement fields to misread.
    """
    return {"posts_crossposted": int(crossposted), "posts_measured": 0,
            "measured": False, "permission_needed": PERMISSION,
            "reason": UNMEASURED_REASON}


def summarize_snapshots(*, crossposted: int, latest_rows: list) -> dict:
    """Instagram block from stored snapshots (latest row per post).

    No rows -> the exact unmeasured block (no numeric engagement fields).
    With rows, totals sum ONLY the posts where Meta returned that metric;
    a metric no measured post returned stays None, never 0, and
    ``totals_measured_posts`` says how many posts each total covers.
    """
    rows = list(latest_rows or [])
    if not rows:
        return measurement_status(crossposted=crossposted)
    totals: dict = {}
    covered: dict = {}
    for metric in METRICS:
        # Wave 86: stored legacy rows can hold negative/bool values
        # (fetch_media_insights rejects them, imports may not); they
        # are not measurements and must not drag a total or inflate
        # its covered-post count. type() excludes bool.
        values = [getattr(r, metric) for r in rows
                  if type(getattr(r, metric, None)) is int
                  and getattr(r, metric) >= 0]
        totals[metric] = sum(values) if values else None
        covered[metric] = len(values)
    from datetime import timezone as _tz
    stamps = [getattr(r, "timestamp", None) for r in rows]
    stamps = [(t.replace(tzinfo=_tz.utc) if t.tzinfo is None else t)
              for t in stamps if t is not None]
    measured = len(rows)
    return {
        "posts_crossposted": int(crossposted),
        "posts_measured": measured,
        "measured": True,
        # Still needed for the unmeasured remainder, if any.
        "permission_needed": PERMISSION if measured < int(crossposted) else None,
        "totals": totals,
        "totals_measured_posts": covered,
        "latest_measured_at": max(stamps).isoformat() if stamps else None,
        "reason": (
            f"Instagram engagement measured for {measured} of "
            f"{int(crossposted)} cross-posted post(s) via the "
            f"'{PERMISSION}' permission; totals cover only the posts "
            "Meta returned each metric for."
            if measured < int(crossposted) else
            f"Instagram engagement measured for all {measured} "
            f"cross-posted post(s) via the '{PERMISSION}' permission."
        ),
    }
