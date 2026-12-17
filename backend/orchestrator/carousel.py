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


def _topic_short(topic: str) -> str:
    return " ".join((topic or "").split()[:3]).strip() or "this topic"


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
        heading = str(idea.get("heading") or idea.get("title") or "").strip()
        body = str(idea.get("body") or idea.get("text") or "").strip()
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
    if hook_text:
        hook = (hook_text or "").strip()
        validate_cover_hook(hook)
    else:
        hook = build_cover_hook(hook_formula, topic, n=n)
    short = _topic_short(topic)
    second = _truncate_body(
        second_hook or f"Here is what changes when you get {short} right."
    )
    stake_text = _truncate_body(
        stake or f"Most people get {short} wrong in the same small ways."
    )
    proof_text = _truncate_body(
        proof or f"Put these {n} steps together and the result shows up fast."
    )
    summary_body = _truncate_body(
        "; ".join(f"{i + 1}. {h}" for i, (h, _b) in enumerate(parsed)),
        limit=SUMMARY_MAX_CHARS,
    )
    end_text = "Save this for later."  # keyword DM sending is not wired; never promise it

    raw: list[tuple[str, str, str]] = [
        ("cover", hook, ""),
        ("second_hook", "Why this matters", second),
        ("stake", "The problem", stake_text),
        *[
            ("body", heading, _truncate_body(body))
            for heading, body in parsed
        ],
        ("proof", "The payoff", proof_text),
        ("summary", "The short version", summary_body),
        ("end", end_text, ""),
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
    "CAROUSEL_SIZE", "BODY_MAX_CHARS", "STYLE_LIMITS", "ONE_IDEA_ROLES",
    "ROLE_TEMPLATE", "CarouselSlide", "Carousel", "build_carousel",
    "render_carousel", "carousel_text_for_judge", "carousel_from_slides",
    "MAX_CAROUSEL_SLIDES",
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
            heading = str(row.get("heading") or row.get("title") or "").strip()
            body = str(row.get("body") or row.get("text") or "").strip()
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
