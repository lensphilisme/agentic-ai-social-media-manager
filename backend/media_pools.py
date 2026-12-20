"""User media pools: product screenshots + raw footage (wave 4).

The honest supply for the two pool motion templates:

- ``product`` pool -> ``product-video`` (the user's own product
  screenshots/photos; AI art never stands in for their product).
- ``footage`` pool -> ``raw_footage_topic_video`` (the user's own
  real clips, one per comparison side; AI art never stands in for
  footage).

Everything here is ownership-scoped by ``user_id``: list, count,
pick, materialize and delete only ever touch the owner's rows.
Bytes go through the media storage factory (durable DB blobs in
production) under ``manual_uploads/user_<id>/media-pools/...`` so
the existing private-media owner gate serves previews unchanged.

Validation is real, not extension-only: product images must decode
as images >=256px on the short side; footage must ffprobe as a
video >=2s. Caps mirror the manual upload / DB media caps.
"""
from __future__ import annotations

import io
import json
import logging
import re
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select

logger = logging.getLogger(__name__)

POOL_KINDS = ("product", "footage")

PRODUCT_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
FOOTAGE_SUFFIXES = {".mp4", ".mov", ".webm"}
POOL_SUFFIXES = {"product": PRODUCT_SUFFIXES,
                 "footage": FOOTAGE_SUFFIXES}

MAX_POOL_BYTES = {"product": 16 * 1024 * 1024,
                  "footage": 32 * 1024 * 1024}
MAX_POOL_ITEMS = 60  # per kind per user; DB media cap is the real wall
# Decompression-bomb guard: a small solid-colour PNG can declare tens
# of megapixels and OOM the 512MB tier when a renderer decodes it.
MAX_POOL_PIXELS = 40_000_000  # 40 MP, far above any phone photo need


class MediaPoolError(RuntimeError):
    """Pool validation/ownership failure, message safe to show."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _check_kind(kind: str) -> str:
    kind = str(kind or "").strip().lower()
    if kind not in POOL_KINDS:
        raise MediaPoolError(
            f"Unknown media pool {kind!r} — expected 'product' or "
            "'footage'.", status_code=404)
    return kind


def _probe_footage_bytes(data: bytes, suffix: str) -> dict:
    """ffprobe uploaded footage from a temp file (duration + size)."""
    import tempfile

    with tempfile.NamedTemporaryFile(
            suffix=suffix, delete=True) as tmp:
        tmp.write(data)
        tmp.flush()
        proc = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries",
             "stream=codec_type,width,height:format=duration",
             "-of", "json", tmp.name],
            capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise MediaPoolError(
            "That file could not be read as a video — upload a real "
            "MP4/MOV/WebM clip.")
    info = json.loads(proc.stdout or "{}")
    video = [s for s in info.get("streams", [])
             if s.get("codec_type") == "video"]
    if not video:
        raise MediaPoolError(
            "That file has no video stream — the footage pool needs "
            "real video clips.")
    duration = float(info.get("format", {}).get("duration") or 0)
    if duration < 2.0:
        raise MediaPoolError(
            f"That clip is only {duration:.1f}s — footage clips "
            "need at least 2 seconds for the comparison template.")
    return {"duration_seconds": round(duration, 2),
            "width": video[0].get("width"),
            "height": video[0].get("height")}


def validate_pool_upload(kind: str, filename: str,
                         data: bytes) -> dict:
    """Validate one upload; returns measured metadata."""
    kind = _check_kind(kind)
    suffix = Path(filename or "").suffix.lower()
    allowed = POOL_SUFFIXES[kind]
    if suffix not in allowed:
        raise MediaPoolError(
            f"The {kind} pool accepts {sorted(allowed)} files, not "
            f"{suffix or '(no extension)'}.")
    if not data:
        raise MediaPoolError("Uploaded file is empty.")
    cap = MAX_POOL_BYTES[kind]
    if len(data) > cap:
        raise MediaPoolError(
            f"Uploaded file is {len(data) / 1048576:.1f} MB; the "
            f"{kind} pool cap is {cap // 1048576} MB per file.",
            status_code=413)
    if kind == "product":
        try:
            from PIL import Image

            with Image.open(io.BytesIO(data)) as img:
                img.verify()
            with Image.open(io.BytesIO(data)) as img:
                width, height = img.size
        except Exception as exc:
            raise MediaPoolError(
                "That file is not a readable image — upload a real "
                "product screenshot or photo (PNG/JPG/WebP).") from exc
        if width * height > MAX_POOL_PIXELS:
            raise MediaPoolError(
                f"That image is {width}x{height} "
                f"({width * height / 1e6:.0f} MP); product media is "
                f"capped at {MAX_POOL_PIXELS // 1_000_000} MP — "
                "resize it and re-upload.", status_code=413)
        if min(width, height) < 256:
            raise MediaPoolError(
                f"That image is {width}x{height}; product media "
                "needs at least 256px on the short side.")
        return {"width": width, "height": height,
                "duration_seconds": None,
                "content_type": f"image/{suffix.lstrip('.')}"
                .replace("jpg", "jpeg")}
    meta = _probe_footage_bytes(data, suffix)
    meta["content_type"] = {
        ".mp4": "video/mp4", ".mov": "video/quicktime",
        ".webm": "video/webm"}[suffix]
    return meta


def pool_counts(db, user_id: int) -> dict:
    """{kind: count} for one user (rotation + picker eligibility)."""
    from backend.models.media_pool import MediaPoolItem

    counts = {kind: 0 for kind in POOL_KINDS}
    if db is None or not user_id:
        return counts
    rows = db.execute(
        select(MediaPoolItem.pool_kind, func.count())
        .where(MediaPoolItem.user_id == int(user_id))
        .group_by(MediaPoolItem.pool_kind)).all()
    for kind, n in rows:
        if kind in counts:
            counts[kind] = int(n)
    return counts


def list_pool_items(db, user_id: int, kind: str | None = None) -> list:
    from backend.models.media_pool import MediaPoolItem

    query = (select(MediaPoolItem)
             .where(MediaPoolItem.user_id == int(user_id))
             .order_by(MediaPoolItem.created_at.desc(),
                       MediaPoolItem.id.desc()))
    if kind is not None:
        query = query.where(
            MediaPoolItem.pool_kind == _check_kind(kind))
    return list(db.execute(query).scalars().all())


def add_pool_item(db, *, user_id: int, kind: str, filename: str,
                  data: bytes, label: str = "",
                  storage=None):
    """Validate + store one upload; returns the MediaPoolItem row."""
    from backend.models.media_pool import MediaPoolItem

    kind = _check_kind(kind)
    meta = validate_pool_upload(kind, filename, data)
    if pool_counts(db, user_id)[kind] >= MAX_POOL_ITEMS:
        raise MediaPoolError(
            f"Your {kind} pool already holds {MAX_POOL_ITEMS} "
            "items — delete some before uploading more.",
            status_code=413)
    safe_name = re.sub(
        r"[^A-Za-z0-9._-]+", "-",
        Path(filename or "upload").name)[:120] or "upload"
    key = (f"manual_uploads/user_{int(user_id)}/media-pools/"
           f"{kind}/{uuid.uuid4().hex[:12]}-{safe_name}")
    if storage is None:
        from backend.media_engine.storage import get_media_storage

        storage = get_media_storage()
    try:
        url = storage.put_bytes(
            key=key, data=data,
            content_type=meta["content_type"])
    except RuntimeError as exc:
        raise MediaPoolError(
            str(exc),
            status_code=getattr(exc, "status_code", 507)) from exc
    item = MediaPoolItem(
        user_id=int(user_id), pool_kind=kind,
        label=str(label or "").strip()[:160],
        filename=safe_name, content_type=meta["content_type"],
        size_bytes=len(data), storage_key=key, media_url=url,
        width=meta.get("width"), height=meta.get("height"),
        duration_seconds=meta.get("duration_seconds"),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def delete_pool_item(db, *, user_id: int, kind: str,
                     item_id: int, storage=None) -> bool:
    """Delete one owned item + its bytes. False when not owned."""
    from backend.models.media_pool import MediaPoolItem

    kind = _check_kind(kind)
    item = db.execute(
        select(MediaPoolItem).where(
            MediaPoolItem.id == int(item_id),
            MediaPoolItem.user_id == int(user_id),
            MediaPoolItem.pool_kind == kind)).scalar_one_or_none()
    if item is None:
        return False
    key = item.storage_key
    db.delete(item)
    db.commit()
    try:
        if storage is None:
            from backend.media_engine.storage import get_media_storage

            storage = get_media_storage()
        storage.delete(key=key)
    except Exception:
        logger.warning(
            "media pool byte delete failed for %s", key,
            exc_info=True)
    return True


def pick_pool_items(db, *, user_id: int, kind: str,
                    limit: int) -> list:
    """Least-recently-used items first (rotation through the pool)."""
    from backend.models.media_pool import MediaPoolItem

    kind = _check_kind(kind)
    rows = db.execute(
        select(MediaPoolItem)
        .where(MediaPoolItem.user_id == int(user_id),
               MediaPoolItem.pool_kind == kind)
        .order_by(MediaPoolItem.last_used_at.asc().nulls_first(),
                  MediaPoolItem.use_count.asc(),
                  MediaPoolItem.id.asc())
        .limit(max(1, int(limit)))).scalars().all()
    return list(rows)


def mark_pool_items_used(db, items) -> None:
    now = datetime.now(timezone.utc)
    for item in items or []:
        item.use_count = int(item.use_count or 0) + 1
        item.last_used_at = now
    if items:
        db.commit()


def materialize_pool_items(items, dest_dir, *, storage=None) -> list:
    """Write pool bytes to local files for the render builders.

    Returns local Paths in item order. A missing blob raises
    MediaPoolError naming the item — the render fails honestly
    instead of substituting anything.
    """
    if storage is None:
        from backend.media_engine.storage import get_media_storage

        storage = get_media_storage()
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    paths = []
    for item in items or []:
        found = storage.get_bytes(key=item.storage_key)
        if not found or not found[0]:
            raise MediaPoolError(
                f"Pool item {item.filename!r} is missing from "
                "media storage — delete it and re-upload. "
                "Refusing to substitute AI art.", status_code=507)
        suffix = Path(item.filename).suffix.lower() or ".bin"
        path = dest / f"pool{item.id}{suffix}"
        path.write_bytes(found[0])
        paths.append(path)
    return paths


def pool_item_public(item) -> dict:
    return {
        "id": item.id,
        "pool_kind": item.pool_kind,
        "label": item.label or "",
        "filename": item.filename,
        "content_type": item.content_type,
        "size_bytes": int(item.size_bytes or 0),
        "media_url": item.media_url,
        "width": item.width,
        "height": item.height,
        "duration_seconds": item.duration_seconds,
        "use_count": int(item.use_count or 0),
        "created_at": (item.created_at.isoformat()
                       if item.created_at else None),
    }


def pool_summary(db, user_id: int) -> dict:
    """Picker/UI summary: counts, minimums, readiness, items."""
    from backend.video_pipeline.motion_design import POOL_MIN_ITEMS

    counts = pool_counts(db, user_id)
    items = list_pool_items(db, user_id)
    return {
        "pools": {
            kind: {
                "count": counts[kind],
                "min_items": POOL_MIN_ITEMS[kind],
                "ready": counts[kind] >= POOL_MIN_ITEMS[kind],
                "items": [pool_item_public(i) for i in items
                          if i.pool_kind == kind],
            }
            for kind in POOL_KINDS
        }
    }
