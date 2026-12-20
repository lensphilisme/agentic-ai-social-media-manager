"""Media pools API (wave 4): the user's own product/footage uploads.

    GET    /media-pools                 summary + items (both pools)
    POST   /media-pools/{kind}          upload (multipart file+label)
    DELETE /media-pools/{kind}/{id}     delete one owned item

kind is ``product`` (screenshots for product-video) or ``footage``
(real clips for raw_footage_topic_video). Ownership-scoped: another
user's item is a 404, never a leak. Bytes live in durable media
storage; see backend/media_pools.py.
"""
from __future__ import annotations

from fastapi import (
    APIRouter, Depends, File, Form, HTTPException, Request, UploadFile,
)
from sqlalchemy.orm import Session

from backend import media_pools
from backend.db.session import get_db
from backend.security.auth import require_user
from backend.security.roles import effective_owner_id

router = APIRouter()


def _pool_error(exc: media_pools.MediaPoolError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("")
def get_media_pools(request: Request,
                    db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    return {"ok": True, **media_pools.pool_summary(db, owner_id)}


@router.post("/{kind}")
async def upload_pool_item(kind: str, request: Request,
                           file: UploadFile = File(...),
                           label: str = Form(""),
                           db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    cap = media_pools.MAX_POOL_BYTES.get(
        str(kind or "").strip().lower(), 16 * 1024 * 1024)
    data = await file.read(cap + 1)
    try:
        item = media_pools.add_pool_item(
            db, user_id=owner_id, kind=kind,
            filename=file.filename or "upload", data=data,
            label=label)
    except media_pools.MediaPoolError as exc:
        raise _pool_error(exc) from exc
    return {"ok": True, "item": media_pools.pool_item_public(item),
            **media_pools.pool_summary(db, owner_id)}


@router.delete("/{kind}/{item_id}")
def delete_pool_item(kind: str, item_id: int, request: Request,
                     db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    owner_id = effective_owner_id(request, user.id)
    try:
        deleted = media_pools.delete_pool_item(
            db, user_id=owner_id, kind=kind, item_id=item_id)
    except media_pools.MediaPoolError as exc:
        raise _pool_error(exc) from exc
    if not deleted:
        raise HTTPException(status_code=404,
                            detail="Pool item not found")
    return {"ok": True, **media_pools.pool_summary(db, owner_id)}
