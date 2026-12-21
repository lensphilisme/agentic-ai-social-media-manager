"""P2 carousel builder (orchestrator side).

From a topic + a list of ideas (+ optional keyword CTA + style) build a
full slide set, 1080x1350, each slide a real PNG rendered through the
existing carousel templates (``carousel_cover`` / ``carousel_body`` /
``carousel_end`` — one visual system, same positions/palette across
slides; the summary slide is a ``carousel_body`` role, not a new
template, so the registry stays consistent).

Slide map (``docs/research/instagram.md`` §1.1):
cover (hook formula, swipe cue, 1/N) -> second-hook (re-hook) ->
stake/problem -> one body slide per idea (heading + <=140-char body) ->
proof/payoff -> summary (all steps on one slide, watermarked to survive
screenshots) -> end (EXACTLY ONE keyword CTA).

Slide-count rules: 5-7 general, 8-10 educational, 9-12 tutorials. With
all seven roles present the set is 6 + len(ideas) slides, so a style
needs at least (min - 6) ideas and at most (max - 6); extra ideas are
trimmed (first ones kept), too few raise ValueError. A carousel is a
multi-image ``quote_image`` form — never a text post (see adapt.py).
"""
from __future__ import annotations

import os
import re
import uuid
from dataclasses import dataclass, field

from backend.orchestrator.carousel_hooks import (
    build_cover_hook,
    normalize_keyword,
    validate_cover_hook,
)

CAROUSEL_SIZE = (1080, 1350)
BODY_MAX_CHARS = 140
SUMMARY_MAX_CHARS = 280
HEADING_MAX_WORDS = 8
# QA 2026-12-17 (title-only slides shipped to LISAYSBEAUTY): EVERY slide,
# cover and end included, must carry a real body — a heading alone is not
# content. Generation enforces this minimum; the judge hard-fails below it.
BODY_MIN_CHARS = 40
BODY_MIN_WORDS = 8


def body_is_substantive(body: str) -> bool:
    """True when ``body`` is real slide copy, not a title-only stub."""
    text = " ".join((body or "").split())
    return len(text) >= BODY_MIN_CHARS and len(text.split()) >= BODY_MIN_WORDS


def slide_body_problems(slides) -> list[str]:
    """Human-readable list of title-only / thin-body slides (empty = OK).

    Accepts slide dicts or CarouselSlide objects. Used by the judge
    (hard fail) and the AI-write parser (repair-or-fail)."""
    problems: list[str] = []
    for i, slide in enumerate(slides or [], start=1):
        if isinstance(slide, dict):
            role = str(slide.get("role") or "body")
            heading = str(slide.get("heading") or slide.get("title") or "")
            body = str(slide.get("body") or slide.get("text") or "")
            if "\n\n" in body and not slide.get("body"):
                body = body.split("\n\n", 1)[1]
        else:
            role = str(getattr(slide, "role", "body") or "body")
            heading = str(getattr(slide, "heading", "") or "")
            body = str(getattr(slide, "body", "") or "")
        if not body_is_substantive(body):
            problems.append(
                f"slide {i} ({role}, {heading[:40]!r}) has no real body "
                f"({len(body.strip())} chars, need >= {BODY_MIN_CHARS} chars / "
                f">= {BODY_MIN_WORDS} words)"
            )
    return problems


_BODY_TEMPLATES = (
    "Start here: {heading_l} is the move that makes {topic} work in practice, not just in theory.",
    "Do this one properly and everything after it gets easier, because {heading_l} removes the usual friction.",
    "Most people rush past this, but {heading_l} is where the final result is quietly decided.",
    "Keep it simple and repeatable: {heading_l}, done the same way every time, is what makes {topic} stick.",
    "This is the step worth slowing down for, since {heading_l} decides how the final result turns out.",
)


_BODY_TEMPLATES_I18N = {
    "es": (
        "Empieza aquí: {heading_l} es el paso que hace que {topic} funcione en la práctica, no solo en teoría.",
        "Haz esto bien y todo lo demás se vuelve más fácil, porque {heading_l} elimina la fricción habitual.",
        "La mayoría pasa de largo, pero {heading_l} es donde se decide el resultado final en silencio.",
        "Mantenlo simple y repetible: {heading_l}, igual cada vez, es lo que hace que {topic} se quede.",
        "Este es el paso para ir despacio, porque {heading_l} decide cómo termina el resultado final.",
    ),
    "ht": (
        "Kòmanse la: {heading_l} se etap ki fè {topic} mache tout bon, pa sèlman nan teyori.",
        "Fè sa byen epi tout rès la vin pi fasil, paske {heading_l} retire friksyon abityèl la.",
        "Pifò moun pase sou sa, men {heading_l} se kote rezilta final la deside an silans.",
        "Kenbe l senp epi repetab: {heading_l}, menm jan chak fwa, se sa ki fè {topic} rete.",
        "Se etap pou w ralanti a, paske {heading_l} deside kijan rezilta final la ap fini.",
    ),
}

# Wave 20: formula copy in the carousel's language. ES/HT ideas used
# to ship under English cover/second/stake/proof/summary/end slides.
_COPY = {
    "en": {
        "second_h": "Why this matters", "stake_h": "The problem",
        "proof_h": "The payoff", "summary_h": "The short version",
        "second": "Here is what changes when you get {short} right, and why the small details decide the result.",
        "stake": "Most people get {short} wrong in the same small ways, then blame the tools instead of the order of steps.",
        "proof": "Put these {n} {steps} together in order and the result shows up fast enough to notice within the first week.",
        "summary_tail": ". Work through them in order, one slide at a time, and check each step off before moving to the next one.",
        "end": "Save this for later.",
        "cover": "A practical walkthrough of {topic}, step by step, with the mistakes to avoid called out on every slide.",
        "end_body": "Keep these steps handy the next time you sit down to do it, and work through them in the same order.",
    },
    "es": {
        "second_h": "Por qué importa", "stake_h": "El problema",
        "proof_h": "El resultado", "summary_h": "La versión corta",
        "second": "Esto es lo que cambia cuando haces bien {short}, y por qué los detalles pequeños deciden el resultado.",
        "stake": "La mayoría hace mal {short} de las mismas formas pequeñas, y luego culpa a las herramientas en vez del orden.",
        "proof": "Junta estos {n} {steps} en orden y el resultado se nota lo bastante rápido en la primera semana.",
        "summary_tail": ". Trabájalos en orden, una lámina a la vez, y marca cada paso antes de seguir con el siguiente.",
        "end": "Guarda esto para luego.",
        "cover": "Un recorrido práctico de {topic}, paso a paso, con los errores que debes evitar en cada lámina.",
        "end_body": "Ten estos pasos a mano la próxima vez que te sientes a hacerlo, y trabájalos en el mismo orden.",
    },
    "ht": {
        "second_h": "Poukisa sa enpòtan", "stake_h": "Pwoblèm nan",
        "proof_h": "Rezilta a", "summary_h": "Vèsyon kout la",
        "second": "Men sa k chanje lè w fè {short} byen, epi poukisa ti detay yo deside rezilta a.",
        "stake": "Pifò moun fè {short} mal nan menm ti fason yo, epi yo blame zouti yo olye lòd etap yo.",
        "proof": "Mete {n} {steps} sa yo ansanm nan lòd epi rezilta a parèt ase vit pou w wè l nan premye semèn nan.",
        "summary_tail": ". Travay yo nan lòd, yon paj alafwa, epi tcheke chak etap anvan w pase nan pwochen an.",
        "end": "Sove sa pou pita.",
        "cover": "Yon gid pratik sou {topic}, etap pa etap, ak erè pou w evite yo sou chak paj.",
        "end_body": "Kenbe etap sa yo tou pre pwochen fwa ou chita pou w fè l, epi travay yo nan menm lòd la.",
    },
}

_ES_MARKERS = {"el", "la", "los", "las", "una", "que", "para", "con",
               "cada", "tu", "tus", "hábitos", "pequeños", "empieza",
               "guarda", "esto", "porque", "cuando", "también"}
_HT_MARKERS = {"ou", "mwen", "nou", "pou", "ak", "nan", "yon", "epi",
               "chak", "abitid", "kòmanse", "sove", "paske", "lè",
               "tout", "jou", "ti", "se", "pa", "yo"}


def detect_carousel_language(text: str) -> str:
    """Conservative ES/HT detection from function words (else en)."""
    words = set(re.findall(r"[^\W\d_]+", (text or "").lower(),
                           re.UNICODE))
    es = len(words & _ES_MARKERS)
    ht = len(words & _HT_MARKERS)
    if ht >= 3 and ht > es:
        return "ht"
    if es >= 3 and es > ht:
        return "es"
    return "en"


def synthesize_body(heading: str, topic: str, index: int = 0,
                    language: str = "en") -> str:
    """Formula body sentence for a heading-only idea (no-AI fallback).

    Deterministic, varied by ``index`` so consecutive slides never repeat
    the same sentence (the judge hard-fails repeated bodies)."""
    heading_clean = " ".join((heading or "").split()).rstrip(".")
    heading_l = heading_clean[:1].lower() + heading_clean[1:] if heading_clean else "this step"
    topic_clean = " ".join((topic or "").split()) or "this"
    templates = _BODY_TEMPLATES_I18N.get(
        str(language or "en").lower().split("-")[0], _BODY_TEMPLATES)
    body = templates[index % len(templates)].format(
        heading_l=heading_l, topic=topic_clean)
    return _truncate_body(body)

STYLE_LIMITS: dict[str, tuple[int, int]] = {
    "general": (5, 7),
    "educational": (8, 10),
    "tutorial": (9, 12),
}

# Roles that carry exactly one idea each (judge: body <= 140 chars,
# headings unique across these slides).
ONE_IDEA_ROLES = ("second_hook", "stake", "body", "proof")

ROLE_TEMPLATE: dict[str, str] = {
    "cover": "carousel_cover",
    "second_hook": "carousel_body",
    "stake": "carousel_body",
    "body": "carousel_body",
    "proof": "carousel_body",
    "summary": "carousel_body",
    "end": "carousel_end",
}


def _truncate_body(body: str, limit: int = BODY_MAX_CHARS) -> str:
    """Truncate ``body`` to ``limit`` chars at a word boundary (with ...)."""
    text = " ".join((body or "").split())
    if len(text) <= limit:
        return text
    cut = text[: limit - 3].rsplit(" ", 1)[0].strip() or text[: limit - 3]
    return cut + "..."


_TOPIC_TRAILING_STOPWORDS = {
    "that", "which", "who", "whom", "with", "for", "to", "of", "and",
    "or", "the", "a", "an", "in", "on", "at", "by", "your", "you",
    "is", "are", "was", "were", "be", "as", "from", "into", "without",
    "que", "de", "para", "con", "los", "las", "una", "ki", "pou",
    "ak", "nan", "epi", "men", "chak", "cada",
}


def _topic_short(topic: str) -> str:
    """Short topic phrase for mid-sentence formula copy.

    Wave 8 round 6 frame inspection: a 3-word cut of "Tiny habits that
    stick" produced "Most people get Tiny habits that wrong" — drop
    trailing function words left dangling by the cut, and lowercase the
    first word (it lands mid-sentence; acronyms keep their case).
    """
    words = (topic or "").split()[:3]
    while len(words) > 1 and words[-1].strip(".,:;!?").lower() in _TOPIC_TRAILING_STOPWORDS:
        words.pop()
    short = " ".join(words).strip(" .,;:") or "this topic"
    if len(short) > 1 and short[0].isupper() and short[1].islower():
        short = short[0].lower() + short[1:]
    return short


@dataclass
class CarouselSlide:
    index: int
    role: str
    template_id: str
    heading: str
    body: str = ""
    word_count: int = 0
    char_count: int = 0
    png_path: str | None = None
    media_url: str | None = None

    def to_dict(self) -> dict:
        return {
            "index": self.index,
            "role": self.role,
            "template_id": self.template_id,
            "heading": self.heading,
            "body": self.body,
            "text": f"{self.heading}\n\n{self.body}".strip(),
            "word_count": self.word_count,
            "char_count": self.char_count,
            "png_path": self.png_path,
            "media_url": self.media_url,
        }


@dataclass
class Carousel:
    topic: str
    style: str
    keyword: str
    hook_formula: str
    slides: list[CarouselSlide] = field(default_factory=list)
    caption: str = ""

    @property
    def total_slides(self) -> int:
        return len(self.slides)

    @property
    def cover_hook(self) -> str:
        for slide in self.slides:
            if slide.role == "cover":
                return slide.heading
        return ""

    def to_dict(self) -> dict:
        return {
            "topic": self.topic,
            "style": self.style,
            "keyword": self.keyword,
            "hook_formula": self.hook_formula,
            "total_slides": self.total_slides,
            "cover_hook": self.cover_hook,
            "caption": self.caption,
            "slides": [s.to_dict() for s in self.slides],
        }


def _idea_heading_body(idea) -> tuple[str, str]:
    if isinstance(idea, dict):
        heading = str(idea.get("heading") or idea.get("title")
                      or idea.get("headline") or "").strip()
        # Providers name the copy field many ways; only reading "body" was
        # one path to title-only slides when the model answered "text".
        body = ""
        for key in ("body", "text", "content", "description", "detail",
                    "details", "subtext", "copy"):
            value = str(idea.get(key) or "").strip()
            if value and value != heading:
                body = value.split("\n\n", 1)[-1].strip() if key == "text" else value
                break
    else:
        heading = str(idea or "").strip()
        body = ""
    if not heading:
        raise ValueError("Every carousel idea needs a heading")
    if len(heading.split()) > HEADING_MAX_WORDS:
        raise ValueError(
            f"Idea heading must be <= {HEADING_MAX_WORDS} words, got "
            f"{len(heading.split())}: {heading!r}"
        )
    return heading, body


def build_carousel(
    *,
    topic: str,
    ideas: list,
    keyword: str | None = "GUIDE",
    style: str = "general",
    hook_formula: str = "numbered",
    hook_text: str | None = None,
    second_hook: str | None = None,
    stake: str | None = None,
    proof: str | None = None,
    language: str | None = None,
) -> Carousel:
    """Build a carousel slide set (metadata only — no PNGs yet).

    ``ideas`` is a list of ``{"heading": ..., "body": ...}`` dicts or
    plain heading strings. ``keyword`` is the one-word ALL-CAPS comment
    keyword for the end slide (``None`` still defaults to GUIDE — a
    carousel always ends with exactly one keyword CTA). ``hook_text``
    overrides the formula hook (still validated to 5-10 words).
    Raises ValueError on a bad style, keyword, hook, heading, or a
    slide count outside the style's range.
    """
    topic = (topic or "").strip()
    if not topic:
        raise ValueError("Carousel topic is required")
    style_key = (style or "general").strip().lower()
    if style_key not in STYLE_LIMITS:
        raise ValueError(f"style must be one of {sorted(STYLE_LIMITS)}, got {style!r}")
    lo, hi = STYLE_LIMITS[style_key]
    keyword = normalize_keyword(keyword or "GUIDE")
    if not ideas:
        raise ValueError("Carousel requires at least one idea")
    parsed = [_idea_heading_body(idea) for idea in ideas]
    max_ideas = hi - 6
    if len(parsed) > max_ideas:
        parsed = parsed[:max_ideas]
    total = 6 + len(parsed)
    if total < lo:
        raise ValueError(
            f"style {style_key!r} needs at least {lo - 6} ideas "
            f"({lo} slides minimum with all roles), got {len(parsed)}"
        )
    n = len(parsed)
    # Language: explicit wins; otherwise detect from topic+ideas so
    # ES/HT carousels never ship English formula slides (Wave 20).
    lang = (str(language).strip().lower().split("-")[0]
            if language else detect_carousel_language(
                topic + " " + " ".join(f"{h} {b}" for h, b in parsed)))
    if lang not in _COPY:
        lang = "en"
    copy = _COPY[lang]
    if hook_text:
        hook = (hook_text or "").strip()
        validate_cover_hook(hook)
    else:
        hook = build_cover_hook(hook_formula, topic, n=n, language=lang)
    short = _topic_short(topic)
    # Every slide carries a real body (QA 2026-12-17): caller-supplied
    # copy that is missing/thin is replaced by a formula sentence built
    # from the heading + topic — never shipped title-only.
    def _ensure(body: str, heading: str, index: int) -> str:
        body = _truncate_body(body)
        return body if body_is_substantive(body) else synthesize_body(heading, topic, index, language=lang)

    second = _ensure(
        second_hook or copy["second"].format(short=short),
        copy["second_h"], 0)
    stake_text = _ensure(
        stake or copy["stake"].format(short=short), copy["stake_h"], 1)
    proof_text = _ensure(
        proof or copy["proof"].format(n=n, steps={"en": "step" if n == 1 else "steps", "es": "paso" if n == 1 else "pasos", "ht": "etap"}[lang]), copy["proof_h"], 2)
    summary_body = _truncate_body(
        "; ".join(f"{i + 1}. {h}" for i, (h, _b) in enumerate(parsed))
        + copy["summary_tail"],
        limit=SUMMARY_MAX_CHARS,
    )
    end_text = copy["end"]  # keyword DM sending is not wired; never promise it
    cover_body = _truncate_body(copy["cover"].format(topic=topic))
    end_body = _truncate_body(copy["end_body"])

    raw: list[tuple[str, str, str]] = [
        ("cover", hook, cover_body),
        ("second_hook", copy["second_h"], second),
        ("stake", copy["stake_h"], stake_text),
        *[
            ("body", heading, _ensure(body, heading, i))
            for i, (heading, body) in enumerate(parsed)
        ],
        ("proof", copy["proof_h"], proof_text),
        ("summary", copy["summary_h"], summary_body),
        ("end", end_text, end_body),
    ]
    slides: list[CarouselSlide] = []
    for i, (role, heading, body) in enumerate(raw, start=1):
        text = f"{heading}\n\n{body}".strip()
        slides.append(CarouselSlide(
            index=i, role=role, template_id=ROLE_TEMPLATE[role],
            heading=heading, body=body,
            word_count=len(text.split()), char_count=len(text),
        ))
    summary_lines = "\n".join(f"{i + 1}. {h}" for i, (h, _b) in enumerate(parsed))
    caption = f"{hook}\n\n{summary_lines}\n\n{end_text}"
    return Carousel(
        topic=topic, style=style_key, keyword=keyword,
        hook_formula=hook_formula, slides=slides, caption=caption,
    )


def render_carousel(carousel: Carousel, *, out_dir: str, style_kwargs: dict | None = None) -> Carousel:
    """Render every slide of ``carousel`` to a real 1080x1350 PNG in ``out_dir``.

    The summary slide is rendered with the watermark kwargs (it is the
    most-saved slide — it must survive screenshots). Returns the same
    carousel with ``png_path`` set per slide.
    """
    from backend.media_engine.providers.phase2_templates import render_carousel_full_set

    os.makedirs(out_dir, exist_ok=True)
    specs = [
        {"role": s.role, "heading": s.heading, "body": s.body, "subtext": ""}
        for s in carousel.slides
    ]
    results = render_carousel_full_set(slides=specs, **(style_kwargs or {}))
    if len(results) != len(carousel.slides):
        raise RuntimeError(
            f"Carousel render returned {len(results)} slides for "
            f"{len(carousel.slides)} specs"
        )
    for slide, result in zip(carousel.slides, results):
        path = os.path.join(out_dir, f"slide-{slide.index:02d}-{slide.role}.png")
        with open(path, "wb") as fh:
            fh.write(result.png_bytes)
        slide.png_path = path
    return carousel


def carousel_text_for_judge(carousel: Carousel) -> str:
    """Joined text for the base judge: cover + one-idea slides only.

    The summary slide repeats the idea headings by design, so it is
    excluded here — the carousel judge checks repetition among the
    one-idea slides separately instead of flagging the summary.
    """
    parts = []
    for slide in carousel.slides:
        if slide.role in ("cover", *ONE_IDEA_ROLES):
            parts.append(slide.to_dict()["text"])
    return "\n\n".join(parts)


__all__ = [
    "CAROUSEL_SIZE", "BODY_MAX_CHARS", "BODY_MIN_CHARS", "BODY_MIN_WORDS",
    "STYLE_LIMITS", "ONE_IDEA_ROLES",
    "ROLE_TEMPLATE", "CarouselSlide", "Carousel", "build_carousel",
    "render_carousel", "carousel_text_for_judge", "carousel_from_slides",
    "MAX_CAROUSEL_SLIDES", "body_is_substantive", "slide_body_problems",
    "synthesize_body",
]


MAX_CAROUSEL_SLIDES = 10  # Facebook carousel cap (post_carousel_to_facebook)


def carousel_from_slides(
    *,
    topic: str,
    slides: list,
    style: str = "general",
    keyword: str | None = "GUIDE",
    hook_formula: str = "numbered",
    caption: str | None = None,
) -> Carousel:
    """Build a Carousel from edited draft slides, verbatim.

    This is the publish-the-draft path: the user's edited headings/bodies
    are used exactly as saved — no formula text is regenerated. Roles are
    kept when valid, otherwise inferred from position (first=cover,
    last=end, middle=body). 2-10 slides (Facebook carousel cap).
    """
    topic = (topic or "").strip()
    if not topic:
        raise ValueError("Carousel topic is required")
    style_key = (style or "general").strip().lower()
    if style_key not in STYLE_LIMITS:
        style_key = "general"
    keyword = normalize_keyword(keyword or "GUIDE")
    rows = list(slides or [])
    if not 2 <= len(rows) <= MAX_CAROUSEL_SLIDES:
        raise ValueError(
            f"A carousel needs 2 to {MAX_CAROUSEL_SLIDES} slides, got {len(rows)}"
        )
    built: list[CarouselSlide] = []
    for i, row in enumerate(rows, start=1):
        if isinstance(row, dict):
            heading = str(row.get("heading") or row.get("title")
                          or row.get("headline") or "").strip()
            # Verbatim: an explicit body is preserved exactly as saved.
            # Alternate keys are read only when body is absent, so a
            # draft saved by another surface never loses its copy.
            if row.get("body") is not None and str(row.get("body")).strip():
                body = str(row.get("body")).strip()
            else:
                body = ""
                for key in ("text", "content", "description", "detail",
                            "subtext", "copy"):
                    value = str(row.get(key) or "").strip()
                    if value and value != heading:
                        body = value.split("\n\n", 1)[-1].strip() if key == "text" else value
                        break
            role = str(row.get("role") or "").strip()
        else:
            heading, body, role = str(row or "").strip(), "", ""
        if not heading:
            raise ValueError(f"Slide {i} needs a heading")
        if role not in ROLE_TEMPLATE:
            role = "cover" if i == 1 else ("end" if i == len(rows) else "body")
        text = f"{heading}\n\n{body}".strip()
        built.append(CarouselSlide(
            index=i, role=role, template_id=ROLE_TEMPLATE[role],
            heading=heading, body=body,
            word_count=len(text.split()), char_count=len(text),
        ))
    if caption is None or not str(caption).strip():
        lines = "\n".join(
            f"{i}. {s.heading}" for i, s in enumerate(built[1:-1], start=1)
        )
        caption = f"{built[0].heading}\n\n{lines}".strip()
    return Carousel(
        topic=topic, style=style_key, keyword=keyword,
        hook_formula=hook_formula, slides=built, caption=str(caption).strip(),
    )
