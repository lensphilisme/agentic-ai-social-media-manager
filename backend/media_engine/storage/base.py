from __future__ import annotations

from abc import ABC, abstractmethod


class MediaStorageError(RuntimeError):
    """Storage failure with a message safe to show the user."""


class MediaTooLargeError(MediaStorageError):
    """One file exceeds the per-file cap."""

    status_code = 413


class MediaQuotaExceededError(MediaStorageError):
    """A total/per-owner storage cap would be exceeded."""

    status_code = 507


def sanitize_key(key: str) -> str:
    """Normalize a storage key the same way every backend always has:
    forward slashes, no leading slash, ``..`` neutralized."""
    return (key or "").replace("\\", "/").lstrip("/").replace("..", "_")


# Absolute per-file sanity cap for local/S3 backends (wave 14).
# DB storage has its own tighter configurable caps; local disk and
# S3 had NO cap at all, so one oversized render/upload could fill
# the disk or bucket. 64 MiB matches the gateway media-upload cap.
MAX_MEDIA_FILE_BYTES = 64 * 1024 * 1024


def check_media_write(key: str, data: bytes) -> str:
    """Validate a write for non-DB backends; return the safe key."""
    safe = sanitize_key(key)
    if not safe:
        raise MediaTooLargeError("Media storage key is empty")
    if len(data) > MAX_MEDIA_FILE_BYTES:
        raise MediaTooLargeError(
            f"Media file is {len(data) // (1024 * 1024)} MiB; storage "
            f"allows at most {MAX_MEDIA_FILE_BYTES // (1024 * 1024)} MiB "
            "per file. Use a smaller file.")
    return safe


def media_url(key: str) -> str:
    return f"/media-files/{sanitize_key(key)}"


class MediaStorage(ABC):
    @abstractmethod
    def put_bytes(self, *, key: str, data: bytes, content_type: str) -> str:
        """Store bytes and return a retrievable URL/path."""

    @abstractmethod
    def put_png(self, *, key: str, png_bytes: bytes) -> str:
        """Store PNG and return a retrievable URL/path."""

    def get_bytes(self, *, key: str) -> tuple[bytes, str] | None:
        """Return (data, content_type) or None when absent/unsupported."""
        return None

    def stat(self, *, key: str) -> tuple[int, str] | None:
        """Return (size_bytes, content_type) without loading data, or None."""
        found = self.get_bytes(key=key)
        if found is None:
            return None
        return len(found[0]), found[1]

    def get_range(self, *, key: str, start: int, end: int | None) -> tuple[bytes, str, int] | None:
        """Return (slice, content_type, total_size) for [start, end]
        inclusive (end None = to EOF), or None when absent."""
        found = self.get_bytes(key=key)
        if found is None:
            return None
        data, content_type = found
        total = len(data)
        if start >= total:
            return b"", content_type, total
        stop = total - 1 if end is None else min(end, total - 1)
        return data[start : stop + 1], content_type, total

    def delete(self, *, key: str) -> None:
        """Best-effort removal (e.g. a rejected gateway respond must
        not leave an orphan file). Default: unsupported."""
        raise NotImplementedError
