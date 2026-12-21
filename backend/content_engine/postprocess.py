from __future__ import annotations

import re


_PARA_SPLIT_RE = re.compile(r"\n\s*\n+")
_SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
# Unicode hashtags: #Kreyòl / #hábitos are hashtags too (Wave 20 —
# the ASCII pattern left them in comment replies).
_HASHTAG_RE = re.compile(r"(?:^|\s)(#[\wÀ-ÿ]{2,64})\b", re.UNICODE)


def _norm_para(p: str) -> str:
    # Normalize whitespace for comparisons, but keep original for output.
    return re.sub(r"\s+", " ", (p or "").strip())


def _sent_tokens(s: str) -> set[str]:
    s = (s or "").lower()
    # Keep accented letters so ES/HT sentences tokenise as themselves,
    # not as ASCII fragments that collide with different sentences.
    s = re.sub(r"[^\w\s]+", " ", s, flags=re.UNICODE)
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        return set()
    toks = [t for t in s.split(" ") if len(t) >= 3]
    return set(toks)


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a.intersection(b))
    union = len(a.union(b))
    return float(inter) / float(union or 1)


def strip_hashtags_from_text(text: str) -> str:
    """
    Remove hashtags from text (used for comment replies, where hashtags look spammy).

    - removes standalone hashtag tokens like #WorkHard
    - trims leftover double spaces
    - removes empty hashtag-only lines
    """
    s = (text or "").strip()
    if not s:
        return s

    lines = []
    for line in s.splitlines():
        # Remove hashtag tokens
        cleaned = _HASHTAG_RE.sub(" ", line)
        cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
        if cleaned:
            lines.append(cleaned)
    return "\n".join(lines).strip()


def dedupe_similar_sentences(text: str, *, threshold: float = 0.86) -> str:
    """
    Remove repeated (near-duplicate) sentences inside a text.

    This catches common LLM failure modes where it restates the same sentence
    later with minor edits.
    """
    s = (text or "").strip()
    if not s:
        return s

    paras = [p.strip() for p in _PARA_SPLIT_RE.split(s) if p.strip()]
    out_paras: list[str] = []
    seen: list[set[str]] = []

    for para in paras:
        parts = [x.strip() for x in _SENT_SPLIT_RE.split(para) if x.strip()]
        out_sents: list[str] = []
        for sent in parts:
            t = _sent_tokens(sent)
            # Only dedupe longer sentences; short ones are often intentional repeats.
            if len(sent) >= 42 and t:
                dup = False
                for prev in seen[-12:]:
                    if _jaccard(t, prev) >= threshold:
                        dup = True
                        break
                if dup:
                    continue
                seen.append(t)
            out_sents.append(sent)

        if out_sents:
            out_paras.append(" ".join(out_sents).strip())

    return "\n\n".join(out_paras).strip()


def dedupe_repeated_text(text: str) -> str:
    """
    Best-effort cleanup for occasional LLM hiccups where it repeats the same
    content twice (or repeats paragraphs back-to-back).

    This is intentionally conservative:
    - remove consecutive duplicate paragraphs
    - collapse full repeated blocks (e.g. A,B,C,A,B,C -> A,B,C)
    """
    s = (text or "").strip()
    if not s:
        return s

    paras = [p.strip() for p in _PARA_SPLIT_RE.split(s) if p.strip()]
    if not paras:
        return s

    # Remove consecutive duplicate paragraphs.
    cleaned: list[str] = []
    prev_n = None
    for p in paras:
        n = _norm_para(p)
        if prev_n is not None and n == prev_n:
            continue
        cleaned.append(p)
        prev_n = n

    # If the whole list is an exact repetition (A,B,... repeated N times), keep one.
    norms = [_norm_para(p) for p in cleaned]
    n = len(norms)
    for k in range(1, max(2, n // 2) + 1):
        if n % k != 0:
            continue
        block = norms[:k]
        if block and block * (n // k) == norms:
            cleaned = cleaned[:k]
            break

    # Final pass: also dedupe near-duplicate sentences across the whole post.
    joined = "\n\n".join(cleaned).strip()
    return dedupe_similar_sentences(joined)


def collapse_redundant_segments(*, hook: str, insight: str, body: str, cta: str) -> tuple[str, str, str, str]:
    """
    Content models sometimes echo the same sentence in multiple fields (hook/body/cta).
    This normalizes by dropping segments that are already contained in a later, larger segment.
    """
    h = (hook or "").strip()
    i = (insight or "").strip()
    b = (body or "").strip()
    c = (cta or "").strip()

    # If body already includes hook/insight verbatim (or near-verbatim), drop them.
    # Case-insensitive: models re-case the hook when echoing it in body.
    nb = _norm_para(b).lower()
    if h and _norm_para(h) and _norm_para(h).lower() in nb:
        h = ""
    if i and _norm_para(i) and _norm_para(i).lower() in nb:
        i = ""

    # If CTA is already present in body, drop it.
    if c and _norm_para(c) and _norm_para(c).lower() in nb:
        c = ""

    # If hook == insight (or very similar), keep hook and drop insight.
    if h and i and _norm_para(h).lower() == _norm_para(i).lower():
        i = ""

    # If hook == body entirely (rare), keep body.
    if h and b and _norm_para(h).lower() == _norm_para(b).lower():
        h = ""

    return h, i, b, c
