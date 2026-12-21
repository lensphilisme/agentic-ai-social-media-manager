"""Comment-keyword automation plumbing (P2).

CRUD + live-keyword lookup for :class:`backend.models.keyword_action.KeywordAction`,
plus the readiness gate for the actual auto-reply send.

What this module does NOT do: send anything. ``attempt_keyword_reply``
checks the existing engagement/permissions model first — the influencer
must have auto-reply enabled AND a selected Facebook/Instagram Page with
an access token — and raises :class:`RuntimeError` with the exact missing
piece when it does not. Even when those pass, no live platform DM sender
is wired in this build, so it still fails loudly instead of pretending
a reply went out. Documented requirements for a real send:

1. Business or Creator Instagram account connected to a Facebook Page.
2. Instagram settings: Messages -> "Allow access to messages" ON.
3. The Page access token stored on the Page row (``pages.access_token``).
4. ``agent.auto_reply_enabled`` True (the existing engagement flag).
5. A live Facebook/Instagram DM sender (not built yet — the existing
   comment pipeline only reads/classifies comments; see
   ``backend/engagement/comment_intelligence/pipeline.py``).
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from backend.models.agent import Agent
from backend.models.keyword_action import KeywordAction
from backend.models.page import Page
from backend.orchestrator.carousel_hooks import normalize_keyword

# Only action that exists today; anything else would save a mapping the
# DM pipeline silently treats as dm_guide (or ignores) — reject it.
KEYWORD_ACTIONS = ("dm_guide",)
# judge_dm blocks DM text over 1000 chars / with >1 link, and an empty
# DM can never send. Saving such a mapping used to succeed and then
# fail on every matching comment; validate at save time instead.
MAX_DM_TEXT = 1000
MAX_REPLY_TEXT = 1000


def _validate_texts(*, action: str, reply_text: str, dm_text: str) -> None:
    import re

    if action not in KEYWORD_ACTIONS:
        raise ValueError(
            f"Unknown keyword action {action!r} — only "
            f"{', '.join(KEYWORD_ACTIONS)} is supported")
    if len(dm_text.strip()) > MAX_DM_TEXT:
        raise ValueError(
            f"DM text is {len(dm_text.strip())} characters; the limit "
            f"is {MAX_DM_TEXT} (longer DMs are blocked by the safety check)")
    if len(re.findall(r"https?://|www\.", dm_text, re.IGNORECASE)) > 1:
        raise ValueError(
            "DM text contains more than one link — keep one link; "
            "extra links are blocked as spam-like")
    if len((reply_text or "").strip()) > MAX_REPLY_TEXT:
        raise ValueError(
            f"Public reply text is over {MAX_REPLY_TEXT} characters")


def keyword_action_to_dict(row: KeywordAction) -> dict:
    return {
        "id": row.id,
        "agent_id": row.agent_id,
        "keyword": row.keyword,
        "action": row.action,
        "reply_text": row.reply_text,
        "dm_text": row.dm_text,
        "post_id": row.post_id,
        "active": bool(row.active),
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def create_keyword_action(
    db: Session,
    *,
    agent_id: int,
    keyword: str,
    reply_text: str = "Sent! Check your DMs.",
    dm_text: str = "",
    action: str = "dm_guide",
    post_id: int | None = None,
) -> KeywordAction:
    """Create (or reactivate) a keyword mapping for an influencer."""
    word = normalize_keyword(keyword)
    _validate_texts(action=action, reply_text=reply_text, dm_text=dm_text)
    # Wave 92: legacy duplicate rows made one_or_none() raise
    # MultipleResultsFound on re-save; take the oldest deterministically.
    existing = (
        db.query(KeywordAction)
        .filter(KeywordAction.agent_id == agent_id)
        .filter(KeywordAction.keyword == word)
        .filter(KeywordAction.post_id == post_id)
        .order_by(KeywordAction.id.asc())
        .first()
    )
    if existing is not None:
        existing.action = action
        # Wave 30: re-saving a keyword with blank fields (the create
        # defaults) used to wipe the saved DM/reply text. Blank means
        # "keep what is saved"; clearing text is an explicit update.
        # The create default is also the API schema default, so it
        # cannot mean "overwrite with the default" on a re-save.
        if (reply_text or "").strip() and reply_text.strip() != "Sent! Check your DMs.":
            existing.reply_text = reply_text.strip()
        if (dm_text or "").strip():
            existing.dm_text = dm_text.strip()
        # Reactivate only when a DM can actually be sent (same rule
        # update_keyword_action enforces): a keyword with no DM text
        # must not report itself live.
        existing.active = bool((existing.dm_text or "").strip())
        db.commit()
        db.refresh(existing)
        return existing
    row = KeywordAction(
        agent_id=agent_id, keyword=word, action=action,
        reply_text=(reply_text or "").strip(),
        dm_text=(dm_text or "").strip(), post_id=post_id,
        # Wave 92: created active with empty DM text, so live_keywords
        # advertised a keyword whose every match would be blocked.
        # It starts paused until DM text is saved (update then allows
        # activation), matching the update-side guard.
        active=bool((dm_text or "").strip()),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_keyword_actions(db: Session, *, agent_id: int, active_only: bool = False) -> list[KeywordAction]:
    q = db.query(KeywordAction).filter(KeywordAction.agent_id == agent_id)
    if active_only:
        q = q.filter(KeywordAction.active.is_(True))
    return q.order_by(KeywordAction.id.asc()).all()


def get_keyword_action(db: Session, *, action_id: int, agent_id: int) -> KeywordAction | None:
    return (
        db.query(KeywordAction)
        .filter(KeywordAction.id == action_id)
        .filter(KeywordAction.agent_id == agent_id)
        .one_or_none()
    )


def update_keyword_action(db: Session, *, row: KeywordAction, **fields) -> KeywordAction:
    # Validate only what this update changes: a legacy row with empty
    # DM text must still be pausable, but an update may not set text
    # the DM judge would block on every comment.
    _validate_texts(
        action=str(fields.get("action") or row.action),
        reply_text=fields.get("reply_text") or "",
        dm_text=fields.get("dm_text") or "",
    )
    if fields.get("dm_text") is not None and not str(fields["dm_text"]).strip() \
            and bool(fields.get("active", row.active)):
        raise ValueError(
            "DM text cannot be cleared while the keyword is active — "
            "pause it first, or save the new DM text")
    if fields.get("active") and not (row.dm_text or "").strip() \
            and not str(fields.get("dm_text") or "").strip():
        raise ValueError(
            "This keyword has no DM text yet — add the message before "
            "activating it, or every match would be blocked")
    if "reply_text" in fields and fields["reply_text"] is not None:
        row.reply_text = str(fields["reply_text"]).strip()
    if "dm_text" in fields and fields["dm_text"] is not None:
        row.dm_text = str(fields["dm_text"]).strip()
    if "action" in fields and fields["action"] is not None:
        row.action = str(fields["action"]).strip()
    if "active" in fields and fields["active"] is not None:
        row.active = bool(fields["active"])
    if "post_id" in fields:
        row.post_id = fields["post_id"]
    db.commit()
    db.refresh(row)
    return row


def live_keywords(agent_id: int, db: Session | None = None) -> list[str]:
    """Keywords currently live for an influencer (active mappings).

    ``db`` may be passed by callers that already hold a session (tests,
    the orchestrator engage step); otherwise a session is opened here.
    """
    if db is not None:
        rows = list_keyword_actions(db, agent_id=agent_id, active_only=True)
        # Post-specific + global rows for one keyword are one live
        # keyword, and a legacy active row with no DM text is not live.
        out: list[str] = []
        for r in rows:
            if (r.dm_text or "").strip() and r.keyword not in out:
                out.append(r.keyword)
        return out
    from backend.db.session import SessionLocal

    with SessionLocal() as session:
        return live_keywords(agent_id, db=session)


def check_keyword_reply_ready(db: Session, *, agent: Agent) -> tuple[bool, str]:
    """Is comment-to-DM actually sendable for this influencer?

    Delegates to the real capability check in
    ``backend/engagement/dm_automation.py``: DM automation must be ON
    (default OFF) and the Page token must verifiably carry a messaging
    permission. Today Facebook Login does not request one, so this
    normally returns False with that exact reason — never a fake ready.
    """
    if not getattr(agent, "dm_automation_enabled", False):
        return False, (
            "DM automation is OFF for this influencer (default) — turn it "
            "on in Growth -> DM automation before keyword DMs can send"
        )
    pages = list(getattr(agent, "pages", None) or [])
    if not pages and getattr(agent, "page_id", None):
        page = db.get(Page, agent.page_id)
        pages = [page] if page else []
    usable = [
        p for p in pages
        if (p.platform or "").lower() in ("facebook", "instagram")
        and (p.access_token or "").strip()
    ]
    if not usable:
        return False, (
            "no selected Facebook/Instagram Page with an access token — "
            "connect a Business/Creator account to a Facebook Page first"
        )
    from backend.engagement.dm_automation import check_capability

    cap = check_capability(usable[0])
    return bool(cap.get("capable")), str(cap.get("reason") or "")


def attempt_keyword_reply(
    db: Session, *, agent: Agent, keyword: str, commenter: str = ""
) -> dict:
    """Attempt a keyword auto-reply — fails loudly, never pretends.

    Looks up the live mapping, checks readiness, and raises
    RuntimeError unless a real send happened. In this build no live
    send exists, so the raise is the correct behaviour: callers (and
    the engage step) must treat a raised error as "not replied".
    """
    word = normalize_keyword(keyword)
    # Wave 92: a post-specific row plus a global row for the same
    # keyword crashed one_or_none() with MultipleResultsFound instead
    # of the honest not-sendable error. Prefer post-specific, then
    # oldest — same precedence as dm_automation.match_keyword_action.
    row = (
        db.query(KeywordAction)
        .filter(KeywordAction.agent_id == agent.id)
        .filter(KeywordAction.keyword == word)
        .filter(KeywordAction.active.is_(True))
        .order_by(KeywordAction.post_id.is_(None).asc(),
                  KeywordAction.id.asc())
        .first()
    )
    if row is None:
        raise RuntimeError(f"No live keyword action for {word!r} on agent {agent.id}")
    ready, reason = check_keyword_reply_ready(db, agent=agent)
    raise RuntimeError(
        f"Keyword auto-reply not sendable from here: {reason} "
        f"(keyword {word!r}, commenter {commenter or 'unknown'} — no reply was sent; "
        "real sends run through backend.engagement.dm_automation.attempt_dm_for_comment)"
    )


__all__ = [
    "keyword_action_to_dict", "create_keyword_action", "list_keyword_actions",
    "get_keyword_action", "update_keyword_action", "live_keywords",
    "check_keyword_reply_ready", "attempt_keyword_reply",
]
