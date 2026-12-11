"""Source-video ingest — yt-dlp, own/licensed material ONLY.

Source: vendor/yt-dlp (Unlicense). Downloading other creators' videos
violates platform ToS and can infringe copyright. Every download therefore
requires an explicit ``own_or_licensed=True`` flag from the caller; without
it this module refuses. The flag is recorded with the job so an audit can
see who asserted ownership/licence for every ingested video.
"""
from __future__ import annotations

from pathlib import Path

from backend.captions.burn import probe_duration, validate_media_path
from config.settings import settings


def _media_root() -> Path:
    root = Path(settings.media_local_dir) / "video_pipeline"
    root.mkdir(parents=True, exist_ok=True)
    return root


def ingest_local(path: str | Path) -> Path:
    """Accept a local file already on disk (validates path, no traversal)."""
    src = validate_media_path(path)
    if not src.exists():
        raise FileNotFoundError(f"Media file not found: {src}")
    return src


def download(url: str, *, own_or_licensed: bool, max_duration_seconds: int = 7200) -> Path:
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
        from yt_dlp import YoutubeDL
    except ImportError as exc:  # pragma: no cover - install guard
        raise RuntimeError("yt-dlp is not installed (pip install yt-dlp)") from exc
    root = _media_root()
    opts = {
        "format": "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
        "outtmpl": str(root / "%(id)s.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "merge_output_format": "mp4",
    }
    try:
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            filename = ydl.prepare_filename(info)
    except Exception as exc:
        raise RuntimeError(f"yt-dlp download failed for {url}: {exc}") from exc
    path = Path(filename)
    if not path.exists():
        # merged output may have a different extension
        candidates = sorted(root.glob(f"{info.get('id', '*')}.*"))
        if not candidates:
            raise RuntimeError(f"yt-dlp finished but no file was produced for {url}")
        path = candidates[0]
    duration = probe_duration(path)
    if duration > max_duration_seconds:
        raise RuntimeError(
            f"Video is {duration:.0f}s, over the {max_duration_seconds}s ingest cap"
        )
    return path
