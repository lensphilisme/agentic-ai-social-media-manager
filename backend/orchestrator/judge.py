"""Deterministic self-judge for drafts (Phase 1 + P0 judge upgrades).

No LLM is required: the rubric is pure string checks, so it runs offline,
is fully unit-testable, and never invents a score. An LLM judge can be
plugged in later behind the clearly-marked hook in :func:`score_draft`
(see ``LLM_JUDGE_HOOK``) — it should *adjust* these checks, never replace
the hard fails (guardrails, placeholders, hashtag spam).

P0 dimensions (see ``score_draft`` for the exact formulas):

1. Hook score (0-25, ``checks["hook_score"]``). The first line is scored
   for specific, verifiable signals — a question, a number, second-person
   address, a mid-sentence proper noun, short length, a strong opener —
   and greeting / summary opens ("hey guys", "welcome back",
   "in this video", "today we're going to") score a flat 5. The score
   lost is ``25 - hook_score`` (a perfect hook deducts 0, a weak hook up
   to 25); the old flat 15-point hook deduction is folded into this.
   ``checks["hook"]`` is True when ``hook_score >= 12``. With
   ``format="carousel"`` the cover hook should be 5-10 words; outside
   that range it loses 8 points.
2. Seconds-between-payoffs (``checks["payoff_gaps"]``). Only runs when
   word timings are supplied (``word_timings`` or a ``transcript`` with
   ``.words``). Silence between words over the threshold hard-fails;
   a clause stretch (reset by , ; : — or sentence punctuation) over
   the threshold deducts gradually and only an extreme run-on
   (> 2x threshold, measured timings) hard-fails — Wave 5 recalibration
   after the canned What-If failed on a normal spoken sentence (see
   :func:`_payoff_check`). Estimated timings deduct but never
   hard-fail. With no timing data the check is SKIPPED
   (``checks["payoff_gaps"]`` is True, with
   ``checks["payoff_gap_note"] == "no timing data — skipped"``);
   timings are never fabricated.
3. AI-tell checklist (``checks["ai_tells"]``). The draft is scanned
   against ``backend/prompts/banned_patterns.md`` via the pack loader's
   own parser (``backend.prompts.loader.find_banned`` — that file is the
   single source of truth; the loader's scanner rules apply, e.g.
   single words match their plain forms, phrases match as written, X/Y
   slots match any words). Two or more concurrent tells = HARD FAIL.
   One tell = a 10-point deduction and a reason naming the tell. If the
   pack file cannot be read at all, a small built-in fallback list is
   used instead so the check still runs. P1 adds two deterministic
   structural tells to the same count (``checks["structural_tells"]``):
   three em-dash clauses in one post, and uniform sentence length
   (3+ sentences, every one 12-20 words). Open, not implemented:
   rule-of-three with parallel abstract nouns — it needs POS tagging
   plus an abstract-noun list, and a naive comma-count would flag
   ordinary lists of concrete specifics.
4. Swap-the-noun test (``checks["swap_noun"]``). Deterministic
   heuristic, documented as such: take the topic noun (explicit
   ``topic_noun`` param, else the longest content word >= 4 chars
   derived from ``topic``), remove it (case-insensitive, whole word,
   singular/plural), and count the concrete specifics left — numbers /
   dates / measurements, capitalised proper nouns mid-sentence, quoted
   strings. Fewer than 2 specifics means the copy is interchangeable
   (it would read the same with "toaster" in place of the topic noun),
   so the draft FAILS (hard fail). With >= 2 specifics it passes — the
   specifics anchor it to the topic. With no topic / topic noun the
   check is SKIPPED, never fabricated. Limits: the heuristic counts
   surface specifics, not meaning — a draft can name two real specifics
   yet still be generic about the topic, and a genuinely specific draft
   can fail if its specifics are all common nouns, lowercase, or the
   topic noun itself (e.g. a draft whose only anchor is the topic word
   repeated). It is a tripwire for interchangeable copy, not a proof
   of topical depth.
5. No-captions allowance (``checks["captions_mode"]``). ``captions_mode``
   is "captions" (default) or "none". There is no caption-presence check
   in this judge today, so mode "none" changes nothing about scoring —
   it is recorded so callers (e.g. wordless video clips) can state that
   the draft intentionally has no captions and must not be penalised
   for that if a caption check is ever added. A draft in mode "none"
   is never failed for missing captions.
6. P2 screenshot-repost credit line (``checks["credit_line"]``). Only
   when ``require_credit=True``: the draft must carry a "via @handle"
   credit line naming the source author/platform. Missing credit is a
   HARD FAIL — a repost without credit is misattribution, not a style
   issue.

``passed`` is True only when ``score >= 60`` and no hard fail fires.
"""
from __future__ import annotations

import re

from backend.security.guardrails import validate_post

PASS_THRESHOLD = 60
MIN_LENGTH = 20
MAX_LENGTH = 2000
MAX_HASHTAGS = 8

# Payoff limits (P0 §2): any word gap or no-punctuation stretch over this
# many seconds is a dead stretch and hard-fails the draft.
PAYOFF_MAX_GAP_S = 5.0
# Swap-the-noun (P0 §4): specifics needed after the topic noun is removed.
SWAP_MIN_SPECIFICS = 2
# AI tells (P0 §3): >= this many concurrent tells hard-fails; 1 deducts.
AI_TELL_HARD_FAIL_COUNT = 2
AI_TELL_DEDUCTION = 10
# P2 screenshot-repost: a credit line names the author + platform, e.g.
# "via @NASA on X". The judge hard-fails a repost draft without one when
# require_credit=True (see score_draft). The pattern matches "via @handle"
# with or without an "on <platform>" tail.
CREDIT_LINE_RE = re.compile(r"\bvia\s+@[\w.\-]+\b", re.IGNORECASE)
# Structural AI tells (P1, from docs/research/facebook-x.md §8.2/§10(a)):
# shape, not vocabulary. Both feed the AI-tell count in score_draft.
STRUCTURAL_EM_DASH_MIN = 3  # three em-dash clauses in one post
STRUCTURAL_UNIFORM_MIN_SENTENCES = 3
STRUCTURAL_UNIFORM_MIN_WORDS = 12
STRUCTURAL_UNIFORM_MAX_WORDS = 20
# Hook (P0 §1): pass threshold on the 0-25 scale; carousel cover length.
HOOK_PASS_SCORE = 12
HOOK_MAX = 25
CAROUSEL_HOOK_MIN_WORDS = 5
CAROUSEL_HOOK_MAX_WORDS = 10
CAROUSEL_LENGTH_PENALTY = 8

_STRONG_OPENERS = {
    "stop", "watch", "listen", "imagine", "discover", "learn", "try", "never",
    "always", "how", "why", "what", "did", "are", "is", "can", "the", "this",
    "here", "your", "you", "we", "breaking", "new", "free", "secret",
    # ES / HT (Wave 20: a Spanish/Creole hook was scored as if it had
    # no opener, no second person and no greeting cap — see below).
    "por", "cómo", "como", "qué", "que", "deja", "nunca", "imagina",
    "descubre", "mira", "escucha", "tu", "tú", "esto", "nadie",
    "poukisa", "kijan", "kisa", "sispann", "janm", "imajine", "gade",
    "koute", "ou", "sa", "pèsonn", "èske",
}
_PLACEHOLDERS = ("[generating]", "[insert", "[todo]", "[placeholder]", "lorem ipsum", "xxx")
# Wave 20: an unfilled hook-library template ("[your topic]", "[the
# fix]", "[Number]") is placeholder copy — it scored 83 and passed.
# Any bracketed fill-in slot hard-fails; "[sic]"/"[1]" citations do not
# match (a slot is bracketed words, not a number or a single short tag).
_BRACKET_SLOT_RE = re.compile(
    r"\[(?:your|the|a|an|number|option|insert|todo|placeholder|"
    r"topic|result|fix|obstacle|situation|challenge|starting|change|"
    r"strongest|things|lessons|tu|el|la|ou|yon)\b[^\]]*\]",
    re.IGNORECASE)

# Greeting / summary opens: score a flat 5 whatever else the line contains.
_WEAK_OPENERS = (
    r"hey guys", r"hey everyone", r"hi guys", r"hi everyone", r"hello everyone",
    r"hello guys", r"welcome back", r"welcome to",
    r"in this video", r"in today'?s video", r"in this post", r"in today'?s episode",
    r"today we'?re going to", r"today we are going to", r"today i'?m going to",
    r"today i am going to",
    # ES / HT equivalents (Wave 20): "Hola a todos, ¿sabían que 7…?"
    # scored 23/25 while its English twin scored the flat 5.
    r"hola a todos", r"hola chicos", r"hola a todas", r"bienvenidos a",
    r"bienvenido a", r"en este video", r"en el video de hoy",
    r"en esta publicación", r"hoy vamos a", r"hoy les voy a",
    r"bonjou tout moun", r"bonswa tout moun", r"alo tout moun",
    r"byenveni sou", r"byenveni nan", r"nan videyo sa a",
    r"nan videyo jodi a", r"jodi a nou pral", r"jodi a mwen pral",
)
# Emoji / hashtag / punctuation prefixes must not dodge the greeting
# cap ("👋 Hey guys…" scored 10, not 5 — Wave 20).
_WEAK_OPENER_RE = re.compile(
    r"^\s*(?:[#@][\wÀ-ÿ]+\s+|[^\w\s]+\s*)?(?:"
    + "|".join(_WEAK_OPENERS) + r")\b", re.IGNORECASE
)
_SECOND_PERSON_RE = re.compile(
    r"\b(you|your|yours|tú|tu|tus|usted|ustedes|vosotros|"
    r"ou|nou|w)\b", re.IGNORECASE)

_STOPWORDS = {
    "about", "with", "from", "that", "this", "these", "those", "when",
    "where", "which", "their", "there", "into", "over", "under", "your",
    "you", "the", "and", "for",
    # ES / HT function words must not become the swap-test noun.
    "para", "con", "los", "las", "una", "unos", "unas", "que", "por",
    "como", "más", "muy", "sin", "sobre", "entre", "desde", "hasta",
    "pou", "ak", "nan", "yon", "epi", "men", "ki", "se", "pa", "chak",
    "tout", "lè", "sa", "yo", "nou", "mwen", "ou",
}

# Fallback AI tells, used ONLY if backend/prompts/banned_patterns.md cannot
# be read at all (loader import or file read fails). Small on purpose: the
# pack file is the source of truth; this keeps the check running, not exact.
_FALLBACK_TELLS = (
    "delve", "moreover", "furthermore", "leverage", "unlock", "elevate",
    "seamless", "robust", "tapestry", "landscape", "navigate",
    "it's important to note", "in conclusion", "let's dive in",
    "in today's fast-paced world", "game-changer", "—", "as an ai",
)

# LLM_JUDGE_HOOK: later, an optional LLM judge may be called here and its
# verdict merged into `checks`/`reasons` (e.g. tone or factuality scores).
# It must never override a hard fail from the deterministic checks below.


def _first_line(text: str) -> str:
    stripped = (text or "").strip()
    if not stripped:
        return ""
    for line in stripped.splitlines():
        if line.strip():
            return line.strip()
    return ""


def _hook_score(text: str, format: str | None = None) -> int:
    """Hook strength, 0-25.

    Question +10, number +8, second-person address (you/your) +8,
    mid-sentence capitalised proper noun +5, first line <= 80 chars +5
    (<= 120 chars +2), strong-opener first word +5; capped at 25.
    Greeting / summary opens score a flat 5. With format="carousel" the
    cover hook should be 5-10 words; outside that range it loses 8.
    """
    first = _first_line(text)
    if not first:
        return 0
    if _WEAK_OPENER_RE.search(first):
        points = 5
    else:
        points = 0
        if first.endswith("?"):
            points += 10
        if re.search(r"\d", first):
            points += 8
        if _SECOND_PERSON_RE.search(first):
            points += 8
        # Mid-sentence capitalised word (not the first word of the line):
        # a specific name/place, e.g. "the Moon", "in Lisbon", "en
        # Madrid", "nan Pòtoprens" (accented capitals count — Wave 20).
        if re.search(r"\s[A-ZÀ-Þ][a-zà-ÿ]{2,}\b", first):
            points += 5
        if len(first) <= 80:
            points += 5
        elif len(first) <= 120:
            points += 2
        # First alphabetic word, accents kept ("¿Por…", "Èske…",
        # "🔥 Why…" all resolve to their real opener).
        _words = re.findall(r"[^\W\d_]+(?:['’][^\W\d_]+)?", first,
                            re.UNICODE)
        first_word = _words[0].lower() if _words else ""
        if first_word in _STRONG_OPENERS:
            points += 5
        points = min(HOOK_MAX, points)
    if format == "carousel":
        word_count = len(first.split())
        if not CAROUSEL_HOOK_MIN_WORDS <= word_count <= CAROUSEL_HOOK_MAX_WORDS:
            points = max(0, points - CAROUSEL_LENGTH_PENALTY)
    return points


def derive_topic_noun(topic: str | None) -> str | None:
    """Longest content word (>= 4 chars) of ``topic`` — the swap-test noun.

    First longest word wins on ties; stopwords are skipped. Returns None
    when the topic has no content word >= 4 chars.
    """
    if not topic:
        return None
    # Unicode letters: "hábitos" must stay "hábitos" (the ASCII regex
    # derived the swap noun "bitos" — Wave 20).
    candidates = [
        w for w in re.findall(r"[^\W\d_]{4,}", topic, re.UNICODE)
        if w.lower() not in _STOPWORDS
    ]
    if not candidates:
        return None
    return max(candidates, key=len)


def _find_ai_tells(text: str) -> list[str]:
    """Banned patterns found in ``text``, in pack order.

    Reuses the pack loader's own parser (``find_banned``) so the scanner
    rules in ``banned_patterns.md`` apply exactly. Falls back to a small
    built-in list if the pack file cannot be read.
    """
    try:
        from backend.prompts.loader import find_banned

        return find_banned(text or "")
    except Exception:
        lowered = (text or "").lower()
        found: list[str] = []
        for pattern in _FALLBACK_TELLS:
            if " " in pattern:
                if pattern in lowered:
                    found.append(pattern)
            elif pattern == "—":
                if "—" in (text or ""):
                    found.append(pattern)
            else:
                stem = pattern[:-1] if pattern.endswith("e") else pattern
                if re.search(r"\b" + re.escape(stem) + r"\w*\b", lowered):
                    found.append(pattern)
        return found


def _find_structural_tells(text: str) -> list[str]:
    """Structural AI tells: shape, not vocabulary.

    Two checks, each a few lines, both deterministic:

    1. Three em-dash clauses in one post (``text.count("—") >= 3``).
       One em dash is human; three is a crutch. The pack file already
       flags a single em dash as one tell, so this adds a second tell
       only at three or more — a post with three em dashes fails on
       tells, a post with one or two does not fail on this alone.
    2. Uniform sentence length: 3+ sentences, every one 12-20 words.
       Humans vary sentence length (a long winding sentence, then a
       short one); a draft where every sentence lands in the same
       band has no burstiness. Sentences are split on ``.!?`` — a
       decimal such as "3.8" splits too, which only makes the check
       more conservative (a split sentence rarely lands in the band).

    NOT implemented: rule-of-three with parallel abstract nouns.
    Spotting it needs part-of-speech tagging plus an abstract-noun
    list, and a naive comma-count would flag ordinary lists of
    concrete specifics, which the playbook wants. Left open.
    """
    tells: list[str] = []
    body = text or ""
    if body.count("\u2014") >= STRUCTURAL_EM_DASH_MIN:
        tells.append("three em-dash clauses (structural)")
    sentences = [s.strip() for s in re.split(r"[.!?]+", body) if s.strip()]
    if len(sentences) >= STRUCTURAL_UNIFORM_MIN_SENTENCES:
        lengths = [len(s.split()) for s in sentences]
        if all(
            STRUCTURAL_UNIFORM_MIN_WORDS <= n <= STRUCTURAL_UNIFORM_MAX_WORDS
            for n in lengths
        ):
            tells.append("uniform sentence length (structural)")
    return tells


def _count_specifics(text: str) -> int:
    """Concrete specifics in ``text``: numbers/dates/measurements +
    capitalised proper nouns mid-sentence + quoted strings.

    A proper noun counts only mid-sentence: a capitalised word at the
    start of the text, after sentence-ending punctuation, or after a
    line break is a sentence start, not evidence of specificity.
    """
    count = 0
    # Numbers / dates / measurements: "3.8", "12", "40 kg", "2026", "1,000".
    count += len(re.findall(r"\b\d+(?:[.,]\d+)?\b", text))
    # Quoted strings: one specific per quoted span (curly/guillemet
    # quotes included — ES/HT copy rarely uses straight quotes).
    count += len(re.findall(
        r'"[^"]+"|\'[^\']+\'|“[^”]+”|«[^»]+»|‘[^’]+’', text))
    # Mid-sentence capitalised words.
    sentence_start_words = {
        "The", "This", "That", "What", "When", "Where", "Which", "There",
        "Here", "Did", "Does", "Have", "Will", "Would", "Should", "Could",
        "Your", "You", "They", "Their", "With", "From", "About", "After",
        "Before", "Today", "Now", "Then", "But", "And", "For", "Not",
        "How", "Why", "Who", "Because", "While", "Every", "Each", "Some",
        "Many", "Most", "More", "First", "One", "Two", "Three", "It", "Its",
        "He", "She", "We", "Our", "His", "Her",
    }
    for match in re.finditer(r"\b[A-ZÀ-Þ][a-zà-ÿ]{2,}\b", text):
        word = match.group(0)
        if word in sentence_start_words:
            continue
        before = text[: match.start()].rstrip()
        if not before:
            continue  # first word of the text
        if before[-1] in ".!?\n":
            continue  # first word of a sentence / line
        count += 1
    return count


def _remove_topic_noun(text: str, noun: str) -> str:
    """Remove ``noun`` (case-insensitive, whole word, singular/plural)."""
    base = noun.strip()
    if not base:
        return text
    if base.lower().endswith("s"):
        suffix = ""
    else:
        suffix = r"(?:es|s)?"
    return re.sub(r"\b" + re.escape(base) + suffix + r"\b", "", text, flags=re.IGNORECASE)


def _normalize_word_timings(word_timings, transcript) -> list[dict] | None:
    """Normalise timings to [{text, start, end}] sorted by start, or None.

    Accepts ``word_timings`` as (start, end) / (start, end, text) tuples,
    dicts with start/end (+text/word), or objects with .start/.end
    (+.text/.word); and ``transcript`` as an object/dict with .words (or
    segments whose words are collected). Returns None when no usable
    timed words exist — callers treat that as "skipped", never fabricated.
    """
    raw: list = []
    if word_timings is not None:
        raw = list(word_timings)
    elif transcript is not None:
        words = None
        segments = None
        if isinstance(transcript, dict):
            words = transcript.get("words")
            segments = transcript.get("segments")
        else:
            words = getattr(transcript, "words", None)
            segments = getattr(transcript, "segments", None)
        if words:
            raw = list(words)
        elif segments:
            for seg in segments:
                seg_words = seg.get("words") if isinstance(seg, dict) else getattr(seg, "words", None)
                if seg_words:
                    raw.extend(list(seg_words))
    if not raw:
        return None
    out: list[dict] = []
    for item in raw:
        start = end = None
        word_text = ""
        if isinstance(item, (list, tuple)):
            if len(item) >= 2:
                start, end = item[0], item[1]
            if len(item) >= 3:
                word_text = str(item[2] or "")
        elif isinstance(item, dict):
            start, end = item.get("start"), item.get("end")
            word_text = str(item.get("text") or item.get("word") or "")
        else:
            start, end = getattr(item, "start", None), getattr(item, "end", None)
            word_text = str(getattr(item, "text", None) or getattr(item, "word", None) or "")
        try:
            start_f, end_f = float(start), float(end)
        except (TypeError, ValueError):
            continue
        if end_f < start_f:
            continue
        out.append({"text": word_text, "start": start_f, "end": end_f})
    if len(out) < 2:
        return None
    out.sort(key=lambda w: w["start"])
    return out


def _payoff_check(word_timings, transcript, payoff_threshold_s: float = PAYOFF_MAX_GAP_S,
                  *, timings_estimated: bool = False) -> dict:
    """Seconds-between-payoffs.

    Returns {passed, skipped, max_gap_s, max_no_punctuation_s, deduction,
    reasons}. ``payoff_threshold_s`` is the per-niche payoff interval
    (P3): the 5s default is the old global rule; a niche such as
    documentary (Kurzgesagt withholds its payoff to the final third)
    passes a much longer stretch.

    Wave 5 recalibration: the old rule hard-failed ANY sentence taking
    longer than the threshold to speak, so the canned What-If script
    (a normal 15-word sentence, ~5.2s at 150wpm on estimated timings)
    scored 63-70 and failed — a spoken sentence is not a dead stretch.
    Now: (a) clause punctuation (, ; : —) resets the stretch, because a
    clause boundary is a payoff beat; (b) silence between words over
    the threshold still hard-fails (real dead air); (c) a clause
    stretch over the threshold is a graduated soft deduction, and only
    an extreme run-on (> 2x the threshold, measured timings) hard-
    fails; (d) estimated timings (proportional word spans, never
    measured) can deduct but never hard-fail on stretch — an estimate
    cannot prove a dead stretch.
    """
    words = _normalize_word_timings(word_timings, transcript)
    if words is None:
        return {
            "passed": True, "skipped": True, "deduction": 0,
            "max_gap_s": None, "max_no_punctuation_s": None,
            "reasons": ["no timing data — skipped"],
        }
    max_gap = 0.0
    for prev, nxt in zip(words, words[1:]):
        max_gap = max(max_gap, nxt["start"] - prev["end"], 0.0)
    # Longest stretch with no clause/sentence punctuation: a clause
    # boundary (, ; : —) is a payoff beat, so it resets the stretch
    # exactly like a sentence end. Only measurable when word texts are
    # present; otherwise None.
    max_stretch: float | None = None
    if any(w["text"] for w in words):
        max_stretch = 0.0
        clause_start: float | None = None
        for w in words:
            if clause_start is None:
                clause_start = w["start"]
            max_stretch = max(max_stretch, w["end"] - clause_start)
            stripped = w["text"].rstrip("\"')]}")
            if stripped.endswith((".", "!", "?", ",", ";", ":", "—", "–")):
                clause_start = None
    reasons: list[str] = []
    failed = False
    deduction = 0
    if max_gap > payoff_threshold_s and not timings_estimated:
        failed = True
        deduction = 30
        reasons.append(
            f"Payoff gap: {max_gap:.1f}s silence between words "
            f"(maximum {payoff_threshold_s:.0f}s)."
        )
    elif max_gap > payoff_threshold_s:
        deduction = max(deduction, 10)
        reasons.append(
            f"Estimated payoff gap: {max_gap:.1f}s silence between words "
            f"(maximum {payoff_threshold_s:.0f}s; estimated timings, "
            "soft deduction only)."
        )
    if max_stretch is not None and max_stretch > payoff_threshold_s:
        hard_cap = 2.0 * payoff_threshold_s
        if max_stretch > hard_cap and not timings_estimated:
            failed = True
            deduction = max(deduction, 30)
            reasons.append(
                f"Payoff gap: {max_stretch:.1f}s run-on with no clause "
                f"or sentence punctuation (maximum {hard_cap:.0f}s)."
            )
        else:
            # Graduated: ~4 points per second over, capped at 15 — a
            # long-but-spoken clause costs points, it is not dead air.
            soft = min(15, max(2, round((max_stretch - payoff_threshold_s) * 4)))
            deduction = max(deduction, soft)
            reasons.append(
                f"Long clause: {max_stretch:.1f}s with no clause break "
                f"(payoff interval {payoff_threshold_s:.0f}s) — "
                "consider splitting the sentence."
            )
    return {
        "passed": not failed, "skipped": False, "deduction": deduction,
        "max_gap_s": round(max_gap, 2),
        "max_no_punctuation_s": round(max_stretch, 2) if max_stretch is not None else None,
        "reasons": reasons,
    }


def score_draft(
    text: str,
    *,
    guardrails: dict | None = None,
    topic: str | None = None,
    format: str | None = None,
    topic_noun: str | None = None,
    word_timings=None,
    transcript=None,
    captions_mode: str = "captions",
    require_credit: bool = False,
    payoff_threshold_s: float = PAYOFF_MAX_GAP_S,
    visual_qa: dict | None = None,
    timings_estimated: bool = False,
    caption_cues=None,
    caption_fg: str = "#FFFFFF",
    caption_bg: str = "#000000",
    recent_posts=None,
    language: str | None = None,
) -> dict:
    """Score a draft 0-100. ``passed`` is True only when score >= 60 and no hard fail fires.

    Optional keyword-only params (all backwards-compatible): ``format``
    ("carousel" applies the 5-10-word cover-hook rule); ``topic_noun``
    (else derived from ``topic`` via :func:`derive_topic_noun`);
    ``word_timings`` (list of (start, end) tuples, or dicts/objects with
    start/end) or ``transcript`` (object/dict with ``.words``) for the
    payoff check; ``captions_mode`` ("captions" | "none" — "none" records
    that the draft intentionally has no captions and is never failed
    for missing captions; no caption check exists today); ``require_credit``
    (P2 screenshot-repost: the draft must carry a "via @handle" credit
    line, else it hard-fails); ``payoff_threshold_s`` (P3 per-niche
    payoff interval, default 5.0 — the old global rule; a niche such
    as documentary passes a much longer stretch); ``visual_qa`` (the
    finished-video visual analysis from
    ``backend/video_pipeline/visuals.py:analyze_video_visuals`` — when
    supplied and it did not pass, the draft hard-fails: a caption-only
    /blank video is unusable no matter how good the script is. This
    closes the hole where text-only judging passed a What-If render
    with no visual layer at all).
    """
    if captions_mode not in ("captions", "none"):
        raise ValueError(f"captions_mode must be 'captions' or 'none', got {captions_mode!r}")
    if payoff_threshold_s <= 0:
        raise ValueError(f"payoff_threshold_s must be > 0, got {payoff_threshold_s!r}")
    text = text or ""
    stripped = text.strip()
    reasons: list[str] = []
    checks: dict = {}
    hard_fail = False
    score = 100

    # 1. Non-empty + minimum length (hard fail when empty).
    checks["non_empty"] = bool(stripped)
    if not stripped:
        hard_fail = True
        score = 0
        reasons.append("Draft is empty.")
        return {"score": 0, "passed": False, "reasons": reasons, "checks": checks}
    checks["min_length"] = len(stripped) >= MIN_LENGTH
    if not checks["min_length"]:
        score -= 30
        reasons.append(f"Draft is too short ({len(stripped)} chars, minimum {MIN_LENGTH}).")

    # 1b. Substance (Wave 74): emoji/hashtag/URL/punctuation-only and
    # one-word-repeated drafts passed at 80-88 — every rubric check
    # was about shape. No real copy = hard fail.
    from backend.content_qa import text_substance

    substance = text_substance(stripped)
    checks["text_substance"] = substance
    if not substance["passed"]:
        hard_fail = True
        score -= 40
        reasons.extend(substance["reasons"])

    # 2. Hook strength (0-25 dimension): what the hook loses is deducted.
    hook_points = _hook_score(stripped, format=format)
    checks["hook_score"] = hook_points
    checks["hook"] = hook_points >= HOOK_PASS_SCORE
    score -= HOOK_MAX - hook_points
    if not checks["hook"]:
        reasons.append(
            "Weak hook: first line scores "
            f"{hook_points}/25 — no question, number, second-person address, "
            "specific name, or strong opener (or it opens with a greeting/summary)."
        )

    # 2b. Hook strength 0-100 (first line / first 3s, content_qa) —
    # recorded as a QA signal; the deduction above stays the gate, so
    # the hook is never double-charged.
    try:
        from backend.content_qa import hook_strength as _hook_strength

        _hs = _hook_strength(stripped, word_timings=word_timings)
        checks["hook_strength"] = _hs["score"]
        checks["hook_grade"] = _hs["grade"]
        checks["hook_first_3s"] = _hs["first_3s_text"]
    except Exception:  # signal only — never break judging
        checks["hook_strength"] = None

    # 3. Clarity: no repeated paragraphs/lines.
    lines = [ln.strip().lower() for ln in stripped.splitlines() if ln.strip()]
    paras = [p.strip().lower() for p in re.split(r"\n\s*\n", stripped) if p.strip()]
    checks["no_repetition"] = len(set(lines)) == len(lines) and len(set(paras)) == len(paras)
    if not checks["no_repetition"]:
        score -= 15
        reasons.append("Draft repeats a paragraph or line.")

    # 4. Length bounds.
    checks["length_bounds"] = MIN_LENGTH <= len(stripped) <= MAX_LENGTH
    if len(stripped) > 2 * MAX_LENGTH:
        # Wave 74: egregiously overlong copy passed at 90 on a -10
        # deduction. Past 2x the rubric maximum it is not a caption/
        # script any template can publish — hard fail. Between MAX
        # and 2x stays a deduction (long-form scripts).
        hard_fail = True
        score -= 40
        reasons.append(
            f"Draft is far too long ({len(stripped)} chars, maximum "
            f"{MAX_LENGTH}) — not publishable copy.")
    elif len(stripped) > MAX_LENGTH:
        score -= 10
        reasons.append(f"Draft is too long ({len(stripped)} chars, maximum {MAX_LENGTH}).")

    # 5. Guardrails (forbidden words / banned phrases / domains) — hard fail.
    issues = validate_post(text=stripped, guardrails=guardrails or {})
    checks["guardrails"] = not issues
    if issues:
        hard_fail = True
        score -= 40
        reasons.append(f"Guardrail violation: {', '.join(issues)}.")

    # 6. Hashtag spam — hard fail.
    hashtags = re.findall(r"#\w+", stripped)
    checks["hashtag_count_ok"] = len(hashtags) <= MAX_HASHTAGS
    if not checks["hashtag_count_ok"]:
        hard_fail = True
        score -= 30
        reasons.append(f"Hashtag spam: {len(hashtags)} hashtags (maximum {MAX_HASHTAGS}).")

    # 7. Placeholder text — hard fail.
    lowered = stripped.lower()
    found = [p for p in _PLACEHOLDERS if p in lowered]
    found += [m.group(0) for m in _BRACKET_SLOT_RE.finditer(stripped)]
    checks["no_placeholders"] = not found
    if found:
        hard_fail = True
        score -= 40
        reasons.append(f"Placeholder text present: {', '.join(found)}.")

    # 8. Topic relevance (soft — a draft that never mentions its topic loses points).
    if topic:
        topic_words = {w.lower() for w in
                       re.findall(r"[^\W\d_]{4,}", topic, re.UNICODE)}
        checks["topic_mentioned"] = bool(
            topic_words & set(re.findall(r"[^\W\d_]{4,}", lowered,
                                         re.UNICODE)))
        if not checks["topic_mentioned"]:
            score -= 15
            reasons.append(f"Draft does not mention its topic ({topic!r}).")
    else:
        checks["topic_mentioned"] = True

    # 9. AI-tell checklist — 2+ tells hard-fail, 1 tell deducts 10.
    # Word/phrase tells come from the pack file; structural tells
    # (three em-dash clauses, uniform sentence length) are appended
    # to the same count, so either kind can combine toward the fail.
    structural_tells = _find_structural_tells(stripped)
    tells = _find_ai_tells(stripped) + structural_tells
    checks["ai_tells"] = tells
    checks["structural_tells"] = structural_tells
    checks["ai_tells_ok"] = not tells
    if len(tells) >= AI_TELL_HARD_FAIL_COUNT:
        hard_fail = True
        score -= 30
        reasons.append(
            f"AI tells: {len(tells)} banned patterns found — "
            f"{', '.join(tells)}."
        )
    elif len(tells) == 1:
        score -= AI_TELL_DEDUCTION
        reasons.append(f"AI tell: banned pattern found — {tells[0]}.")

    # 10. Swap-the-noun test — interchangeable copy hard-fails.
    noun = (topic_noun or "").strip() or derive_topic_noun(topic)
    if noun:
        without_noun = _remove_topic_noun(stripped, noun)
        specifics = _count_specifics(without_noun)
        checks["swap_noun"] = specifics >= SWAP_MIN_SPECIFICS
        checks["swap_noun_specifics"] = specifics
        checks["swap_noun_topic"] = noun
        if not checks["swap_noun"]:
            hard_fail = True
            score -= 25
            reasons.append(
                f"Swap-the-noun: after removing the topic noun ({noun!r}) the "
                f"draft has only {specifics} concrete specific(s) (need "
                f"{SWAP_MIN_SPECIFICS}) — it would read the same about a "
                "toaster."
            )
    else:
        checks["swap_noun"] = True
        checks["swap_noun_specifics"] = None
        checks["swap_noun_topic"] = None
        checks["swap_noun_note"] = "no topic — skipped"

    # 11. Seconds-between-payoffs — a dead stretch over the (per-niche)
    # payoff threshold hard-fails.
    payoff = _payoff_check(word_timings, transcript, payoff_threshold_s,
                           timings_estimated=timings_estimated)
    checks["payoff_gaps"] = payoff["passed"]
    checks["payoff_threshold_s"] = payoff_threshold_s
    checks["payoff_deduction"] = payoff["deduction"]
    checks["timings_estimated"] = bool(timings_estimated)
    checks["max_payoff_gap_s"] = payoff["max_gap_s"]
    checks["max_no_punctuation_s"] = payoff["max_no_punctuation_s"]
    if payoff["skipped"]:
        checks["payoff_gap_note"] = payoff["reasons"][0]
    else:
        if not payoff["passed"]:
            hard_fail = True
        score -= payoff["deduction"]
        reasons.extend(payoff["reasons"])

    # 12. No-captions allowance: recorded, never penalised. No caption
    # check exists in this judge today, so mode "none" deducts nothing —
    # the mode is honoured by construction, and a future caption check
    # must skip drafts in mode "none".
    checks["captions_mode"] = captions_mode

    # 13. P2 screenshot-repost credit line: when require_credit=True the
    # draft must name the source author (and platform), e.g.
    # "via @NASA on X". A repost without credit is misattribution, so it
    # is a hard fail, not a deduction.
    checks["credit_line"] = True
    if require_credit:
        checks["credit_line"] = bool(CREDIT_LINE_RE.search(stripped))
        if not checks["credit_line"]:
            hard_fail = True
            score -= 30
            reasons.append(
                "Screenshot repost has no credit line — name the author "
                "and platform (e.g. 'via @handle on X')."
            )

    # 14. Visual layer (finished video only): caption-only/blank frames
    # hard-fail. ``visual_qa=None`` (text drafts, pre-render scripts)
    # skips the check and records that it was skipped — never faked.
    if visual_qa is None:
        checks["visual_layer"] = None
        checks["visual_qa_note"] = "no finished video — visual QA skipped"
    else:
        visual_ok = bool(visual_qa.get("passed")) and bool(
            visual_qa.get("visual_layer", visual_qa.get("passed")))
        checks["visual_layer"] = visual_ok
        checks["visual_qa"] = {
            "caption_only": bool(visual_qa.get("caption_only")),
            "blank": bool(visual_qa.get("blank")),
            "motion": visual_qa.get("motion"),
        }
        if not visual_ok:
            hard_fail = True
            score -= 40
            detail = "; ".join(visual_qa.get("reasons") or [])
            reasons.append(
                "No visual layer: the finished video is caption-only/blank"
                + (f" ({detail})" if detail else "")
                + " — regenerate with a visual before publishing."
            )

    # 15. Caption readability (Wave 5): only when cues are supplied.
    # Unreadable captions deduct (max 15); they do not hard-fail a
    # script whose visual layer is real — re-cueing fixes them.
    if caption_cues is None:
        checks["caption_readability"] = None
    else:
        from backend.content_qa import check_caption_readability

        readability = check_caption_readability(
            caption_cues, fg=caption_fg, bg=caption_bg)
        checks["caption_readability"] = readability
        if not readability["passed"]:
            score -= min(15, 5 * len(readability["reasons"]))
            reasons.extend(readability["reasons"])
        # Wave 74: egregious captions (flashing/stacked/broken-timing/
        # letterless/invisible) hard-fail the draft, matching the
        # render gate — a deduction let them publish.
        from backend.content_qa import caption_readability_gate

        gate = caption_readability_gate(
            caption_cues, fg=caption_fg, bg=caption_bg)
        checks["caption_readability_gate"] = gate["verdict"]
        if gate["hard_fail"]:
            hard_fail = True
            score -= 30
            reasons.extend(
                r for r in gate["egregious_reasons"]
                if r not in reasons)

    # 16. Duplicate content vs recent posts for the same page/agent
    # (Wave 5): the caller scopes ``recent_posts``; a near-duplicate
    # (>=90% normalised similarity) hard-fails (hold), 75-90% warns
    # with a deduction. No recent list = skipped, never assumed clean.
    if recent_posts is None:
        checks["duplicate_content"] = None
        checks["duplicate_note"] = "no recent posts supplied — skipped"
    else:
        from backend.content_qa import check_duplicate_content

        dup = check_duplicate_content(stripped, recent_posts)
        checks["duplicate_content"] = dup
        if dup["action"] == "hold":
            hard_fail = True
            score -= 30
            reasons.extend(dup["reasons"])
        elif dup["action"] == "warn":
            score -= 10
            reasons.extend(dup["reasons"])

    # 17. Hook-bait mismatch (Wave 74): a hook about one thing over a
    # body about another scored 100. First line vs the rest.
    from backend.content_qa import check_hook_bait, check_language_match

    _lines = [ln for ln in stripped.splitlines() if ln.strip()]
    # Carousel covers legitimately share no words with step bodies;
    # slide-body/repeat gates own carousel delivery.
    if len(_lines) >= 2 and format != "carousel":
        bait = check_hook_bait(_lines[0], "\n".join(_lines[1:]))
        checks["hook_bait"] = bait
        if not bait["passed"]:
            hard_fail = True
            score -= 30
            reasons.extend(bait["reasons"])
    else:
        checks["hook_bait"] = None

    # 18. Wrong language (Wave 74): generation is directed to the
    # agent/page language; nothing verified the result. Only a
    # confident stopword verdict hard-fails (see content_qa).
    if language:
        lang_check = check_language_match(stripped, language)
        checks["language_match"] = lang_check
        if not lang_check["passed"]:
            hard_fail = True
            score -= 30
            reasons.extend(lang_check["reasons"])
    else:
        checks["language_match"] = None

    score = max(0, min(100, score))
    passed = score >= PASS_THRESHOLD and not hard_fail
    if passed and not reasons:
        reasons.append("Draft passed all rubric checks.")
    # Skill stamp: this deterministic judge implements the judge
    # rubric skill; record its id/hash/version on every verdict so
    # a score can be traced to the rubric that produced it. (No AI
    # is called here; the optional LLM judge receives the skill
    # text itself -- see integrations/autorubric_judge.py.)
    from backend.skill_injection import resolve_skill

    return {"score": score, "passed": passed, "reasons": reasons,
            "checks": checks,
            "skill": resolve_skill(purpose="judge").metadata()}


# ---------------------------------------------------------------------------
# P2 — carousel judging (score_carousel)
# ---------------------------------------------------------------------------

# End-slide asks: distinct verbs that count as a CTA. A keyword CTA
# ("Comment 'GUIDE' and I'll DM you the guide") counts as ONE ask —
# the DM is the fulfilment of that ask, not a second ask, so "dm" is
# deliberately not in this list.
# CTA ask GROUPS (Wave 20): one group = one ask, in EN/ES/HT/FR/PT.
# "Guarda esto para luego" / "Sove sa pou pita" counted 0 asks and
# hard-failed every ES/HT carousel; "guarda y comparte" is two asks.
_CTA_GROUPS = (
    ("comment", "comenta", "comentad", "kòmante", "commente", "comenta aí"),
    ("save", "guarda", "guardad", "sove", "enregistre", "salva", "guarde"),
    ("share", "comparte", "compartid", "pataje", "partage", "compartilha"),
    ("follow", "sigue", "sígueme", "swiv", "suis", "segue", "siga"),
    ("like", "dale like", "renmen", "aime", "curte"),
    ("subscribe", "suscríbete", "abonne", "inscreva"),
    ("tap", "toca", "tape", "peze"),
    ("click", "haz clic", "clique", "klike", "clica"),
    ("visit", "visita", "vizite", "visite"),
    ("download", "descarga", "telechaje", "télécharge", "baixa"),
    ("sign up", "regístrate", "enskri", "inscris", "cadastra"),
    ("join", "únete", "rantre", "rejoins", "junta"),
)
_CTA_VERBS = tuple(v for group in _CTA_GROUPS for v in group)
CAROUSEL_BODY_MAX_CHARS = 140


def _slide_field(slide, key: str, default: str = "") -> str:
    if isinstance(slide, dict):
        return str(slide.get(key) or default)
    return str(getattr(slide, key, default) or default)


def _carousel_slides(slides) -> list[dict]:
    """Normalise carousel slides to {role, heading, body, text} dicts."""
    out: list[dict] = []
    for slide in slides or []:
        if isinstance(slide, dict):
            heading = str(slide.get("heading") or slide.get("text") or "")
            body = str(slide.get("body") or "")
            if not body and "\n\n" in heading:
                heading, body = heading.split("\n\n", 1)
            out.append({
                "role": str(slide.get("role") or "body"),
                "heading": heading.strip(), "body": body.strip(),
                "text": f"{heading}\n\n{body}".strip(),
            })
        else:
            heading = str(getattr(slide, "heading", "") or "")
            body = str(getattr(slide, "body", "") or "")
            out.append({
                "role": str(getattr(slide, "role", "body") or "body"),
                "heading": heading.strip(), "body": body.strip(),
                "text": f"{heading}\n\n{body}".strip(),
            })
    return out


def _count_cta_asks(end_text: str) -> tuple[int, list[str]]:
    lowered = (end_text or "").lower()
    # One count per ask group: "save / guarda" bilingual end slides
    # are one ask, "guarda y comparte" is two.
    found = [group[0] for group in _CTA_GROUPS
             if any(re.search(r"\b" + re.escape(v) + r"\b", lowered)
                    for v in group)]
    quoted = re.findall(r"'([^']+)'|\"([^\"]+)\"|“([^”]+)”|«([^»]+)»",
                        end_text or "")
    quoted = [(a or b or c or d, "") for a, b, c, d in quoted]
    keywords = [a or b for a, b in quoted if (a or b).strip()]
    return len(found), keywords


def score_carousel(slides, *, topic: str | None = None, guardrails: dict | None = None,
                   language: str | None = None) -> dict:
    """Score a carousel (list of slide dicts / CarouselSlide objects).

    Runs the base :func:`score_draft` (``format="carousel"``) on the
    cover + one-idea slides, then adds the carousel rules:

    - cover hook 5-10 words (hard fail outside the range);
    - every one-idea slide (second_hook, stake, body, proof) has a body
      of <= 140 chars (hard fail) and one heading;
    - no repeated ideas across the one-idea slides (normalised heading
      or body duplicated = hard fail). The summary slide repeats the
      steps by design and is excluded from this check;
    - the end slide has EXACTLY ONE CTA (a keyword CTA counts as one;
      zero asks or two asks = hard fail).

    Threshold stays 60; all existing checks are kept via score_draft.
    """
    norm = _carousel_slides(slides)
    reasons: list[str] = []
    checks: dict = {}
    hard_fail = False
    deductions = 0

    cover = next((s for s in norm if s["role"] == "cover"), norm[0] if norm else None)
    one_idea = [s for s in norm if s["role"] in ("second_hook", "stake", "body", "proof")]
    end = next((s for s in norm if s["role"] == "end"), None)

    # Base judge on cover + one-idea slides (summary excluded: it repeats
    # the steps by design; end excluded: it is a CTA, not copy).
    base_text = "\n\n".join(s["text"] for s in ([cover] if cover else []) + one_idea if s["text"])
    base = score_draft(base_text, guardrails=guardrails, topic=topic,
                       format="carousel", language=language)
    score = int(base["score"])
    reasons.extend(base["reasons"])
    checks.update({f"base_{k}": v for k, v in base["checks"].items()})
    if not base["passed"]:
        hard_fail = True

    # 1. Cover hook 5-10 words — hard fail (the base judge only deducts 8).
    cover_words = len((cover or {}).get("heading", "").split()) if cover else 0
    checks["cover_word_count"] = cover_words
    checks["cover_hook_length_ok"] = CAROUSEL_HOOK_MIN_WORDS <= cover_words <= CAROUSEL_HOOK_MAX_WORDS
    if cover is None:
        hard_fail = True
        deductions += 25
        reasons.append("Carousel has no cover slide.")
    elif not checks["cover_hook_length_ok"]:
        hard_fail = True
        deductions += 25
        reasons.append(
            f"Cover hook must be {CAROUSEL_HOOK_MIN_WORDS}-{CAROUSEL_HOOK_MAX_WORDS} "
            f"words, got {cover_words}."
        )

    # 2. One idea per slide: body <= 140 chars, one heading.
    overlong = [s for s in one_idea if len(s["body"]) > CAROUSEL_BODY_MAX_CHARS]
    checks["body_max_chars"] = CAROUSEL_BODY_MAX_CHARS
    checks["body_lengths_ok"] = not overlong
    checks["one_idea_slides"] = len(one_idea)
    if overlong:
        hard_fail = True
        deductions += 20
        reasons.append(
            "Body slide(s) over 140 chars: "
            + ", ".join(f"{s['heading'][:40]!r} ({len(s['body'])} chars)" for s in overlong)
            + "."
        )
    # 2b. Central QA gate: title-only / empty / stub-body slides hard
    # fail (backend.content_qa is the shared gate for every path).
    from backend.content_qa import check_slide_bodies

    bodies_qa = check_slide_bodies(norm)
    checks["slide_bodies_ok"] = bodies_qa["passed"]
    checks["bad_slides"] = bodies_qa["bad_slides"]
    if not bodies_qa["passed"]:
        hard_fail = True
        deductions += 25
        reasons.extend(bodies_qa["reasons"])
    long_headings = [s for s in one_idea if len(s["heading"].split()) > 8]
    if long_headings:
        deductions += 10
        reasons.append(
            "Heading(s) over 8 words: "
            + ", ".join(f"{s['heading'][:40]!r}" for s in long_headings) + "."
        )

    # 2b. Title-only slides are unusable content (QA 2026-12-17: a
    # LISAYSBEAUTY carousel shipped headings with empty bodies and this
    # judge passed it 96/100). EVERY slide — cover and end included —
    # must carry a real body. Hard fail, no exceptions.
    from backend.orchestrator.carousel import slide_body_problems

    body_problems = slide_body_problems(norm)
    checks["body_min_ok"] = not body_problems
    checks["slide_bodies_ok"] = not body_problems
    checks["title_only_slides"] = body_problems
    checks["bad_slides"] = body_problems
    if body_problems:
        hard_fail = True
        deductions += 30
        reasons.append(
            "Title-only slide(s) with no real body: "
            + "; ".join(body_problems) + "."
        )

    # 3. No repeated ideas across one-idea slides.
    def _norm(text: str) -> str:
        # Keep accented letters: "pè" vs "pe" are different HT words,
        # not a repeated idea (Wave 20).
        return re.sub(r"[^\w]+", " ", (text or "").lower(),
                      flags=re.UNICODE).strip()
    seen: dict[str, str] = {}
    repeats: list[str] = []
    for s in one_idea:
        for key in (_norm(s["heading"]), _norm(s["body"])):
            if key and len(key) >= 4:
                if key in seen and key not in repeats:
                    repeats.append(key)
                seen[key] = s["heading"]
    checks["no_repeated_ideas"] = not repeats
    if repeats:
        hard_fail = True
        deductions += 20
        reasons.append(f"Repeated idea(s) across slides: {', '.join(repeats[:3])}.")

    # 4. End slide: exactly one CTA.
    if end is None:
        hard_fail = True
        deductions += 25
        reasons.append("Carousel has no end slide.")
        checks["end_cta_count"] = 0
        checks["end_cta_ok"] = False
    else:
        ask_count, keywords = _count_cta_asks(end["text"])
        checks["end_cta_count"] = ask_count
        checks["end_keywords"] = keywords
        checks["end_cta_ok"] = ask_count == 1
        if ask_count == 0:
            hard_fail = True
            deductions += 25
            reasons.append("End slide has no clear call to action.")
        elif ask_count > 1:
            hard_fail = True
            deductions += 25
            reasons.append(
                f"End slide has {ask_count} asks — pick exactly one "
                "(a keyword CTA counts as one)."
            )
        if len(keywords) > 1:
            hard_fail = True
            deductions += 25
            reasons.append(
                f"End slide names {len(keywords)} keywords — exactly one keyword CTA."
            )

    score = max(0, min(100, score - deductions))
    passed = score >= PASS_THRESHOLD and not hard_fail
    if not passed:
        # The base judge may have passed the cover+body text while a
        # carousel rule hard-failed (e.g. title-only slides); its
        # "passed all rubric checks" line must not ride along on a
        # failing verdict (Wave 8 round 6 regression corpus).
        reasons = [r for r in reasons
                   if r != "Draft passed all rubric checks."]
    if passed and not reasons:
        reasons.append("Carousel passed all rubric checks.")
    return {
        "score": score, "passed": passed, "reasons": reasons,
        "checks": checks, "base_judge": base,
    }
