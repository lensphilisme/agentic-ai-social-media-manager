import logging
import mimetypes
from pathlib import Path, PurePosixPath
import re
from urllib.parse import unquote, urlsplit
from fastapi import HTTPException
from backend.models.agent import Agent
from config.settings import settings

MAX_MEDIA_BYTES = 24 * 1024 * 1024

logger = logging.getLogger(__name__)


def _read_limit() -> int:
    # DB-stored media may legitimately be up to the per-file cap; serving
    # must not 413 a file storage accepted.
    try:
        return max(MAX_MEDIA_BYTES, int(settings.media_db_max_file_bytes or 0))
    except Exception:
        return MAX_MEDIA_BYTES


def private_key(url: str) -> str | None:
    try:
        parsed = urlsplit(url)
    except ValueError:
        raise HTTPException(400, 'Invalid media URL') from None
    allowed_hosts = {
        urlsplit(settings.public_base_url or '').netloc,
        urlsplit(getattr(settings, 'render_external_url', None) or '').netloc,
        urlsplit(settings.resolved_public_base_url() or '').netloc,
        'localhost:8000', '127.0.0.1:8000', 'backend:8000',
    }
    if parsed.scheme and parsed.netloc not in allowed_hosts:
        return None
    path = unquote(parsed.path)
    if not path.startswith('/media-files/'):
        return None
    key = path[len('/media-files/'):]
    if (not key or len(key) > 1024 or '\\' in key
            or any(ord(c) < 33 or ord(c) == 127 for c in key)
            or '//' in key or key.endswith('/')
            or any(part in {'.', '..'} for part in key.split('/'))
            or PurePosixPath(key).is_absolute()):
        raise HTTPException(400, 'Invalid private media path')
    return key


def check_media_owner(db, key: str | None, user_id: int):
    if key is None:
        raise HTTPException(404, 'Media not found')
    account_match = re.match(r'user_(\d+)/misc/', key)
    if account_match and int(account_match.group(1)) == user_id:
        return
    # P2 fix: manual media is stored user-owned under manual_uploads/ and
    # screenshots/ (template renders, uploads, carousel slides, screenshot
    # captures). Those paths 404'd here before — the gate only knew
    # user_<id>/misc/ and agent_<id>/ — so every /media-files/ preview in
    # Manual Studio was broken. Same strength as the misc rule: the id in
    # the path must equal the requesting user.
    manual_match = re.match(r'(?:manual_uploads|screenshots)/user_(\d+)/', key)
    if manual_match and int(manual_match.group(1)) == user_id:
        return
    # Owned generated-media prefixes whose paths carry no user id:
    # ownership is resolved from the owning row, never assumed.
    # - gateway/<kind>/<request_id>.<ext>  -> GatewayRequest.user_id
    # - captions/<job_id>_captioned.* | captions/<job_id>.srt |
    #   captions/<upload> (matched to a job's stored paths) -> CaptionJob
    # - captions/user_<id>/... and video_pipeline/user_<id>/... (new
    #   writers namespace by owner; legacy un-namespaced clips have no
    #   owner row and stay denied rather than leaking across accounts)
    owned_match = re.match(r'(?:captions|video_pipeline)/user_(\d+)/', key)
    if owned_match and int(owned_match.group(1)) == user_id:
        return
    if db is not None:
        # Durable DB media records its owner at write time; a matching
        # owner allows keys whose path carries no user/agent id (e.g.
        # channel_assets/...). Mismatch/absent falls through to the
        # existing rules below — never widens access beyond the owner.
        try:
            from sqlalchemy import select as _select
            from backend.models.media_blob import MediaBlob
            # Savepoint: a missing table (pre-migration) must not poison
            # the caller's transaction on Postgres.
            with db.begin_nested():
                blob_owner = db.execute(
                    _select(MediaBlob.owner_user_id).where(MediaBlob.key == key)
                ).scalar_one_or_none()
            if blob_owner is not None and int(blob_owner) == user_id:
                return
        except Exception:
            pass
        gateway_match = re.match(r'gateway/(?:image|video)/([A-Za-z0-9-]{8,64})\.[A-Za-z0-9]+$', key)
        if gateway_match:
            from backend.models.gateway_request import GatewayRequest
            row = db.get(GatewayRequest, gateway_match.group(1))
            if row is not None and row.user_id == user_id:
                return
            raise HTTPException(404, 'Media not found')
        video_match = re.match(r'video_pipeline/([A-Za-z0-9-]{8,64})/', key)
        if video_match:
            from backend.models.operations import Job
            row = db.get(Job, video_match.group(1))
            if row is not None and row.kind == 'long_to_shorts' and row.user_id == user_id:
                return
            raise HTTPException(404, 'Media not found')
        caption_match = re.match(r'captions/(\d+)(?:_captioned\.[A-Za-z0-9]+|\.srt)$', key)
        if key.startswith('captions/'):
            from backend.models.caption_job import CaptionJob
            job = db.get(CaptionJob, int(caption_match.group(1))) if caption_match else None
            if job is None:
                name = key.rsplit('/', 1)[-1]
                job = next((j for j in db.query(CaptionJob).filter(CaptionJob.user_id == user_id).order_by(CaptionJob.id.desc()).limit(500).all()
                            if any((getattr(j, f) or '').replace('\\', '/').rsplit('/', 1)[-1] == name
                                   for f in ('source_path', 'srt_path', 'output_path'))), None)
            if job is not None and job.user_id == user_id:
                return
            raise HTTPException(404, 'Media not found')
    match = re.match(r'(?:screenshots/)?agent_(\d+)/', key)
    if not match:
        raise HTTPException(404, 'Media not found')
    agent = db.get(Agent, int(match.group(1)))
    if not agent or agent.user_id != user_id:
        raise HTTPException(404, 'Media not found')



def validate_watermark_logo(value, *, user_id: int,
                            agent_id: int | None = None) -> str:
    """Normalize a watermark logo reference to an OWN-media key (Wave 114).

    The stored value used to be a free-form local path handed straight
    to ``Image.open`` at render time: any signed-in user could point it
    at another tenant's predictable media file (or any image on the
    server filesystem) and have it pasted into their own generated
    image. Only a media key inside the owner's own prefixes is a logo
    now — ``/media-files/<key>`` or the bare key; absolute paths, URLs,
    traversal and foreign prefixes raise ValueError. Empty stays empty
    (text-only watermark). ``agent_<id>/`` keys need the agent id so a
    create (no agent yet) cannot claim another agent's renders; the
    owner can PATCH the logo in once the influencer exists.
    """
    raw = str(value or "").strip()
    if not raw:
        return ""
    if len(raw) > 500:
        raise ValueError("Watermark logo reference is too long")
    key = raw[len("/media-files/"):] if raw.startswith("/media-files/") else raw
    if (key.startswith(("/", "\\")) or "\\" in key or "://" in key
            or any(ord(c) < 33 or ord(c) == 127 for c in key)
            or "//" in key or key.endswith("/")
            or any(part in {".", ".."} for part in key.split("/"))):
        raise ValueError(
            "Watermark logo must be one of your uploaded media files")
    uid = int(user_id)
    own_prefixes = (
        f"manual_uploads/user_{uid}/", f"screenshots/user_{uid}/",
        f"user_{uid}/misc/", f"captions/user_{uid}/",
        f"video_pipeline/user_{uid}/",
    )
    if key.startswith(own_prefixes):
        return key
    if agent_id is not None and key.startswith(
            (f"agent_{int(agent_id)}/", f"screenshots/agent_{int(agent_id)}/")):
        return key
    raise ValueError("Watermark logo must be one of your uploaded media files")


def _storage_kind() -> str:
    try:
        from backend.media_engine.storage import resolved_media_storage_kind
        return resolved_media_storage_kind()
    except Exception:
        return 'local'


def _local_path(key: str) -> Path | None:
    root = Path(settings.media_local_dir).resolve()
    path = (root / key).resolve()
    if root not in path.parents:
        return None
    return path


def _s3_configured() -> bool:
    return bool(settings.s3_bucket and settings.s3_access_key_id and settings.s3_secret_access_key)


def _sources() -> list[str]:
    """Read order. DB first when it is the selected backend (durable
    copy wins over a stale ephemeral file); local first otherwise
    (existing behavior), with the other stores as fallbacks so media
    survives backend switches and pre-migration local files still serve."""
    kind = _storage_kind()
    if kind == 'db':
        order = ['db', 'local']
    elif kind == 's3':
        order = ['local', 's3', 'db']
    else:
        order = ['local', 'db']
    if kind == 'db' and _s3_configured():
        order.append('s3')
    return order


def _stat_source(source: str, key: str) -> tuple[int, str] | None:
    if source == 'local':
        path = _local_path(key)
        if path is None or not path.is_file():
            return None
        return path.stat().st_size, mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
    if source == 'db':
        from backend.media_engine.storage.db import DbMediaStorage
        return DbMediaStorage().stat(key=key)
    if source == 's3':
        if not _s3_configured():
            return None
        try:
            from backend.media_engine.storage.s3 import build_s3_storage_from_settings
            return build_s3_storage_from_settings().stat(key=key)
        except Exception:
            return None
    return None


def _resolve(key: str) -> tuple[str, int, str]:
    for source in _sources():
        found = _stat_source(source, key)
        if found is not None:
            return source, found[0], found[1]
    raise HTTPException(404, 'Media not found')


def stat_media(key: str) -> tuple[int, str]:
    """(size, mime) for a media key across DB/local/S3, or 404."""
    _source, size, mime = _resolve(key)
    return size, mime


def _lazy_ingest(key: str, data: bytes, mime: str) -> None:
    """Best-effort: a local file read while MEDIA_STORAGE=db (written by
    a direct-to-disk path that bypasses storage) is copied into the DB
    so it survives the next redeploy. Never fails the read; quota/cap
    rejections are logged with the clear storage message."""
    if _storage_kind() != 'db':
        return
    try:
        from backend.media_engine.storage.db import DbMediaStorage
        store = DbMediaStorage()
        if store.stat(key=key) is None:
            store.put_bytes(key=key, data=data, content_type=mime)
    except Exception as exc:
        logger.warning('media lazy-ingest skipped for %s: %s', key, exc)


def read_media(key: str) -> tuple[bytes, str]:
    source, size, mime = _resolve(key)
    if size > _read_limit():
        raise HTTPException(413, 'Media exceeds preview limit')
    if source == 'local':
        path = _local_path(key)
        data = path.read_bytes()
        _lazy_ingest(key, data, mime)
        return data, mime
    if source == 'db':
        from backend.media_engine.storage.db import DbMediaStorage
        found = DbMediaStorage().get_bytes(key=key)
        if found is None:
            raise HTTPException(404, 'Media not found')
        return found
    # s3
    try:
        from backend.media_engine.storage.s3 import build_s3_storage_from_settings
        found = build_s3_storage_from_settings().get_bytes(key=key)
    except Exception:
        found = None
    if found is None:
        raise HTTPException(404, 'Media unavailable')
    if len(found[0]) > _read_limit():
        raise HTTPException(413, 'Media exceeds preview limit')
    return found


def read_media_range(key: str, start: int, end: int | None) -> tuple[bytes, str, int]:
    """(slice, mime, total) for HTTP Range serving (Instagram/video
    fetchers). Slices in SQL / on disk / via S3 Range where possible."""
    source, size, mime = _resolve(key)
    if start >= size:
        return b'', mime, size
    stop = size - 1 if end is None else min(end, size - 1)
    if source == 'local':
        path = _local_path(key)
        if size <= _read_limit():
            data = path.read_bytes()
            _lazy_ingest(key, data, mime)
            return data[start:stop + 1], mime, size
        with path.open('rb') as fh:
            fh.seek(start)
            return fh.read(stop - start + 1), mime, size
    if source == 'db':
        from backend.media_engine.storage.db import DbMediaStorage
        found = DbMediaStorage().get_range(key=key, start=start, end=stop)
        if found is None:
            raise HTTPException(404, 'Media not found')
        return found
    try:
        from backend.media_engine.storage.s3 import build_s3_storage_from_settings
        found = build_s3_storage_from_settings().get_range(key=key, start=start, end=stop)
    except Exception:
        found = None
    if found is None:
        raise HTTPException(404, 'Media unavailable')
    return found
