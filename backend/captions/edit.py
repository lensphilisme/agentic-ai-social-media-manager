"""Edit decision list (EDL): silence trim + filler removal (P0, spec §4.1).

Pure transcript work — no new models needed, Whisper word timings already
exist. The EDL is computed BEFORE any cutting, so a human or the judge can
review it; every cut and every removed filler is recorded with timestamps.

Rules (spec §4.1):
- Silence trim: cut inter-word gaps > ``silence_threshold_s`` (default 0.5 s;
  0.7 s for finance-authority). Do NOT cut to zero: leave ``leave_s``
  (default 0.12 s) of room tone / breath.
- Filler removal: delete tokens in the filler set (English only in v1).
  "like" is removed only as a discourse marker (sentence-initial or after a
  pause); lexical "like" ("looks like", "like this") is kept. "actually" /
  "basically" / "I mean" only when sentence-initial and followed by a pause.
- Protected pauses (never trimmed): a pause that precedes a punchline/number
  (the next word is a keyword per the highlight rules or contains a digit),
  and — for story/emotional categories — working pauses in general.
- Retakes / false starts: exact-duplicate 2–4 word repeats within 3 s are
  auto-removed (keep the last, cleanest take); anything else is only flagged.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from backend.captions.ass_templates import FILLERS, pick_keyword
from backend.captions.models import Segment, Transcript

#: Filler tokens removed as whole words. "like" is handled separately
#: (discourse use only) — see _is_discourse_like.
FILLER_WORDS = {"um", "uh", "er", "ah", "hmm", "mm"}
#: Multi-word / sentence-initial fillers, removed only in that position.
SENTENCE_INITIAL_FILLERS = {"basically", "actually"}
DISCOURSE_PHRASES = {"you know", "i mean"}

#: Words after which a pause is protected (punchline/number follows).
_PROTECTED_NEXT = re.compile(r"\d")


def _is_discourse_like(words, index: int) -> bool:
    """Is this 'like' a discourse marker (removable) or lexical (keep)?

    Discourse 'like' sits sentence-initially or right after a pause
    (>0.3 s since the previous word). Lexical 'like' follows a verb or
    a noun ("looks like rain", "a place like this") — kept.
    """
    word = words[index]
    if index == 0:
        return True
    prev = words[index - 1]
    if word.start - prev.end > 0.3:
        return True
    prev_text = (prev.text or "").strip().lower()
    if prev_text.endswith((".", "!", "?")):
        return True
    return False


def _is_filler(words, index: int) -> tuple[bool, str]:
    """Is words[index] a removable filler? Returns (is_filler, rule)."""
    word = words[index]
    text = (word.text or "").strip().lower()
    if text in FILLER_WORDS:
        return True, "filler_word"
    if text == "like" and _is_discourse_like(words, index):
        return True, "discourse_like"
    if text in SENTENCE_INITIAL_FILLERS:
        prev_is_sentence_end = index == 0 or words[index - 1].text.strip().endswith((".", "!", "?"))
        next_start = words[index + 1].start if index + 1 < len(words) else None
        if prev_is_sentence_end and next_start is not None and next_start - word.end > 0.2:
            return True, "sentence_initial_filler"
    # Multi-word discourse phrases ("you know", "I mean") — matched on the
    # first word; the second word is removed with it by the caller.
    if text in {"you", "i"} and index + 1 < len(words):
        phrase = f"{text} {words[index + 1].text.strip().lower()}"
        if phrase in DISCOURSE_PHRASES:
            return True, "discourse_phrase"
    return False, ""


def compute_edl(
    words,
    *,
    silence_threshold_s: float = 0.5,
    leave_s: float = 0.12,
    remove_fillers: bool = True,
    category: str = "general",
    trim_silence: bool = True,
) -> dict:
    """Compute the edit decision list for a word list.

    Returns a dict with:
    - ``cuts``: [{start, end, duration, reason}] — media ranges to remove.
    - ``removed_fillers``: [{word, start, end, rule}] — words deleted.
    - ``retakes``: [{start, end, kept_text}] — duplicate starts removed.
    - ``kept_words``: the word list after filler/retake removal (timings
      are ORIGINAL timings; use :func:`apply_edl_to_transcript` to shift).
    - ``protected_pauses``: [{start, end, reason}] — gaps deliberately kept.
    """
    words = list(words)
    cuts: list[dict] = []
    removed_fillers: list[dict] = []
    retakes: list[dict] = []
    protected: list[dict] = []
    skip: set[int] = set()

    # --- Filler removal + retake detection (word-level) ---
    if remove_fillers:
        i = 0
        while i < len(words):
            if i in skip:
                i += 1
                continue
            is_filler, rule = _is_filler(words, i)
            if is_filler:
                removed_fillers.append(
                    {"word": words[i].text.strip(), "start": round(words[i].start, 3),
                     "end": round(words[i].end, 3), "rule": rule}
                )
                skip.add(i)
                # A discourse phrase removes its second word too.
                if rule == "discourse_phrase" and i + 1 < len(words):
                    removed_fillers.append(
                        {"word": words[i + 1].text.strip(), "start": round(words[i + 1].start, 3),
                         "end": round(words[i + 1].end, 3), "rule": rule}
                    )
                    skip.add(i + 1)
                    i += 2
                    continue
                i += 1
                continue
            i += 1

        # Retakes: exact-duplicate 2–4 word runs starting within 3 s.
        # Work on (original index, word) pairs so duplicate text can never
        # mis-map an index.
        kept_pairs = [(idx, w) for idx, w in enumerate(words) if idx not in skip]
        for n in (4, 3, 2):
            j = 0
            while j + n < len(kept_pairs):
                run_a = [w.text.strip().lower() for _, w in kept_pairs[j:j + n]]
                run_b = [w.text.strip().lower() for _, w in kept_pairs[j + n:j + 2 * n]]
                if run_a == run_b and kept_pairs[j + n][1].start - kept_pairs[j][1].start <= 3.0:
                    retakes.append(
                        {"start": round(kept_pairs[j][1].start, 3),
                         "end": round(kept_pairs[j + n - 1][1].end, 3),
                         "kept_text": " ".join(run_b)}
                    )
                    for k in range(j, j + n):
                        skip.add(kept_pairs[k][0])
                    j += 2 * n
                else:
                    j += 1

    kept_words = [w for idx, w in enumerate(words) if idx not in skip]

    # --- Silence trim (gap-level, on the kept words) ---
    if trim_silence:
        for a, b in zip(kept_words, kept_words[1:]):
            gap = b.start - a.end
            if gap <= silence_threshold_s:
                continue
            # Protected: pause before a punchline/number (punchline room).
            # Only a NUMBER or an emphasis-lexicon word protects the pause —
            # an ordinary content word does not; every pause would otherwise
            # be "protected" and nothing would ever be trimmed.
            next_text = (b.text or "").strip()
            _, rule = pick_keyword([b], previous_keyword=None)
            is_protected = bool(_PROTECTED_NEXT.search(next_text)) or rule in {"number", "emphasis"}
            if category.lower() in {"story", "emotional"}:
                is_protected = True
            if is_protected:
                protected.append(
                    {"start": round(a.end, 3), "end": round(b.start, 3),
                     "reason": "pre-punchline beat" if _PROTECTED_NEXT.search(next_text) or rule else "story/emotional pause"}
                )
                continue
            cut_start = a.end + leave_s
            cut_end = b.start
            if cut_end - cut_start >= 0.05:
                cuts.append(
                    {"start": round(cut_start, 3), "end": round(cut_end, 3),
                     "duration": round(cut_end - cut_start, 3), "reason": "silence"}
                )

    return {
        "cuts": cuts,
        "removed_fillers": removed_fillers,
        "retakes": retakes,
        "kept_words": kept_words,
        "protected_pauses": protected,
    }


def _shifted_time(t: float, cuts: list[dict]) -> float:
    """Map an original timestamp onto the post-cut timeline."""
    removed = sum(c["duration"] for c in cuts if c["end"] <= t)
    # A timestamp inside a cut lands on the cut start (post-cut time).
    for c in cuts:
        if c["start"] <= t < c["end"]:
            removed += t - c["start"]
    return max(0.0, t - removed)


def apply_edl_to_transcript(transcript: Transcript, edl: dict) -> Transcript:
    """Return a new Transcript with filler words removed and timings
    shifted onto the post-cut timeline (silence cuts collapse the gaps)."""
    cuts = edl.get("cuts", [])
    kept = edl.get("kept_words", list(transcript.words))
    kept_ids = {id(w) for w in kept}
    words = []
    for w in transcript.words:
        if id(w) not in kept_ids:
            continue
        words.append(
            w.model_copy(update={
                "start": round(_shifted_time(w.start, cuts), 3),
                "end": round(_shifted_time(w.end, cuts), 3),
            })
        )
    segments: list[Segment] = []
    for seg in transcript.segments:
        seg_start = round(_shifted_time(seg.start, cuts), 3)
        seg_end = round(_shifted_time(seg.end, cuts), 3)
        if seg.words:
            seg_words = [
                w for w in words
                if seg_start - 0.01 <= w.start < seg_end + 0.01
            ]
            if not seg_words:
                continue  # every word in this segment was a removed filler
        else:
            # Wordless segments (e.g. manual video beats) are kept as-is,
            # only re-timed — there is nothing to filter.
            seg_words = []
        segments.append(
            Segment(id=len(segments), start=seg_start, end=seg_end,
                    text=seg.text, words=seg_words)
        )
    duration = round(_shifted_time(transcript.duration, cuts), 3) if transcript.duration else 0.0
    return Transcript(
        language=transcript.language,
        duration=duration,
        segments=segments,
        words=words,
        text=" ".join(w.text.strip() for w in words),
    )


def apply_cuts(input_path: str | Path, cuts: list[dict], output_path: str | Path) -> Path:
    """Cut the listed ranges OUT of a media file (video+audio together).

    The kept segments are concatenated with an ffmpeg filter graph
    (trim/atrim + concat). With no cuts, the file is stream-copied.
    Returns the output path.
    """
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg is not installed.")
    src = Path(input_path)
    if not src.exists():
        raise FileNotFoundError(f"Media file not found: {src}")
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not cuts:
        import shutil as _shutil
        _shutil.copyfile(src, out)
        return out
    # Kept ranges: complement of the cuts, from 0 to the file duration.
    from backend.captions.burn import probe_duration

    duration = probe_duration(src)
    kept: list[tuple[float, float]] = []
    cursor = 0.0
    for c in sorted(cuts, key=lambda x: x["start"]):
        if c["start"] > cursor:
            kept.append((cursor, c["start"]))
        cursor = max(cursor, c["end"])
    if cursor < duration:
        kept.append((cursor, duration))
    kept = [(s, e) for s, e in kept if e - s > 0.05]
    if not kept:
        raise RuntimeError("EDL removes the whole clip — refusing to render empty output")

    v_filters: list[str] = []
    a_filters: list[str] = []
    for i, (s, e) in enumerate(kept):
        v_filters.append(f"[0:v]trim=start={s:.3f}:end={e:.3f},setpts=PTS-STARTPTS[v{i}]")
        a_filters.append(f"[0:a]atrim=start={s:.3f}:end={e:.3f},asetpts=PTS-STARTPTS[a{i}]")
    inputs = "".join(f"[v{i}][a{i}]" for i in range(len(kept)))
    fc = ";".join(v_filters + a_filters) + f";{inputs}concat=n={len(kept)}:v=1:a=1[v][a]"
    cmd = [
        "ffmpeg", "-y", "-i", str(src),
        "-filter_complex", fc,
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "ultrafast", "-threads", "1", "-crf", "23", "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "128k",
        str(out),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"ffmpeg timed out applying cuts to {src}") from exc
    if result.returncode != 0:
        raise RuntimeError(
            f"ffmpeg failed applying cuts to {src} (exit {result.returncode}): "
            f"{result.stderr.strip()[-2000:]}"
        )
    if not out.exists() or out.stat().st_size == 0:
        raise RuntimeError(f"ffmpeg produced no output for {src}")
    return out
