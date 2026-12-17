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
"""
from __future__ import annotations

import hmac
import logging
import mimetypes
import os

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from backend.db.session import SessionLocal
from backend.errors import safe_error_message
from backend.gateway import service as gateway
from backend.models.gateway_request import GatewayRequest
from backend.security.auth import require_user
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
    if not hmac.compare_digest(provided, secret):
        raise HTTPException(status_code=401, detail="invalid gateway secret")


class ClaimBody(BaseModel):
    limit: int = Field(default=5, ge=1, le=20)


class RespondBody(BaseModel):
    id: str
    response_text: str | None = None
    media_url: str | None = None


class FailBody(BaseModel):
    id: str
    error: str = "gateway request failed"


def _gateway_http(exc: gateway.GatewayError) -> HTTPException:
    if isinstance(exc, gateway.GatewayConflict):
        return HTTPException(status_code=409, detail=safe_error_message(
            exc, "Gateway request is no longer pending."))
    if isinstance(exc, gateway.GatewayValidationError):
        return HTTPException(status_code=422, detail=safe_error_message(
            exc, "That gateway request could not be completed. Check the details and try again."))
    if isinstance(exc, gateway.GatewayQueueFull):
        return HTTPException(status_code=429, detail=safe_error_message(
            exc, "Gateway queue is full. Try again shortly."))
    return HTTPException(status_code=502, detail=safe_error_message(
        exc, "Gateway request failed. Try again in a moment."))


class MediaBody(BaseModel):
    kind: str  # image | video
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
            data = await upload.read()
            if not data:
                raise HTTPException(status_code=422, detail="media file is empty")
            if len(data) > _MAX_MEDIA_BYTES:
                raise HTTPException(status_code=413, detail="media file too large")
            ctype = (getattr(upload, "content_type", "") or "").split(";")[0].strip().lower()
            ext = _MEDIA_EXT.get(ctype) or os.path.splitext(getattr(upload, "filename", "") or "")[1].lower()
            if ext not in set(_MEDIA_EXT.values()):
                ext = ".mp4" if row.kind == "video" else ".png"
                ctype = ctype or (mimetypes.guess_type(f"x{ext}")[0] or "application/octet-stream")
            from backend.media_engine.storage import get_media_storage

            storage = get_media_storage()
            key = f"gateway/{row.kind}/{row.id}{ext}"
            try:
                media_url = storage.put_bytes(key=key, data=data, content_type=ctype)
            except RuntimeError as exc:
                # e.g. DB media per-file/quota cap: clear 413/507, not 500.
                raise HTTPException(
                    status_code=getattr(exc, "status_code", 500), detail=str(exc)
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
            body = RespondBody(**(await request.json()))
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


@app_router.post("/media")
def request_media(body: MediaBody, request: Request) -> dict:
    user = require_user(request)
    if body.kind not in {"image", "video"}:
        raise HTTPException(status_code=422, detail="kind must be image or video")
    try:
        gateway.validate_params(body.params or {})
    except gateway.GatewayError as exc:
        raise _gateway_http(exc) from exc
    db = SessionLocal()
    try:
        # Daily quota + queued-work concurrency before enqueueing media
        # generation (image and video both draw on the image budget).
        from backend.models.gateway_request import GatewayRequest as _GR
        from backend.security.quotas import check_generation_concurrency, reserve_generation

        active = db.query(_GR).filter(
            _GR.user_id == user.id, _GR.status.in_(["pending", "processing"])
        ).count()
        check_generation_concurrency(active)
        reserve_generation(user.id, "image")
        try:
            row = gateway.enqueue(
                db,
                kind=body.kind,
                prompt={"prompt": body.prompt},
                params=body.params or {},
                user_id=user.id,
                # Media takes longer than a text answer; give the
                # agent a generous window before expiry.
                ttl_seconds=max(settings.muse_gateway_timeout_s, 900),
            )
        except gateway.GatewayError as exc:
            raise _gateway_http(exc) from exc
        return {"request": gateway.status_payload(row)}
    finally:
        db.close()


@app_router.get("/requests/{request_id}")
def request_status(request_id: str, request: Request) -> dict:
    user = require_user(request)
    db = SessionLocal()
    try:
        gateway.sweep_expired(db)
        row = db.get(GatewayRequest, request_id)
        # Strict ownership: system rows (user_id NULL) are not
        # readable by any signed-in user either.
        if row is None or row.user_id != user.id:
            raise HTTPException(status_code=404, detail="gateway request not found")
        return {"request": gateway.status_payload(row)}
    finally:
        db.close()
