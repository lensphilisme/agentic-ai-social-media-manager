"""Headless-Chromium driver for the Three.js What-If renderer.

No new prod dependencies: Playwright + Chromium are already in
``backend/Dockerfile`` (``INSTALL_CAPTURE_BROWSER``, for screenshots)
and Three.js r180 is vendored as two minified text files under
``vendor/`` (MIT, see ``vendor/LICENSE-threejs.txt``) — no npm
install, no network at render time.

Memory discipline for the 512 MB prod tier (measured locally:
Chromium PSS ~220-255 MB while rendering): all beats render in ONE
browser session as JPEG frames on disk, the browser is closed, and
only then does ffmpeg encode each segment — Chromium and ffmpeg
never peak together. Scenes render ~540 px wide at 12 unique fps
(slow deliberate gestures; ffmpeg duplicates to 24 fps and upscales
to the canvas), Lambert materials, no shadow maps / MSAA.

Every failure (no Chromium, WebGL unavailable, timeout, blank
frames) returns ``None`` per segment so the caller falls back to
gateway image / local motion art — never a blank video, never an
exception that kills the render. ``THREEJS_VISUALS=0`` disables.
"""
from __future__ import annotations

import base64
import hashlib
import logging
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from backend.video_pipeline.threejs.spec import spec_template_key

logger = logging.getLogger(__name__)

HERE = Path(__file__).resolve().parent
SCENE_HTML = HERE / "scene.html"
OUTPUT_FPS = 24

_CHROMIUM_ARGS = [
    "--no-sandbox", "--disable-dev-shm-usage", "--mute-audio",
    "--allow-file-access-from-files",  # file:// ES-module imports
    "--renderer-process-limit=1", "--disable-extensions",
    "--disable-background-networking", "--no-first-run",
    "--disable-sync", "--js-flags=--max-old-space-size=128",
]

_renderer_version: str | None = None


def threejs_enabled() -> bool:
    return os.environ.get("THREEJS_VISUALS", "1").strip().lower() not in (
        "0", "false", "no", "off")


def unique_fps() -> int:
    try:
        return min(24, max(8, int(os.environ.get("THREEJS_FPS", "12"))))
    except ValueError:
        return 12


def render_width(canvas_w: int) -> int:
    override = os.environ.get("THREEJS_RENDER_WIDTH", "").strip()
    if override.isdigit():
        return min(canvas_w, max(270, int(override)))
    # Prod free tier: 540 wide upscaled to the 720 canvas. Locally the
    # canvas is 1080 and there is CPU to spare: render 720.
    return min(canvas_w, 540 if os.environ.get("RENDER") else 720)


def renderer_version() -> str:
    """Hash of the scene code + vendored Three.js (cache invalidation)."""
    global _renderer_version
    if _renderer_version is None:
        h = hashlib.sha256()
        for name in ("scene.js", "scene.html",
                     "vendor/three.module.min.js", "vendor/three.core.min.js"):
            path = HERE / name
            h.update(name.encode())
            h.update(str(path.stat().st_size).encode() if path.exists() else b"missing")
            if name == "scene.js" and path.exists():
                h.update(path.read_bytes())
        _renderer_version = "threejs-r180-" + h.hexdigest()[:16]
    return _renderer_version


def chromium_available() -> bool:
    """Cheap pre-check so fallback is instant when no browser exists."""
    roots = [os.environ.get("PLAYWRIGHT_BROWSERS_PATH"),
             str(Path.home() / ".cache" / "ms-playwright")]
    for root in roots:
        if root and Path(root).is_dir():
            if any(Path(root).glob("chromium*/**/chrome")) or \
                    any(Path(root).glob("chromium*/**/headless_shell")):
                return True
    return False


def cache_dir() -> Path:
    override = os.environ.get("THREEJS_CACHE_DIR", "").strip()
    path = Path(override) if override else \
        Path.home() / ".cache" / "agentic-threejs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _prune_cache(path: Path, keep: int = 160) -> None:
    try:
        files = sorted(path.glob("*.mp4"), key=lambda p: p.stat().st_mtime)
        for old in files[:-keep] if len(files) > keep else []:
            old.unlink(missing_ok=True)
            old.with_suffix(".jpg").unlink(missing_ok=True)
    except OSError:
        pass


def _decode_frame(data_url: str) -> bytes | None:
    if not isinstance(data_url, str) or "," not in data_url:
        return None
    try:
        raw = base64.b64decode(data_url.split(",", 1)[1], validate=True)
    except (ValueError, TypeError):
        return None
    # JPEG magic + a real frame, not a 1-colour stub.
    return raw if len(raw) > 4000 and raw[:2] == b"\xff\xd8" else None


def _encode_segment(frames_dir: Path, out_path: Path, *, fps: int,
                    canvas_w: int, canvas_h: int, ffmpeg: str) -> bool:
    cmd = [
        ffmpeg, "-y", "-v", "error", "-filter_threads", "1",
        "-framerate", str(fps), "-i", str(frames_dir / "%04d.jpg"),
        "-vf", (f"scale={canvas_w}:{canvas_h}:flags=lanczos,"
                f"fps={OUTPUT_FPS},setsar=1,format=yuv420p"),
        "-an", "-c:v", "libx264", "-preset", "ultrafast", "-threads", "1",
        "-crf", "26", "-g", "24", str(out_path),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.warning("threejs ffmpeg encode failed: %s", exc)
        return False
    ok = result.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 0
    if not ok:
        logger.warning("threejs ffmpeg encode failed (exit %s): %s",
                       result.returncode, (result.stderr or "")[-400:])
    return ok


def render_segments(specs: list[dict], out_dir: str | Path, *,
                    canvas_w: int, canvas_h: int,
                    ffmpeg: str = "ffmpeg") -> list[dict | None]:
    """Render one silent MP4 segment per spec; ``None`` = fall back.

    Cache hits (same spec + geometry + renderer build) copy the
    cached segment. Uncached specs share one Chromium session.
    """
    results: list[dict | None] = [None] * len(specs)
    if not specs or not threejs_enabled() or shutil.which(ffmpeg) is None:
        return results
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    fps = unique_fps()
    rw = render_width(canvas_w)
    rh = int(round(rw * canvas_h / canvas_w)) // 2 * 2
    version = renderer_version()
    cache = cache_dir()
    _prune_cache(cache)

    pending: list[tuple[int, dict, str, Path, Path]] = []
    for i, spec in enumerate(specs):
        # Template-level cache: same scene-code template reuses one
        # render across videos (beat/topic/seed excluded by design).
        key = spec_template_key(spec, width=canvas_w, height=canvas_h,
                                fps=fps, renderer_version=version)
        out_path = out_dir / f"visual-seg-{spec['scene_index'] + 1}-threejs.mp4"
        still_path = out_dir / f"visual-scene-{spec['scene_index'] + 1}-threejs.jpg"
        cached_mp4, cached_jpg = cache / f"{key}.mp4", cache / f"{key}.jpg"
        if cached_mp4.is_file() and cached_mp4.stat().st_size > 0:
            shutil.copyfile(cached_mp4, out_path)
            if cached_jpg.is_file():
                shutil.copyfile(cached_jpg, still_path)
            results[i] = {"path": str(out_path), "still_path": str(still_path),
                          "cache_hit": True, "cache_key": key, "frames": 0,
                          "render_ms": 0}
        else:
            pending.append((i, spec, key, out_path, still_path))
    if not pending:
        return results
    if not chromium_available():
        logger.warning("threejs visuals: no Playwright Chromium found; "
                       "falling back to gateway/local art")
        return results

    started = time.monotonic()
    frame_dirs: dict[int, Path] = {}
    # Frames on the cache disk, not the system temp dir: a small
    # tmpfs /tmp (512 MB here) filled mid-batch and the whole 3D
    # batch fell back to local motion art (Wave 106, ENOSPC at
    # scene 6 of 8 while Chromium's profile shared the tmpfs).
    tmp = Path(tempfile.mkdtemp(prefix="threejs-frames-", dir=cache))
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, args=_CHROMIUM_ARGS)
            try:
                page = browser.new_page(viewport={"width": rw, "height": rh})
                page.set_default_timeout(180_000)
                page.goto(SCENE_HTML.as_uri())
                page.wait_for_function("window.__sceneReady === true",
                                       timeout=30_000)
                for i, spec, key, out_path, still_path in pending:
                    count = max(12, int(round(spec["duration_s"] * fps)))
                    t0 = time.monotonic()
                    try:
                        data_urls = page.evaluate(
                            "([spec,w,h,n]) => window.__scene.renderFrames(spec,w,h,n)",
                            [spec, rw, rh, count])
                    except Exception as exc:  # noqa: BLE001 - fall back per beat
                        logger.warning("threejs scene %s failed (%s); "
                                       "falling back", spec["scene_index"], exc)
                        continue
                    frames = [_decode_frame(u) for u in data_urls or []]
                    if len(frames) != count or any(f is None for f in frames):
                        logger.warning("threejs scene %s returned %s/%s usable "
                                       "frames; falling back",
                                       spec["scene_index"],
                                       sum(f is not None for f in frames), count)
                        continue
                    fdir = tmp / f"seg-{i}"
                    fdir.mkdir(parents=True, exist_ok=True)
                    for n, raw in enumerate(frames):
                        (fdir / f"{n:04d}.jpg").write_bytes(raw)
                    still_path.write_bytes(frames[len(frames) // 2])
                    frame_dirs[i] = fdir
                    results[i] = {"path": str(out_path),
                                  "still_path": str(still_path),
                                  "cache_hit": False, "cache_key": key,
                                  "frames": count,
                                  "render_ms": int((time.monotonic() - t0) * 1000)}
            finally:
                browser.close()  # closed BEFORE ffmpeg: peak-memory split
        # Encode after the browser is gone.
        for i, spec, key, out_path, still_path in pending:
            if i not in frame_dirs:
                continue
            if _encode_segment(frame_dirs[i], out_path, fps=fps,
                               canvas_w=canvas_w, canvas_h=canvas_h,
                               ffmpeg=ffmpeg):
                try:
                    shutil.copyfile(out_path, cache / f"{key}.mp4")
                    if still_path.is_file():
                        shutil.copyfile(still_path, cache / f"{key}.jpg")
                except OSError as exc:
                    logger.warning("threejs cache write failed: %s", exc)
            else:
                results[i] = None
        logger.info("threejs visuals: %s/%s segments in %.1fs "
                    "(%sx%s @%sfps unique)",
                    sum(r is not None for r in results), len(specs),
                    time.monotonic() - started, rw, rh, fps)
    except Exception as exc:  # noqa: BLE001 - whole batch falls back
        logger.warning("threejs visuals unavailable (%s); falling back "
                       "to gateway/local art", exc)
        for i, *_ in pending:
            if results[i] is not None and not results[i].get("cache_hit"):
                results[i] = None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return results


def render_still(spec: dict, out_path: str | Path, *, width: int = 540,
                 height: int = 960, t: float = 0.55) -> Path | None:
    """One evidence/QA still for a spec, or None if unavailable."""
    if not threejs_enabled() or not chromium_available():
        return None
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, args=_CHROMIUM_ARGS)
            try:
                page = browser.new_page(viewport={"width": width, "height": height})
                page.goto(SCENE_HTML.as_uri())
                page.wait_for_function("window.__sceneReady === true",
                                       timeout=30_000)
                data_url = page.evaluate(
                    "([spec,w,h,t]) => window.__scene.renderStill(spec,w,h,t)",
                    [spec, width, height, t])
            finally:
                browser.close()
        raw = _decode_frame(data_url)
        if raw is None:
            return None
        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(raw)
        return out
    except Exception as exc:  # noqa: BLE001
        logger.warning("threejs still failed: %s", exc)
        return None


__all__ = [
    "OUTPUT_FPS", "threejs_enabled", "unique_fps", "render_width",
    "renderer_version", "chromium_available", "cache_dir",
    "render_segments", "render_still",
]
