from __future__ import annotations

from pathlib import Path

from config.settings import settings

from backend.media_engine.storage.base import (
    MediaStorage, check_media_write, sanitize_key)


class LocalMediaStorage(MediaStorage):
    def __init__(self) -> None:
        self._root = Path(settings.media_local_dir)
        self._root.mkdir(parents=True, exist_ok=True)

    def put_bytes(self, *, key: str, data: bytes, content_type: str) -> str:
        # key should be a relative path without traversal.
        # content_type is currently unused for local storage but kept for parity with S3/CDN storage.
        _ = content_type
        safe = check_media_write(key, data)
        path = (self._root / safe).resolve()
        # Ensure inside root
        if self._root.resolve() not in path.parents and path != self._root.resolve():
            raise RuntimeError("Invalid storage key")
        path.parent.mkdir(parents=True, exist_ok=True)
        # Atomic publish (wave 14): write to a sibling temp file and
        # rename, so a crash/concurrent reader never sees a torn
        # half-written file at the served path.
        import os
        import uuid

        tmp = path.with_name(f".{path.name}.tmp-{uuid.uuid4().hex[:12]}")
        try:
            tmp.write_bytes(data)
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
        rel = safe
        return f"/media-files/{rel}"

    def put_png(self, *, key: str, png_bytes: bytes) -> str:
        return self.put_bytes(key=key, data=png_bytes, content_type="image/png")

    def _path_for(self, key: str) -> Path:
        safe = sanitize_key(key)
        path = (self._root / safe).resolve()
        if self._root.resolve() not in path.parents:
            raise RuntimeError("Invalid storage key")
        return path

    def get_bytes(self, *, key: str) -> tuple[bytes, str] | None:
        import mimetypes

        path = self._path_for(key)
        if not path.is_file():
            return None
        return path.read_bytes(), mimetypes.guess_type(path.name)[0] or "application/octet-stream"

    def stat(self, *, key: str) -> tuple[int, str] | None:
        import mimetypes

        path = self._path_for(key)
        if not path.is_file():
            return None
        return path.stat().st_size, mimetypes.guess_type(path.name)[0] or "application/octet-stream"

    def get_range(self, *, key: str, start: int, end: int | None) -> tuple[bytes, str, int] | None:
        import mimetypes

        path = self._path_for(key)
        if not path.is_file():
            return None
        total = path.stat().st_size
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if start >= total:
            return b"", mime, total
        stop = total - 1 if end is None else min(end, total - 1)
        with path.open("rb") as fh:
            fh.seek(start)
            return fh.read(stop - start + 1), mime, total

    def delete(self, *, key: str) -> None:
        safe = sanitize_key(key)
        path = (self._root / safe).resolve()
        if self._root.resolve() not in path.parents:
            raise RuntimeError("Invalid storage key")
        path.unlink(missing_ok=True)
