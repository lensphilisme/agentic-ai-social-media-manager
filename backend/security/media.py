import mimetypes
from pathlib import Path, PurePosixPath
import re
from urllib.parse import unquote, urlsplit
from fastapi import HTTPException
from backend.models.agent import Agent
from config.settings import settings

MAX_MEDIA_BYTES = 24 * 1024 * 1024


def private_key(url: str) -> str | None:
    try:
        parsed = urlsplit(url)
    except ValueError:
        raise HTTPException(400, 'Invalid media URL') from None
    allowed_host = urlsplit(settings.public_base_url or '').netloc
    if parsed.scheme and parsed.netloc not in {allowed_host, 'localhost:8000', '127.0.0.1:8000', 'backend:8000'}:
        return None
    path = unquote(parsed.path)
    if not path.startswith('/media-files/'):
        return None
    key = path[len('/media-files/'):]
    if not key or '\\' in key or any(part in {'.', '..'} for part in key.split('/')) or PurePosixPath(key).is_absolute():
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


def read_media(key: str) -> tuple[bytes, str]:
    root = Path(settings.media_local_dir).resolve()
    path = (root / key).resolve()
    if root not in path.parents or not path.is_file():
        if settings.media_storage != 's3' or root not in path.parents:
            raise HTTPException(404, 'Media not found')
        from backend.media_engine.storage.s3 import build_s3_storage_from_settings
        store = build_s3_storage_from_settings()
        try:
            obj = store._client.get_object(Bucket=store._cfg.bucket, Key=key)
            stream = obj['Body']
            try:
                if int(obj.get('ContentLength', 0)) > MAX_MEDIA_BYTES:
                    raise HTTPException(413, 'Media exceeds preview limit')
                data = stream.read(MAX_MEDIA_BYTES + 1)
            finally:
                stream.close()
            if len(data) > MAX_MEDIA_BYTES:
                raise HTTPException(413, 'Media exceeds preview limit')
            return data, obj.get('ContentType') or 'application/octet-stream'
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(404, 'Media unavailable') from None
    if path.stat().st_size > MAX_MEDIA_BYTES:
        raise HTTPException(413, 'Media exceeds preview limit')
    return path.read_bytes(), mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
