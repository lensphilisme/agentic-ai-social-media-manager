from fastapi import APIRouter, Request, Response
from backend.db import session as db_session
from backend.security.auth import require_user
from backend.security.media import private_key, check_media_owner, read_media
from backend.security.signed_media import verify_signed_media
from backend.security.tenant import scope_session

router = APIRouter()


@router.get('/{key:path}')
def preview(key: str, request: Request, expires: str | None = None, sig: str | None = None):
    key = private_key('/media-files/' + key)
    if not verify_signed_media(key, expires, sig):
        # Normal path: signed-in owner only. The signed path above is for
        # Instagram's media fetcher — a short-lived HMAC over this exact
        # file (see backend/security/signed_media.py), nothing broader.
        user = require_user(request)
        db = db_session.SessionLocal()
        try:
            scope_session(db, user.id)
            check_media_owner(db, key, user.id)
        finally:
            db.close()
    data, mime = read_media(key)
    # SVG/HTML must never execute in the application's origin.
    if mime not in {'image/png', 'image/jpeg', 'image/webp', 'image/gif', 'video/mp4'}:
        mime = 'application/octet-stream'
    return Response(data, media_type=mime, headers={'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff', 'Content-Security-Policy': "default-src 'none'; sandbox", 'Content-Disposition': 'inline' if mime != 'application/octet-stream' else 'attachment'})
