"""Import existing local media files into durable DB storage.

Run once before/after switching a deployment to ``MEDIA_STORAGE=db``
(e.g. in a Render shell, while the old ephemeral files still exist):

    python -m backend.media_engine.storage.migrate_local [--root media] [--dry-run]

Idempotent by sha256: a file whose key already holds identical bytes
is skipped, so re-running imports nothing new. Files over the per-file
cap or past quota are reported (not silently dropped) and the command
exits non-zero if any file failed, so automation notices.
"""
from __future__ import annotations

import argparse
import hashlib
import mimetypes
import sys
from dataclasses import dataclass, field
from pathlib import Path

from config.settings import settings
from backend.media_engine.storage.base import MediaStorageError

MEDIA_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".webp", ".gif",
    ".mp4", ".mov", ".webm", ".mp3", ".wav", ".m4a", ".srt",
}


@dataclass
class ImportReport:
    imported: int = 0
    skipped_identical: int = 0
    skipped_non_media: int = 0
    would_import: int = 0
    errors: list[str] = field(default_factory=list)

    def summary(self) -> str:
        parts = [
            f"imported={self.imported}",
            f"skipped_identical={self.skipped_identical}",
            f"skipped_non_media={self.skipped_non_media}",
        ]
        if self.would_import:
            parts.append(f"would_import={self.would_import}")
        parts.append(f"errors={len(self.errors)}")
        return " ".join(parts)


def import_local_media(root: str | Path, storage=None, *, dry_run: bool = False) -> ImportReport:
    """Copy every media file under ``root`` into DB storage.

    ``storage`` is injectable for tests; by default a DbMediaStorage
    (regardless of MEDIA_STORAGE, since importing is the point).
    """
    if storage is None:
        from backend.media_engine.storage.db import DbMediaStorage

        storage = DbMediaStorage()
    root_path = Path(root)
    report = ImportReport()
    if not root_path.is_dir():
        report.errors.append(f"media root does not exist: {root_path}")
        return report
    for path in sorted(p for p in root_path.rglob("*") if p.is_file()):
        if path.suffix.lower() not in MEDIA_SUFFIXES:
            report.skipped_non_media += 1
            continue
        key = path.relative_to(root_path).as_posix()
        try:
            data = path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            existing_sha = storage.sha_for_key(key) if hasattr(storage, "sha_for_key") else None
            if existing_sha == digest:
                report.skipped_identical += 1
                continue
            if dry_run:
                report.would_import += 1
                continue
            mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            storage.put_bytes(key=key, data=data, content_type=mime)
            report.imported += 1
        except (MediaStorageError, OSError) as exc:
            report.errors.append(f"{key}: {exc}")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=settings.media_local_dir,
                        help="local media directory (default: MEDIA_LOCAL_DIR)")
    parser.add_argument("--dry-run", action="store_true",
                        help="report what would be imported without writing")
    args = parser.parse_args(argv)
    report = import_local_media(args.root, dry_run=args.dry_run)
    print(f"local media import from {args.root}: {report.summary()}")
    for error in report.errors:
        print(f"  ERROR {error}", file=sys.stderr)
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
