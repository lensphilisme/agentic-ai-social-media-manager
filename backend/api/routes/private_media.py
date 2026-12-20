from fastapi import APIRouter, HTTPException, Request, Response
from backend.db import session as db_session
from backend.security.auth import require_user
from backend.security.roles import effective_owner_id
from backend.security.media import private_key, check_media_owner, read_media, read_media_range, stat_media
from backend.security.signed_media import verify_signed_media
from backend.security.tenant import scope_session

router = APIRouter()

_SAFE_MIME = {'image/png', 'image/jpeg', 'image/webp', 'image/gif', 'video/mp4'}


def _parse_range(header: str | None, total: int) -> tuple[int, int] | None:
    """Single-range ``Range: bytes=...`` -> (start, end inclusive).

    Returns None for absent/multi-range headers (serve full body, which
    RFC 9110 allows). Raises 416 for a syntactically single range that
    cannot be satisfied. Video fetchers (Instagram) use ranges to probe
    and resume; DB/local/S3 reads slice without loading the whole file.
    """
    if not header or not header.strip().lower().startswith('bytes='):
        return None
    spec = header.strip()[len('bytes='):].strip()
    if ',' in spec or '-' not in spec:
        return None
    first, _, last = spec.partition('-')
    first, last = first.strip(), last.strip()
    try:
        if first == '':
            suffix = int(last)
            if suffix <= 0 or total == 0:
                raise ValueError
            return max(0, total - suffix), total - 1
        start = int(first)
        end = total - 1 if last == '' else min(int(last), total - 1)
    except ValueError:
        raise HTTPException(416, 'Range not satisfiable',
                            headers={'Content-Range': f'bytes */{total}'}) from None
    if start < 0 or start >= total or end < start:
        raise HTTPException(416, 'Range not satisfiable',
                            headers={'Content-Range': f'bytes */{total}'})
    return start, end


@router.api_route('/{key:path}', methods=['GET', 'HEAD'])
def preview(key: str, request: Request, expires: str | None = None, sig: str | None = None):
    key = private_key('/media-files/' + key)
    if not verify_signed_media(key, expires, sig):
        # Normal path: signed-in owner only. The signed path above is for
        # Instagram's media fetcher — a short-lived HMAC over this exact
        # file (see backend/security/signed_media.py), nothing broader.
        user = require_user(request)
        owner_id = effective_owner_id(request, user.id)
        db = db_session.SessionLocal()
        try:
            scope_session(db, owner_id)
            check_media_owner(db, key, owner_id)
        finally:
            db.close()
    total, mime = stat_media(key)
    # SVG/HTML must never execute in the application's origin.
    if mime not in _SAFE_MIME:
        mime = 'application/octet-stream'
    headers = {'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff',
               'Content-Security-Policy': "default-src 'none'; sandbox",
               'Content-Disposition': 'inline' if mime != 'application/octet-stream' else 'attachment',
               'Accept-Ranges': 'bytes'}
    headers['ETag'] = f'"{total}"'
    if request.method == 'HEAD':
        # Meta's fetcher probes with HEAD/Range first: answer from
        # stat alone — loading the whole blob for a HEAD is slow and
        # spikes RAM on the 512MB tier.
        headers['Content-Length'] = str(total)
        return Response(b'', media_type=mime, headers=headers)
    byte_range = _parse_range(request.headers.get('range'), total)
    if byte_range is not None:
        start, end = byte_range
        data, _mime, total = read_media_range(key, start, end)
        headers['Content-Range'] = f'bytes {start}-{start + len(data) - 1}/{total}'
        headers['Content-Length'] = str(len(data))
        return Response(data, status_code=206, media_type=mime, headers=headers)
    data, _mime = read_media(key)
    headers['Content-Length'] = str(len(data))
    return Response(data, media_type=mime, headers=headers)
