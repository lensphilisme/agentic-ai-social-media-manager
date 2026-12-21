"""Live Muse gateway endpoints.

Internal (agent-facing, outside the user-session router):
- GET  /internal/gateway/pending-count — public, count only. The
  hook detector on Muse's side polls this; detectors carry no
  secrets, so it must never return prompt content.
- POST /internal/gateway/claim   — X-Cron-Secret auth.
- POST /internal/gateway/respond — X-Cron-Secret auth; JSON
  {id, response_text} / {id, media_url}, or multipart form with
  id + file for generated image/video (stored via media storage).
- POST /internal/gateway/fail    — X-Cron-Secret auth {id, error}.

These routes are exempt from the gateway HMAC in backend/api/main.py
(the shared secret is their auth), same pattern as /internal/cron/tick.

App-facing (user session, mounted in api_router under /gateway):
- POST /gateway/media — enqueue image|video generation, returns
  request id immediately; UI polls status (never blocks minutes).
- GET  /gateway/requests/{id} — status/result for own requests.
- GET  /gateway/health — aggregate pickup health for any signed-in
  user; detail fields (ages, last claim/answer times) admin-only.
"""
from __future__ import annotations

import hmac
import logging
import mimetypes
import os

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from pydantic import Field
from backend.validation import StrictBaseModel

from backend.db.session import SessionLocal
from backend.errors import safe_error_message
from backend.gateway import service as gateway
from backend.models.gateway_request import GatewayRequest
from backend.security.auth import require_user
from backend.security.roles import effective_owner_id
from config.settings import settings

logger = logging.getLogger(__name__)

internal_router = APIRouter()
app_router = APIRouter()

_MAX_MEDIA_BYTES = 64 * 1024 * 1024
_MEDIA_EXT = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "video/mp4": ".mp4",
    "video/webm": ".webm",
    "video/quicktime": ".mov",
}


def _require_secret(request: Request) -> None:
    secret = settings.cron_secret
    if not secret:
        raise HTTPException(status_code=503, detail="gateway not configured")
    provided = request.headers.get("x-cron-secret") or ""
    # Bytes compare: a non-ASCII header value must 401, not 500
    # (compare_digest(str, str) raises on non-ASCII; wave 101).
    if not hmac.compare_digest(provided.encode("utf-8", "replace"),
                               secret.encode()):
        raise HTTPException(status_code=401, detail="invalid gateway secret")


class ClaimBody(StrictBaseModel):
    limit: int = Field(default=5, ge=1, le=20)


class RespondBody(StrictBaseModel):
    id: str = Field(max_length=64)
    response_text: str | None = Field(default=None, max_length=200_000)
    media_url: str | None = Field(default=None, max_length=4096)


class FailBody(StrictBaseModel):
    id: str = Field(max_length=64)
    error: str = Field(default="gateway request failed", max_length=4000)


def _gateway_http(exc: gateway.GatewayError) -> HTTPException:
    if isinstance(exc, gateway.GatewayConflict):
        return HTTPException(status_code=409, detail=safe_error_message(
            exc, "That request already finished. Refresh and try again."))
    if isinstance(exc, gateway.GatewayValidationError):
        return HTTPException(status_code=422, detail=safe_error_message(
            exc, "That request could not be completed. Check the details and try again."))
    if isinstance(exc, gateway.GatewayQueueFull):
        return HTTPException(status_code=429, detail=safe_error_message(
            exc, "Too many requests are waiting right now. Wait a few minutes and try again."))
    return HTTPException(status_code=502, detail=safe_error_message(
        exc, "That did not finish — it may be temporarily unavailable. Try again in a few minutes."))


class MediaBody(StrictBaseModel):
    kind: str = Field(max_length=16)  # image | video
    prompt: str = Field(min_length=1, max_length=8000)
    params: dict = Field(default_factory=dict)


@internal_router.get("/internal/gateway/pending-count")
def pending_count() -> dict:
    db = SessionLocal()
    try:
        return {"pending": gateway.pending_count(db)}
    finally:
        db.close()


@internal_router.post("/internal/gateway/claim")
def claim(body: ClaimBody, request: Request) -> dict:
    _require_secret(request)
    db = SessionLocal()
    try:
        rows = gateway.claim(db, limit=body.limit)
        return {"requests": [gateway.request_payload(r) for r in rows]}
    finally:
        db.close()


@internal_router.post("/internal/gateway/respond")
async def respond(request: Request) -> dict:
    _require_secret(request)
    content_type = (request.headers.get("content-type") or "").lower()
    db = SessionLocal()
    try:
        if content_type.startswith("multipart/form-data"):
            form = await request.form()
            request_id = str(form.get("id") or "")
            upload = form.get("file")
            if not request_id or upload is None or not hasattr(upload, "read"):
                raise HTTPException(status_code=422, detail="multipart respond needs id + file")
            # Reject terminal/expired/kind-mismatched rows BEFORE any
            # file is written, so a rejected respond leaves no orphan.
            gateway.sweep_expired(db)
            row = db.get(GatewayRequest, request_id)
            if row is None:
                raise HTTPException(status_code=404, detail="gateway request not found")
            if row.status in gateway.TERMINAL:
                raise HTTPException(
                    status_code=409, detail=f"gateway request already {row.status}"
                )
            if row.kind not in {"image", "video"}:
                raise HTTPException(
                    status_code=422, detail="multipart respond is for image/video requests"
                )
            # Stream with a hard cap: read() unbounded would load an
            # arbitrarily large body into RAM before the size check.
            chunks: list[bytes] = []
            total = 0
            while True:
                chunk = await upload.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > _MAX_MEDIA_BYTES:
                    raise HTTPException(status_code=413, detail="media file too large")
                chunks.append(chunk)
            data = b"".join(chunks)
            if not data:
                raise HTTPException(status_code=422, detail="media file is empty")
            ctype = (getattr(upload, "content_type", "") or "").split(";")[0].strip().lower()
            ext = _MEDIA_EXT.get(ctype) or os.path.splitext(getattr(upload, "filename", "") or "")[1].lower()
            if ext not in set(_MEDIA_EXT.values()):
                ext = ".mp4" if row.kind == "video" else ".png"
                ctype = ctype or (mimetypes.guess_type(f"x{ext}")[0] or "application/octet-stream")
            # Wave 19: content-type/filename are claims, not proof —
            # the stored extension drives serving mime, so verify the
            # container magic matches before anything is written.
            _magic_ok = {
                ".png": data.startswith(b"\x89PNG\r\n\x1a\n"),
                ".jpg": data.startswith(b"\xff\xd8\xff"),
                ".jpeg": data.startswith(b"\xff\xd8\xff"),
                ".webp": len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP",
                ".gif": data.startswith((b"GIF87a", b"GIF89a")),
                ".mp4": len(data) >= 12 and data[4:8] == b"ftyp",
                ".mov": len(data) >= 12 and data[4:8] == b"ftyp",
                ".webm": data.startswith(b"\x1a\x45\xdf\xa3"),
            }.get(ext, False)
            if not _magic_ok:
                raise HTTPException(
                    status_code=422,
                    detail="media file content does not match its type")
            from backend.media_engine.storage import get_media_storage

            storage = get_media_storage()
            key = f"gateway/{row.kind}/{row.id}{ext}"
            try:
                media_url = storage.put_bytes(key=key, data=data, content_type=ctype)
            except RuntimeError as exc:
                # e.g. DB media per-file/quota cap: clear 413/507, not 500.
                raise HTTPException(
                    status_code=getattr(exc, "status_code", 500),
                    detail=safe_error_message(
                        exc, "That file could not be stored. Try again."),
                ) from exc
            try:
                done = gateway.respond(db, request_id=request_id, media_url=media_url)
            except gateway.GatewayError as exc:
                # Lost a race with fail/expiry/another respond after
                # the write: remove the file rather than orphan it.
                try:
                    storage.delete(key=key)
                except Exception:
                    logger.exception("could not delete rejected gateway media %s", key)
                raise _gateway_http(exc) from exc
            if done is None:
                try:
                    storage.delete(key=key)
                except Exception:
                    logger.exception("could not delete rejected gateway media %s", key)
                raise HTTPException(status_code=404, detail="gateway request not found")
        else:
            try:
                payload = await request.json()
            except Exception:
                raise HTTPException(status_code=422, detail="respond needs a JSON body") from None
            if not isinstance(payload, dict):
                raise HTTPException(status_code=422, detail="respond needs a JSON object")
            try:
                body = RespondBody(**payload)
            except Exception:
                raise HTTPException(status_code=422, detail="invalid respond body") from None
            try:
                done = gateway.respond(
                    db,
                    request_id=body.id,
                    response_text=body.response_text,
                    media_url=body.media_url,
                )
            except gateway.GatewayError as exc:
                raise _gateway_http(exc) from exc
            if done is None:
                raise HTTPException(status_code=404, detail="gateway request not found")
        return {"ok": True, "request": gateway.status_payload(done)}
    finally:
        db.close()


@internal_router.post("/internal/gateway/fail")
def fail(body: FailBody, request: Request) -> dict:
    _require_secret(request)
    db = SessionLocal()
    try:
        try:
            row = gateway.fail(db, request_id=body.id, error=body.error)
        except gateway.GatewayError as exc:
            raise _gateway_http(exc) from exc
        if row is None:
            raise HTTPException(status_code=404, detail="gateway request not found")
        return {"ok": True, "request": gateway.status_payload(row)}
    finally:
        db.close()


@app_router.get("/health")
def hook_health(request: Request) -> dict:
    """Hook/agent pickup health for the dashboard + account page.

    Signed-in only; never prompts, responses, ids, or secrets.
    Wave 11: regular users (and API keys, even an admin's) get the
    aggregate view; detail fields are admin-only, mirroring
    ``require_admin`` (plan == "admin", session auth).
    """
    user = require_user(request)
    is_admin = (
        getattr(user, "plan", None) == "admin"
        and getattr(request.state, "auth_via", None) != "api_key"
    )
    db = SessionLocal()
    try:
        return {"health": gateway.hook_health(db, include_detail=is_admin)}
    finally:
        db.close()


@app_router.get("/limits")
def batch_limits(request: Request) -> dict:
    """Batch/queue limits the Studio and account UI state in plain copy."""
    require_user(request)
    return {"limits": gateway.batch_limits()}


@app_router.post("/media")
def request_media(body: MediaBody, request: Request) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    if body.kind not in {"image", "video"}:
        raise HTTPException(status_code=422, detail="Please choose an image or a video.")
    try:
        gateway.validate_params(body.params or {})
        # Reject an over-size batch before any quota is reserved.
        gateway.validate_batch_params(body.kind, body.params or {})
    except gateway.GatewayError as exc:
        raise _gateway_http(exc) from exc
    db = SessionLocal()
    try:
        # Daily quota + queued-work concurrency before enqueueing media
        # generation (image and video both draw on the image budget).
        from backend.models.gateway_request import GatewayRequest as _GR
        from backend.security.quotas import (
            check_generation_concurrency, reserve_generation,
            reserve_generation_slot)

        # Wave 63: count+reserve+enqueue serialized per user,
        # or concurrent media enqueues overshoot the cap.
        with reserve_generation_slot(owner_id, "gateway_media"):
            # Expired-but-unswept rows are not active work (wave 14):
            # counting them 429-blocked new media until some unrelated
            # enqueue/claim happened to sweep.
            from datetime import datetime, timezone

            from sqlalchemy import or_ as _or

            _now = datetime.now(timezone.utc)
            active = db.query(_GR).filter(
                _GR.user_id == owner_id, _GR.status.in_(["pending", "processing"]),
                _or(_GR.expires_at.is_(None), _GR.expires_at > _now),
            ).count()
            check_generation_concurrency(active)
            quota_token = reserve_generation(owner_id, "image")
            try:
                row = gateway.enqueue(
                    db,
                    kind=body.kind,
                    prompt={"prompt": body.prompt},
                    params=body.params or {},
                    user_id=owner_id,
                    # Tie the reservation to the row so a later
                    # fail/expire refunds it exactly once (wave 101);
                    # a deduped row stores no token and the refund
                    # below returns this call's reservation instead.
                    quota_token=quota_token,
                    quota_kind="image",
                    # Media takes longer than a text answer; give the
                    # agent a generous window before expiry.
                    ttl_seconds=max(settings.muse_gateway_timeout_s, 900),
                )
            except gateway.GatewayError as exc:
                # Enqueue never happened (queue full / invalid): the work
                # will not run, so give the reserved quota back instead
                # of burning the user's daily image budget on a 429.
                from backend.security.quotas import refund_generation

                refund_generation(owner_id, "image", token=quota_token)
                raise _gateway_http(exc) from exc
            except Exception:
                # Wave 59: a non-gateway enqueue failure (DB error) also
                # queued nothing — refund instead of leaking the charge.
                from backend.security.quotas import refund_generation

                refund_generation(owner_id, "image", token=quota_token)
                raise
            if getattr(row, "_ai_cache_deduped", False):
                # Identical request already pending/done: no new work was
                # queued, so the pre-reserved quota goes back.
                from backend.security.quotas import refund_generation

                refund_generation(owner_id, "image", token=quota_token)
            return {"request": gateway.status_payload(row)}
    finally:
        db.close()


@app_router.get("/requests/{request_id}")
def request_status(request_id: str, request: Request) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    db = SessionLocal()
    try:
        gateway.sweep_expired(db)
        row = db.get(GatewayRequest, request_id)
        # Strict ownership: system rows (user_id NULL) are not
        # readable by any signed-in user either.
        if row is None or row.user_id != owner_id:
            raise HTTPException(status_code=404, detail="That request could not be found — it may have been removed.")
        return {"request": gateway.status_payload(row)}
    finally:
        db.close()
