"""faster-whisper wrapper. The model is loaded lazily (never at import time).

The `transcriber` parameter exists ONLY for tests: an injectable callable
``transcriber(path, model=..., language=...) -> Transcript | dict``. The
production path always calls real faster-whisper and raises a clear error
when it is not installed.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from config.settings import settings

from backend.captions.models import Segment, Transcript, Word

_MODEL_CACHE: dict[tuple[str, str, str], Any] = {}


def _load_model(model_name: str, device: str, compute_type: str):
    key = (model_name, device, compute_type)
    if key not in _MODEL_CACHE:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:  # pragma: no cover - exercised by install check
            raise RuntimeError(
                "faster-whisper is not installed. Install it with: "
                "pip install faster-whisper>=1.0"
            ) from exc
        _MODEL_CACHE[key] = WhisperModel(model_name, device=device, compute_type=compute_type)
    return _MODEL_CACHE[key]


def transcribe_file(
    path: str | Path,
    *,
    model: str | None = None,
    language: str | None = None,
    transcriber: Callable[..., Transcript | dict] | None = None,
) -> Transcript:
    """Transcribe an audio/video file, returning word-level timestamps."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Media file not found: {path}")
    model_name = model or settings.whisper_model

    if transcriber is not None:
        result = transcriber(str(path), model=model_name, language=language)
        if isinstance(result, Transcript):
            return result
        return Transcript.model_validate(result)

    whisper = _load_model(model_name, settings.whisper_device, settings.whisper_compute_type)
    segments_iter, info = whisper.transcribe(
        str(path), language=language, word_timestamps=True
    )
    segments: list[Segment] = []
    words: list[Word] = []
    for seg in segments_iter:
        seg_words = [
            Word(text=w.word, start=float(w.start), end=float(w.end), probability=float(w.probability))
            for w in (getattr(seg, "words", None) or [])
        ]
        words.extend(seg_words)
        segments.append(
            Segment(
                id=int(seg.id),
                start=float(seg.start),
                end=float(seg.end),
                text=(seg.text or "").strip(),
                words=seg_words,
            )
        )
    duration = float(getattr(info, "duration", 0.0) or 0.0)
    if not duration and segments:
        duration = segments[-1].end
    return Transcript(
        language=getattr(info, "language", None),
        duration=duration,
        segments=segments,
        words=words,
        text=" ".join(s.text for s in segments if s.text).strip(),
    )
