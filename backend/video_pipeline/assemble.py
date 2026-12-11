"""Assemble a FINISHED video: silent AI visual + our narration + our captions.

The full loop (user brief, 2026-11-30): the AI video generator produces
VISUALS ONLY. Stripping the generator's audio was only half the job —
the finished video must carry OUR narration (Kokoro TTS) and OUR
captions (faster-whisper timings + the template's own ASS burn-in),
assembled with FFmpeg. This module is that reusable path:

    AI visual (silent) -> Kokoro narration -> Whisper word timings
    -> ASS burn-in (template's own caption style) -> FFmpeg mux

Steps, in order:

1. Resolve the video template (``backend/video_pipeline/video_templates.py``)
   — the template owns the caption template, the secondary caption
   template (e.g. finance headline cards) and the captions mode.
2. Kokoro TTS narrates the script (same OpenAI-compatible
   ``/v1/audio/speech`` call as ``backend/manual/video_service.py``;
   the ``speak`` parameter exists ONLY for tests). No Kokoro -> a clear
   RuntimeError, never silence.
3. faster-whisper transcribes the narration (``backend/captions/transcribe.py``,
   reused, never reimplemented) for real word timings. An empty
   transcript raises — timings are never fabricated or synthesised.
4. FFmpeg muxes the narration over the visual. The generator's audio is
   dropped first: only ``0:v`` (the visual) and ``1:a`` (our narration)
   are mapped, so a generator audio stream can never leak through.
5. The template's captions are burned on top with the shared ASS path
   (``backend/captions/burn.py``), exactly as the P5 AI path does.

Duration rule (``MUX_RULE = "visual_length"``) — the visual sets the
finished length, always:

- narration shorter than the visual: the narration is padded with
  silence (``apad``) to the visual length;
- narration longer than the visual: the narration is trimmed to the
  visual length (``-t``); the visual is never stretched, looped, or
  frozen on its last frame to cover a long narration, and the narration
  tail past the visual is cut — so keep scripts near the visual length.

The judge is run for the record only and NEVER gates this assembly:
this is a local render the user explicitly asked for (P0 rule). A
failing score is recorded in the result as ``judge`` /
``publishable``; the video is still produced. (Contrast the P5 paid
path, where the judge blocks before any fal call is made.)
"""
from __future__ import annotations

import json
import shutil
import subprocess
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Callable

from backend.captions.burn import burn_in, probe_duration
from backend.captions.models import CaptionStyle, Transcript
from backend.captions.transcribe import transcribe_file
from backend.video_pipeline.video_templates import resolve_video_template
from config.settings import settings

#: The duration rule applied by every assembly in this module.
#: The visual sets the finished length; the narration is padded with
#: silence when shorter and trimmed when longer (see module docstring).
MUX_RULE = "visual_length"


def _kokoro_speak(text: str, out_path: Path, *, voice: str = "af_heart") -> Path:
    """Narrate ``text`` with Kokoro TTS into ``out_path`` (WAV).

    Mirrors ``backend/manual/video_service._kokoro_speak`` (same endpoint,
    voice and error contract) — duplicated here rather than imported so
    ``backend/video_pipeline`` never imports ``backend/manual`` (which
    imports this package). A missing/unreachable service raises
    RuntimeError with the setup step, never silence.
    """
    base = (settings.kokoro_base_url or "").strip().rstrip("/")
    if not base:
        raise RuntimeError(
            "Finished-video assembly needs a voice service: Kokoro TTS is "
            "not configured. Start the kokoro-tts microservice "
            "(services/kokoro-tts/) and set KOKORO_BASE_URL, e.g. "
            "http://127.0.0.1:8880. No video was assembled."
        )
    payload = json.dumps(
        {
            "model": "kokoro",
            "input": text,
            "voice": voice,
            "response_format": "wav",
        }
    ).encode()
    req = urllib.request.Request(
        f"{base}/v1/audio/speech",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            audio = resp.read()
    except urllib.error.HTTPError as exc:
        raise RuntimeError(
            f"Kokoro TTS failed (HTTP {exc.code}): {exc.read()[:300].decode(errors='replace')}"
        ) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach Kokoro TTS at {base}: {exc.reason}") from exc
    if not audio:
        raise RuntimeError("Kokoro TTS returned empty audio — no video was assembled.")
    out_path.write_bytes(audio)
    return out_path


def _mux_narration_over_visual(
    visual_path: Path, audio_path: Path, out_path: Path,
    *, video_duration: float, narration_duration: float,
) -> tuple[Path, str]:
    """Mux our narration over the (silent) visual, dropping generator audio.

    Only ``0:v`` and ``1:a`` are mapped, so any audio stream the
    generator baked into the visual is dropped, never mixed in.
    Returns (out_path, mux_detail) where mux_detail names the duration
    handling applied under MUX_RULE.
    """
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg is not installed — finished video cannot be muxed.")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if narration_duration < video_duration:
        detail = (
            f"padded narration with {video_duration - narration_duration:.2f}s "
            f"of silence to the visual length ({video_duration:.2f}s)"
        )
    elif narration_duration > video_duration:
        detail = (
            f"trimmed narration by {narration_duration - video_duration:.2f}s "
            f"to the visual length ({video_duration:.2f}s); narration tail cut"
        )
    else:
        detail = "narration and visual are the same length; no pad or trim"
    base_cmd = [
        "ffmpeg", "-y",
        "-i", str(visual_path),
        "-i", str(audio_path),
        "-map", "0:v", "-map", "1:a",
        "-af", f"apad=whole_dur={video_duration:.2f}",
        "-t", f"{video_duration:.2f}",
        "-c:a", "aac",
    ]
    # Try a video stream copy first (no quality loss); fall back to a
    # re-encode when the visual's codec cannot live in an MP4 container.
    for video_args in (["-c:v", "copy"], ["-c:v", "libx264", "-pix_fmt", "yuv420p"]):
        result = subprocess.run(
            base_cmd + video_args + [str(out_path)],
            capture_output=True, text=True, timeout=600,
        )
        if result.returncode == 0 and out_path.exists() and out_path.stat().st_size > 0:
            return out_path, detail
    raise RuntimeError(
        f"ffmpeg failed muxing narration over {visual_path} "
        f"(exit {result.returncode}): {result.stderr.strip()[-800:]}"
    )


def assemble_finished_video(
    *,
    visual_path: str | Path,
    script: str,
    template_key: str,
    out_dir: str | Path,
    job_id: str | None = None,
    captions_mode: str | None = None,
    caption_override=None,
    voice: str = "af_heart",
    topic: str | None = None,
    speak: Callable[..., Path] | None = None,
    transcriber: Callable[..., Transcript | dict] | None = None,
    run_judge: bool = True,
) -> dict:
    """Assemble one finished video from a silent AI visual + a script.

    ``visual_path`` — an existing AI-generated visual file (its audio, if
    any, is dropped at mux time). ``script`` — the narration text, kept
    near the visual's length (see MUX_RULE). ``template_key`` — a video
    template key (e.g. ``"zack-d-style"``); the template owns the caption
    template, secondary caption template and default captions mode.
    ``out_dir`` — where ``narration.wav``, ``with-audio.mp4`` and the
    finished ``video.mp4`` (plus the ``.ass`` / ``.srt`` /
    ``.caption_style.json`` sidecars from the burn) are written.

    ``speak`` / ``transcriber`` exist ONLY for tests (injected stand-ins
    for Kokoro / faster-whisper); the production path always calls the
    real services. ``topic`` is the human subject of the script, used
    only for the record-only judge score (default: the template name);
    ``run_judge`` scores the script for the record; the score never
    gates the render.
    """
    script = (script or "").strip()
    if not script:
        raise ValueError("assemble_finished_video needs a non-empty script")
    visual = Path(visual_path)
    if not visual.exists():
        raise FileNotFoundError(f"Visual file not found: {visual}")
    # The template owns the look — an unknown key raises before any TTS.
    video_tpl = resolve_video_template(template_key)
    if captions_mode is None:
        captions_mode = video_tpl.pipeline.captions_mode
    job_id = job_id or uuid.uuid4().hex[:12]
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    video_duration = probe_duration(visual)
    if video_duration <= 0:
        raise RuntimeError(f"Visual has no playable duration: {visual}")

    # 1. Narration — Kokoro (real service unless a test injects `speak`).
    audio_path = out / "narration.wav"
    if speak is not None:
        speak(script, audio_path)
        if not audio_path.exists() or audio_path.stat().st_size == 0:
            raise RuntimeError("The injected speak step produced no audio — no video was assembled.")
    else:
        _kokoro_speak(script, audio_path, voice=voice)
    narration_duration = probe_duration(audio_path)
    if narration_duration <= 0:
        raise RuntimeError("Narration audio has no playable duration — no video was assembled.")

    # 2. Word timings — real faster-whisper (reused, never reimplemented).
    transcript = transcribe_file(audio_path, transcriber=transcriber)
    if not transcript.words and not transcript.segments:
        raise RuntimeError(
            "Whisper returned no words for the narration — timings cannot "
            "be fabricated, so no video was assembled."
        )

    # 3. Mux — generator audio dropped, duration rule applied.
    with_audio, mux_detail = _mux_narration_over_visual(
        visual, audio_path, out / "with-audio.mp4",
        video_duration=video_duration, narration_duration=narration_duration,
    )

    # 4. Burn-in — the template's own caption style (+ secondary system).
    final_path = burn_in(
        with_audio, transcript, out / "video.mp4",
        style=CaptionStyle(
            template_key=video_tpl.pipeline.caption_template,
            secondary_template_key=video_tpl.pipeline.secondary_caption_template,
            captions_mode=captions_mode,
            caption_override=caption_override,
        ),
    )
    ass_path = final_path.with_suffix(".ass")
    style_path = final_path.with_suffix(".caption_style.json")

    # 5. Judge for the record only — a failing score never blocks this
    # explicit user-requested local render (P0 rule).
    judge: dict | None = None
    judge_error: str | None = None
    if run_judge:
        try:
            from backend.orchestrator.judge import score_draft

            judge = score_draft(
                script,
                guardrails={},
                topic=topic or video_tpl.name,
                transcript=transcript,
                captions_mode=captions_mode,
            )
        except Exception as exc:  # record-only: never fail the render
            judge_error = f"{type(exc).__name__}: {exc}"

    return {
        "ok": True,
        "job_id": job_id,
        "template_key": video_tpl.key,
        "template_name": video_tpl.name,
        "caption_template": video_tpl.pipeline.caption_template,
        "secondary_caption_template": video_tpl.pipeline.secondary_caption_template,
        "captions_mode": captions_mode,
        "script": script,
        "narration": script,
        "video_duration_seconds": round(video_duration, 2),
        "narration_duration_seconds": round(narration_duration, 2),
        "duration_seconds": round(probe_duration(final_path), 2),
        "audio_path": str(audio_path),
        "with_audio_path": str(with_audio),
        "video_path": str(final_path),
        "ass_path": str(ass_path) if ass_path.exists() else None,
        "caption_style_path": str(style_path) if style_path.exists() else None,
        "transcript_text": transcript.text,
        "word_count": len(transcript.words),
        "mux_rule": MUX_RULE,
        "mux_detail": mux_detail,
        "judge": judge,
        "judge_error": judge_error,
        # Record-only: a failing judge does NOT block this render.
        "publishable": bool(judge["passed"]) if judge is not None else None,
    }
