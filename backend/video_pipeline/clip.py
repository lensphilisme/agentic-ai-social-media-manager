"""Cut + reframe a moment to 9:16 and burn captions in (FFmpeg + Phase 1).

Reframe: centre-crop the frame to 1080x1920 (scale up to cover, then crop).
Face-tracking reframe (Autoclip's speaker tracking) is a later step — the
centre crop is the honest baseline and is labelled as such in the output.
Captions come from Phase 1's burn_in (imported, not duplicated); the clip's
transcript is windowed to the moment first.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from backend.captions.burn import burn_in, probe_duration
from backend.captions.models import CaptionStyle, Transcript
from backend.video_pipeline.moments import window_transcript

VERTICAL_W = 1080
VERTICAL_H = 1920


def reframe_vertical(
    input_path: str | Path,
    output_path: str | Path,
    *,
    start: float,
    end: float,
) -> Path:
    """Cut [start, end] from input and reframe to 1080x1920 (centre crop)."""
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg is not installed.")
    src = Path(input_path)
    if not src.exists():
        raise FileNotFoundError(f"Media file not found: {src}")
    if end <= start:
        raise RuntimeError(f"Invalid clip window: start={start} end={end}")
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    vf = (
        f"scale={VERTICAL_W}:{VERTICAL_H}:force_original_aspect_ratio=increase,"
        f"crop={VERTICAL_W}:{VERTICAL_H},setsar=1"
    )
    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start), "-to", str(end),
        "-i", str(src),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "ultrafast", "-threads", "1", "-crf", "23", "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "128k",
        str(out),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError(
            f"FFmpeg reframe failed: {(proc.stderr or '')[-800:]}"
        )
    return out


def clip_with_captions(
    input_path: str | Path,
    transcript: Transcript,
    output_path: str | Path,
    *,
    start: float,
    end: float,
    style: CaptionStyle | None = None,
) -> Path:
    """Cut + reframe a moment to 9:16, then burn its (windowed) captions in."""
    tmp = Path(output_path).with_suffix(".reframed.mp4")
    reframe_vertical(input_path, tmp, start=start, end=end)
    windowed = window_transcript(transcript, start=start, end=end)
    if (style or CaptionStyle()).captions_mode == "none":
        # Visual-first clip: no captions required, no speech required —
        # burn_in in "none" mode returns the reframed clip (plus watermark).
        return burn_in(tmp, windowed, output_path, style=style)
    if not windowed.segments:
        raise RuntimeError(
            "Cannot caption clip: the chosen moment has no transcribed speech"
        )
    return burn_in(tmp, windowed, output_path, style=style)
