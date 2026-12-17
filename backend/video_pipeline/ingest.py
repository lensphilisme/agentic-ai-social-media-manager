"""Source-video ingest — yt-dlp, own/licensed material ONLY.

Source: vendor/yt-dlp (Unlicense). Downloading other creators' videos
violates platform ToS and can infringe copyright. Every download therefore
requires an explicit ``own_or_licensed=True`` flag from the caller; without
it this module refuses. The flag is recorded with the job so an audit can
see who asserted ownership/licence for every ingested video.

SSRF (WAVE 2A): the destination is validated with
``backend.security.http.public_destination`` before yt-dlp runs (public
host, standard ports, no credentials), a metadata precheck enforces the
duration/filesize caps before any media bytes download, and yt-dlp runs
with ``max_filesize`` + ``noplaylist``. Residual: yt-dlp extractors fetch
their own follow-up URLs (manifests/CDN) outside the DNS-pinned
transport, so redirect-to-private inside an extractor cannot be fully
pinned here — the initial destination check plus caps are the bound.
"""
from __future__ import annotations

from pathlib import Path

from backend.captions.burn import probe_duration, validate_media_path
from backend.security.http import public_destination
from config.settings import settings

MAX_DOWNLOAD_BYTES = 512 * 1024 * 1024  # 512 MiB ingest cap


def _media_root(user_id: int | None = None) -> Path:
    root = Path(settings.media_local_dir) / "video_pipeline"
    if user_id is not None:
        root = root / f"user_{int(user_id)}"
    root.mkdir(parents=True, exist_ok=True)
    return root


def ingest_local(
    path: str | Path,
    *,
    user_id: int | None = None,
    agent_ids: tuple[int, ...] | list[int] = (),
) -> Path:
    """Accept a local file already on disk.

    With ``user_id`` (every API-supplied source_path) the file must live
    in the caller's own dirs; see backend.captions.burn.allowed_roots.
    """
    src = validate_media_path(path, user_id=user_id, agent_ids=agent_ids)
    if not src.exists():
        raise FileNotFoundError(f"Media file not found: {src}")
    return src


def download(
    url: str,
    *,
    own_or_licensed: bool,
    max_duration_seconds: int = 7200,
    user_id: int | None = None,
) -> Path:
    """Download a video with yt-dlp. Refuses unless ownership/licence is asserted."""
    if not own_or_licensed:
        raise RuntimeError(
            "Refusing to download: yt-dlp ingest requires own_or_licensed=True. "
            "Only the influencer's own uploads, licensed, or public-domain "
            "material may be repurposed — never other creators' videos."
        )
    if not url.startswith(("http://", "https://")):
        raise RuntimeError("download needs a public http(s) URL")
    try:
        public_destination(url)
    except RuntimeError as exc:
        raise RuntimeError(f"download needs a public http(s) URL: {exc}") from exc
    try:
        from yt_dlp import YoutubeDL
    except ImportError as exc:  # pragma: no cover - install guard
        raise RuntimeError("yt-dlp is not installed (pip install yt-dlp)") from exc
    root = _media_root(user_id)
    opts = {
        "format": "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
        "outtmpl": str(root / "%(id)s.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "merge_output_format": "mp4",
        "noplaylist": True,
        "max_filesize": MAX_DOWNLOAD_BYTES,
        "restrictfilenames": True,
        "socket_timeout": 30,
        "retries": 2,
    }
    try:
        with YoutubeDL(opts) as ydl:
            # Duration/filesize precheck on metadata BEFORE downloading
            # media bytes, so an over-cap video costs no bandwidth/disk.
            info = ydl.extract_info(url, download=False)
            if not info:
                raise RuntimeError(f"yt-dlp found no media at {url}")
            duration = info.get("duration")
            if duration is not None and float(duration) > max_duration_seconds:
                raise RuntimeError(
                    f"Video duration {float(duration):.0f}s is over the "
                    f"{max_duration_seconds}s ingest cap"
                )
            size = info.get("filesize") or info.get("filesize_approx")
            if size is not None and int(size) > MAX_DOWNLOAD_BYTES:
                raise RuntimeError(
                    f"Video filesize {int(size)} bytes is over the "
                    f"{MAX_DOWNLOAD_BYTES} byte ingest cap"
                )
            info = ydl.extract_info(url, download=True)
            filename = ydl.prepare_filename(info)
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError(f"yt-dlp download failed for {url}: {exc}") from exc
    path = Path(filename)
    if not path.exists():
        # merged output may have a different extension
        candidates = sorted(root.glob(f"{info.get('id', '*')}.*"))
        if not candidates:
            raise RuntimeError(f"yt-dlp finished but no file was produced for {url}")
        path = candidates[0]
    if path.stat().st_size > MAX_DOWNLOAD_BYTES:
        path.unlink(missing_ok=True)
        raise RuntimeError(
            f"Downloaded video exceeds the {MAX_DOWNLOAD_BYTES} byte ingest cap"
        )
    duration = probe_duration(path)
    if duration > max_duration_seconds:
        path.unlink(missing_ok=True)
        raise RuntimeError(
            f"Video is {duration:.0f}s, over the {max_duration_seconds}s ingest cap"
        )
    return path
