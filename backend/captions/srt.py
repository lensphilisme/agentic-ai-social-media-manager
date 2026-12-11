"""Pure SRT / WebVTT rendering from a Transcript. No I/O, fully unit-testable."""
from __future__ import annotations

from backend.captions.models import Transcript, Word


def format_timestamp(seconds: float) -> str:
    """SRT timestamp: HH:MM:SS,mmm (clamps negatives, rounds to ms)."""
    total_ms = max(0, int(round(float(seconds) * 1000)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def format_timestamp_vtt(seconds: float) -> str:
    return format_timestamp(seconds).replace(",", ".")


def group_words(
    words: list[Word], *, max_chars: int = 42, max_duration: float = 2.5
) -> list[tuple[float, float, str]]:
    """Group words into caption cues: at most ~max_chars and ~max_duration each.

    Words are never split; a single very long word forms its own cue.
    """
    cues: list[tuple[float, float, str]] = []
    current: list[Word] = []

    def flush() -> None:
        if not current:
            return
        cues.append((current[0].start, current[-1].end, " ".join(w.text.strip() for w in current if w.text.strip())))

    for word in words:
        text = (word.text or "").strip()
        if not text:
            continue
        candidate = [*current, word]
        joined = " ".join(w.text.strip() for w in candidate if w.text.strip())
        too_long = len(joined) > max_chars and current
        too_slow = current and (word.end - current[0].start) > max_duration
        if too_long or too_slow:
            flush()
            current = [word]
        else:
            current = candidate
    flush()
    return [(s, e, t) for (s, e, t) in cues if t]


def segments_to_cues(transcript: Transcript, *, max_chars: int = 42, max_duration: float = 2.5) -> list[tuple[float, float, str]]:
    """Word-level grouping when words exist, otherwise one cue per segment."""
    words = list(transcript.words)
    if not words:
        for seg in transcript.segments:
            words.extend(seg.words)
    if words:
        return group_words(words, max_chars=max_chars, max_duration=max_duration)
    return [
        (seg.start, seg.end, seg.text.strip())
        for seg in transcript.segments
        if seg.text.strip()
    ]


def to_srt(transcript: Transcript, *, max_chars: int = 42, max_duration: float = 2.5) -> str:
    cues = segments_to_cues(transcript, max_chars=max_chars, max_duration=max_duration)
    lines: list[str] = []
    for i, (start, end, text) in enumerate(cues, start=1):
        lines.append(str(i))
        lines.append(f"{format_timestamp(start)} --> {format_timestamp(end)}")
        lines.append(text)
        lines.append("")
    return "\n".join(lines)


def to_vtt(transcript: Transcript, *, max_chars: int = 42, max_duration: float = 2.5) -> str:
    cues = segments_to_cues(transcript, max_chars=max_chars, max_duration=max_duration)
    lines = ["WEBVTT", ""]
    for start, end, text in cues:
        lines.append(f"{format_timestamp_vtt(start)} --> {format_timestamp_vtt(end)}")
        lines.append(text)
        lines.append("")
    return "\n".join(lines)
