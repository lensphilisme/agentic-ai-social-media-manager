"""Phase 2 — long-form splitter.

Splits long text into numbered parts (part n of m) for posting as a series.
Each part is adapted per channel like any other post (see adapt.py). The
series id is a stable UUID5 of the normalized text, so re-splitting the same
long text yields the same series id — parts of one long post always belong
to one series, even across retries.
"""
from __future__ import annotations

import re
import uuid

DEFAULT_MAX_CHARS = 400
MAX_PARTS = 10

_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"“\(])")


def split_long_form(
    text: str,
    *,
    max_chars: int = DEFAULT_MAX_CHARS,
    max_parts: int = MAX_PARTS,
) -> dict:
    """Split ``text`` into parts. Returns {series_id, parts: [{index, total, text}]}.

    Splits on sentence boundaries so no part cuts a sentence in half. A
    single sentence longer than ``max_chars`` is hard-split at the limit.
    Text that already fits in one part returns exactly one part. Empty text
    returns zero parts (and a series id of "").
    """
    clean = " ".join((text or "").split())
    if not clean:
        return {"series_id": "", "parts": []}
    series_id = str(uuid.uuid5(uuid.NAMESPACE_URL, clean))
    sentences = [s.strip() for s in _SENTENCE_RE.split(clean) if s.strip()]
    parts: list[str] = []
    current = ""
    for sentence in sentences:
        while len(sentence) > max_chars:
            # Hard-split an over-long sentence; keep the remainder for the loop.
            if current:
                parts.append(current)
                current = ""
            parts.append(sentence[:max_chars].rstrip())
            sentence = sentence[max_chars:].lstrip()
        candidate = f"{current} {sentence}".strip() if current else sentence
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                parts.append(current)
            current = sentence
    if current:
        parts.append(current)
    parts = parts[: max(1, max_parts)]
    total = len(parts)
    return {
        "series_id": series_id,
        "parts": [
            {"index": i + 1, "total": total, "text": part, "label": f"Part {i + 1} of {total}"}
            for i, part in enumerate(parts)
        ],
    }


def is_long_form(text: str, *, max_chars: int = DEFAULT_MAX_CHARS) -> bool:
    """True when the text needs splitting (longer than one part)."""
    return len(" ".join((text or "").split())) > max_chars
