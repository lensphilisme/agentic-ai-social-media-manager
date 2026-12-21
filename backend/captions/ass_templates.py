"""ASS caption templates — word-timed burn-in styles (P0).

Adapted in part from Autoclip's ``backend/autoclip/pipeline/captions.py``
(MIT, https://github.com/artbyjazi/autoclip — vendored at
``vendor/autoclip/``): the grouping rules (sentence break, gap break, word
cap), the ``\\kf`` karaoke event, and the one-event-per-word highlighting
technique are theirs, credited here and kept close so future Autoclip
fixes can be ported. Everything else is ours: the 10 templates below
(spec ``docs/CAPTION-MONEYPRINTER-SPEC.md`` §2, both Hormozi variants as
separate templates to A/B), the keyword-highlight decision rules (§3), the
positions (lower_middle / center), the classic-line char-capped grouping,
the two-speaker modifier, and the min-display hold. P5 adds
``hormozi_observed`` (watched finding: white bold lowercase, yellow
reserved for money figures and quotes — ``docs/P4-WATCHED.md`` §
Motivation) and ``finance_headline`` (the headline-card half of the
finance two-system burn — ``docs/P4-WATCHED.md`` § Finance; use it as a
per-group override via ``build_ass(group_template=...)``, never as the
whole-video template).

Font substitution, recorded honestly: the spec wants Montserrat Black for
the Hormozi templates, but the bundled ``Montserrat.ttf`` is a variable
font whose default instance renders thin in libass, and there is no
Montserrat-Black file in the repo. The Hormozi templates therefore use
"Archivo Black" (``ArchivoBlack-Regular.ttf``, OFL, bundled) — the same
heavy-grotesque voice, and it renders at full weight. If a real
Montserrat-Black file is ever bundled, swap ``font``/``font_file`` on
``hormozi_classic`` / ``hormozi_current`` and re-run the template tests.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

import pysubs2
from pydantic import BaseModel, Field

log = logging.getLogger(__name__)

FONTS_DIR = Path(__file__).resolve().parents[1] / "media_engine" / "fonts"

#: Reference canvas. Styles are authored against this and scaled to the real
#: output size, so a preset looks identical at 9:16, 1:1, and 16:9.
REFERENCE_HEIGHT = 1920

#: Minimum time a word must stay visible (BBC guidance, spec §1.2 rule 6).
MIN_WORD_DISPLAY_S = 0.3
#: A pause longer than this ends a caption group regardless of word count.
DEFAULT_MAX_GAP_S = 0.4

#: Words Whisper hears that are almost never content — removed by the edit
#: pass (backend/captions/edit.py) and never highlighted.
FILLERS = {
    "um", "uh", "er", "ah", "hmm", "mm", "you know", "i mean",
    "basically", "actually", "like", "yeah", "yep", "okay", "ok",
}
#: Seeded emphasis lexicon (spec §3 rule 3). Per-influencer lists extend this.
EMPHASIS_LEXICON = {
    "stop", "start", "free", "secret", "never", "always", "win", "lose",
    "money", "now", "first", "last", "only", "new", "best", "worst",
    "truth", "lie", "lies", "proof", "hack", "warning",
}
_STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "so", "of", "to", "in", "on",
    "for", "with", "at", "by", "is", "are", "was", "were", "it", "its",
    "this", "that", "these", "those", "i", "you", "he", "she", "we", "they",
    "my", "your", "his", "her", "our", "their", "as", "if", "then", "than",
    "from", "about", "into", "over", "after", "before", "when", "while",
    "do", "does", "did", "can", "could", "will", "would", "should", "just",
    "very", "really", "much", "more", "most", "all", "any", "no", "not",
}

_GREETING_OPENERS = {
    "hey", "hi", "hello", "welcome", "good", "yo",
}


def hex_to_ass(colour: str, alpha: int = 0) -> pysubs2.Color:
    """``#RRGGBB`` -> pysubs2 colour (ASS stores ``&HAABBGGRR``)."""
    value = colour.lstrip("#")
    if len(value) != 6:
        raise ValueError(f"Expected #RRGGBB, got {colour!r}")
    r, g, b = (int(value[i:i + 2], 16) for i in (0, 2, 4))
    return pysubs2.Color(r, g, b, alpha)


def ass_colour_override(colour: str) -> str:
    r"""``#RRGGBB`` as an inline ASS ``\c`` value, e.g. ``&H00E5FF&``."""
    value = colour.lstrip("#")
    r, g, b = (int(value[i:i + 2], 16) for i in (0, 2, 4))
    return f"&H{b:02X}{g:02X}{r:02X}&"


class CaptionTemplate(BaseModel):
    """One caption template (spec §1.1). Sizes are fractions of frame height."""

    key: str
    label: str
    font_file: str
    font_name: str
    size_ratio: float
    primary: str = "#FFFFFF"
    accent: str | None = None
    accent_mode: str = "none"  # none | active_word | keyword | money_only | karaoke_fill | speaker
    outline: str = "#000000"
    outline_width: float = 4.0
    shadow: float = 0.0
    bold: bool = True
    all_caps: bool = True
    position: str = "lower_middle"  # lower_middle | center | bottom | top
    margin_v_ratio: float = 0.24
    max_words: int = 4
    max_chars: int = 42
    max_gap_s: float = DEFAULT_MAX_GAP_S
    animation: str = "scale"  # none | pop | karaoke | scale
    scale_percent: int = 118
    pop_duration_s: float = 0.18
    boxed: bool = False
    box_colour: str = "#000000"
    box_alpha: int = 40
    emoji: bool = False
    line_spacing: float = 1.0
    # Balanced grouping (Wave 115, what_if_pop): partition each
    # sentence into even groups instead of greedy fill + 1-word orphan
    # ("tonight?"), moving the group cadence toward the skill's
    # 2-3 s without dropping words or breaking the word/char caps.
    balanced_groups: bool = False

    @property
    def font_path(self) -> Path:
        return FONTS_DIR / self.font_file


TEMPLATES: dict[str, CaptionTemplate] = {
    "hormozi_classic": CaptionTemplate(
        key="hormozi_classic",
        label="Hormozi Classic",
        font_file="ArchivoBlack-Regular.ttf",
        font_name="Archivo Black",
        size_ratio=0.052,
        primary="#FFFFFF",
        accent="#FFD93D",
        accent_mode="keyword",
        outline_width=5.0,
        shadow=0.0,
        all_caps=True,
        position="lower_middle",
        margin_v_ratio=0.35,
        max_words=3,
        max_chars=14,  # all-caps Archivo Black is wider
        animation="pop",
        scale_percent=105,
        pop_duration_s=0.18,
    ),
    "hormozi_current": CaptionTemplate(
        key="hormozi_current",
        label="Hormozi Current",
        font_file="ArchivoBlack-Regular.ttf",
        font_name="Archivo Black",
        size_ratio=0.052,
        primary="#FFFFFF",
        accent=None,
        accent_mode="none",
        outline_width=5.0,
        shadow=0.0,
        all_caps=False,
        position="lower_middle",
        margin_v_ratio=0.35,
        max_words=4,
        max_chars=15,
        animation="scale",
        scale_percent=105,
        pop_duration_s=0.18,
    ),
    "hormozi_observed": CaptionTemplate(
        # P5 (watched, docs/P4-WATCHED.md § Motivation): Hormozi's current
        # Shorts default is white bold LOWERCASE, yellow reserved for
        # money figures and quotes — not all-caps, not yellow-everywhere.
        # Same frame size/position as hormozi_current; the difference is
        # the accent rule: keyword highlighting (numbers/money first, via
        # pick_keyword rule 1) instead of weight-only emphasis.
        key="hormozi_observed",
        label="Hormozi Observed",
        font_file="ArchivoBlack-Regular.ttf",
        font_name="Archivo Black",
        size_ratio=0.052,
        primary="#FFFFFF",
        accent="#FFEB00",
        # Yellow is reserved for money figures / numbers ONLY
        # (motivation grammar); ordinary emphasis is weight, not colour.
        accent_mode="money_only",
        outline_width=5.0,
        shadow=3.0,
        all_caps=False,
        position="lower_middle",
        margin_v_ratio=0.35,
        max_words=4,
        max_chars=15,
        animation="scale",
        scale_percent=105,
        pop_duration_s=0.18,
    ),
    "finance_headline": CaptionTemplate(
        # P5 (watched, docs/P4-WATCHED.md § Finance): the headline-card
        # half of the finance two-system burn — a big boxed headline word
        # or number, centre frame. Per-group override only (see
        # build_ass group_template=...); the caption track itself stays
        # clean_lower.
        key="finance_headline",
        label="Finance Headline",
        font_file="Anton-Regular.ttf",
        font_name="Anton",
        # 8% of frame height — the registry's headline ceiling (see
        # test_p0.py: size_ratio must stay in 0.02–0.08); still ~2.4x
        # the clean_lower caption track, i.e. unmistakably a headline.
        size_ratio=0.08,
        primary="#FFFFFF",
        accent="#FFD93D",
        accent_mode="keyword",
        outline_width=5.0,
        shadow=0.0,
        all_caps=True,
        position="center",
        margin_v_ratio=0.10,
        max_words=3,
        max_chars=24,
        animation="none",
        boxed=True,
        box_colour="#000000",
        box_alpha=200,
    ),
    "bold_pop": CaptionTemplate(
        key="bold_pop",
        label="Bold Pop",
        font_file="Anton-Regular.ttf",
        font_name="Anton",
        size_ratio=0.062,
        primary="#FFFFFF",
        accent="#FFE500",
        accent_mode="active_word",
        outline_width=5.0,
        shadow=0.0,
        all_caps=True,
        position="lower_middle",
        margin_v_ratio=0.24,
        max_words=4,
        animation="scale",
        scale_percent=118,
    ),
    "karaoke_fill": CaptionTemplate(
        key="karaoke_fill",
        label="Karaoke Fill",
        font_file="Anton-Regular.ttf",
        font_name="Anton",
        size_ratio=0.058,
        primary="#FFFFFF",
        accent="#31E981",
        accent_mode="karaoke_fill",
        outline_width=4.0,
        shadow=0.0,
        all_caps=True,
        position="lower_middle",
        margin_v_ratio=0.24,
        max_words=5,
        animation="karaoke",
    ),
    "single_word": CaptionTemplate(
        key="single_word",
        label="Single Word",
        font_file="Anton-Regular.ttf",
        font_name="Anton",
        size_ratio=0.075,
        primary="#FFFFFF",
        accent="#FFE500",
        accent_mode="active_word",
        outline_width=5.0,
        shadow=0.0,
        all_caps=True,
        position="center",
        margin_v_ratio=0.50,
        max_words=1,
        animation="scale",
        scale_percent=115,
        pop_duration_s=0.10,
    ),
    "clean_lower": CaptionTemplate(
        key="clean_lower",
        label="Clean Lower",
        font_file="Inter[opsz,wght].ttf",
        font_name="Inter",
        size_ratio=0.034,
        primary="#FFFFFF",
        accent=None,
        accent_mode="none",
        outline_width=2.0,
        shadow=1.0,
        bold=False,
        all_caps=False,
        position="bottom",
        margin_v_ratio=0.10,
        max_words=8,
        animation="none",
    ),
    "boxed": CaptionTemplate(
        key="boxed",
        label="Boxed",
        font_file="Anton-Regular.ttf",
        font_name="Anton",
        size_ratio=0.052,
        primary="#FFFFFF",
        accent="#FF4D4D",
        accent_mode="active_word",
        outline_width=0.0,
        shadow=0.0,
        all_caps=True,
        position="lower_middle",
        margin_v_ratio=0.24,
        max_words=4,
        animation="scale",
        scale_percent=112,
        boxed=True,
        box_colour="#000000",
        box_alpha=30,
    ),
    "classic_line": CaptionTemplate(
        key="classic_line",
        label="Classic Line",
        font_file="Inter[opsz,wght].ttf",
        font_name="Inter",
        size_ratio=0.028,
        primary="#FFFFFF",
        accent=None,
        accent_mode="none",
        outline_width=1.5,
        shadow=0.0,
        bold=False,
        all_caps=False,
        position="bottom",
        margin_v_ratio=0.10,
        max_words=12,
        max_chars=42,
        animation="none",
    ),
}

# Dedicated caption styles for the deep video templates (skill
# alignment audit 2026-12-20): each template's visual grammar declares
# its caption size/colour/words, so the burn must not borrow a shared
# style whose accent or size contradicts that grammar.
TEMPLATES.update({
    "what_if_pop": CaptionTemplate(
        # What-If: 2-4 words, bold white, thick outline, ~8% of frame
        # height (grammar ~1/12, capped at the registry ceiling),
        # 15-20% up from the bottom, no coloured keyword.
        key="what_if_pop", label="What-If Pop",
        font_file="Anton-Regular.ttf", font_name="Anton",
        size_ratio=0.08, primary="#FFFFFF", accent=None,
        accent_mode="none", outline_width=6.0, all_caps=False,
        position="lower_middle", margin_v_ratio=0.18, max_words=4,
        # Wave 54 frame check: 4 long words at 8% type ran edge to
        # edge (24 chars ~ full frame width). Cap chars, not just
        # words, so groups stay inside the margins.
        max_chars=20,
        # Wave 115: one static caption per group. The per-word scale
        # pop churned every ~0.3 s; the grammar changes the caption
        # every 2-3 s with the shot. Balanced groups remove the
        # 1-word orphans the char cap stranded ("tonight?").
        animation="none", balanced_groups=True,
    ),
    "crayo_karaoke": CaptionTemplate(
        # Faceless Short: word-by-word reveal, never more than 3-4
        # words on screen, white/yellow highlight (never green).
        key="crayo_karaoke", label="Faceless Karaoke",
        font_file="Anton-Regular.ttf", font_name="Anton",
        size_ratio=0.058, primary="#FFFFFF", accent="#FFE500",
        accent_mode="karaoke_fill", outline_width=4.0, all_caps=True,
        position="lower_middle", margin_v_ratio=0.24, max_words=4,
        max_chars=19, animation="karaoke",
    ),
    "documentary_lower": CaptionTemplate(
        # Science Documentary auto-caption track: small white BOLD
        # bottom-centre captions under the graphic title system.
        key="documentary_lower", label="Documentary Lower",
        font_file="Inter[opsz,wght].ttf", font_name="Inter",
        size_ratio=0.034, primary="#FFFFFF", accent=None,
        accent_mode="none", outline_width=2.0, shadow=1.0, bold=True,
        all_caps=False, position="bottom", margin_v_ratio=0.10,
        max_words=8, animation="none",
    ),
    "documentary_title": CaptionTemplate(
        # Documentary graphic title (secondary, number/title groups):
        # huge bold type in a coloured pill at centre, 8% of height.
        key="documentary_title", label="Documentary Title",
        font_file="ArchivoBlack-Regular.ttf", font_name="Archivo Black",
        size_ratio=0.08, primary="#FFFFFF", accent="#FFD93D",
        accent_mode="keyword", outline_width=0.0, all_caps=True,
        position="center", margin_v_ratio=0.10, max_words=4,
        max_chars=20, animation="none", boxed=True,
        box_colour="#0B0F0E", box_alpha=170,
    ),
    "finance_lower": CaptionTemplate(
        # Finance caption track: white bold outlined, ONE green
        # highlight word per caption.
        key="finance_lower", label="Finance Lower",
        font_file="Inter[opsz,wght].ttf", font_name="Inter",
        size_ratio=0.034, primary="#FFFFFF", accent="#31E981",
        accent_mode="keyword", outline_width=3.0, shadow=1.0,
        bold=True, all_caps=False, position="bottom",
        margin_v_ratio=0.10, max_words=4, animation="none",
    ),
    "story_serif": CaptionTemplate(
        # Storyteller: bold condensed serif, white with the key word
        # in ORANGE, thick outline, 2-4 words per beat.
        key="story_serif", label="Story Serif",
        font_file="SourceSerif4[opsz,wght].ttf", font_name="Source Serif 4",
        size_ratio=0.058, primary="#FFFFFF", accent="#FF7A00",
        accent_mode="keyword", outline_width=4.0, bold=True,
        all_caps=False, position="lower_middle", margin_v_ratio=0.18,
        max_words=4, max_chars=18, animation="none",
    ),
})

DEFAULT_TEMPLATE = "hormozi_observed"


def get_template(key: str) -> CaptionTemplate:
    """Return a template by key, raising a clear error for unknown keys."""
    try:
        return TEMPLATES[key]
    except KeyError as exc:
        raise ValueError(
            f"Unknown caption template {key!r}. Available: {', '.join(TEMPLATES)}"
        ) from exc


def list_templates() -> list[dict]:
    """Registry entries for the API / UI (params only, no rendering)."""
    out = []
    for key, t in TEMPLATES.items():
        d = t.model_dump()
        d["font_available"] = t.font_path.exists()
        out.append(d)
    return out


# ---------------------------------------------------------------------------
# Word grouping (adapted from Autoclip: sentence break, gap break, word cap;
# ours adds the char cap for classic_line and the min-display hold).
# ---------------------------------------------------------------------------

_SENTENCE_END = re.compile(r"[.!?…]\s*$")


@dataclass
class CaptionGroup:
    words: list = field(default_factory=list)

    @property
    def start(self) -> float:
        return self.words[0].start if self.words else 0.0

    @property
    def end(self) -> float:
        return self.words[-1].end if self.words else 0.0

    @property
    def text(self) -> str:
        return " ".join(w.text.strip() for w in self.words)


def _ends_sentence(word) -> bool:
    return bool(_SENTENCE_END.search((word.text or "").strip()))


def _balanced_groups(words, *, max_words, max_gap_s, max_chars):
    """Partition each sentence into even caption groups (Wave 115).

    Greedy fill strands the sentence tail as a 1-word orphan group
    ("the Moon vanished" / "tonight?") that flashes for ~0.5 s.
    Dynamic programming over each sentence (split first on sentence
    punctuation and long pauses, same boundaries as greedy) picks
    the partition that keeps every group inside the word/char caps
    while penalising orphans and sub-0.7 s groups. Word order and
    coverage are exact — balancing never drops or repeats a word.
    """
    segments: list[list] = []
    current: list = []
    clean = [w for w in words if (w.text or "").strip()]
    for index, word in enumerate(clean):
        if current and word.start - current[-1].end > max_gap_s:
            segments.append(current)
            current = []
        current.append(word)
        if _ends_sentence(word) and index < len(clean) - 1:
            segments.append(current)
            current = []
    if current:
        segments.append(current)

    groups: list[CaptionGroup] = []
    for segment in segments:
        n = len(segment)
        inf = float("inf")
        dp = [inf] * (n + 1)
        dp[0] = 0.0
        back = [0] * (n + 1)
        for j in range(1, n + 1):
            for i in range(max(0, j - max_words), j):
                chunk = segment[i:j]
                chars = len(" ".join(w.text.strip() for w in chunk))
                duration = chunk[-1].end - chunk[0].start
                # Per-group cost favours fewer, longer groups (the
                # 2-3 s cadence direction) inside the caps.
                cost = dp[i] + 1.2 + (max_words - len(chunk)) * 0.15
                if chars > max_chars:
                    cost += 100.0 * (chars - max_chars)
                if len(chunk) == 1 and n > 1:
                    cost += 8.0  # orphan group
                if duration < 0.7:
                    cost += (0.7 - duration) * 6.0
                if cost < dp[j]:
                    dp[j] = cost
                    back[j] = i
        chunks = []
        j = n
        while j > 0:
            i = back[j]
            chunks.append(segment[i:j])
            j = i
        groups.extend(CaptionGroup(words=c) for c in reversed(chunks))
    return [g for g in groups if g.words]


#: Egregious caption speed (mirrors content_qa.CAPTION_CPS_EGREGIOUS):
#: a group faster than this hard-fails the render gate.
MAX_CUE_CPS = 32.0
#: A re-cued (merged) group may wrap to two lines but never wider
#: than the gate's egregious line length.
MAX_RECUE_CHARS = 64


def _recue_fast_groups(groups: list[CaptionGroup]) -> list[CaptionGroup]:
    """Merge egregiously fast groups with a neighbour (Wave 115).

    Narration sometimes rushes a phrase (Kokoro's closing question:
    4 words in 0.48 s = 35+ chars/sec), and Whisper timings make the
    group flash past unreadably — the Wave 6 gate then refuses the
    whole render (the two p4 VideoFlow errors). Splitting cannot
    help (chars/time is fixed); the standard re-cue is to show the
    fast phrase together with its neighbour so the combined cue
    stays on screen long enough to read. Only groups above the
    egregious threshold merge, preferring the next group (previous
    when the fast group ends a sentence or the track), and only
    while the merged line stays within MAX_RECUE_CHARS. Genuinely
    unreadable tracks (every word huge and instant) stay fast and
    the gate still refuses them.
    """
    groups = list(groups)
    changed = True
    while changed and len(groups) > 1:
        changed = False
        for index, group in enumerate(groups):
            duration = group.end - group.start
            if duration <= 0 or len(group.text) / duration <= MAX_CUE_CPS:
                continue
            ends_sentence = _ends_sentence(group.words[-1])
            order = ([index - 1, index + 1] if ends_sentence
                     else [index + 1, index - 1])
            for neighbour in order:
                if not 0 <= neighbour < len(groups):
                    continue
                lo, hi = min(index, neighbour), max(index, neighbour)
                merged_words = groups[lo].words + groups[hi].words
                merged_text = " ".join(w.text.strip() for w in merged_words)
                if len(merged_text) > MAX_RECUE_CHARS:
                    continue
                groups[lo:hi + 1] = [CaptionGroup(words=merged_words)]
                changed = True
                break
            if changed:
                break
    return groups


# Wave 118: Whisper sometimes splits one written token across two
# word timings — "3" + ".8" burned as documentary caption "3 .8",
# likewise "$ 5", "5 %", "1 ,000", "don 't", "Wait . . .". Tokens
# that can never start a written word attach to the previous token
# (no space) before grouping, so every caption path draws the token
# as written. A trailing-period number only merges with a following
# digit run when the pause is too short for a sentence break
# ("Chapter 3. 8 people" stays two sentences).
_ATTACH_NEXT = re.compile(
    r"^(?:[.,!?;:%)\]]+|[.,]\d[\d.,]*|'(?:s|t|re|ve|ll|d|m))$",
    re.IGNORECASE)


def _merge_split_tokens(words) -> list:
    import copy

    merged: list = []
    for word in words or []:
        text = (word.text or "").strip()
        if not text:
            continue
        if merged:
            prev = merged[-1]
            prev_text = (prev.text or "").strip()
            gap = word.start - prev.end
            attach = bool(_ATTACH_NEXT.match(text)) and (
                # ".8"/",000" only attach to a number ("3.8", "1,000");
                # a leading-dot token after a word is left alone.
                not re.match(r"^[.,]\d", text)
                or bool(re.search(r"\d$", prev_text)))
            if not attach and prev_text in ("$", "€", "£") \
                    and text[:1].isdigit():
                attach = True
            if not attach and re.fullmatch(r"\d+\.", prev_text) \
                    and text.isdigit() and gap <= 0.15:
                attach = True
            if not attach and (text == "-" or prev_text.endswith("-")):
                attach = True
            if attach:
                joined = copy.copy(prev)
                joined.text = prev_text + text
                joined.end = word.end
                if getattr(word, "probability", None) is not None \
                        and getattr(joined, "probability", None) is not None:
                    joined.probability = min(joined.probability,
                                             word.probability)
                merged[-1] = joined
                continue
        merged.append(word)
    return merged


def group_words(
    words,
    *,
    max_words: int = 4,
    max_gap_s: float = DEFAULT_MAX_GAP_S,
    max_chars: int = 42,
    balanced: bool = False,
) -> list[CaptionGroup]:
    """Split words into caption-sized groups.

    Breaks, in priority order: sentence-ending punctuation, a pause longer
    than ``max_gap_s``, the word cap, and the char cap. Never splits a word;
    a single long word is its own group; never spans two sentences
    (except the egregious-speed re-cue merge, see
    ``_recue_fast_groups``). ``balanced=True`` partitions each
    sentence evenly instead of greedy fill (see ``_balanced_groups``).
    Split tokens ("3" + ".8") merge first (Wave 118).
    """
    words = _merge_split_tokens(words)
    if balanced:
        return _recue_fast_groups(_balanced_groups(
            words, max_words=max_words, max_gap_s=max_gap_s,
            max_chars=max_chars))
    groups: list[CaptionGroup] = []
    current: list = []

    def _joined(candidate) -> str:
        return " ".join(w.text.strip() for w in candidate if w.text.strip())

    for index, word in enumerate(words):
        text = (word.text or "").strip()
        if not text:
            continue
        if current:
            gap = word.start - current[-1].end
            too_long = len(_joined([*current, word])) > max_chars
            if gap > max_gap_s or len(current) >= max_words or too_long:
                groups.append(CaptionGroup(words=current))
                current = []
        current.append(word)
        if _ends_sentence(word) and index < len(words) - 1:
            groups.append(CaptionGroup(words=current))
            current = []

    if current:
        groups.append(CaptionGroup(words=current))
    return _recue_fast_groups([g for g in groups if g.words])


# ---------------------------------------------------------------------------
# Keyword highlight (spec §3) — one word per group, recorded for review.
# ---------------------------------------------------------------------------

def _is_content_word(text: str) -> bool:
    return text.lower() not in _STOPWORDS and text.lower() not in FILLERS


def pick_keyword(
    words, *, previous_keyword: str | None = None
) -> tuple[int | None, str | None]:
    """Pick the highlight word in a group. Returns (index, rule) or (None, None).

    Rules in priority order: 1) numbers/money, 2) named entities (capitalised
    mid-group), 3) emphasis-lexicon verbs / low-confidence content words,
    4) longest content word. Hard constraints: max one per group; never the
    same word as the previous group's keyword; never filler; Whisper
    probability < 0.5 disqualifies a word from highlighting.
    """
    prev = (previous_keyword or "").strip().lower()
    candidates = []
    for i, w in enumerate(words):
        text = (w.text or "").strip()
        if not text or text.lower() in FILLERS:
            continue
        if getattr(w, "probability", 1.0) < 0.5:
            continue
        candidates.append((i, text))
    if not candidates:
        return None, None

    def _usable(i: int, text: str) -> bool:
        return text.lower() != prev

    # Rule 1: numbers and money.
    for i, text in candidates:
        if any(ch.isdigit() for ch in text) and _usable(i, text):
            return i, "number"
    # Rule 2: named entities — capitalised word that is not the group opener.
    for i, text in candidates:
        if i > 0 and text[:1].isupper() and text[1:].islower() and _usable(i, text):
            return i, "entity"
    # Rule 3: emphasis lexicon, then low-confidence content words.
    for i, text in candidates:
        if text.lower().strip(".,!?") in EMPHASIS_LEXICON and _usable(i, text):
            return i, "emphasis"
    for i, text in candidates:
        if getattr(words[i], "probability", 1.0) < 0.7 and _is_content_word(text) and _usable(i, text):
            return i, "low_confidence"
    # Rule 4: longest content word. If there is no content word at all
    # (a group of pure stopwords/fillers), there is no keyword — the
    # fallback must never highlight a stopword like "so".
    content = [(i, t) for i, t in candidates if _is_content_word(t) and _usable(i, t)]
    if content:
        i, text = max(content, key=lambda pair: len(pair[1]))
        return i, "longest_content"
    return None, None


# ---------------------------------------------------------------------------
# ASS generation
# ---------------------------------------------------------------------------

STYLE_NAME = "P0Caption"


def _build_ass_style(template: CaptionTemplate, *, height: int, scale: float) -> pysubs2.SSAStyle:
    style = pysubs2.SSAStyle()
    style.fontname = template.font_name
    style.fontsize = round(height * template.size_ratio)
    style.primarycolor = hex_to_ass(template.primary)
    style.secondarycolor = hex_to_ass(template.accent or template.primary)
    style.outlinecolor = hex_to_ass(template.outline)
    style.backcolor = hex_to_ass(template.box_colour, alpha=template.box_alpha)
    style.bold = template.bold
    style.outline = template.outline_width * scale
    style.shadow = template.shadow * scale
    style.borderstyle = 3 if template.boxed else 1
    if template.position == "center":
        style.alignment = pysubs2.Alignment.MIDDLE_CENTER
    elif template.position == "top":
        style.alignment = pysubs2.Alignment.TOP_CENTER
    else:  # lower_middle | bottom
        style.alignment = pysubs2.Alignment.BOTTOM_CENTER
    style.marginv = round(height * template.margin_v_ratio)
    style.marginl = style.marginr = round(height * 0.03)
    return style


# Burned-caption text safety (QA round 7): libass shapes bidi and
# falls back to system fonts, so Arabic/Hebrew captions render (the
# Docker image installs fonts-noto-core for that fallback) — RTL is
# KEPT here, unlike the Pillow templates which have no fallback.
# Emoji are stripped: no bundled/system colour-emoji face renders in
# libass here, they burned as hex tofu boxes. Bidi controls and ASS
# override braces/backslashes are stripped so caption copy can never
# reorder surrounding words or inject {\pos...} style tags.
_CAPTION_STRIP = re.compile(
    "[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D\u20E3"
    "\u200B-\u200F\u202A-\u202E\u2060-\u2064\u2066-\u2069\uFEFF{}]"
)


def sanitize_caption_text(text: str) -> str:
    import unicodedata

    cleaned = unicodedata.normalize("NFC", text or "")
    cleaned = _CAPTION_STRIP.sub("", cleaned.replace("\\", ""))
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip()


def _text_of(word, template: CaptionTemplate) -> str:
    text = sanitize_caption_text(word.text or "")
    return text.upper() if template.all_caps else text


# Wave 118: a single very long word cannot wrap (libass breaks at
# spaces), so it burned clipped at both edges. Measure the word in
# the template face; shrink the event font (``\fs``) until it fits
# the usable width, down to a readability floor — past the floor,
# hard-break the word into fitting chunks (``\N``) at the floor size.
_LONG_WORD_FLOOR = 0.45
_MEASURE_FONT_CACHE: dict = {}


def _measure_font(template: CaptionTemplate, size_px: int):
    key = (template.key, size_px, template.bold)
    font = _MEASURE_FONT_CACHE.get(key)
    if font is None:
        from PIL import ImageFont

        font = ImageFont.truetype(str(template.font_path), size_px)
        if template.bold:
            try:
                font.set_variation_by_axes([800])
            except Exception:
                try:
                    font.set_variation_by_name("Bold")
                except Exception:
                    pass
        _MEASURE_FONT_CACHE[key] = font
    return font


def _fit_word(text: str, template: CaptionTemplate,
              width: int, height: int) -> tuple[str, float]:
    """(display text, font scale) so one word fits the caption width."""
    if not text or width <= 0 or height <= 0:
        return text, 1.0
    base_size = max(8, round(height * template.size_ratio))
    usable = (width - 2 * round(height * 0.03)
              - 2 * template.outline_width * (height / REFERENCE_HEIGHT))
    pop = (template.scale_percent / 100.0
           if template.animation in {"scale", "pop"} else 1.0)
    try:
        font = _measure_font(template, base_size)
        measured = font.getlength(text) * pop
    except Exception:
        return text, 1.0
    if measured <= usable:
        return text, 1.0
    scale = usable / measured
    if scale >= _LONG_WORD_FLOOR:
        return text, scale
    # At the floor the word still overflows: break it into chunks
    # that fit at floor size (no hyphen — a caption break, not a
    # spelling change).
    floor_font = _measure_font(
        template, max(8, round(base_size * _LONG_WORD_FLOOR)))
    chunks, current = [], ""
    for ch in text:
        if current and floor_font.getlength(current + ch) * pop > usable:
            chunks.append(current)
            current = ch
        else:
            current += ch
    if current:
        chunks.append(current)
    return "\\N".join(chunks), _LONG_WORD_FLOOR


def _group_fit(group: CaptionGroup, template: CaptionTemplate,
               width: int, height: int) -> tuple[list[str], float]:
    """Display texts + one font scale for the whole group (constant
    across per-word events so the size never jumps mid-group)."""
    texts, scale = [], 1.0
    for word in group.words:
        text, word_scale = _fit_word(
            _text_of(word, template), template, width, height)
        texts.append(text)
        scale = min(scale, word_scale)
    return texts, scale


def _fs_tag(template: CaptionTemplate, height: int, scale: float) -> str:
    if scale >= 1.0:
        return ""
    size = max(8, round(height * template.size_ratio * scale))
    return "{\\fs%d}" % size


def _event(start_s: float, end_s: float, text: str, offset: float,
           *, style_name: str = STYLE_NAME) -> pysubs2.SSAEvent:
    return pysubs2.SSAEvent(
        start=pysubs2.make_time(s=max(0.0, start_s - offset)),
        end=pysubs2.make_time(s=max(0.0, end_s - offset)),
        text=text,
        style=style_name,
    )


def _held_end(word, group: CaptionGroup, index: int) -> float:
    """Word display end: hold short words so every word is visible
    >= MIN_WORD_DISPLAY_S (spec §1.2 rule 6), but never past the next
    word's start — a hold must not swallow the following word."""
    end = word.end
    min_end = word.start + MIN_WORD_DISPLAY_S
    if end < min_end:
        next_start = (
            group.words[index + 1].start
            if index + 1 < len(group.words)
            else group.end
        )
        if next_start > word.start:
            end = min(min_end, next_start)
    return end


def _static_event(group: CaptionGroup, template: CaptionTemplate, offset: float,
                  *, style_name: str = STYLE_NAME,
                  width: int = 1080, height: int = 1920) -> pysubs2.SSAEvent:
    texts, scale = _group_fit(group, template, width, height)
    text = _fs_tag(template, height, scale) + " ".join(texts)
    return _event(group.start, group.end, text, offset, style_name=style_name)


def _karaoke_event(group: CaptionGroup, template: CaptionTemplate, offset: float,
                   *, style_name: str = STYLE_NAME,
                   width: int = 1080, height: int = 1920) -> pysubs2.SSAEvent:
    r"""``\kf`` sweep: the fill crosses each word over its own duration."""
    texts, scale = _group_fit(group, template, width, height)
    parts: list[str] = []
    for index, word in enumerate(group.words):
        duration_cs = max(1, round((word.end - word.start) * 100))
        if index + 1 < len(group.words):
            gap = group.words[index + 1].start - word.end
            if 0 < gap < 0.5:
                duration_cs += round(gap * 100)
        parts.append(f"{{\\kf{duration_cs}}}{texts[index]}")
    text = _fs_tag(template, height, scale) + " ".join(parts)
    return _event(group.start, group.end, text, offset, style_name=style_name)


def _per_word_events(
    group: CaptionGroup,
    template: CaptionTemplate,
    offset: float,
    *,
    keyword_index: int | None = None,
    speaker_mode: bool = False,
    style_name: str = STYLE_NAME,
    width: int = 1080,
    height: int = 1920,
) -> list[pysubs2.SSAEvent]:
    """One event per word; the full group stays on screen, only the active
    word changes. Active word: accent colour (if the template has one in this
    mode) + scale. Keyword mode: the keyword word is accent-coloured in
    EVERY event; the active word additionally pops. Speaker mode: words are
    coloured per speaker instead (A white, B yellow italic)."""
    events: list[pysubs2.SSAEvent] = []
    accent = template.accent
    scale = template.scale_percent
    texts, fit_scale = _group_fit(group, template, width, height)
    fs_tag = _fs_tag(template, height, fit_scale)

    def _speaker_of(word) -> str | None:
        return getattr(word, "speaker", None)

    for active, word in enumerate(group.words):
        rendered: list[str] = []
        for index, other in enumerate(group.words):
            text = texts[index]
            tags: list[str] = []
            if fs_tag:
                # Per-word: a following {\r} reset must not restore
                # full size mid-event (Wave 118 long-word shrink).
                tags.append(fs_tag[1:-1])
            if speaker_mode and _speaker_of(other):
                spk = str(_speaker_of(other)).strip().lower()
                if spk in {"b", "speaker_b", "speaker 2", "2"}:
                    tags.append("\\c&H00D93DFF&")  # #FFD93D yellow, ASS BGR
                    tags.append("\\i1")
                # speaker A stays default (white, upright)
            elif template.accent_mode == "keyword" and index == keyword_index and accent:
                tags.append(f"\\c{ass_colour_override(accent)}")
            elif template.accent_mode == "active_word" and index == active and accent:
                tags.append(f"\\c{ass_colour_override(accent)}")
            if index == active and template.animation in {"scale", "pop"}:
                tags.append(f"\\fscx{scale}\\fscy{scale}")
            if tags:
                rendered.append("{" + "".join(tags) + "}" + text + "{\\r}")
            else:
                rendered.append(text)
        end = word.end if active + 1 < len(group.words) else group.end
        next_start = group.words[active + 1].start if active + 1 < len(group.words) else end
        held = max(_held_end(word, group, active), next_start)
        events.append(_event(word.start, held, " ".join(rendered), offset, style_name=style_name))
    return events


def build_ass(
    words,
    template: CaptionTemplate,
    *,
    width: int,
    height: int,
    time_offset_s: float = 0.0,
    speaker_mode: bool = False,
    group_template=None,
) -> tuple[pysubs2.SSAFile, dict]:
    """Build an ASS subtitle file for a clip.

    Returns (subs, report) where report records every highlight decision
    (spec §1 principle 5: automated emphasis must be reviewable) and
    whether two-speaker fell back to the base template.

    ``group_template`` is an optional per-group override
    ``(group_index, group) -> CaptionTemplate | None`` — a group that
    returns a template is rendered in that template's style (registered
    under its own style name) instead of the base template. P5 uses it
    for the finance two-system burn: number/headline groups get the
    ``finance_headline`` card while the rest stay on the caption track.
    """
    if not template.font_path.exists():
        raise FileNotFoundError(
            f"Caption font missing for template {template.key!r}: {template.font_path}"
        )
    subs = pysubs2.SSAFile()
    subs.info["PlayResX"] = str(width)
    subs.info["PlayResY"] = str(height)
    subs.info["ScaledBorderAndShadow"] = "yes"
    subs.info["WrapStyle"] = "0"

    scale = height / REFERENCE_HEIGHT
    subs.styles[STYLE_NAME] = _build_ass_style(template, height=height, scale=scale)
    style_names: dict[str, str] = {template.key: STYLE_NAME}

    def _style_for(override: CaptionTemplate | None) -> tuple[CaptionTemplate, str]:
        if override is None or override.key == template.key:
            return template, STYLE_NAME
        name = style_names.get(override.key)
        if name is None:
            name = f"P0Caption{len(style_names) + 1}"
            if not override.font_path.exists():
                raise FileNotFoundError(
                    f"Caption font missing for template {override.key!r}: {override.font_path}"
                )
            subs.styles[name] = _build_ass_style(override, height=height, scale=scale)
            style_names[override.key] = name
        return override, name

    groups = group_words(
        words,
        max_words=template.max_words,
        max_gap_s=template.max_gap_s,
        max_chars=template.max_chars,
        balanced=template.balanced_groups,
    )
    highlights: list[dict] = []
    previous_keyword: str | None = None
    speakers_present = any(getattr(w, "speaker", None) for w in words)
    use_speaker = bool(speaker_mode and speakers_present)
    fallback = bool(speaker_mode and not speakers_present)
    if fallback:
        log.info("two_speaker requested but no speaker labels on words — falling back to base rendering")

    override_groups = 0
    override_keys: list[str] = []
    for group_index, group in enumerate(groups):
        override = group_template(group_index, group) if group_template is not None else None
        group_tpl, style_name = _style_for(override)
        if group_tpl is not template:
            override_groups += 1
            if group_tpl.key not in override_keys:
                override_keys.append(group_tpl.key)
        keyword_index, rule = (None, None)
        if group_tpl.accent_mode in ("keyword", "money_only"):
            keyword_index, rule = pick_keyword(group.words, previous_keyword=previous_keyword)
            if group_tpl.accent_mode == "money_only" and rule != "number":
                keyword_index, rule = None, None
            if keyword_index is not None:
                previous_keyword = group.words[keyword_index].text.strip()
                highlights.append(
                    {
                        "word": group.words[keyword_index].text.strip(),
                        "start_s": round(group.words[keyword_index].start, 3),
                        "rule": rule,
                        "template": group_tpl.key,
                    }
                )
        if group_tpl.animation == "karaoke":
            subs.events.append(_karaoke_event(
                group, group_tpl, time_offset_s, style_name=style_name,
                width=width, height=height))
        elif group_tpl.animation in {"scale", "pop"}:
            subs.events.extend(
                _per_word_events(
                    group, group_tpl, time_offset_s,
                    keyword_index=keyword_index, speaker_mode=use_speaker,
                    style_name=style_name, width=width, height=height,
                )
            )
        else:
            subs.events.append(_static_event(
                group, group_tpl, time_offset_s, style_name=style_name,
                width=width, height=height))

    report = {
        "template": template.key,
        "groups": len(groups),
        "events": len(subs.events),
        "highlights": highlights,
        "speaker_mode": use_speaker,
        "speaker_fallback": fallback,
        "override_template": override_keys[0] if override_keys else None,
        "override_groups": override_groups,
    }
    return subs, report


def write_ass(
    path: Path,
    words,
    template: CaptionTemplate,
    *,
    width: int,
    height: int,
    time_offset_s: float = 0.0,
    speaker_mode: bool = False,
    group_template=None,
) -> tuple[Path, dict]:
    """Render captions to an .ass file; return (path, highlight report)."""
    subs, report = build_ass(
        words, template, width=width, height=height,
        time_offset_s=time_offset_s, speaker_mode=speaker_mode,
        group_template=group_template,
    )
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    subs.save(str(path), encoding="utf-8")
    return path, report
