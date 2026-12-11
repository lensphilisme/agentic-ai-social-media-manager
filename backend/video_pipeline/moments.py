"""Viral-moment scoring for long→short clipping.

Two methods, always labelled so the caller knows which one ran:
- "llm": an LLM ranks candidate windows (needs settings.openai_api_key).
  Patterns from MoneyPrinterTurbo / Autoclip / AI-Youtube-Shorts-Generator.
- "heuristic": transparent transcript scoring — words in window, questions,
  exclamations, and topic-keyword overlap. Used when no LLM key exists, and
  as the fallback if the LLM call fails. It is honest about being a heuristic.

Candidate windows are 15–60s slices of the transcript; the top N by score
become clips. Nothing here is "viral" by magic — scores are recorded with
their method and reason so the judge/analyst can learn what actually worked.
"""
from __future__ import annotations

import json
import re

from backend.captions.models import Segment, Transcript
from config.settings import settings


def _effective_max_seconds(default_max: float, chapter_rhythm_s: float | None) -> float:
    """Cap a window at the niche's chapter rhythm (P3), never below 15s.

    Fast niches (e.g. what-if, ~30s chapters) get shorter windows;
    slow niches never blow a clip window past its default cap — chapter
    rhythm shortens windows, it does not lengthen them. None = default.
    """
    if chapter_rhythm_s is None:
        return default_max
    try:
        rhythm = float(chapter_rhythm_s)
    except (TypeError, ValueError):
        return default_max
    if rhythm != rhythm or rhythm <= 0:
        return default_max
    return max(15.0, min(default_max, rhythm))


def candidate_windows(
    transcript: Transcript, *, min_seconds: float = 15.0, max_seconds: float = 60.0,
    chapter_rhythm_s: float | None = None,
) -> list[dict]:
    """Slide a window over transcript segments; return scored-window skeletons.

    ``chapter_rhythm_s`` (P3, optional) caps the window length at the
    niche's chapter rhythm — see :func:`_effective_max_seconds`.
    Default behaviour is unchanged when it is not passed.
    """
    max_seconds = _effective_max_seconds(max_seconds, chapter_rhythm_s)
    segments = [s for s in transcript.segments if (s.text or "").strip()]
    if not segments:
        return []
    windows: list[dict] = []
    start_idx = 0
    while start_idx < len(segments):
        start = segments[start_idx].start
        end = start
        words: list[str] = []
        idx = start_idx
        while idx < len(segments) and segments[idx].start - start < max_seconds:
            end = max(end, segments[idx].end)
            words.extend(segments[idx].text.split())
            idx += 1
        if end - start >= min_seconds:
            windows.append(
                {
                    "start": round(start, 2),
                    "end": round(end, 2),
                    "text": " ".join(s.text for s in segments[start_idx:idx]),
                    "word_count": len(words),
                }
            )
        # step by ~half a window so moments are not missed at boundaries
        start_idx += max(1, (idx - start_idx) // 2)
    return windows


def _heuristic_score(window: dict, *, topic: str | None) -> tuple[float, str]:
    text = window["text"]
    score = float(window["word_count"])
    reasons = [f"{window['word_count']} words"]
    if "?" in text:
        score += 15.0
        reasons.append("asks a question")
    if "!" in text:
        score += 8.0
        reasons.append("exclamation / strong beat")
    if topic:
        keywords = [w.lower() for w in re.findall(r"[A-Za-z]{4,}", topic)]
        hits = sum(1 for kw in keywords if kw in text.lower())
        if hits:
            score += 10.0 * hits
            reasons.append(f"{hits} topic-keyword hit(s)")
    return score, "; ".join(reasons)


def _llm_score(windows: list[dict], *, topic: str | None) -> list[dict] | None:
    """Ask the LLM to rank windows. Returns None on any failure (caller falls back)."""
    api_key = getattr(settings, "openai_api_key", None)
    if not api_key:
        return None
    try:
        import httpx
    except ImportError:
        return None
    payload_windows = [
        {"i": i, "start": w["start"], "end": w["end"], "text": w["text"][:600]}
        for i, w in enumerate(windows)
    ]
    prompt = (
        "You rank moments from a video transcript for short-form clips. "
        "Score each window 0-100 for viral short potential: strong hook in the "
        "first seconds, a complete idea, emotion or surprise, and fit with the "
        f"topic ({topic or 'general'}). Reply with JSON ONLY: a list of "
        '{"i": <index>, "score": <0-100>, "reason": "<short>"} for the top windows.'
        f"\n\nWindows:\n{json.dumps(payload_windows)}"
    )
    try:
        resp = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": getattr(settings, "openai_text_model", "gpt-5-mini"),
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.2,
            },
            timeout=60,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        ranked = json.loads(content)
        by_i = {int(r["i"]): r for r in ranked if "i" in r and "score" in r}
        out = []
        for i, w in enumerate(windows):
            if i in by_i:
                out.append(
                    {
                        **w,
                        "score": float(by_i[i]["score"]),
                        "method": "llm",
                        "reason": str(by_i[i].get("reason", ""))[:200],
                    }
                )
        return out or None
    except Exception:
        return None


def _ends_sentence(text: str) -> bool:
    return text.rstrip().endswith((".", "!", "?", "…"))


def refine_moment_window(
    transcript: Transcript, start: float, end: float, *,
    min_seconds: float = 15.0, max_seconds: float = 90.0,
    chapter_rhythm_s: float | None = None,
) -> tuple[float, float]:
    """Snap a moment window to sentence boundaries + nearby silence.

    ``chapter_rhythm_s`` (P3, optional) caps the refined window at the
    niche's chapter rhythm — see :func:`_effective_max_seconds`.
    Default behaviour is unchanged when it is not passed.

    Adapted from Autoclip ``boundaries.py:refine`` (MIT, vendored at
    ``vendor/autoclip/``): sentence snap (search ±12 words, prefer the
    earlier start), duration clamp to [min, max] seconds, silence alignment
    (start 0.12 s into a preceding gap when one exists within 0.75 s; hold
    0.28 s after the last word). Returns the original (start, end) when no
    word timings exist or no better edge can be found — never fabricated.
    """
    max_seconds = _effective_max_seconds(max_seconds, chapter_rhythm_s)
    words = list(transcript.words)
    if not words:
        for seg in transcript.segments:
            words.extend(seg.words)
    if not words:
        return start, end

    # --- Start: the word active AT `start` (its end is past start), walk
    # back <=12 words to that sentence's start. (Using the first word
    # at/after `start` would jump to the NEXT sentence instead.)
    first_idx = next((i for i, w in enumerate(words) if w.end > start), None)
    if first_idx is None:
        first_idx = next((i for i, w in enumerate(words) if w.start >= start), None)
    if first_idx is None:
        return start, end
    start_idx = first_idx
    for i in range(first_idx, max(-1, first_idx - 12), -1):
        if i == 0 or _ends_sentence(words[i - 1].text):
            start_idx = i
            break
    new_start = words[start_idx].start
    # Silence-align: start 0.12 s into a preceding gap when one is close.
    if start_idx > 0:
        gap_start = words[start_idx - 1].end
        if 0 < new_start - gap_start <= 0.75:
            new_start = max(0.0, gap_start + 0.12)

    # --- End: last word at/before end, walk forward <=12 words to a sentence end.
    last_idx = next((i for i in reversed(range(len(words))) if words[i].end <= end), None)
    if last_idx is None:
        return start, end
    end_idx = last_idx
    for i in range(last_idx, min(len(words), last_idx + 12)):
        if _ends_sentence(words[i].text):
            end_idx = i
            break
    new_end = words[end_idx].end + 0.28  # hold after the last word

    # --- Duration clamp on sentence boundaries.
    if new_end - new_start > max_seconds:
        # Pull the end back to an earlier sentence end.
        for i in range(end_idx, start_idx, -1):
            if _ends_sentence(words[i].text) and words[i].end + 0.28 - new_start <= max_seconds:
                new_end = words[i].end + 0.28
                break
    if new_end - new_start < min_seconds:
        for i in range(end_idx + 1, min(len(words), end_idx + 13)):
            if _ends_sentence(words[i].text):
                new_end = words[i].end + 0.28
                break
    duration = transcript.duration or new_end
    new_start = max(0.0, new_start)
    new_end = min(new_end, duration if duration > 0 else new_end)
    if new_end - new_start < 1.0:
        return start, end
    return round(new_start, 2), round(new_end, 2)


def score_moments(
    transcript: Transcript, *, topic: str | None = None, top_n: int = 3,
    chapter_rhythm_s: float | None = None,
) -> dict:
    """Score candidate windows; return top_n moments with method + reasons.

    ``chapter_rhythm_s`` (P3, optional) sizes the candidate and refined
    windows to the niche's chapter rhythm (fast niches get shorter
    windows); default behaviour is unchanged when it is not passed.
    """
    windows = candidate_windows(transcript, chapter_rhythm_s=chapter_rhythm_s)
    if not windows:
        return {"ok": True, "method": "none", "moments": [], "reason": "no speech in transcript"}
    llm = _llm_score(windows, topic=topic)
    if llm is not None:
        moments = sorted(llm, key=lambda m: m["score"], reverse=True)[:top_n]
        method = "llm"
    else:
        scored = []
        for w in windows:
            score, reason = _heuristic_score(w, topic=topic)
            scored.append({**w, "score": score, "method": "heuristic", "reason": reason})
        moments = sorted(scored, key=lambda m: m["score"], reverse=True)[:top_n]
        method = "heuristic"
    # Snap every chosen window to sentence boundaries + silence (Autoclip
    # refine rules). The snap never invents content — it only moves edges.
    refined = []
    for m in moments:
        rs, re_ = refine_moment_window(
            transcript, float(m["start"]), float(m["end"]),
            chapter_rhythm_s=chapter_rhythm_s,
        )
        refined.append({**m, "start": rs, "end": re_, "refined": True})
    result: dict = {"ok": True, "method": method, "moments": refined}
    if chapter_rhythm_s is not None:
        result["chapter_rhythm_s"] = chapter_rhythm_s
    if method == "heuristic":
        result["note"] = "No LLM key configured — moments scored by a transparent transcript heuristic, not an LLM."
    return result


def window_transcript(transcript: Transcript, *, start: float, end: float) -> Transcript:
    """Clip a transcript to [start, end], shifting times so the window starts at 0."""
    segments: list[Segment] = []
    words = []
    for seg in transcript.segments:
        if seg.end < start or seg.start > end:
            continue
        seg_words = [
            w.model_copy(update={"start": max(0.0, w.start - start), "end": max(0.0, w.end - start)})
            for w in seg.words
            if w.end >= start and w.start <= end
        ]
        segments.append(
            Segment(
                id=len(segments),
                start=max(0.0, seg.start - start),
                end=max(0.0, min(seg.end, end) - start),
                text=seg.text,
                words=seg_words,
            )
        )
        words.extend(seg_words)
    text = " ".join(s.text for s in segments)
    return Transcript(
        language=transcript.language,
        duration=max(0.0, end - start),
        segments=segments,
        words=words,
        text=text,
    )
