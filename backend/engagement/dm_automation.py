"""Comment-to-DM keyword automation over the official Meta Graph API.

How a real send works (official APIs only, no scraping/browser tricks):

- Facebook Page: ``POST /{page-id}/messages`` with
  ``recipient={"comment_id": <id>}``, ``message={"text": ...}``,
  ``messaging_type="RESPONSE"`` and the Page access token. Requires the
  ``pages_messaging`` permission.
- Instagram (professional account linked to the Page):
  ``POST /{ig-id}/messages`` with the same recipient shape. Requires
  ``instagram_manage_messages`` (+ ``instagram_basic``) and the account's
  "Allow access to messages" setting ON.

Reality check for THIS app: Facebook Login currently requests
pages_show_list, pages_read_engagement, pages_manage_posts,
pages_manage_engagement, instagram_basic, instagram_content_publish
(``backend/integrations/facebook/oauth.py``) — neither messaging
permission is in that list, and both need Meta App Review before they can
be granted to non-test users. So today the capability check below will
normally report ``blocked`` with that exact reason, the UI shows it, and
NOTHING is sent or faked. The sender code path is real and unit-tested
with a mocked Graph transport; it activates only when a Page token
actually carries the messaging permission (verified live via
``GET /me/permissions`` on the Page token, never assumed).

Safety contract (same bar as comment auto-reply):
- Default OFF per agent (``agents.dm_automation_enabled``), independent
  of ``auto_reply_enabled``.
- Self-judge always applies to the DM text (guardrails, placeholders,
  spam, AI tells; at most one link, since a guide link is the point).
- Every attempt is audited (AgentActionLog) and recorded in
  ``dm_send_attempts``; one attempt per (agent, comment) — no double DMs.
- Hourly cap reuses ``agent.max_replies_per_hour``.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

import requests

from backend.engagement.comment_intelligence.auto_reply import audit
from backend.integrations.facebook.graph import graph_version
from backend.models.feature_stack import DmSendAttempt
from backend.models.keyword_action import KeywordAction
from backend.security.crypto import decrypt_token

FB_PERMISSION = "pages_messaging"
IG_PERMISSION = "instagram_manage_messages"

BLOCKED_REASON = (
    "Messaging permission missing: comment-to-DM needs '{perm}', which "
    "Facebook Login does not request today (scopes: pages_show_list, "
    "pages_read_engagement, pages_manage_posts, pages_manage_engagement, "
    "instagram_basic, instagram_content_publish) and which requires Meta "
    "App Review. Nothing was sent."
)


def judge_dm(text: str, *, guardrails: dict | None = None) -> dict:
    """Self-judge for DM text. Like judge_reply but one link is allowed."""
    from backend.engagement.comment_intelligence.sentiment import classify_comment_full
    from backend.orchestrator.judge import score_draft
    from backend.security.guardrails import validate_post

    body = (text or "").strip()
    reasons: list[str] = []
    if not body:
        return {"passed": False, "score": 0, "reasons": ["DM text is empty"]}
    if len(body) > 1000:
        reasons.append("DM text is over 1000 characters")
    if len(re.findall(r"https?://|www\.", body, re.IGNORECASE)) > 1:
        reasons.append("DM contains more than one link")
    # The one allowed link is the payload, not spam evidence: classify
    # the surrounding text only.
    without_link = re.sub(r"https?://\S+|www\.\S+", "", body, flags=re.IGNORECASE)
    if classify_comment_full(without_link).category == "spam":
        reasons.append("DM looks like spam")
    guardrail_error = validate_post(text=body, guardrails=guardrails or {})
    if guardrail_error:
        reasons.append(str(guardrail_error))
    checks = (score_draft(body, guardrails=guardrails or {}).get("checks") or {})
    if not checks.get("no_placeholders", True) or re.search(r"\{[a-z_]+\}|\[[a-z_ ]+\]", body, re.I):
        reasons.append("DM contains a placeholder")
    if not checks.get("ai_tells_ok", True):
        reasons.append("DM has multiple AI-tell phrases")
    score = max(0, 100 - 34 * len(reasons))
    return {"passed": not reasons, "score": score, "reasons": reasons}


def match_keyword_action(db, *, agent_id: int, comment_text: str,
                         post_id: int | None = None) -> KeywordAction | None:
    """Active keyword mapping whose keyword appears as a whole word."""
    text = f" {(comment_text or '').strip().upper()} "
    rows = (db.query(KeywordAction)
            .filter(KeywordAction.agent_id == agent_id,
                    KeywordAction.active.is_(True))
            .all())
    for row in rows:
        if row.post_id is not None and post_id is not None and row.post_id != post_id:
            continue
        if re.search(rf"(?<![A-Z0-9]){re.escape(row.keyword.upper())}(?![A-Z0-9])", text):
            return row
    return None


def _graph_url(path: str) -> str:
    return f"https://graph.facebook.com/{graph_version()}/{path.lstrip('/')}"


def check_capability(page, *, transport=None) -> dict:
    """Can this Page token actually send DMs? Verified, never assumed.

    ``transport`` is injectable for tests: callable(method, url, **kw)
    returning an object with .status_code and .json().
    """
    platform = (getattr(page, "platform", "") or "").lower()
    if platform not in ("facebook", "instagram"):
        return {"capable": False, "permission": None,
                "reason": f"Platform '{platform or 'unknown'}' has no official DM API here."}
    if not (getattr(page, "access_token", "") or "").strip():
        return {"capable": False, "permission": None,
                "reason": "No Page access token stored — reconnect the Page first."}
    perm = IG_PERMISSION if (platform == "instagram" or getattr(page, "instagram_id", None)) \
        else FB_PERMISSION
    # A Facebook Page token can serve both surfaces; prefer checking both
    # when an IG account is linked, FB otherwise.
    wanted = [IG_PERMISSION, FB_PERMISSION] if getattr(page, "instagram_id", None) else [FB_PERMISSION]
    try:
        token = decrypt_token(page.access_token)
    except Exception:
        return {"capable": False, "permission": perm,
                "reason": "Stored Page token cannot be read on this server "
                          "(encryption key missing/rotated) — reconnect the Page. Nothing was sent."}
    get = transport or (lambda method, url, **kw: requests.request(method, url, timeout=30, **kw))
    try:
        resp = get("GET", _graph_url("me/permissions"),
                   params={"access_token": token})
        data = resp.json() if resp.status_code < 400 else {}
    except Exception:
        return {"capable": False, "permission": perm,
                "reason": "Could not verify messaging permission with Meta "
                          "(network/API error). Nothing was sent."}
    granted = {str(d.get("permission")) for d in (data.get("data") or [])
               if isinstance(d, dict) and d.get("status") == "granted"}
    for candidate in wanted:
        if candidate in granted:
            return {"capable": True, "permission": candidate,
                    "reason": f"Page token carries '{candidate}'."}
    return {"capable": False, "permission": wanted[0],
            "reason": BLOCKED_REASON.format(perm=wanted[0])}


def send_dm(page, *, comment_id: str, text: str, permission: str,
            transport=None) -> str:
    """One official Graph send. Returns platform message id or raises."""
    token = decrypt_token(page.access_token)
    if permission == IG_PERMISSION and getattr(page, "instagram_id", None):
        target = str(page.instagram_id)
    else:
        target = str(page.page_id)
    post = transport or (lambda method, url, **kw: requests.request(method, url, timeout=30, **kw))
    resp = post("POST", _graph_url(f"{target}/messages"), data={
        "recipient": json.dumps({"comment_id": str(comment_id)}),
        "message": json.dumps({"text": text}),
        "messaging_type": "RESPONSE",
        "access_token": token,
    })
    try:
        data = resp.json()
    except Exception:
        data = {}
    if resp.status_code >= 400 or not isinstance(data, dict) or data.get("error"):
        # Never surface Graph payloads/tokens; code only.
        code = ((data.get("error") or {}).get("code") if isinstance(data, dict) else None)
        raise RuntimeError(f"Meta rejected the DM send (Graph error code {code}).")
    return str(data.get("message_id") or data.get("id") or "")


def attempt_dm_for_comment(db, *, agent, page, comment, post_id: int | None = None,
                           transport=None, capability: dict | None = None) -> dict | None:
    """Keyword-comment -> DM attempt. None = no keyword matched (no-op).

    Otherwise returns {status, reason, keyword} with status in
    sent|blocked|failed|skipped. Caller commits.
    """
    action = match_keyword_action(db, agent_id=agent.id,
                                  comment_text=getattr(comment, "content", ""),
                                  post_id=post_id)
    if action is None:
        return None
    platform_comment_id = str(getattr(comment, "comment_id", "") or "")
    existing = (db.query(DmSendAttempt)
                .filter(DmSendAttempt.agent_id == agent.id,
                        DmSendAttempt.platform_comment_id == platform_comment_id)
                .one_or_none())
    if existing is not None and existing.status == "sent":
        return {"status": "skipped", "keyword": action.keyword,
                "reason": "DM already sent for this comment (dedupe)."}

    def record(status: str, reason: str, judge: dict | None = None,
               message_id: str | None = None) -> dict:
        row = existing or DmSendAttempt(
            agent_id=agent.id, platform_comment_id=platform_comment_id)
        row.keyword = action.keyword
        row.status = status
        row.detail = reason[:2000]
        row.judge = judge or {}
        if message_id:
            row.platform_message_id = message_id
        db.add(row)
        audit(db, agent_id=agent.id, action_type=f"dm_{status}", comment=comment,
              detail={"reason": reason, "keyword": action.keyword,
                      "judge_passed": bool((judge or {}).get("passed", True)),
                      "judge_reasons": (judge or {}).get("reasons", [])})
        return {"status": status, "keyword": action.keyword, "reason": reason}

    if not getattr(agent, "dm_automation_enabled", False):
        return record("blocked", "DM automation is OFF for this agent (default).")
    judge = judge_dm(action.dm_text, guardrails=getattr(agent, "guardrails", None) or {})
    if not judge["passed"]:
        return record("blocked", "Self-judge blocked the DM: " + "; ".join(judge["reasons"]), judge)
    hour_ago = datetime.now(timezone.utc) - timedelta(hours=1)
    sent_recent = (db.query(DmSendAttempt)
                   .filter(DmSendAttempt.agent_id == agent.id,
                           DmSendAttempt.status == "sent",
                           DmSendAttempt.created_at >= hour_ago).count())
    if sent_recent >= int(getattr(agent, "max_replies_per_hour", 15) or 0):
        return record("blocked", "Hourly DM cap reached (max_replies_per_hour).", judge)
    cap = capability if capability is not None else check_capability(page, transport=transport)
    if not cap.get("capable"):
        return record("blocked", cap.get("reason") or "Messaging not available.", judge)
    try:
        message_id = send_dm(page, comment_id=platform_comment_id,
                             text=action.dm_text, permission=cap["permission"],
                             transport=transport)
    except Exception as exc:  # noqa: BLE001 - recorded, never raised into pipeline
        return record("failed", str(exc)[:500], judge)
    return record("sent", f"DM sent via {cap['permission']}.", judge, message_id)
