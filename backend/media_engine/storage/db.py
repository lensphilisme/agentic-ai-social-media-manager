"""Durable media storage in the application Postgres (``media_blobs``).

Why this is the free-tier default: Render's web-service disk is
ephemeral (local media is lost on redeploy), S3/Vercel Blob/GitHub
storage all need a new account or token, and the Neon Postgres the app
already uses persists. The trade-off is database space (Neon free is
~0.5 GB total), so writes enforce three caps and fail loudly instead
of silently filling the database:

- per file:  ``MEDIA_DB_MAX_FILE_BYTES``  (default 32 MiB)
- per owner: ``MEDIA_DB_MAX_OWNER_BYTES`` (default 175 MiB)
- total:     ``MEDIA_DB_MAX_TOTAL_BYTES`` (default 350 MiB)

Re-putting the same key with identical bytes is a no-op (idempotent by
sha256), which makes the local->DB import script safely re-runnable.
Re-putting a key with different bytes replaces it; quota is charged
only the size delta.
"""
from __future__ import annotations

import hashlib
import logging
import re
import threading
from typing import Callable

from sqlalchemy import delete as sa_delete, func, select, text, update as sa_update
from sqlalchemy.exc import IntegrityError

from config.settings import settings
from backend.media_engine.storage.base import (
    MediaQuotaExceededError,
    MediaStorage,
    MediaTooLargeError,
    media_url,
    sanitize_key,
)

logger = logging.getLogger(__name__)

# Advisory-lock key serializing quota accounting across processes on
# Postgres (two concurrent puts must not both pass the total cap).
_QUOTA_LOCK = 1942194108

# In-process counterpart of the advisory lock: SQLite (local/tests)
# has no advisory locks, so concurrent puts each read the same total
# and all passed the cap (wave 99 probe: 8x60B into a 100B cap).
# Serializing put/delete in-process keeps caps exact on every
# dialect; Postgres still takes the advisory lock for multi-process.
_WRITE_LOCK = threading.RLock()

_OWNER_PATTERNS = (
    re.compile(r"user_(\d+)/"),
    re.compile(r"(?:manual_uploads|screenshots|captions|video_pipeline)/user_(\d+)/"),
)


def owner_user_id_for_key(key: str, db=None) -> int | None:
    """Best-effort owner derivation from a storage key.

    Direct patterns carry the user id in the path. ``agent_<id>/`` and
    ``gateway/<kind>/<request_id>`` resolve through their owning rows
    when a session is available. Unknown keys return None: they still
    count against the total cap, just not a per-owner cap.
    """
    for pattern in _OWNER_PATTERNS:
        match = pattern.match(key)
        if match:
            return int(match.group(1))
    if db is not None:
        agent_match = re.match(r"(?:screenshots/)?agent_(\d+)/", key)
        if agent_match:
            try:
                from backend.models.agent import Agent

                agent = db.get(Agent, int(agent_match.group(1)))
                return int(agent.user_id) if agent is not None else None
            except Exception:
                return None
        gateway_match = re.match(r"gateway/(?:image|video)/([A-Za-z0-9-]{8,64})\.[A-Za-z0-9]+$", key)
        if gateway_match:
            try:
                from backend.models.gateway_request import GatewayRequest

                row = db.get(GatewayRequest, gateway_match.group(1))
                return int(row.user_id) if row is not None and row.user_id else None
            except Exception:
                return None
    return None


def _mib(n: int) -> str:
    return f"{n / (1024 * 1024):.0f} MiB"


class DbMediaStorage(MediaStorage):
    """MediaStorage backed by the ``media_blobs`` table.

    ``session_factory`` is injectable for tests; production uses the
    app's ``SessionLocal`` (unscoped: storage is a background concern,
    ownership is enforced at the serving route, not here).
    """

    def __init__(
        self,
        session_factory: Callable | None = None,
        *,
        max_file_bytes: int | None = None,
        max_total_bytes: int | None = None,
        max_owner_bytes: int | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._max_file = max_file_bytes
        self._max_total = max_total_bytes
        self._max_owner = max_owner_bytes
        self._table_ready = False

    # -- plumbing ------------------------------------------------------
    def _sessions(self):
        if self._session_factory is not None:
            return self._session_factory
        from backend.db.session import SessionLocal

        return SessionLocal

    def _caps(self) -> tuple[int, int, int]:
        return (
            int(self._max_file if self._max_file is not None else settings.media_db_max_file_bytes),
            int(self._max_total if self._max_total is not None else settings.media_db_max_total_bytes),
            int(self._max_owner if self._max_owner is not None else settings.media_db_max_owner_bytes),
        )

    def _ensure_table(self, db) -> None:
        """Create media_blobs if migrations have not run yet.

        The table is also created by run_migrations (model registered in
        backend.models); this keeps a fresh deploy working even when
        AUTO_MIGRATE is off, with the same database user either way.
        """
        if self._table_ready:
            return
        from backend.models.media_blob import MediaBlob

        bind = db.get_bind()
        try:
            # Separate autocommit connection: DDL must not abort the
            # caller's transaction if another process creates it first.
            with bind.connect() as conn:
                MediaBlob.__table__.create(
                    bind=conn.execution_options(isolation_level="AUTOCOMMIT"),
                    checkfirst=True,
                )
        except Exception:
            logger.warning("media_blobs ensure-table failed; continuing", exc_info=True)
        self._table_ready = True

    # -- writes --------------------------------------------------------
    def put_bytes(self, *, key: str, data: bytes, content_type: str) -> str:
        from backend.models.media_blob import MediaBlob

        safe = sanitize_key(key)
        if not safe:
            raise MediaTooLargeError("Media storage key is empty")
        max_file, max_total, max_owner = self._caps()
        size = len(data)
        if size > max_file:
            raise MediaTooLargeError(
                f"Media file is {_mib(size)}; database media storage allows at most "
                f"{_mib(max_file)} per file (MEDIA_DB_MAX_FILE_BYTES). "
                "Use a smaller file or configure S3 storage (MEDIA_STORAGE=s3)."
            )
        with _WRITE_LOCK:
            return self._put_bytes_locked(safe, data, content_type, size, max_total, max_owner)

    def _put_bytes_locked(self, safe, data, content_type, size, max_total, max_owner) -> str:
        from backend.models.media_blob import MediaBlob

        digest = hashlib.sha256(data).hexdigest()
        ct = (content_type or "application/octet-stream").split(";", 1)[0].strip() or "application/octet-stream"

        for attempt in (1, 2):
            try:
                with self._sessions()() as db:
                    self._ensure_table(db)
                    if db.get_bind().dialect.name == "postgresql":
                        db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _QUOTA_LOCK})
                    # Columns only: never load the stored bytes to compare.
                    # Actual byte length, not size_bytes: a corrupt/
                    # hand-edited row must not understate quota (wave 99).
                    existing = db.execute(
                        select(MediaBlob.sha256, func.length(MediaBlob.data),
                               MediaBlob.owner_user_id)
                        .where(MediaBlob.key == safe)
                    ).first()
                    owner = owner_user_id_for_key(safe, db)
                    if existing is not None and existing[0] == digest:
                        if existing[2] != owner:
                            # Same bytes, owner moved (agent transferred
                            # / deleted): re-attribute, or the old owner
                            # keeps read access + quota for new bytes.
                            if owner is not None:
                                self._check_owner_cap(db, owner, size, max_owner)
                            db.execute(sa_update(MediaBlob)
                                       .where(MediaBlob.key == safe)
                                       .values(owner_user_id=owner,
                                               size_bytes=size))
                            db.commit()
                        return media_url(safe)  # idempotent re-put
                    delta = size - (int(existing[1]) if existing is not None else 0)
                    if delta > 0:
                        total = int(db.execute(select(func.coalesce(func.sum(func.length(MediaBlob.data)), 0))).scalar_one())
                        if total + delta > max_total:
                            raise MediaQuotaExceededError(
                                f"Database media storage is full ({_mib(total)} of {_mib(max_total)} used; "
                                "MEDIA_DB_MAX_TOTAL_BYTES). Delete old media or configure S3 storage "
                                "(MEDIA_STORAGE=s3) before generating more."
                            )
                    if owner is not None:
                        # Charge the new owner the full size when the
                        # blob moves owners (its old bytes were charged
                        # to someone else); only the delta when replacing
                        # own file. Checked even when delta <= 0: a
                        # smaller replacement can still breach the new
                        # owner's cap on transfer.
                        added = size if (existing is None or existing[2] != owner) else delta
                        if added > 0:
                            self._check_owner_cap(db, owner, added, max_owner)
                    if existing is not None:
                        # Always re-attribute (None included): keeping
                        # a stale owner grants them the new bytes.
                        values = dict(data=data, content_type=ct,
                                      size_bytes=size, sha256=digest,
                                      owner_user_id=owner)
                        db.execute(sa_update(MediaBlob).where(MediaBlob.key == safe).values(**values))
                    else:
                        db.add(MediaBlob(
                            key=safe, owner_user_id=owner, content_type=ct,
                            size_bytes=size, sha256=digest, data=data,
                        ))
                    db.commit()
                    return media_url(safe)
            except IntegrityError:
                if attempt == 2:
                    raise
                # Lost a race inserting the same key; retry as an update.
                continue
        return media_url(safe)  # pragma: no cover

    @staticmethod
    def _check_owner_cap(db, owner: int, added: int, max_owner: int) -> None:
        from backend.models.media_blob import MediaBlob

        owner_total = int(db.execute(
            select(func.coalesce(func.sum(func.length(MediaBlob.data)), 0))
            .where(MediaBlob.owner_user_id == owner)
        ).scalar_one())
        if owner_total + added > max_owner:
            raise MediaQuotaExceededError(
                f"Your stored media is {_mib(owner_total)} of the {_mib(max_owner)} "
                "per-account database limit (MEDIA_DB_MAX_OWNER_BYTES). "
                "Delete old media or configure S3 storage (MEDIA_STORAGE=s3)."
            )

    def put_png(self, *, key: str, png_bytes: bytes) -> str:
        return self.put_bytes(key=key, data=png_bytes, content_type="image/png")

    # -- reads ---------------------------------------------------------
    def get_bytes(self, *, key: str) -> tuple[bytes, str] | None:
        from backend.models.media_blob import MediaBlob

        safe = sanitize_key(key)
        try:
            with self._sessions()() as db:
                self._ensure_table(db)
                row = db.execute(
                    select(MediaBlob.data, MediaBlob.content_type,
                           MediaBlob.sha256, MediaBlob.size_bytes)
                    .where(MediaBlob.key == safe)
                ).first()
        except Exception:
            logger.exception("media blob read failed for %s", safe)
            return None
        if row is None:
            return None
        data = bytes(row[0])
        # Corrupt blob (bytes/size/sha disagree): refuse honestly
        # (404 upstream) instead of serving wrong bytes as the file.
        if len(data) != int(row[3]) or hashlib.sha256(data).hexdigest() != row[2]:
            logger.error("media blob corrupt for %s: size/sha mismatch", safe)
            return None
        return data, row[1] or "application/octet-stream"

    def stat(self, *, key: str) -> tuple[int, str] | None:
        from backend.models.media_blob import MediaBlob

        safe = sanitize_key(key)
        try:
            with self._sessions()() as db:
                self._ensure_table(db)
                row = db.execute(
                    select(func.length(MediaBlob.data), MediaBlob.content_type).where(MediaBlob.key == safe)
                ).first()
        except Exception:
            logger.exception("media blob stat failed for %s", safe)
            return None
        if row is None:
            return None
        return int(row[0]), row[1] or "application/octet-stream"

    def get_range(self, *, key: str, start: int, end: int | None) -> tuple[bytes, str, int] | None:
        """Slice in SQL (Postgres bytea substring / SQLite substr) so a
        range request never loads the whole blob into memory."""
        from backend.models.media_blob import MediaBlob

        safe = sanitize_key(key)
        try:
            with self._sessions()() as db:
                self._ensure_table(db)
                meta = db.execute(
                    select(func.length(MediaBlob.data), MediaBlob.content_type).where(MediaBlob.key == safe)
                ).first()
                if meta is None:
                    return None
                total, ct = int(meta[0]), meta[1] or "application/octet-stream"
                # Clamp here, not just in the HTTP range parser: substring
                # semantics diverge by dialect for out-of-range args
                # (Postgres errors on negative length and treats start<1
                # specially; SQLite counts negative start from the end).
                start = max(0, int(start))
                if start >= total:
                    return b"", ct, total
                stop = total - 1 if end is None else min(int(end), total - 1)
                if stop < start:
                    return b"", ct, total
                # SQL substring is 1-based: from start+1, length stop-start+1.
                chunk = db.execute(
                    select(func.substring(MediaBlob.data, start + 1, stop - start + 1))
                    .where(MediaBlob.key == safe)
                ).scalar_one()
                return bytes(chunk or b""), ct, total
        except Exception:
            logger.exception("media blob range read failed for %s", safe)
            return None

    def delete(self, *, key: str) -> None:
        from backend.models.media_blob import MediaBlob

        safe = sanitize_key(key)
        with _WRITE_LOCK, self._sessions()() as db:
            self._ensure_table(db)
            db.execute(sa_delete(MediaBlob).where(MediaBlob.key == safe))
            db.commit()

    # -- accounting ----------------------------------------------------
    def total_bytes(self) -> int:
        from backend.models.media_blob import MediaBlob

        with self._sessions()() as db:
            self._ensure_table(db)
            return int(db.execute(select(func.coalesce(func.sum(func.length(MediaBlob.data)), 0))).scalar_one())

    def sha_for_key(self, key: str) -> str | None:
        from backend.models.media_blob import MediaBlob

        with self._sessions()() as db:
            self._ensure_table(db)
            return db.execute(
                select(MediaBlob.sha256).where(MediaBlob.key == sanitize_key(key))
            ).scalar_one_or_none()
