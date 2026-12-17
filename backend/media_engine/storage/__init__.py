"""Media storage selection: one factory every writer must use.

``MEDIA_STORAGE`` values:
- ``db``    Postgres bytea (media_blobs) — durable on Render+Neon free tier.
- ``local`` local disk under MEDIA_LOCAL_DIR — dev only; ephemeral on Render.
- ``s3``    S3-compatible bucket (requires S3_BUCKET + keys).
- ``auto``  (default) s3 when S3 credentials are fully configured, else
  ``db`` in production on Postgres, else ``local``.

Explicit values always win over auto-detection, so an operator who set
MEDIA_STORAGE=local on Render must change it to db (or remove it) to
get durable media — see docs/DEPLOYMENT.md.
"""
from __future__ import annotations

from config.settings import settings
from backend.media_engine.storage.base import MediaStorage, MediaStorageError

__all__ = ["get_media_storage", "resolved_media_storage_kind", "MediaStorage"]


def resolved_media_storage_kind() -> str:
    raw = (getattr(settings, "media_storage", None) or "auto").strip().lower()
    if raw in {"db", "database", "postgres", "postgresql"}:
        return "db"
    if raw in {"local", "s3"}:
        return raw
    if raw not in {"auto", ""}:
        raise MediaStorageError(
            f"MEDIA_STORAGE={raw!r} is not supported; use db, local, s3, or auto"
        )
    # auto
    if settings.s3_bucket and settings.s3_access_key_id and settings.s3_secret_access_key:
        return "s3"
    environment = (settings.environment or "local").strip().lower()
    database_url = (settings.database_url or "").strip().lower()
    if environment not in {"local", "development", "test"} and database_url.startswith("postgres"):
        return "db"
    return "local"


def get_media_storage() -> MediaStorage:
    kind = resolved_media_storage_kind()
    if kind == "db":
        from backend.media_engine.storage.db import DbMediaStorage

        return DbMediaStorage()
    if kind == "s3":
        from backend.media_engine.storage.s3 import build_s3_storage_from_settings

        return build_s3_storage_from_settings()
    from backend.media_engine.storage.local import LocalMediaStorage

    return LocalMediaStorage()
