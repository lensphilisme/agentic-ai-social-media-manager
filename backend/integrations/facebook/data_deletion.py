"""Meta data-deletion callback: signed_request verification + deletion.

Meta POSTs ``signed_request=<signature>.<payload>`` (form-encoded) to the
callback URL registered in the app dashboard when a person removes the app
and asks for their data to be deleted. Both parts are base64url without
padding; the signature is HMAC-SHA256 of the *encoded payload string* keyed
with the app secret, and the payload JSON carries
``{"algorithm": "HMAC-SHA256", "issued_at": ..., "user_id": "<app-scoped
id>"}``. We answer ``{"url": <status URL>, "confirmation_code": <code>}``.

What deletion means here (deliberately scoped, and stated on /data-deletion
and /privacy): every Facebook Page connection made by that app-scoped user
id — in whichever app account(s) connected it — is disconnected and the
data obtained from Meta for those Pages is deleted:

- stored Page access token, linked Instagram id/username, and the stored
  app-scoped Facebook user id itself are cleared;
- comments, post analytics, and Page metrics fetched from Meta for those
  Pages are deleted, and Meta platform ids on posts are cleared;
- agents feeding those Pages are paused and queued/scheduled posts for
  them are cancelled, so nothing can publish after deletion;
- parked (not yet connected) Facebook Login discoveries for the person
  are dropped from memory.

Kept: the app account itself, agent/influencer configuration, and content
the user created in the app (posts/drafts/media) — that is the account
holder's own data, removable via account deletion (Option B on
/data-deletion). Content already published to Facebook/Instagram stays on
Meta's platforms. A Page row remains as a disconnected shell (posts/agents
reference it), exactly like the in-app Disconnect.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from config.settings import settings

MAX_SIGNED_REQUEST_BYTES = 8192

# Replay defence (Wave 8, owner decision — see docs/OPERATOR_RUNBOOK.md §6).
#
# A captured signed_request is a bearer credential for "delete this
# person's Facebook connection": without a freshness bound it could be
# replayed months later, after the person reconnected, and would
# disconnect them again. Two layers, deliberately Meta-retry tolerant:
#
# 1. Freshness window on issued_at: at most 7 days old, at most 5 minutes
#    in the future (clock skew). 7 days is far wider than a typical
#    webhook window (minutes) because the cost asymmetry runs the other
#    way here: Meta retries callbacks that fail, and this backend has
#    real multi-day outage modes (free-tier pause/spin-down, deploys), so
#    a tight window risks rejecting a genuine deletion request outright
#    and retaining data the person asked to delete. The wide window is
#    safe only because of layer 2.
# 2. Idempotency: a request is keyed by hash(user_id, issued_at) with a
#    unique column. An exact replay (Meta retry, or a captured copy)
#    inside the window returns the ORIGINAL confirmation code and
#    deletes/counts nothing again — so even a replay after the person
#    reconnected cannot disconnect the new connection. A genuinely new
#    request from Meta carries a new issued_at, gets a new key, and
#    deletes normally.
#
# Tradeoff accepted: a first delivery that arrives >7 days after
# issued_at is rejected (400) even if genuine, and a replay >7 days
# after the original is likewise rejected rather than re-answering with
# the old code (the deletion itself already completed; the status URL
# from the first response keeps working). The person can re-request
# deletion in Facebook settings or by email (Option B on
# /data-deletion). Tighten MAX_AGE only if Meta's retry horizon and our
# worst outage are both known to be shorter.
MAX_SIGNED_REQUEST_AGE_SECONDS = 7 * 24 * 60 * 60
MAX_FUTURE_SKEW_SECONDS = 5 * 60


class InvalidSignedRequest(ValueError):
    """Malformed, wrongly signed, or missing the fields Meta must send."""


def _app_secret() -> str:
    return (getattr(settings, "meta_app_secret", None) or "").strip()


def _b64url_decode(value: str) -> bytes:
    # Meta omits padding; reject characters outside the base64url alphabet
    # rather than letting the decoder silently skip them.
    if not value or any(c not in
                         "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
                         for c in value):
        raise InvalidSignedRequest("invalid signed_request")
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


@dataclass(frozen=True)
class ParsedSignedRequest:
    facebook_user_id: str
    issued_at: int
    # Hash of (user_id, issued_at): identifies this one deletion-request
    # event for idempotent replay handling without storing the raw id.
    request_key_hash: str


def parse_signed_request_detailed(
    signed_request: str, *, now: float | None = None
) -> ParsedSignedRequest:
    """Verify a Meta signed_request: HMAC, then issued_at freshness.

    Raises InvalidSignedRequest on any problem (one generic message: the
    response must not reveal which check failed) and RuntimeError when the
    app secret is not configured at all. ``now`` (epoch seconds) is
    injectable for tests; production uses the wall clock.
    """
    secret = _app_secret()
    if not secret:
        raise RuntimeError("Meta app secret is not configured")
    if (
        not isinstance(signed_request, str)
        or not signed_request
        or len(signed_request.encode("utf-8", "ignore")) > MAX_SIGNED_REQUEST_BYTES
    ):
        raise InvalidSignedRequest("invalid signed_request")
    try:
        encoded_signature, encoded_payload = signed_request.split(".", 1)
        signature = _b64url_decode(encoded_signature)
        payload_raw = _b64url_decode(encoded_payload)
    except (ValueError, TypeError):
        raise InvalidSignedRequest("invalid signed_request") from None
    expected = hmac.new(
        secret.encode("utf-8"), encoded_payload.encode("ascii"), hashlib.sha256
    ).digest()
    if not hmac.compare_digest(signature, expected):
        raise InvalidSignedRequest("invalid signed_request")
    try:
        payload = json.loads(payload_raw)
    except (ValueError, UnicodeDecodeError):
        raise InvalidSignedRequest("invalid signed_request") from None
    if not isinstance(payload, dict) or payload.get("algorithm") != "HMAC-SHA256":
        raise InvalidSignedRequest("invalid signed_request")
    raw_user_id = payload.get("user_id")
    user_id = str(raw_user_id).strip() if raw_user_id is not None else ""
    # App-scoped ids are numeric strings; anything else is not a request we
    # can (or should) map to a stored connection.
    if not user_id.isdigit() or len(user_id) > 32:
        raise InvalidSignedRequest("invalid signed_request")
    # issued_at is required and must be epoch seconds (Meta's format).
    # bool is an int subclass — reject it and every non-int explicitly so
    # a string/float timestamp cannot smuggle past the freshness check.
    issued_at = payload.get("issued_at")
    if not isinstance(issued_at, int) or isinstance(issued_at, bool):
        raise InvalidSignedRequest("invalid signed_request")
    current = time.time() if now is None else now
    age = current - issued_at
    if age > MAX_SIGNED_REQUEST_AGE_SECONDS or age < -MAX_FUTURE_SKEW_SECONDS:
        # Stale (possible replay of a captured request) or future-dated
        # beyond clock skew. Same generic error as every other failure.
        raise InvalidSignedRequest("invalid signed_request")
    return ParsedSignedRequest(
        facebook_user_id=user_id,
        issued_at=issued_at,
        request_key_hash=hashlib.sha256(
            f"{user_id}:{issued_at}".encode("utf-8")
        ).hexdigest(),
    )


def parse_signed_request(signed_request: str, *, now: float | None = None) -> str:
    """Verify a Meta signed_request and return its app-scoped user id."""
    return parse_signed_request_detailed(signed_request, now=now).facebook_user_id


def delete_facebook_user_data(db: Session, facebook_user_id: str) -> dict:
    """Delete the Meta connection data for one app-scoped Facebook user id.

    Runs in the caller's transaction (caller commits). Idempotent: a repeat
    request finds no connected Pages and reports zeroes. Returns counts
    only — never ids or content.
    """
    from backend.models.agent import Agent
    from backend.models.agent_page import agent_pages
    from backend.models.analytics import Analytics
    from backend.models.comment import Comment
    from backend.models.operations import SecurityEvent
    from backend.models.page import Page
    from backend.models.page_metric import PageMetric
    from backend.models.post import Post

    pages = (
        db.query(Page)
        .filter(Page.platform == "facebook", Page.facebook_user_id == facebook_user_id)
        .all()
    )
    counts = {
        "pages_disconnected": 0,
        "agents_paused": 0,
        "posts_cancelled": 0,
        "comments_deleted": 0,
        "analytics_deleted": 0,
        "page_metrics_deleted": 0,
    }
    if not pages:
        return counts

    page_ids = [page.id for page in pages]
    owner_ids = sorted({page.user_id for page in pages})
    post_ids = [
        row[0] for row in db.query(Post.id).filter(Post.page_id.in_(page_ids)).all()
    ]

    if post_ids:
        counts["comments_deleted"] = int(
            db.query(Comment)
            .filter(Comment.post_id.in_(post_ids))
            .delete(synchronize_session=False)
            or 0
        )
        counts["analytics_deleted"] = int(
            db.query(Analytics)
            .filter(Analytics.post_id.in_(post_ids))
            .delete(synchronize_session=False)
            or 0
        )
        # Meta platform ids / engagement fetched from Meta go too; the
        # user's own post content stays with their account.
        db.query(Post).filter(Post.id.in_(post_ids)).update(
            {
                Post.platform_post_id: None,
                Post.instagram_media_id: None,
                Post.instagram_status: None,
                Post.engagement_score: 0.0,
                Post.engagement_points: 0,
            },
            synchronize_session=False,
        )
    counts["page_metrics_deleted"] = int(
        db.query(PageMetric)
        .filter(PageMetric.page_id.in_(page_ids))
        .delete(synchronize_session=False)
        or 0
    )
    counts["posts_cancelled"] = int(
        db.query(Post)
        .filter(Post.page_id.in_(page_ids), Post.post_status.in_(["queued", "scheduled"]))
        .update(
            {
                Post.post_status: "canceled",
                Post.approved: False,
                Post.error_message: "Facebook connection deleted; post cancelled.",
            },
            synchronize_session=False,
        )
        or 0
    )

    agent_ids = {
        row[0] for row in db.query(Agent.id).filter(Agent.page_id.in_(page_ids)).all()
    } | {
        row[0]
        for row in db.query(agent_pages.c.agent_id)
        .filter(agent_pages.c.page_id.in_(page_ids))
        .all()
    }
    if agent_ids:
        counts["agents_paused"] = int(
            db.query(Agent)
            .filter(Agent.id.in_(agent_ids), Agent.status == "active")
            .update({Agent.status: "paused"}, synchronize_session="fetch")
            or 0
        )

    now = datetime.now(timezone.utc)
    for page in pages:
        page.access_token = ""
        page.instagram_id = None
        page.instagram_username = None
        page.facebook_user_id = None
        page.credential_issue_at = now
    counts["pages_disconnected"] = len(pages)

    for owner_id in owner_ids:
        # Per-owner count only: the same Facebook person may have
        # connected Pages in other app accounts, and one owner's audit
        # row must not reveal how many Pages were deleted elsewhere.
        own_pages = sum(1 for page in pages if page.user_id == owner_id)
        db.add(
            SecurityEvent(
                user_id=owner_id,
                event_type="facebook_data_deleted",
                detail=f"pages={own_pages} actor=meta_data_deletion",
            )
        )
    db.flush()
    return counts


def record_deletion_request(
    db: Session,
    facebook_user_id: str,
    counts: dict,
    request_key_hash: str | None = None,
) -> str:
    """Persist the confirmation-code record (hashes only) and return the
    code. Caller commits."""
    from backend.models.data_deletion import DataDeletionRequest

    confirmation_code = secrets.token_urlsafe(24)
    db.add(
        DataDeletionRequest(
            confirmation_code=confirmation_code,
            facebook_user_id_hash=hashlib.sha256(
                facebook_user_id.encode("utf-8")
            ).hexdigest(),
            request_key_hash=request_key_hash,
            status="completed",
            detail=dict(counts),
            completed_at=datetime.now(timezone.utc),
        )
    )
    db.flush()
    return confirmation_code


def _existing_confirmation_code(db: Session, request_key_hash: str) -> str | None:
    from backend.models.data_deletion import DataDeletionRequest

    row = (
        db.query(DataDeletionRequest.confirmation_code)
        .filter(DataDeletionRequest.request_key_hash == request_key_hash)
        .one_or_none()
    )
    return row[0] if row else None


def process_deletion_request(
    db: Session, parsed: ParsedSignedRequest
) -> tuple[str, bool]:
    """Delete + record, idempotently. Returns (confirmation_code, replayed).

    An exact replay of an already-processed request (same user_id +
    issued_at) returns the original code with ``replayed=True`` and
    deletes/counts/records nothing again. Caller commits; on a
    concurrent duplicate the unique request-key constraint decides the
    winner and the loser re-reads the winner's code instead of erroring
    (Meta would otherwise retry a request that already succeeded).
    """
    existing = _existing_confirmation_code(db, parsed.request_key_hash)
    if existing is not None:
        return existing, True
    try:
        counts = delete_facebook_user_data(db, parsed.facebook_user_id)
        code = record_deletion_request(
            db, parsed.facebook_user_id, counts, parsed.request_key_hash
        )
    except IntegrityError:
        # Lost a race with a concurrent delivery of the same request:
        # our deletion rolled back with the insert, the winner's stands.
        db.rollback()
        existing = _existing_confirmation_code(db, parsed.request_key_hash)
        if existing is None:
            raise
        return existing, True
    return code, False
