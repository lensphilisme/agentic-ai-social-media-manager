"""Live Muse gateway: queue broker between the app and Muse.

Pattern adapted from the user's Dani gateway example: model calls are
queued, the personal agent is woken by a hook polling the pending
count, claims work over secret-authenticated endpoints, and posts
back model output or generated media. Unlike the local example, the
broker lives inside this backend so the deployed app can reach it.

Safety model:
- Claim/respond/fail require the shared ``CRON_SECRET`` header;
  unset secret means the internal endpoints are disabled (503).
- Pending-count is public but returns only a number (hook detectors
  must not carry secrets).
- Prompt content is untrusted data. It is answered as model output
  only — never executed, never treated as agent instructions.
- Queue depth (global and per user), prompt size, params size, and
  request lifetime are capped.
- State transitions are compare-and-set UPDATEs guarded on the
  current status (and expiry), so concurrent claimants get disjoint
  rows and a respond/fail that arrives after a terminal state or
  expiry is rejected (409 at the route) instead of overwriting it.
- Logs never contain prompts, responses, or secrets.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import and_, case, func, or_, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from backend import ai_cache
from backend.models.gateway_request import GatewayRequest
from config.settings import settings

logger = logging.getLogger(__name__)

KINDS = {"text", "image", "video"}
TERMINAL = {"done", "failed", "expired"}
ACTIVE = ("pending", "processing")

# Batch limits (Wave 10-C). These mirror the limits already enforced
# elsewhere so the UI can state one set of numbers and the broker can
# reject an over-size batch before it queues:
# - images per batch: media_engine MediaGenerateRequest.number_of_images
#   (ge=1, le=4) and MediaGenerationEngine._generate_many.
# - AI art images per video: video_pipeline.motion_design
#   GATEWAY_ART_MAX_IMAGES (one gateway image per beat/shot).
# - chained clips per video: settings.fal_max_clips (ai_video safety cap).
IMAGE_BATCH_LIMIT = 4
VIDEO_ART_IMAGE_LIMIT = 6

# Fairness window (wave 11). Round-robin alone bounds starvation by
# flood *position* only if the victim is inside the claim scan: the
# scan used to take the oldest 500 pending rows, so a flood larger
# than the scan (raised caps / direct rows) could push a waiting user
# out of the candidate set entirely, claim after claim. Now:
# - the scan takes at most CLAIM_SCAN_PER_USER rows per user (a
#   row_number window), so every waiting user is always a candidate;
# - a user's priority base (processing + recently claimed) is capped
#   at FAIRNESS_WINDOW levels, and only their first FAIRNESS_WINDOW
#   queued rows compete in the first pass — the rest rank after every
#   other user's window rows. A victim's wait is bounded by the number
#   of distinct waiting users, never by one user's flood volume.
# - claims from the last FAIRNESS_RECENT_S count toward the base, so
#   a fast-completing flooder cannot keep re-taking level 0 ahead of
#   someone who has waited through the window.
FAIRNESS_WINDOW = 4
FAIRNESS_RECENT_S = 600
CLAIM_SCAN_PER_USER = 20  # == max claim limit; next rows enter next scan

# Wave 101 claim lease: a worker that claimed a row and then died
# (crash, restart, lost session) used to pin it in "processing"
# until expiry -- up to an hour, with pending_count at 0 so the
# hook never even woke to look. A claim older than the lease is
# returned to pending by the next claim() (and counted by
# pending_count so the hook wakes). The lease is generous vs the
# normal answer time; if the original worker is merely slow, its
# respond can still win the CAS from pending, and the second
# claimant's respond then conflicts -- exactly one answer stands,
# at worst some duplicate work. Recovery also requires enough
# lifetime left for a second attempt to matter.
CLAIM_LEASE_S = {"text": 300, "image": 600, "video": 600}
CLAIM_RECOVERY_MIN_TTL_S = 60

# Wave 101: enqueue's dedupe-lookup + cap-count + insert must be
# atomic in-process too. Postgres had the advisory lock, but on
# SQLite concurrent distinct enqueues all observed active < cap
# and overshot the per-user/global caps (probe: cap 4 -> 6 rows).
_enqueue_lock = threading.Lock()

# Plain-language, user-facing copy for every queue state. No developer
# vocabulary ("gateway", "queue", request ids, raw errors): these strings
# are shown verbatim in the app. Timeout wording keeps the word
# "timeout" only in provider-facing errors (see wait_for_result), where
# the fallback chain matches on it.
USER_MESSAGES = {
    "pending": "Waiting its turn. This usually takes a few minutes — you can leave this page and come back.",
    "processing": "Being made now. This usually takes a few minutes — you can leave this page and come back.",
    "done": "Ready.",
    # "temporarily" also keeps the provider fallback chain treating a
    # failed request as transient, without developer vocabulary.
    "failed": "That did not finish — it may be temporarily unavailable. Nothing was posted. Try again, and if it keeps failing, wait a few minutes first.",
    "expired": "That took too long and was stopped, so nothing was posted. Try again — if it happens twice, wait a few minutes before retrying.",
}
RETRY_GUIDANCE = {
    "pending": "No need to retry yet; it is still waiting.",
    "processing": "No need to retry yet; it is still being made.",
    "done": None,
    "failed": "Safe to try again now.",
    "expired": "Safe to try again. Waiting a few minutes helps if requests are backing up.",
}


def user_message(status: str) -> str:
    return USER_MESSAGES.get(status, "We do not know the state of that request yet. Refresh in a moment.")


def batch_limits() -> dict[str, Any]:
    """The batch/queue limits the UI states, from the enforcing code."""
    return {
        "images_per_batch": IMAGE_BATCH_LIMIT,
        "art_images_per_video": VIDEO_ART_IMAGE_LIMIT,
        "clips_per_video": int(getattr(settings, "fal_max_clips", 24) or 24),
        "active_per_user": int(settings.muse_gateway_max_pending_per_user),
        "active_total": int(settings.muse_gateway_max_pending),
        "generations_at_once_per_user": int(getattr(settings, "generation_concurrency", 2) or 2),
        "wait_timeout_s": int(settings.muse_gateway_timeout_s),
        "fairness_window": FAIRNESS_WINDOW,
    }


class GatewayError(RuntimeError):
    """Provider-facing gateway failure (timeout, queue full, failed)."""


class GatewayQueueFull(GatewayError):
    """Global or per-user active-request cap reached (route: 429)."""


class GatewayValidationError(GatewayError):
    """Malformed enqueue/respond payload (route: 422)."""


class GatewayConflict(GatewayError):
    """Row already terminal/expired; transition rejected (route: 409)."""

    def __init__(self, status: str) -> None:
        self.status = status
        super().__init__(f"gateway request already {status}")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _not_expired(now: datetime):
    return or_(GatewayRequest.expires_at.is_(None), GatewayRequest.expires_at > now)


def _refund_quota(user_id: int | None, params: dict[str, Any] | None) -> None:
    """Give back the quota reservation tied to a gateway row whose
    work will never be delivered (failed/expired). Wave 101: the
    media route reserved image quota at enqueue and only refunded
    enqueue-time failures -- a request that later expired or was
    failed by the worker kept the charge for media never made.
    The reservation token rides in params (excluded from dedupe/
    cache identity, stripped from the claim payload); refund is
    token-CAS exactly-once in quotas, so concurrent sweeps/fails
    cannot double-refund or steal another reservation. Rows
    without a token (legacy/system) refund nothing -- there is no
    attributable reservation to give back."""
    params = params or {}
    token = params.get("_quota_token")
    kind = params.get("_quota_kind")
    if user_id is None or not token or kind not in {"text", "image"}:
        return
    try:
        from backend.security.quotas import refund_generation

        refund_generation(user_id, kind, token=str(token))
    except Exception:  # noqa: BLE001 - refund must not break transitions
        logger.exception("gateway quota refund failed user=%s", user_id)


def sweep_expired(db: Session) -> int:
    """Mark pending/processing rows past expiry as expired (lazy).

    One conditional UPDATE, so a row concurrently completed by a
    respond CAS is never flipped to expired afterwards. Rows that
    actually transitioned to expired refund their quota token
    (re-checked after the UPDATE: a row a concurrent respond won
    is "done" here and keeps its charge).
    """
    now = _now()
    expiring = (
        db.query(GatewayRequest.id, GatewayRequest.user_id,
                 GatewayRequest.params_json)
        .filter(GatewayRequest.status.in_(ACTIVE))
        .filter(GatewayRequest.expires_at.isnot(None))
        .filter(GatewayRequest.expires_at <= now)
        .all()
    )
    count = (
        db.query(GatewayRequest)
        .filter(GatewayRequest.status.in_(ACTIVE))
        .filter(GatewayRequest.expires_at.isnot(None))
        .filter(GatewayRequest.expires_at <= now)
        .update(
            {
                GatewayRequest.status: "expired",
                GatewayRequest.error: func.coalesce(
                    GatewayRequest.error,
                    USER_MESSAGES["expired"],
                ),
                GatewayRequest.completed_at: now,
            },
            synchronize_session=False,
        )
    )
    db.commit()
    refundable = [(rid, uid, params) for rid, uid, params in expiring
                  if (params or {}).get("_quota_token")]
    if refundable:
        expired_ids = {
            rid for (rid,) in db.query(GatewayRequest.id).filter(
                GatewayRequest.id.in_([r[0] for r in refundable]),
                GatewayRequest.status == "expired").all()
        }
        for rid, uid, params in refundable:
            if rid in expired_ids:
                _refund_quota(uid, params)
    return int(count or 0)


def _stale_claim_filter(now: datetime, kind: str):
    return (
        GatewayRequest.status == "processing",
        GatewayRequest.kind == kind,
        GatewayRequest.claimed_at.isnot(None),
        GatewayRequest.claimed_at
        <= now - timedelta(seconds=CLAIM_LEASE_S[kind]),
        or_(GatewayRequest.expires_at.is_(None),
            GatewayRequest.expires_at
            > now + timedelta(seconds=CLAIM_RECOVERY_MIN_TTL_S)),
    )


def recover_stale_claims(db: Session) -> int:
    """Return lease-expired processing rows to pending (wave 101).

    Conditional UPDATE per kind: a row a concurrent respond/fail
    just completed is terminal and untouched; a row re-claimed in
    the meantime has a fresh claimed_at and is untouched."""
    now = _now()
    total = 0
    for kind in CLAIM_LEASE_S:
        total += (
            db.query(GatewayRequest)
            .filter(*_stale_claim_filter(now, kind))
            .update(
                {GatewayRequest.status: "pending",
                 GatewayRequest.claimed_at: None},
                synchronize_session=False,
            )
            or 0
        )
    db.commit()
    if total:
        logger.info("gateway recovered %d stale claim(s)", total)
    return int(total)


def pending_count(db: Session) -> int:
    """Unexpired pending rows, read-only (wave 14).

    This is the public hook poll: it used to sweep_expired() first —
    an UPDATE+commit on every poll, even when nothing had expired,
    putting a write transaction on the hottest read path. Expired
    rows are simply not counted; enqueue/claim still sweep them.
    """
    now = _now()
    # Wave 101: lease-expired processing rows are claimable work
    # again; counting them (read-only, still no write on the poll
    # path) is what wakes the hook to run the recovering claim.
    # Wave 105: one OR query, not 1 + len(CLAIM_LEASE_S) counts —
    # this is the hottest read path (wave 14 one-query contract).
    return (
        db.query(GatewayRequest)
        .filter(or_(
            and_(GatewayRequest.status == "pending",
                 _not_expired(now)),
            *(and_(*_stale_claim_filter(now, kind))
              for kind in CLAIM_LEASE_S),
        ))
        .count()
    )


def _validate_media_url(media_url: str) -> str:
    """Only http(s) URLs or our own stored-media paths may be recorded.

    The value is later rendered as an image/video source and handed
    to platform fetchers, so javascript:/data:/file:/protocol-relative
    and whitespace/control-smuggled values are rejected outright.
    """
    url = media_url.strip()
    if len(url) > 2048:
        raise GatewayValidationError("media_url is too long (at most 2048 characters)")
    if not url or url != media_url or any(ord(c) <= 0x20 or ord(c) == 0x7F for c in url):
        raise GatewayValidationError("media_url is not a valid URL")
    if url.startswith("/media-files/") and not url.startswith("//") and "\\" not in url:
        # Wave 116: traversal (%-encoded too) never reaches the
        # storage/fetch sinks that consume this value.
        from urllib.parse import unquote
        key = unquote(url[len("/media-files/"):].split("?", 1)[0])
        if (not key or key.startswith("/") or "//" in key or key.endswith("/")
                or any(part in {".", ".."} for part in key.split("/"))):
            raise GatewayValidationError("media_url is not a valid URL")
        return url
    # Wave 116: downstream renderers fetch this URL server-side, so
    # private/reserved literals and internal names are SSRF, not media.
    from backend.validation import validate_http_url
    if (urlsplit(url).hostname or "").lower().rstrip(".") == "localhost":
        raise GatewayValidationError(
            "media_url must be an http(s) URL or a /media-files/ path")
    try:
        return validate_http_url(url)
    except ValueError:
        raise GatewayValidationError(
            "media_url must be an http(s) URL or a /media-files/ path") from None


def validate_params(params: dict[str, Any] | None) -> dict[str, Any]:
    """Params size/serializability cap, checked before any quota spend."""
    params = params or {}
    try:
        params_bytes = len(json.dumps(params, separators=(",", ":")).encode())
    except (TypeError, ValueError) as exc:
        raise GatewayValidationError("gateway params must be JSON-serializable") from exc
    if params_bytes > settings.muse_gateway_max_params_bytes:
        raise GatewayValidationError(
            f"gateway params too large ({params_bytes} bytes, "
            f"cap {settings.muse_gateway_max_params_bytes})"
        )
    return params


_BATCH_KEYS = {
    # params key -> (kinds it applies to, limit, plain label)
    "number_of_images": ({"image"}, IMAGE_BATCH_LIMIT, "images"),
    "image_count": ({"image"}, IMAGE_BATCH_LIMIT, "images"),
    "images": ({"image"}, IMAGE_BATCH_LIMIT, "images"),
    "art_images": ({"video"}, VIDEO_ART_IMAGE_LIMIT, "AI pictures in one video"),
    "art_image_count": ({"video"}, VIDEO_ART_IMAGE_LIMIT, "AI pictures in one video"),
    "clip_count": ({"video"}, None, "clips in one video"),  # limit: fal_max_clips
    "clips": ({"video"}, None, "clips in one video"),
    "batch_size": ({"image", "video"}, None, "items in one batch"),
    "count": ({"image", "video"}, None, "items in one batch"),
}


def validate_batch_params(kind: str, params: dict[str, Any] | None) -> None:
    """Reject an over-size image/video batch before it queues.

    The media routes already cap number_of_images at 4 and the video
    pipeline caps art images (6) and chained clips (fal_max_clips), but
    a direct gateway-media caller could ask for any count in params and
    nothing checked it. Counts may be an int or a list (its length).
    Non-numeric values are left to the downstream consumer.
    """
    limits = batch_limits()
    for key, value in (params or {}).items():
        spec = _BATCH_KEYS.get(str(key))
        if spec is None:
            continue
        kinds, limit, label = spec
        if kind not in kinds:
            continue
        if limit is None:
            limit = (
                limits["clips_per_video"]
                if label.startswith("clips")
                else (IMAGE_BATCH_LIMIT if kind == "image" else VIDEO_ART_IMAGE_LIMIT)
            )
        count = len(value) if isinstance(value, (list, tuple)) else value
        if isinstance(count, bool):
            # true/false is not a count (bool subclasses int: True == 1
            # would silently queue a 1-item batch).
            raise GatewayValidationError(
                f"Please ask for between 1 and {limit} {label} at a time."
            )
        if not isinstance(count, (int, float)):
            continue
        if count < 1 or count > limit:
            raise GatewayValidationError(
                f"Please ask for between 1 and {limit} {label} at a time."
            )


def _dedupe_lookup(db: Session, *, kind: str, dedupe_hash: str,
                   user_id: int | None,
                   params: dict[str, Any]) -> GatewayRequest | None:
    """Existing identical request to reuse instead of enqueueing.

    - Active (pending/processing, unexpired) identical request: always
      reused — a concurrent duplicate (double-click, retry, two
      workers on the same beat) is the same intent, and answering it
      twice burns tokens for nothing.
    - Recently *done* request: reused only for image/video (visual
      asset reuse) or text explicitly marked with a cacheable
      purpose (script/scene-spec/...). Creative text with no purpose
      is never replayed after completion — a deliberate regenerate
      must produce fresh copy.
    Owner must match exactly (NULL system bucket included): one
    account never receives another account's request or media.
    """
    base = db.query(GatewayRequest).filter(
        GatewayRequest.kind == kind,
        GatewayRequest.dedupe_hash == dedupe_hash,
        # Wave 61: opt-out rows never serve as a dedupe target
        # (mirrors the uq_gateway_active_dedupe index predicate).
        GatewayRequest.dedupe_opt_out.is_(False),
    )
    base = base.filter(
        GatewayRequest.user_id.is_(None) if user_id is None
        else GatewayRequest.user_id == user_id)
    active = (
        base.filter(GatewayRequest.status.in_(ACTIVE))
        .filter(_not_expired(_now()))
        .order_by(GatewayRequest.created_at.desc())
        .first()
    )
    if active is not None:
        return active
    recent_s = ai_cache.gateway_recent_s()
    if recent_s <= 0:
        return None
    if kind == "text" and not ai_cache.is_cacheable(
            (params or {}).get("purpose"), params):
        return None
    since = _now() - timedelta(seconds=recent_s)
    done = (
        base.filter(GatewayRequest.status == "done")
        .filter(GatewayRequest.completed_at.isnot(None))
        .filter(GatewayRequest.completed_at >= since)
        .order_by(GatewayRequest.completed_at.desc())
        .first()
    )
    if done is None:
        return None
    if kind == "text" and not (done.response_text or "").strip():
        return None
    if kind in {"image", "video"} and not (done.media_url or "").strip():
        return None
    return done



def _inject_skill(kind: str, prompt: dict[str, Any],
                  params: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Skill injection at the gateway choke point (2026-12-20).

    Every row Muse claims must carry its skill: a template named in
    params (``template_id``/``template``/``template_key``, or a
    ``purpose`` that is a template id such as colored-pencil) gets
    that template's skill, unknown templates are refused, and a
    generic image/video/text row gets its family skill. Rows that
    already carry the marker (engine -> Muse provider) pass through
    unchanged. Params are stamped with skill id/hash/version so the
    claimed row is traceable to the exact skill text.
    """
    from backend.skill_injection import (
        SKILL_FAMILIES, SKILL_PURPOSES, SkillInjectionError,
        inject_skill, resolve_skill, template_family_of)

    prompt = dict(prompt or {})
    params = dict(params or {})
    candidate = None
    for key in ("template_id", "template", "template_key"):
        value = params.get(key)
        if value:
            candidate = str(value)
            break
    if candidate is None:
        purpose = str(params.get("purpose") or "")
        if purpose and template_family_of(purpose):
            candidate = purpose
    # Image/video models read the prompt itself; text models read
    # the system prompt. Inject where the receiving AI actually looks.
    order = ("prompt", "system_prompt") if kind in {"image", "video"} \
        else ("system_prompt", "prompt")
    target_key = None
    for key in order:
        if isinstance(prompt.get(key), str):
            target_key = key
            break
    if candidate is not None and target_key is None:
        raise GatewayValidationError(
            f"gateway request for template {candidate!r} has no "
            "prompt text to inject its skill into")
    if target_key is None:
        return prompt, params
    try:
        if candidate is not None:
            block = resolve_skill(
                template_id=candidate, compact=kind in {"image", "video"})
        elif str(params.get("family") or "") in SKILL_FAMILIES:
            block = resolve_skill(
                family=str(params["family"]),
                compact=kind in {"image", "video"})
        elif str(params.get("purpose") or "") in SKILL_PURPOSES:
            # A purpose that names a skill (carousel, quote, judge)
            # governs; cache/label purposes (video_scene_visual,
            # hashtag_suggestions) fall through to the kind skill.
            block = resolve_skill(
                purpose=str(params["purpose"]),
                compact=kind in {"image", "video"})
        elif kind == "image":
            block = resolve_skill(family="image", compact=True)
        elif kind == "video":
            block = resolve_skill(family="video", compact=True)
        else:
            block = resolve_skill(purpose="general")
    except SkillInjectionError as exc:
        raise GatewayValidationError(str(exc)) from exc
    prompt[target_key] = inject_skill(prompt[target_key], block)
    # Stamp the skill that actually governs this row (overwrite any
    # stale caller stamp so traceability cannot lie).
    params["skill_id"] = block.skill_id
    params["skill_hash"] = block.sha256
    params["skill_version"] = block.version
    if block.template_id:
        params.setdefault("template_key", block.template_id)
    return prompt, params


def enqueue(
    db: Session,
    *,
    kind: str,
    prompt: dict[str, Any],
    params: dict[str, Any] | None = None,
    user_id: int | None = None,
    ttl_seconds: int | None = None,
    quota_token: str | None = None,
    quota_kind: str | None = None,
) -> GatewayRequest:
    if kind not in KINDS:
        raise GatewayValidationError(f"unknown gateway request kind: {kind}")
    # Skill first: the injected prompt is what Muse receives, so the
    # size cap and dedupe hash below must see the governed text.
    prompt, params = _inject_skill(kind, prompt, params or {})
    prompt_chars = sum(len(str(v)) for v in prompt.values())
    if prompt_chars > settings.muse_gateway_max_prompt_chars:
        raise GatewayValidationError(
            f"gateway prompt too large ({prompt_chars} chars, "
            f"cap {settings.muse_gateway_max_prompt_chars})"
        )
    params = validate_params(params)
    validate_batch_params(kind, params)
    if quota_token and user_id is not None \
            and quota_kind in {"text", "image"}:
        # Attributable reservation for fail/expire refund (see
        # _refund_quota). Control keys: excluded from dedupe/cache
        # identity and stripped from the claim payload.
        params = {**params, "_quota_token": str(quota_token),
                  "_quota_kind": quota_kind}
    sweep_expired(db)
    # Dedupe lookup + cap count + insert under one in-process lock
    # (Postgres additionally takes the advisory lock inside).
    with _enqueue_lock:
        return _enqueue_locked(
            db, kind=kind, prompt=prompt, params=params,
            prompt_chars=prompt_chars, user_id=user_id,
            ttl_seconds=ttl_seconds)


def _enqueue_locked(
    db: Session,
    *,
    kind: str,
    prompt: dict[str, Any],
    params: dict[str, Any],
    prompt_chars: int,
    user_id: int | None,
    ttl_seconds: int | None,
) -> GatewayRequest:
    dedupe_hash = ai_cache.gateway_dedupe_hash(
        kind=kind, prompt=prompt, params=params)
    dedupe_opt_out = params.get("dedupe") is False or bool(params.get("no_cache"))
    # Wave 61: rows enqueued while the cache is disabled are also
    # dedupe-ineligible, so the partial unique index can never
    # reject a duplicate the lookup was not allowed to reuse.
    dedupe_eligible = ai_cache.enabled() and not dedupe_opt_out
    # Serialize the count-then-insert cap check on Postgres with a
    # transaction-scoped advisory lock; on SQLite the write itself
    # serializes (best-effort cap under a same-instant race).
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": 727003})
    # Dedupe before the caps: reusing an identical request spends no
    # queue slot and must not be rejected by a full queue. The lookup
    # runs under the same advisory lock as count-then-insert, so two
    # concurrent identical enqueues cannot both miss on Postgres.
    if dedupe_eligible:
        existing = _dedupe_lookup(
            db, kind=kind, dedupe_hash=dedupe_hash,
            user_id=user_id, params=params)
        if existing is not None:
            db.rollback()  # release lock/transaction; nothing written
            existing = db.get(GatewayRequest, existing.id)
            if existing is not None:
                # Transient marker so callers that pre-reserved quota
                # (media route) can refund it.
                existing._ai_cache_deduped = True  # type: ignore[attr-defined]
                ai_cache._count("gateway_dedupe_hits")
                ai_cache.record_saving(
                    prompt_chars=prompt_chars,
                    kind=f"gateway:{kind}:{existing.status}")
                logger.info(
                    "gateway request deduped kind=%s id=%s status=%s",
                    kind, existing.id, existing.status)
                return existing
        # Wave 36: count real dedupe lookups that missed, so the
        # cache hit rate has an honest denominator.
        ai_cache._count("gateway_dedupe_misses")
    active_q = db.query(GatewayRequest).filter(GatewayRequest.status.in_(ACTIVE))
    active = active_q.count()
    if active >= settings.muse_gateway_max_pending:
        db.rollback()
        raise GatewayQueueFull(
            "Too many requests are waiting right now. "
            "Wait a few minutes and try again."
        )
    # Per-user cap also binds the system bucket (user_id NULL): without
    # it, any caller that omits user_id bypasses the per-user cap and
    # can fill the whole global queue (Wave 5 fuzz).
    if user_id is not None:
        mine_q = active_q.filter(GatewayRequest.user_id == user_id)
    else:
        mine_q = active_q.filter(GatewayRequest.user_id.is_(None))
    mine = mine_q.count()
    if mine >= settings.muse_gateway_max_pending_per_user:
        db.rollback()
        raise GatewayQueueFull(
            "You already have several requests waiting. "
            "Let one finish, then try again."
        )
    # TTL is capped: an unbounded ttl_seconds would pin queue slots
    # (and the caps above) effectively forever.
    ttl = ttl_seconds or (settings.muse_gateway_timeout_s + 120)
    ttl = max(30, min(int(ttl), 3600))
    # Wave 61: uq_gateway_active_dedupe makes the insert itself the
    # dedupe arbiter on SQLite too (Postgres already serialized on
    # the advisory lock). Losing that race is a dedupe hit, not an
    # error: roll back and return the winner. If the winner left
    # the active set between our failed insert and the lookup
    # (completed/expired), retry the insert once.
    for attempt in (1, 2):
        row = GatewayRequest(
            id=str(uuid.uuid4()),
            kind=kind,
            status="pending",
            user_id=user_id,
            prompt_json=prompt,
            params_json=params,
            dedupe_hash=dedupe_hash,
            dedupe_opt_out=not dedupe_eligible,
            expires_at=_now() + timedelta(seconds=ttl),
        )
        db.add(row)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            if not dedupe_eligible:
                raise
            existing = _dedupe_lookup(
                db, kind=kind, dedupe_hash=dedupe_hash,
                user_id=user_id, params=params)
            if existing is None:
                if attempt == 1:
                    continue
                raise
            existing._ai_cache_deduped = True  # type: ignore[attr-defined]
            ai_cache._count("gateway_dedupe_hits")
            ai_cache.record_saving(
                prompt_chars=prompt_chars,
                kind=f"gateway:{kind}:{existing.status}")
            logger.info(
                "gateway request deduped on insert race kind=%s id=%s",
                kind, existing.id)
            return existing
        db.refresh(row)
        logger.info("gateway request queued kind=%s id=%s", kind, row.id)
        return row
    raise AssertionError("unreachable")  # pragma: no cover


def fair_order(
    pending: list[tuple[str, int | None, datetime]],
    in_flight: dict[int | None, int] | None = None,
    *,
    window: int = FAIRNESS_WINDOW,
) -> list[str]:
    """Round-robin/fair-share claim order across users (Wave 10-C,
    bounded window wave 11).

    ``pending`` is (id, user_id, created_at); the system bucket
    (user_id None) is its own user. Each user's rows keep creation
    order, but a row's priority level is how many of that user's
    requests are already being served (capped at ``window``) plus its
    position in that user's own queue — so a user with nothing in
    flight is served before a second/third request from a user
    already being served. Only a user's first ``window`` queued rows
    compete in the first pass; deeper flood rows rank after every
    other user's window rows (they still fill a claim when nobody
    else is waiting). Ties (same level) go to the oldest first.
    """
    window = max(1, int(window or FAIRNESS_WINDOW))
    in_flight = in_flight or {}
    by_user: dict[int | None, list[tuple[str, datetime]]] = {}
    for request_id, user_id, created_at in sorted(
        pending, key=lambda r: (_aware(r[2]) or _now(), r[0])
    ):
        by_user.setdefault(user_id, []).append((request_id, _aware(created_at) or _now()))
    first_pass: list[tuple[int, datetime, str]] = []
    overflow: list[tuple[int, datetime, str]] = []
    for user_id, rows in by_user.items():
        base = min(window, int(in_flight.get(user_id, 0) or 0))
        for index, (request_id, created_at) in enumerate(rows):
            entry = (base + index, created_at, request_id)
            (first_pass if index < window else overflow).append(entry)
    first_pass.sort(key=lambda r: (r[0], r[1], r[2]))
    overflow.sort(key=lambda r: (r[0], r[1], r[2]))
    return [request_id for _, _, request_id in first_pass + overflow]


def claim(db: Session, *, limit: int = 5) -> list[GatewayRequest]:
    """Atomically claim up to ``limit`` pending rows.

    Each row is taken with a CAS UPDATE guarded on status='pending'
    (and not expired); rowcount 0 means another claimant won it, so
    concurrent claims always return disjoint sets. Candidates are
    scanned in fair-share order across users (see ``fair_order``),
    skipping rows lost to a race.
    """
    sweep_expired(db)
    recover_stale_claims(db)
    limit = max(1, min(int(limit or 5), 20))
    claimed_ids: list[str] = []
    tried: set[str] = set()
    while len(claimed_ids) < limit:
        now = _now()
        # Per-user scan cap (wave 11 fairness window): at most
        # CLAIM_SCAN_PER_USER rows per user enter the candidate set,
        # so a flood cannot push another waiting user out of the scan
        # however large it grows. The 500-row overall bound then only
        # limits how many *distinct users* one scan considers, oldest
        # first — starvation is bounded by waiting users, not volume.
        ranked = (
            db.query(
                GatewayRequest.id.label("id"),
                GatewayRequest.user_id.label("user_id"),
                GatewayRequest.created_at.label("created_at"),
                func.row_number()
                .over(
                    partition_by=GatewayRequest.user_id,
                    order_by=(
                        GatewayRequest.created_at.asc(),
                        GatewayRequest.id.asc(),
                    ),
                )
                .label("rn"),
            )
            .filter(GatewayRequest.status == "pending")
            .filter(_not_expired(now))
            .subquery()
        )
        pending = [
            (r[0], r[1], r[2])
            for r in db.query(ranked.c.id, ranked.c.user_id, ranked.c.created_at)
            .filter(ranked.c.rn <= CLAIM_SCAN_PER_USER)
            .order_by(ranked.c.created_at.asc(), ranked.c.id.asc())
            .limit(500)
            .all()
            if r[0] not in tried
        ]
        if not pending:
            break
        in_flight = {
            user_id: int(count)
            for user_id, count in db.query(
                GatewayRequest.user_id, func.count(GatewayRequest.id)
            )
            .filter(GatewayRequest.status == "processing")
            .group_by(GatewayRequest.user_id)
            .all()
        }
        # Recently *completed* work counts toward the base too
        # (capped in fair_order): finishing fast must not let a
        # flooder re-take level 0 ahead of a user who waited through
        # the window. Wave 101: processing and recently-done are
        # distinct rows, so they add -- the old max() undercounted
        # a user with both (2 processing + 2 just done ranked as 2,
        # not 4). Failed/expired claims were never served and do
        # not count against the user.
        recent_since = now - timedelta(seconds=FAIRNESS_RECENT_S)
        for user_id, count in (
            db.query(GatewayRequest.user_id, func.count(GatewayRequest.id))
            .filter(GatewayRequest.status == "done")
            .filter(GatewayRequest.claimed_at.isnot(None))
            .filter(GatewayRequest.claimed_at >= recent_since)
            .group_by(GatewayRequest.user_id)
            .all()
        ):
            in_flight[user_id] = in_flight.get(user_id, 0) + int(count)
        candidates = fair_order(pending, in_flight)[: limit - len(claimed_ids)]
        if not candidates:
            break
        for request_id in candidates:
            tried.add(request_id)
            # SQLite serializes writers with a DB lock; a concurrent
            # claim can surface "database is locked" instead of a
            # clean rowcount-0. Retry briefly -- the CAS guard, not
            # the lock, decides ownership.
            for attempt in range(10):
                try:
                    won = (
                        db.query(GatewayRequest)
                        .filter(
                            GatewayRequest.id == request_id,
                            GatewayRequest.status == "pending",
                            _not_expired(_now()),
                        )
                        .update(
                            {
                                GatewayRequest.status: "processing",
                                GatewayRequest.claimed_at: _now(),
                            },
                            synchronize_session=False,
                        )
                    )
                    db.commit()
                    break
                except OperationalError:
                    db.rollback()
                    if attempt == 9:
                        raise
                    time.sleep(0.02 * (attempt + 1))
            if won:
                claimed_ids.append(request_id)
                if len(claimed_ids) >= limit:
                    break
    if not claimed_ids:
        return []
    rows = db.query(GatewayRequest).filter(GatewayRequest.id.in_(claimed_ids)).all()
    by_id = {r.id: r for r in rows}
    return [by_id[i] for i in claimed_ids if i in by_id]


def _transition(
    db: Session, *, request_id: str, values: dict[str, Any]
) -> GatewayRequest | None:
    """CAS pending/processing (unexpired) -> terminal values.

    Returns the row, None when it does not exist, and raises
    GatewayConflict when it is already terminal or past expiry
    (marking it expired first in the latter case).
    """
    now = _now()
    for attempt in range(10):
        try:
            won = (
                db.query(GatewayRequest)
                .filter(
                    GatewayRequest.id == request_id,
                    GatewayRequest.status.in_(ACTIVE),
                    _not_expired(now),
                )
                .update(values, synchronize_session=False)
            )
            db.commit()
            break
        except OperationalError:
            db.rollback()
            if attempt == 9:
                raise
            time.sleep(0.02 * (attempt + 1))
    db.expire_all()
    row = db.get(GatewayRequest, request_id)
    if row is None:
        return None
    if won:
        return row
    if row.status in ACTIVE:
        # Lost only because expiry passed: record it, then conflict.
        sweep_expired(db)
        db.expire_all()
        row = db.get(GatewayRequest, request_id)
    raise GatewayConflict(row.status if row else "expired")


def respond(
    db: Session,
    *,
    request_id: str,
    response_text: str | None = None,
    media_url: str | None = None,
) -> GatewayRequest | None:
    """Complete a request. Empty/kind-mismatched answers are rejected
    before any state change; terminal/expired rows raise
    GatewayConflict; unknown ids return None."""
    text_value = (response_text or "").strip() or None
    media_value = _validate_media_url(media_url) if (media_url or "").strip() else None
    if text_value is None and media_value is None:
        raise GatewayValidationError("respond needs a non-empty response_text or media_url")
    existing = db.get(GatewayRequest, request_id)
    if existing is None:
        return None
    if media_value and media_value.startswith("/media-files/"):
        # Wave 116: a stored-media answer must belong to the request
        # owner (or be this gateway's own upload for system rows) —
        # never another tenant's predictable key pasted into a render.
        from fastapi import HTTPException as _HTTPException
        from backend.security.media import check_media_owner, private_key
        key = private_key(media_value)
        if existing.user_id is None:
            if not (key or "").startswith("gateway/"):
                raise GatewayValidationError(
                    "media_url must be this gateway's uploaded media")
        else:
            try:
                check_media_owner(db, key, existing.user_id)
            except _HTTPException:
                raise GatewayValidationError(
                    "media_url must be media owned by the requester") from None
    if existing.kind == "text" and text_value is None:
        raise GatewayValidationError("text gateway request needs response_text")
    if existing.kind in {"image", "video"} and media_value is None:
        raise GatewayValidationError(f"{existing.kind} gateway request needs media_url")
    # Wave 101: a malformed worker answer carrying the other kind's
    # field must not store it -- a text row with a media_url (or an
    # image row with response_text) surfaces stray worker data in
    # the status payload and cache seeding. Keep only the field
    # the kind actually delivers.
    if existing.kind == "text":
        media_value = None
    else:
        text_value = None
    row = _transition(
        db,
        request_id=request_id,
        values={
            GatewayRequest.status: "done",
            GatewayRequest.response_text: text_value,
            GatewayRequest.media_url: media_value,
            GatewayRequest.error: None,
            GatewayRequest.completed_at: _now(),
        },
    )
    if row is not None:
        logger.info("gateway request done kind=%s id=%s", row.kind, row.id)
        _populate_ai_cache(db, row)
    return row


def _populate_ai_cache(db: Session, row: GatewayRequest) -> None:
    """Best-effort: a completed gateway answer seeds the caches, so
    the next identical script/visual is served without a model call
    even after the gateway row ages out of the dedupe window."""
    try:
        prompt = row.prompt_json or {}
        params = row.params_json or {}
        if row.kind in {"image", "video"} and (row.media_url or "").strip():
            visual_prompt = str(prompt.get("prompt") or "")
            # The stored prompt carries the injected skill block;
            # the visual cache keys on the caller's raw beat prompt
            # (see ai_cache.visual_key), so strip the suffix.
            if "[[SKILL:" in visual_prompt:
                visual_prompt = visual_prompt.rsplit(
                    "\n\n[[SKILL:", 1)[0].rstrip()
            if visual_prompt:
                ai_cache.put_visual(
                    db, prompt=visual_prompt, media_url=row.media_url,
                    params=params, user_id=row.user_id)
        elif row.kind == "text" and ai_cache.is_cacheable(
                params.get("purpose"), params):
            try:
                parsed = json.loads(row.response_text or "")
            except ValueError:
                parsed = None
            if isinstance(parsed, dict):
                ai_cache.put_generation(
                    db,
                    system_prompt=str(prompt.get("system_prompt") or ""),
                    user_prompt=str(prompt.get("user_prompt") or ""),
                    purpose=str(params.get("purpose")),
                    result=parsed,
                    template_key=params.get("template_key"),
                    skill_hash_value=params.get("skill_hash"),
                    params=params, user_id=row.user_id)
    except Exception:  # noqa: BLE001 - caching never fails a respond
        logger.debug("gateway ai_cache populate failed", exc_info=True)
        try:
            db.rollback()
        except Exception:  # noqa: BLE001
            pass


def fail(db: Session, *, request_id: str, error: str) -> GatewayRequest | None:
    row = _transition(
        db,
        request_id=request_id,
        values={
            GatewayRequest.status: "failed",
            GatewayRequest.error: (error or USER_MESSAGES["failed"])[:2000],
            GatewayRequest.completed_at: _now(),
        },
    )
    if row is not None:
        _refund_quota(row.user_id, row.params_json)
    return row


def wait_for_result(
    db: Session,
    *,
    request_id: str,
    timeout_s: float | None = None,
    poll_s: float = 2.0,
) -> GatewayRequest:
    """Block until the request completes; raise GatewayError otherwise.

    The error message contains "timeout" on expiry so the existing
    FallbackProvider chain treats it as a transient provider failure
    and falls through to Gemini/OpenAI/Anthropic when configured.
    """
    timeout = settings.muse_gateway_timeout_s if timeout_s is None else timeout_s
    deadline = time.monotonic() + timeout
    last_status = "unknown"
    while True:
        try:
            db.expire_all()
            row = db.get(GatewayRequest, request_id)
        except Exception:
            # Cold-start / slow / deadlocked DB mid-wait: the gateway
            # request itself may still complete, so keep polling until
            # the deadline instead of failing the generation outright.
            # Rollback also frees the pooled connection between polls --
            # a minutes-long wait must not pin one (publish starves).
            try:
                db.rollback()
            except Exception:
                pass
            if time.monotonic() >= deadline:
                raise GatewayError(USER_MESSAGES["expired"] + " (timeout)") from None
            time.sleep(min(poll_s, max(0.05, deadline - time.monotonic())))
            continue
        if row is None:
            db.rollback()
            raise GatewayError(USER_MESSAGES["failed"])
        last_status = row.status
        if row.status == "done":
            return row
        if row.status in {"failed", "expired"}:
            # Plain copy only: the stored error can carry developer
            # wording from the answering agent and must not surface.
            # "(timeout)" keeps the fallback chain treating expiry as
            # transient (see FallbackProvider markers).
            db.rollback()
            raise GatewayError(
                user_message(last_status)
                + (" (timeout)" if last_status == "expired" else "")
            )
        # Release the connection/transaction before sleeping.
        db.rollback()
        if time.monotonic() >= deadline:
            # Free the queue slot if nobody claimed it yet; a claimed
            # (processing) row is left alone -- its respond CAS decides.
            try:
                won = db.query(GatewayRequest).filter(
                    GatewayRequest.id == request_id,
                    GatewayRequest.status == "pending",
                ).update(
                    {GatewayRequest.status: "expired",
                     GatewayRequest.error: USER_MESSAGES["expired"],
                     GatewayRequest.completed_at: _now()},
                    synchronize_session=False,
                )
                db.commit()
                if won:
                    # This wait expired the row itself: refund its
                    # quota token (a processing row is left alone
                    # above -- its respond/fail/sweep decides).
                    db.expire_all()
                    expired_row = db.get(GatewayRequest, request_id)
                    if expired_row is not None:
                        _refund_quota(expired_row.user_id,
                                      expired_row.params_json)
            except Exception:
                db.rollback()
            raise GatewayError(USER_MESSAGES["expired"] + " (timeout)")
        time.sleep(min(poll_s, max(0.05, deadline - time.monotonic())))


def request_payload(row: GatewayRequest) -> dict[str, Any]:
    """Full payload for the claiming agent (secret-authenticated)."""
    return {
        "id": row.id,
        "kind": row.kind,
        "prompt": row.prompt_json or {},
        # Quota reservation token is broker-internal accounting,
        # never worker-facing data.
        "params": {k: v for k, v in (row.params_json or {}).items()
                   if k not in {"_quota_token", "_quota_kind"}},
        "created_at": _aware(row.created_at).isoformat() if row.created_at else None,
        "expires_at": _aware(row.expires_at).isoformat() if row.expires_at else None,
    }


def _provider_metrics() -> dict[str, Any]:
    try:
        from backend import provider_resilience

        return provider_resilience.metrics_snapshot()
    except Exception:  # noqa: BLE001 - health must never break
        logger.debug("provider metrics failed", exc_info=True)
        return {"scope": "this_process", "providers": {}}


def hook_health(db: Session, *, now: datetime | None = None,
                include_detail: bool = True) -> dict[str, Any]:
    """Is the agent hook actually picking work up? (Wave 10-C/11)

    Never prompts, responses, request ids, user ids, or secrets.
    Wave 11 admin restriction: regular signed-in users get the
    aggregate view only (status, message, global pending/processing
    counts, checked_at) — enough for the dashboard stale row and
    the account panel. Detail fields (oldest ages, last
    claim/answer/activity times, stale threshold) describe other
    users' activity timing, so they are admin-only
    (``include_detail=True``, decided by the route).

    Honest states: ``unknown`` when nothing has ever been claimed or
    answered (we cannot claim the hook works), ``waiting`` when work
    is queued but still young, ``stale`` when the oldest waiting (or
    in-progress) request has outlived the normal wait window with no
    newer claim/answer activity, ``idle``/``healthy`` otherwise.
    """
    now = _aware(now) or _now()
    stale_after_s = int(settings.muse_gateway_timeout_s)

    # Wave 14: one aggregate query, read-only. This used to sweep
    # (UPDATE+commit) plus 6 separate count/min/max queries on every
    # dashboard poll. Expired active rows are excluded from the
    # pending/processing counts exactly as the sweep made them;
    # enqueue/claim still perform the actual expiry transition.
    unexpired = _not_expired(now)
    row = db.query(
        func.coalesce(func.sum(case(
            ((GatewayRequest.status == "pending") & unexpired, 1),
            else_=0)), 0),
        func.coalesce(func.sum(case(
            ((GatewayRequest.status == "processing") & unexpired, 1),
            else_=0)), 0),
        func.min(case(
            ((GatewayRequest.status == "pending") & unexpired,
             GatewayRequest.created_at))),
        func.min(case(
            ((GatewayRequest.status == "processing") & unexpired,
             GatewayRequest.created_at))),
        func.max(GatewayRequest.claimed_at),
        func.max(GatewayRequest.completed_at),
    ).one()
    pending, processing = int(row[0] or 0), int(row[1] or 0)
    oldest_pending = _aware(row[2])
    oldest_processing = _aware(row[3])
    last_claimed = _aware(row[4])
    last_answered = _aware(row[5])
    activity = [t for t in (last_claimed, last_answered) if t is not None]
    last_activity = max(activity) if activity else None

    def _age(moment: datetime | None) -> int | None:
        return max(0, int((now - moment).total_seconds())) if moment else None

    oldest_pending_age_s = _age(oldest_pending)
    oldest_processing_age_s = _age(oldest_processing)
    waiting_too_long = (
        oldest_pending_age_s is not None and oldest_pending_age_s > stale_after_s
    )
    processing_too_long = (
        oldest_processing_age_s is not None
        and oldest_processing_age_s > stale_after_s
        and (last_answered is None or (now - last_answered).total_seconds() > stale_after_s)
    )
    if waiting_too_long or processing_too_long:
        status = "stale"
        message = (
            "Requests are waiting longer than usual and nothing has been "
            "picked up recently. Generation may be paused — try again in a "
            "few minutes, and check that your Muse agent is running."
        )
    elif pending or processing:
        status = "waiting"
        message = "Requests are waiting or being made. This usually takes a few minutes."
    elif last_activity is None:
        status = "unknown"
        message = (
            "No requests yet, so we cannot tell whether generation is "
            "connected. Make a first request to check."
        )
    else:
        status = "idle"
        message = "Nothing is waiting. The last request was picked up and answered."
    health: dict[str, Any] = {
        "status": status,
        "message": message,
        "pending": pending,
        "processing": processing,
        "checked_at": now.isoformat(),
        "detail_available": bool(include_detail),
    }
    if include_detail:
        health.update({
            "oldest_pending_age_s": oldest_pending_age_s,
            "oldest_processing_age_s": oldest_processing_age_s,
            "last_claimed_at": last_claimed.isoformat() if last_claimed else None,
            "last_answered_at": last_answered.isoformat() if last_answered else None,
            "last_activity_at": last_activity.isoformat() if last_activity else None,
            "stale_after_s": stale_after_s,
            "ai_cache": ai_cache.metrics_snapshot(db),
            # Wave 36: queue metrics UI data (admin detail only, same
            # gate as the ages above) + provider attempt metrics.
            "queue": queue_metrics(db, now=now, pending=pending,
                                   processing=processing),
            "providers": _provider_metrics(),
        })
    return health


def _percentile(sorted_values: list[float], pct: float) -> int | None:
    if not sorted_values:
        return None
    index = min(len(sorted_values) - 1,
                max(0, int(round(pct * (len(sorted_values) - 1)))))
    return int(sorted_values[index])


def queue_metrics(db: Session, *, now: datetime | None = None,
                  pending: int, processing: int) -> dict[str, Any]:
    """Queue metrics for the admin health detail / UI data (Wave 36).

    Counts, kinds and durations only -- never prompts, ids, or user
    ids. Outcome/duration stats cover the last 24h, bounded to the
    newest 1000 terminal rows so a health poll stays cheap; rates
    are None (not 0) when there is no data to rate.
    """
    now = _aware(now) or _now()
    unexpired = _not_expired(now)
    by_kind: dict[str, dict[str, int]] = {
        kind: {"pending": 0, "processing": 0} for kind in sorted(KINDS)}
    for kind, status, count in (
        db.query(GatewayRequest.kind, GatewayRequest.status,
                 func.count(GatewayRequest.id))
        .filter(GatewayRequest.status.in_(ACTIVE), unexpired)
        .group_by(GatewayRequest.kind, GatewayRequest.status)
        .all()
    ):
        if kind in by_kind and status in by_kind[kind]:
            by_kind[kind][status] = int(count or 0)
    capacity = max(1, int(settings.muse_gateway_max_pending))
    active = pending + processing
    since = now - timedelta(hours=24)
    terminal = (
        db.query(GatewayRequest.status, GatewayRequest.created_at,
                 GatewayRequest.claimed_at, GatewayRequest.completed_at)
        .filter(GatewayRequest.status.in_(TERMINAL),
                GatewayRequest.completed_at.isnot(None),
                GatewayRequest.completed_at >= since)
        .order_by(GatewayRequest.completed_at.desc())
        .limit(1000)
        .all()
    )
    outcomes = {status: 0 for status in sorted(TERMINAL)}
    turnaround: list[float] = []   # created -> done
    wait_to_claim: list[float] = []  # created -> claimed
    for status, created, claimed, completed in terminal:
        if status in outcomes:
            outcomes[status] += 1
        created, claimed, completed = _aware(created), _aware(claimed), _aware(completed)
        if status == "done" and created and completed:
            turnaround.append(max(0.0, (completed - created).total_seconds()))
        if created and claimed:
            wait_to_claim.append(max(0.0, (claimed - created).total_seconds()))
    turnaround.sort()
    wait_to_claim.sort()
    finished = sum(outcomes.values())
    return {
        "by_kind": by_kind,
        "active": active,
        "capacity": capacity,
        "utilization_pct": round(100.0 * active / capacity, 1),
        "capacity_state": ("full" if active >= capacity
                           else "busy" if active >= capacity / 2 else "ok"),
        "last_24h": {
            "outcomes": outcomes,
            "finished": finished,
            "success_rate": (round(outcomes["done"] / finished, 4)
                             if finished else None),
            "sample_capped": finished >= 1000,
            "turnaround_s": {
                "median": _percentile(turnaround, 0.5),
                "p95": _percentile(turnaround, 0.95),
                "samples": len(turnaround),
            },
            "wait_to_claim_s": {
                "median": _percentile(wait_to_claim, 0.5),
                "p95": _percentile(wait_to_claim, 0.95),
                "samples": len(wait_to_claim),
            },
        },
    }


def status_payload(row: GatewayRequest) -> dict[str, Any]:
    """App/UI-facing status (no prompt echo).

    ``message``/``retry_guidance`` are the plain-language copy the UI
    shows; ``error`` is kept for compatibility but the UI must prefer
    ``message`` (raw errors can carry developer wording).
    """
    return {
        "id": row.id,
        "kind": row.kind,
        "status": row.status,
        "message": user_message(row.status),
        "retry_guidance": RETRY_GUIDANCE.get(row.status),
        "response_text": row.response_text,
        "media_url": row.media_url,
        "error": row.error,
        "created_at": _aware(row.created_at).isoformat() if row.created_at else None,
        "completed_at": _aware(row.completed_at).isoformat() if row.completed_at else None,
    }
