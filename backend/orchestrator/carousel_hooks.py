"""Carousel cover-hook formulas (P2).

Implements 6 of the 13 formulas from ``docs/research/instagram.md`` §1.2.
Every formula is a named function taking a topic (and numbers) and
returning a cover hook. EVERY produced hook is validated to 5-10 words
(``validate_cover_hook`` raises :class:`ValueError` outside that range)
— enforcement, not documentation. The judge enforces the same range
(``backend/orchestrator/judge.py``, ``format="carousel"``).

Formulas implemented:
- H-01 numbered promise — ``[N] [topic] tips that [result]``
- H-02 contrarian — ``Why [topic] actually [negates it]``
- H-04 question / cognitive gap — ``Why do some [topic] get [result]?``
- H-05 specific "Save This" promise — ``Save this: [N] [topic] tips to keep``
- H-10 "Stop doing this" — ``Stop making these [topic] mistakes today``
- H-13 numbered list with pain spoiler — ``[N] [topic] mistakes (#K will hurt)``

The topic is shortened to its first 1-2 content words so a long topic
cannot push the hook over 10 words; callers that pass a pre-written
``hook_text`` should validate it with :func:`validate_cover_hook`
themselves (the carousel builder does).
"""
from __future__ import annotations

import re

COVER_MIN_WORDS = 5
COVER_MAX_WORDS = 10

_STOPWORDS = {
    "about", "with", "from", "that", "this", "these", "those", "when",
    "where", "which", "their", "there", "into", "over", "under", "your",
    "you", "the", "and", "for", "how", "why", "what", "best", "ways",
    # ES / HT function words (Wave 20).
    "para", "con", "los", "las", "una", "que", "por", "como", "más",
    "muy", "sin", "sobre", "entre", "pou", "ak", "nan", "yon", "epi",
    "men", "ki", "se", "pa", "chak", "tout", "lè", "sa", "yo", "nou",
}


def validate_cover_hook(hook: str) -> int:
    """Return the word count of ``hook``; raise ValueError outside 5-10 words."""
    words = (hook or "").split()
    n = len(words)
    if not COVER_MIN_WORDS <= n <= COVER_MAX_WORDS:
        raise ValueError(
            f"Cover hook must be {COVER_MIN_WORDS}-{COVER_MAX_WORDS} words, "
            f"got {n}: {hook!r}"
        )
    return n


def _topic_words(topic: str, max_words: int = 2) -> str:
    """First ``max_words`` content words of ``topic`` (lowercased)."""
    # Unicode letters: "hábitos" stays whole (ASCII regex produced
    # the cover hook "3 h bitos tips that save you money" — Wave 20).
    words = [
        w for w in re.findall(r"[^\W\d_][^\W\d_\-]*", topic or "",
                              re.UNICODE)
        if w.lower() not in _STOPWORDS and len(w) > 1
    ]
    if not words:
        raise ValueError(f"Topic {topic!r} has no usable words for a cover hook")
    return " ".join(w.lower() for w in words[:max_words])


def _finish(hook: str) -> str:
    validate_cover_hook(hook)
    return hook


def hook_numbered_promise(topic: str, n: int = 7, result: str = "that save you money") -> str:
    """H-01 — ``[N] [topic] tips that [result]``."""
    if not 1 <= int(n) <= 20:
        raise ValueError(f"n must be 1-20, got {n!r}")
    noun = "tip" if int(n) == 1 else "tips"
    return _finish(f"{int(n)} {_topic_words(topic)} {noun} {result}".strip())


def hook_contrarian(topic: str, claim: str = "hurts your growth") -> str:
    """H-02 — ``Why [topic] actually [claim]``."""
    return _finish(f"Why {_topic_words(topic)} actually {claim}".strip())


def hook_question(topic: str, result: str = "get 10x more saves?") -> str:
    """H-04 — ``Why do some [topic] [result]?``"""
    return _finish(f"Why do some {_topic_words(topic)} {result}".strip())


def hook_save_promise(topic: str, n: int = 7) -> str:
    """H-05 — ``Save this: [N] [topic] tips to keep``."""
    if not 1 <= int(n) <= 20:
        raise ValueError(f"n must be 1-20, got {n!r}")
    noun = "tip" if int(n) == 1 else "tips"
    return _finish(f"Save this: {int(n)} {_topic_words(topic)} {noun} to keep")


def hook_stop_doing(topic: str) -> str:
    """H-10 — ``Stop making these [topic] mistakes today``."""
    return _finish(f"Stop making these {_topic_words(topic)} mistakes today")


def hook_numbered_pain(topic: str, n: int = 7, pain_num: int = 4) -> str:
    """H-13 — ``[N] [topic] mistakes (#K will hurt)``."""
    if not 1 <= int(n) <= 20:
        raise ValueError(f"n must be 1-20, got {n!r}")
    if not 1 <= int(pain_num) <= int(n):
        raise ValueError(f"pain_num must be 1-{n}, got {pain_num!r}")
    noun = "mistake" if int(n) == 1 else "mistakes"
    return _finish(f"{int(n)} {_topic_words(topic)} {noun} (#{int(pain_num)} will hurt)")


HOOK_FORMULAS: dict[str, dict] = {
    "numbered": {"id": "H-01", "name": "numbered promise", "func": hook_numbered_promise},
    "contrarian": {"id": "H-02", "name": "contrarian", "func": hook_contrarian},
    "question": {"id": "H-04", "name": "question / cognitive gap", "func": hook_question},
    "save_promise": {"id": "H-05", "name": 'specific "Save This" promise', "func": hook_save_promise},
    "stop_doing": {"id": "H-10", "name": '"Stop doing this"', "func": hook_stop_doing},
    "numbered_pain": {"id": "H-13", "name": "numbered list with pain spoiler", "func": hook_numbered_pain},
}


# Wave 20: ES/HT cover formulas. An ES/HT carousel used to open with
# an English formula hook over Spanish/Creole slides.
_HOOK_I18N = {
    "es": {
        "numbered": "{n} consejos de {topic} que sí funcionan",
        "contrarian": "Por qué {topic} frena tu crecimiento",
        "question": "¿Por qué algunos logran más con {topic}?",
        "save_promise": "Guarda esto: {n} consejos de {topic}",
        "stop_doing": "Deja de cometer estos errores de {topic}",
        "numbered_pain": "{n} errores de {topic} (el {k} duele)",
    },
    "ht": {
        "numbered": "{n} konsèy {topic} ki mache tout bon",
        "contrarian": "Poukisa {topic} ap ralanti pwogrè ou",
        "question": "Poukisa kèk moun reyisi plis ak {topic}?",
        "save_promise": "Sove sa: {n} konsèy {topic} pou w kenbe",
        "stop_doing": "Sispann fè erè {topic} sa yo jodi a",
        "numbered_pain": "{n} erè {topic} (nimewo {k} ap fè mal)",
    },
}


def build_cover_hook(formula: str, topic: str, *, n: int = 7,
                     language: str = "en", **kwargs) -> str:
    """Build a cover hook with the named formula (validated to 5-10 words).

    ``formula`` is a key of :data:`HOOK_FORMULAS` (``numbered``,
    ``contrarian``, ``question``, ``save_promise``, ``stop_doing``,
    ``numbered_pain``). Unknown formula raises ValueError.
    """
    entry = HOOK_FORMULAS.get((formula or "").strip().lower())
    lang = str(language or "en").strip().lower().split("-")[0]
    if entry is not None and lang in _HOOK_I18N:
        template = _HOOK_I18N[lang][(formula or "").strip().lower()]
        hook = template.format(
            n=int(n), k=min(4, int(n)), topic=_topic_words(topic))
        return _finish(hook)
    if entry is None:
        raise ValueError(
            f"Unknown cover-hook formula {formula!r}; "
            f"known: {sorted(HOOK_FORMULAS)}"
        )
    func = entry["func"]
    # Only the numbered formulas take n; the rest ignore it.
    if entry["id"] in ("H-01", "H-05", "H-13"):
        if entry["id"] == "H-13" and "pain_num" not in kwargs:
            kwargs["pain_num"] = min(4, int(n))
        return func(topic, n=n, **kwargs)
    return func(topic, **kwargs)


def normalize_keyword(keyword: str) -> str:
    """Normalise a comment keyword: one word, ALL CAPS, 2-12 letters/digits.

    Raises ValueError otherwise — a keyword with spaces or punctuation
    cannot be typed reliably as a comment and must not be silently fixed.
    """
    word = (keyword or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{2,12}", word):
        raise ValueError(
            f"Keyword must be one word of 2-12 letters/digits, got {keyword!r}"
        )
    return word


__all__ = [
    "COVER_MIN_WORDS", "COVER_MAX_WORDS", "HOOK_FORMULAS",
    "validate_cover_hook", "build_cover_hook", "normalize_keyword",
    "hook_numbered_promise", "hook_contrarian", "hook_question",
    "hook_save_promise", "hook_stop_doing", "hook_numbered_pain",
]
