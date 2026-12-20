"""Meta data-deletion callback + confirmation-code status (public routes).

Mounted outside the authenticated api_router in backend/api/main.py: Meta
calls the callback with no user session — the signed_request HMAC (app
secret) is its credential — and the status URL is a capability URL keyed
by the unguessable confirmation code. Register in the Meta app dashboard
(App settings → Basic → User Data Deletion → Data Deletion Callback URL):

    https://<backend-host>/facebook/data-deletion-callback
"""

from __future__ import annotations

from urllib.parse import parse_qs

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from backend.integrations.facebook import data_deletion
from backend.integrations.facebook.oauth import pending_connections
from config.settings import settings

router = APIRouter()


def _status_url(request: Request, confirmation_code: str) -> str:
    base = settings.resolved_public_base_url() or str(request.base_url)
    return f"{base.rstrip('/')}/facebook/data-deletion-status/{confirmation_code}"


@router.post("/facebook/data-deletion-callback")
async def facebook_data_deletion_callback(request: Request) -> JSONResponse:
    # Meta posts application/x-www-form-urlencoded with one signed_request
    # field. Parse the body directly (size-capped) instead of depending on
    # multipart form handling.
    body = await request.body()
    if len(body) > data_deletion.MAX_SIGNED_REQUEST_BYTES * 2:
        raise HTTPException(400, "Invalid signed_request")
    try:
        fields = parse_qs(body.decode("utf-8"), keep_blank_values=True)
    except UnicodeDecodeError:
        raise HTTPException(400, "Invalid signed_request") from None
    signed_request = (fields.get("signed_request") or [""])[0]
    try:
        # HMAC + issued_at freshness (7-day window, 5-min future skew).
        parsed = data_deletion.parse_signed_request_detailed(signed_request)
    except RuntimeError:
        raise HTTPException(503, "Data deletion callback is not configured") from None
    except data_deletion.InvalidSignedRequest:
        raise HTTPException(400, "Invalid signed_request") from None

    from backend.db.session import SessionLocal

    db = SessionLocal()
    try:
        # Idempotent: an exact replay returns the original confirmation
        # code and deletes/counts nothing again.
        confirmation_code, replayed = data_deletion.process_deletion_request(
            db, parsed
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    if not replayed:
        # Parked Facebook Login discoveries hold Page tokens in memory; a
        # deletion request must not leave them connectable. (Not on
        # replay: a discovery parked after the original deletion belongs
        # to a fresh reconnection the replay must not disturb.)
        pending_connections.purge_facebook_user(parsed.facebook_user_id)
    return JSONResponse(
        {
            "url": _status_url(request, confirmation_code),
            "confirmation_code": confirmation_code,
        }
    )


@router.get("/facebook/data-deletion-status/{confirmation_code}")
def facebook_data_deletion_status(confirmation_code: str) -> dict:
    from backend.db.session import SessionLocal
    from backend.models.data_deletion import DataDeletionRequest

    db = SessionLocal()
    try:
        row = (
            db.query(DataDeletionRequest)
            .filter(DataDeletionRequest.confirmation_code == confirmation_code)
            .one_or_none()
        )
        if row is None:
            raise HTTPException(404, "Unknown confirmation code")
        return {
            "confirmation_code": row.confirmation_code,
            "status": row.status,
            "requested_at": row.created_at.isoformat() if row.created_at else None,
            "completed_at": row.completed_at.isoformat() if row.completed_at else None,
            "pages_disconnected": int((row.detail or {}).get("pages_disconnected", 0)),
        }
    finally:
        db.close()
