"""Template bank — Pillow renderer (22 templates).

Quote-with-text posts are ALWAYS rendered from this library — never from
an AI image generator (see backend/media_engine/ai_image.py). The same ids
exist in the frontend Satori route
(frontend/web/src/app/api/templates/route.ts) for the browser-side renderer.

Design source: docs/DESIGN-SPECS.md (canvas sizes §1, safe padding §2,
font sizes §3, line length §4, contrast §5, watermark §6, carousel §7,
story safe zones §8, X-card anatomy §9, patterns §11). Every template
carries its spec reference in TEMPLATES["spec_ref"].

Per-render parameters (all templates, via ``render_template(..., **kwargs)``):
- ``background`` / ``text_color`` / ``accent`` — hex ("#RRGGBB") or RGB tuple.
  Defaults come from the template's palette in TEMPLATES.
- ``watermark`` / ``watermark_text`` — handle text (e.g. "@anna"); an optional
  ``watermark_logo`` local image path is pasted beside it.
- ``watermark_enabled`` — bool; default: ON iff a watermark text is supplied
  (explicit True + a ``handle`` kwarg also watermarks with the handle).
  ``watermark_position`` — "bottom-right" (default), "bottom-center",
  "bottom-left", "top-right", "top-left". ``watermark_opacity`` 0–1 (0.5).
  Per-influencer defaults live on the Agent model (``template_colors``,
  ``watermark_enabled``/``watermark_text``/``watermark_position``) and are
  passed in by the adapt step — see ``style_kwargs_for_agent``.
"""
from __future__ import annotations

import io
import re
from typing import Tuple

from PIL import Image, ImageDraw

from backend.media_engine.providers.render_common import (
    RenderResult,
    _bundled_font,
    _wrap_text,
    strip_unsupported_glyphs,
    draw_text_mixed,
    text_bbox_mixed,
    text_length_mixed,
    contrast_ratio,
    draw_watermark,
    parse_color,
)

INK = (11, 15, 14)          # #0B0F0E
BONE = (247, 244, 236)      # #F7F4EC
EMERALD = (0, 208, 158)     # #00D09E
BRASS = (232, 160, 32)      # #E8A020
MUTED = (150, 150, 145)
WHITE = (255, 255, 255)
SKY = (29, 155, 240)       # X blue
DARK_CARD = (21, 32, 43)   # X dark
GREY = (113, 118, 123)
X_GREY = (83, 100, 113)    # #536471 (light X secondary)
X_GREY_DARK = (113, 118, 123)  # #71767B (dark X secondary)
# Readability floor for the X-card body (wave 11): DESIGN-SPECS §9 puts
# body text at 28-36 px on a 1200-wide card. Shrink-to-fit must never
# go below this floor — copy that still does not fit at the floor is
# truncated with an ellipsis instead of becoming unreadable or
# overflowing the card.
X_POST_BODY_MIN_FONT = 28


def _to_png(img: Image.Image, prompt: str) -> RenderResult:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return RenderResult(png_bytes=buf.getvalue(), prompt_used=prompt)


# ---------------------------------------------------------------------------
# Template registry — 22 templates. The six Phase 2 ids are stable (the
# adapt step and tests depend on them); the rest are the bank expansion.
# ---------------------------------------------------------------------------

def _spec(tid: str, name: str, size, form: str, description: str, family: str,
          fonts: list[str], palette: dict, preview_text: str, spec_ref: str,
          is_carousel: bool = False, slide_role: str | None = None) -> dict:
    return {
        "name": name, "size": size, "form": form, "description": description,
        "family": family, "fonts": fonts, "palette": palette,
        "preview_text": preview_text, "spec_ref": spec_ref,
        "engines": ["pillow", "satori"],
        "is_carousel_family": is_carousel, "slide_role": slide_role,
        "carousel_set": (["carousel_cover", "carousel_body", "carousel_end"]
                         if is_carousel else None),
    }


TEMPLATES: dict[str, dict] = {
    # --- Phase 2 originals (ids stable) ---
    "quote": _spec("quote", "Quote", (1080, 1080), "quote_image",
        "Big serif quote on a dark card, with an attribution line.",
        "serif_quote", ["serif", "sans"],
        {"background": "#0B0F0E", "text": "#F7F4EC", "accent": "#00D09E"},
        "Every tune tells a story, but most analyzers never say a word.",
        "DESIGN-SPECS §11 pattern 4"),
    "x_post": _spec("x_post", "X-style post", (1200, 675), "quote_image",
        "Dark X-style post card: avatar initial, name, handle, text.",
        "x_style", ["sans", "inter"],
        {"background": "#000000", "text": "#E7E9EA", "accent": "#1D9BF0"},
        "Every tune tells a story, but most analyzers never say a word. Here is what yours is hiding.",
        "DESIGN-SPECS §9"),
    "bold_type": _spec("bold_type", "Bold typography", (1080, 1080), "quote_image",
        "Huge bold type on a solid accent background.",
        "bold_typography", ["grotesque_black", "sans"],
        {"background": "#E8A020", "text": "#0B0F0E", "accent": "#0B0F0E"},
        "TURN IT UP", "DESIGN-SPECS §3a display headline"),
    "minimal": _spec("minimal", "Minimal", (1080, 1080), "quote_image",
        "Small centred serif text on a light bone background.",
        "minimal", ["serif", "sans"],
        {"background": "#F7F4EC", "text": "#0B0F0E", "accent": "#00D09E"},
        "Less noise. More signal.", "DESIGN-SPECS §11 pattern 4 (minimal quote)"),
    "news_headline": _spec("news_headline", "News headline", (1080, 1080), "quote_image",
        "News-style headline card: kicker, big serif headline, accent bar.",
        "news_headline", ["serif", "sans"],
        {"background": "#0B0F0E", "text": "#F7F4EC", "accent": "#00D09E"},
        "Local band's new single tops the charts in a single weekend",
        "DESIGN-SPECS §6a news / §11 pattern 1"),
    "story_9_16": _spec("story_9_16", "Story 9:16", (1080, 1920), "story",
        "Vertical 9:16 story card: big centred text, handle footer.",
        "story", ["serif", "sans"],
        {"background": "#0B0F0E", "text": "#F7F4EC", "accent": "#00D09E"},
        "Your sound, your story. Tonight, 8 PM.", "DESIGN-SPECS §8"),
    # --- Minimal family ---
    "minimal_dark": _spec("minimal_dark", "Minimal dark", (1080, 1080), "quote_image",
        "Minimal, inverted: small centred serif text, white on near-black.",
        "minimal", ["serif", "sans"],
        {"background": "#0B0F0E", "text": "#F7F4EC", "accent": "#00D09E"},
        "Less noise. More signal.", "DESIGN-SPECS §5 safe pair white on #0F1419"),
    "minimal_white": _spec("minimal_white", "Minimal white", (1080, 1080), "quote_image",
        "Minimal on pure white: small centred serif text, black on white.",
        "minimal", ["serif", "sans"],
        {"background": "#FFFFFF", "text": "#0B0F0E", "accent": "#00D09E"},
        "Less noise. More signal.", "DESIGN-SPECS §5 safe pair #0F1419 on white"),
    # --- Serif quote family ---
    "serif_quote": _spec("serif_quote", "Classic serif quote", (1080, 1080), "quote_image",
        "Classic quote card: giant accent quote mark, centred serif, author + handle.",
        "serif_quote", ["serif2", "sans"],
        {"background": "#F7F4EC", "text": "#0B0F0E", "accent": "#E8A020"},
        "Every tune tells a story, but most analyzers never say a word.",
        "DESIGN-SPECS §11 pattern 4"),
    "portrait_quote": _spec("portrait_quote", "Portrait quote 4:5", (1080, 1350), "quote_image",
        "Serif quote on the 4:5 portrait canvas — the most feed space for a quote.",
        "serif_quote", ["serif", "sans"],
        {"background": "#0B0F0E", "text": "#F7F4EC", "accent": "#00D09E"},
        "Every tune tells a story, but most analyzers never say a word.",
        "DESIGN-SPECS §1 IG portrait 1080×1350; §11 pattern 4"),
    # --- X-style family ---
    "x_post_light": _spec("x_post_light", "X-style post (light)", (1200, 675), "quote_image",
        "Light X-style post card: white card, dark text, grey handle.",
        "x_style", ["sans", "inter"],
        {"background": "#FFFFFF", "text": "#0F1419", "accent": "#1D9BF0"},
        "Every tune tells a story, but most analyzers never say a word.",
        "DESIGN-SPECS §9 (light variant)"),
    "x_post_square": _spec("x_post_square", "X-style post (square)", (1080, 1080), "quote_image",
        "Dark X-style post card on the square IG feed canvas.",
        "x_style", ["sans", "inter"],
        {"background": "#000000", "text": "#E7E9EA", "accent": "#1D9BF0"},
        "Every tune tells a story, but most analyzers never say a word.",
        "DESIGN-SPECS §9 (1080×1080 variant)"),
    # --- Gradient accent bar (pattern 1) ---
    "gradient_bar": _spec("gradient_bar", "Gradient accent bar", (1080, 1080), "quote_image",
        "Solid background with a bold vertical gradient bar on the left edge.",
        "gradient_bar", ["grotesque_black", "sans"],
        {"background": "#F7F4EC", "text": "#0B0F0E", "accent": "#00D09E"},
        "One thing you need to know today.", "DESIGN-SPECS §11 pattern 1 (left-bar)"),
    "gradient_top_bar": _spec("gradient_top_bar", "Gradient top bar", (1080, 1080), "quote_image",
        "Announcement card: full-width gradient bar across the top, big headline.",
        "gradient_bar", ["grotesque_black", "sans"],
        {"background": "#0B0F0E", "text": "#F7F4EC", "accent": "#E8A020"},
        "One thing you need to know today.", "DESIGN-SPECS §11 pattern 1 (top-bar)"),
    # --- Big-number / stat card (pattern 2) ---
    "stat_card": _spec("stat_card", "Big-number stat card", (1080, 1080), "quote_image",
        "One enormous number as the hero, a short label, one support line, source.",
        "stat_card", ["grotesque_black", "sans"],
        {"background": "#0B0F0E", "text": "#F7F4EC", "accent": "#FFD60A"},
        "87%", "DESIGN-SPECS §11 pattern 2"),
    # --- Question / poll (pattern 3) ---
    "question_card": _spec("question_card", "Question / poll card", (1080, 1080), "quote_image",
        "Short question as headline, 2–4 answer rows with letter chips.",
        "question_poll", ["grotesque_black", "sans"],
        {"background": "#F7F4EC", "text": "#0B0F0E", "accent": "#1D9BF0"},
        "Which one should we open next?", "DESIGN-SPECS §11 pattern 3"),
    "question_binary": _spec("question_binary", "This or That split", (1080, 1080), "quote_image",
        "Binary choice: two halves, two colours, one question on top.",
        "question_poll", ["grotesque_black", "sans"],
        {"background": "#0B0F0E", "text": "#F7F4EC", "accent": "#00D09E"},
        "Studio or live?", "DESIGN-SPECS §11 pattern 3 (binary variant)"),
    # --- Carousel family (one family, three slide roles) ---
    "carousel_cover": _spec("carousel_cover", "Carousel cover", (1080, 1350), "quote_image",
        "Carousel slide 1: the hook — one short headline, swipe cue, slide count.",
        "carousel", ["grotesque_black", "sans"],
        {"background": "#0B0F0E", "text": "#F7F4EC", "accent": "#00D09E"},
        "7 budget meals under $5", "DESIGN-SPECS §7 cover", True, "cover"),
    "carousel_body": _spec("carousel_body", "Carousel body slide", (1080, 1350), "quote_image",
        "Carousel body slide: one idea — short heading + 1–2 sentences, page number.",
        "carousel", ["grotesque_black", "sans"],
        {"background": "#F7F4EC", "text": "#0B0F0E", "accent": "#00D09E"},
        "Meal 1: Rice, beans, and one good sauce.", "DESIGN-SPECS §7 body", True, "body"),
    "carousel_end": _spec("carousel_end", "Carousel end / CTA", (1080, 1350), "quote_image",
        "Carousel last slide: one clear ask — save, share, follow, or comment.",
        "carousel", ["grotesque_black", "sans"],
        {"background": "#0B0F0E", "text": "#F7F4EC", "accent": "#E8A020"},
        "Save this for later.", "DESIGN-SPECS §7 end/CTA", True, "end"),
    # --- Typewriter / story extras ---
    "mono_type": _spec("mono_type", "Mono typewriter", (1080, 1080), "quote_image",
        "Typewriter-style mono text, left-aligned, with a blinking-block cursor.",
        "bold_typography", ["mono", "mono_bold"],
        {"background": "#F7F4EC", "text": "#0B0F0E", "accent": "#00D09E"},
        "Less noise. More signal.", "DESIGN-SPECS §3e max 2 typefaces"),
    "story_headline": _spec("story_headline", "Story headline", (1080, 1920), "story",
        "Story headline in the top third of the safe zone, support line mid-canvas.",
        "story", ["grotesque_black", "sans"],
        {"background": "#0B0F0E", "text": "#F7F4EC", "accent": "#00D09E"},
        "Your sound, your story.", "DESIGN-SPECS §8 story headline"),
}

# Back-compat aliases (older template ids used by the media engine).
TEMPLATE_ALIASES: dict[str, str] = {
    "x-post": "x_post",
    "story": "story_9_16",
    "headline": "news_headline",
    "carousel": "carousel_cover",
}


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _style(kwargs: dict, template_id: str) -> dict:
    """Resolve background / text / accent from kwargs over the template palette."""
    pal = TEMPLATES[template_id]["palette"]
    return {
        "background": parse_color(kwargs.get("background"), parse_color(pal["background"], INK)),
        "text": parse_color(kwargs.get("text_color") or kwargs.get("text"), parse_color(pal["text"], BONE)),
        "accent": parse_color(kwargs.get("accent"), parse_color(pal["accent"], EMERALD)),
    }


def _watermark_args(kwargs: dict, default_position: str = "bottom-right") -> dict:
    """Resolve watermark settings. Enabled by default iff a watermark text
    (or an explicit True + handle) is supplied — plain renders stay clean."""
    text = str(kwargs.get("watermark_text") or kwargs.get("watermark") or "").strip()
    enabled = kwargs.get("watermark_enabled")
    if enabled is None:
        enabled = bool(text)
    if enabled and not text:
        text = str(kwargs.get("handle") or "").strip()
    return {
        "enabled": bool(enabled) and bool(text or kwargs.get("watermark_logo")),
        "text": text,
        "position": str(kwargs.get("watermark_position") or default_position),
        "opacity": float(kwargs.get("watermark_opacity") or 0.5),
        "logo": kwargs.get("watermark_logo"),
    }


# Wave 20: template chrome (swipe cue, answer footer, default end
# line, binary options) in the render language — ES/HT cards used to
# carry English chrome over Spanish/Creole copy.
_CHROME = {
    "en": {"swipe": "Swipe \u2192", "answer": "Answer in the comments",
           "follow": "Follow for more.", "this": "This", "that": "That"},
    "es": {"swipe": "Desliza \u2192", "answer": "Responde en los comentarios",
           "follow": "S\u00edgueme para m\u00e1s.", "this": "Esto", "that": "Eso"},
    "ht": {"swipe": "Glise \u2192", "answer": "Reponn nan k\u00f2mant\u00e8 yo",
           "follow": "Swiv mwen pou plis.", "this": "Sa a", "that": "Sa a l\u00e0"},
    "fr": {"swipe": "Glissez \u2192", "answer": "R\u00e9pondez en commentaire",
           "follow": "Suivez-moi pour plus.", "this": "Ceci", "that": "Cela"},
    "pt": {"swipe": "Deslize \u2192", "answer": "Responda nos coment\u00e1rios",
           "follow": "Siga-me para mais.", "this": "Isto", "that": "Isso"},
}


def _chrome(kwargs: dict) -> dict:
    lang = str(kwargs.get("language") or kwargs.get("caption_language")
               or "en").strip().lower().replace("_", "-").split("-")[0]
    return _CHROME.get(lang, _CHROME["en"])


def _finish(img: Image.Image, prompt: str, kwargs: dict, default_position: str = "bottom-right") -> RenderResult:
    wm = _watermark_args(kwargs, default_position)
    if wm["enabled"]:
        draw_watermark(img, wm["text"], position=wm["position"],
                       opacity=wm["opacity"], logo_path=wm["logo"])
    return _to_png(img, prompt)


def _text_height(draw, line: str, font) -> int:
    bbox = text_bbox_mixed(draw, (0, 0), line, font=font)
    return (bbox[3] - bbox[1]) + 8


def _draw_centered(draw, lines: list[str], font, y: int, w: int, fill) -> int:
    for line in lines:
        bbox = text_bbox_mixed(draw, (0, 0), line, font=font)
        x = (w - (bbox[2] - bbox[0])) // 2
        draw_text_mixed(draw, (x, y), line, font=font, fill=fill)
        y += _text_height(draw, line, font)
    return y


def _fit_font(draw, text: str, font_key: str, size: int, max_width: int,
              min_size: int = 24, weight: int | None = None):
    """Largest font at/below ``size`` whose longest wrapped line fits."""
    size = max(min_size, size)
    while size > min_size:
        font = _bundled_font(font_key, size, weight=weight)
        lines = _wrap_text(draw, text, font, max_width)
        if lines and max(text_length_mixed(draw, ln, font=font) for ln in lines) <= max_width:
            return font, lines
        size -= 4
    font = _bundled_font(font_key, min_size, weight=weight)
    return font, _wrap_text(draw, text, font, max_width)


def _fit_block(draw, text: str, font_key: str, size: int, max_width: int,
               max_height: int, min_size: int = 28, weight: int | None = None):
    """Shrink-to-fit: largest font at/below ``size`` whose wrapped lines
    ALL fit ``max_height`` (QA 2026-12-17: fixed sizes + line caps were
    silently truncating long copy mid-sentence on most templates).
    Short copy keeps its design size; only long copy shrinks."""
    size = max(min_size, size)
    while size > min_size:
        font = _bundled_font(font_key, size, weight=weight)
        lines = _wrap_text(draw, text or "", font, max_width)
        if sum(_text_height(draw, ln, font) for ln in lines) <= max_height:
            return font, lines
        size -= 4
    font = _bundled_font(font_key, min_size, weight=weight)
    lines = _wrap_text(draw, text or "", font, max_width)
    # Wave 20 long-text stress: at the readability floor the block
    # used to return every line and callers drew past the canvas /
    # over footers and swipe cues. Truncate visibly ("...") to the
    # box instead — honest, never silent overflow.
    if sum(_text_height(draw, ln, font) for ln in lines) > max_height:
        lines = _truncate_lines(draw, lines, font, max_width,
                                max(1, int(max_height)))
    return font, lines


def _ellipsize(draw, text: str, font, max_width: int) -> str:
    """One line, honestly truncated with "..." to fit ``max_width``."""
    if text_length_mixed(draw, text, font=font) <= max_width:
        return text
    trimmed = text.rstrip()
    while trimmed and text_length_mixed(
            draw, trimmed + "...", font=font) > max_width:
        trimmed = trimmed[:-1].rstrip()
    return (trimmed + "...") if trimmed else "..."


def _truncate_lines(draw, lines: list[str], font, max_width: int,
                    max_height: int) -> list[str]:
    """Keep as many wrapped lines as fit ``max_height``; when copy is
    dropped, the last kept line ends with "..." so the truncation is
    visible rather than silent. At least one line is always kept."""
    kept: list[str] = []
    used = 0
    for line in lines:
        height = _text_height(draw, line, font)
        if kept and used + height > max_height:
            kept[-1] = _ellipsize(draw, kept[-1] + "...", font, max_width)
            return kept
        kept.append(line)
        used += height
    return kept


def _gradient_bar(draw, img_w: int, img_h: int, c1, c2, *, vertical: bool = True,
                  x: int = 0, y: int = 0, w: int = 24, h: int | None = None) -> None:
    """A two-stop gradient bar (DESIGN-SPECS §11 pattern 1)."""
    h = h if h is not None else img_h
    steps = h if vertical else w
    for i in range(max(1, steps)):
        t = i / max(1, steps - 1)
        col = tuple(int(c1[j] + (c2[j] - c1[j]) * t) for j in range(3))
        if vertical:
            draw.line([(x, y + i), (x + w, y + i)], fill=col)
        else:
            draw.line([(x + i, y), (x + i, y + h)], fill=col)


def _compact_count(n) -> str:
    try:
        n = int(n)
    except Exception:
        return str(n)
    if n >= 1_000_000:
        v = f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".")
        return f"{v}M"
    if n >= 1_000:
        v = f"{n / 1_000:.1f}".rstrip("0").rstrip(".")
        return f"{v}K"
    return str(n)


def _clean_attribution(attribution: str | None) -> str:
    """One em-dash, whoever supplied it (Wave 39: "— — Name" shipped
    when the copy already carried its dash)."""
    name = re.sub(r"^[\s\-—–·]+", "", str(attribution or "")).strip()
    return f"— {name}" if name else ""


# --- Wave 39: structure-from-text -------------------------------------------
# The autonomous adapt path passes ONLY draft text (+ style/handle) —
# never options/label/support kwargs. Stat/question/binary therefore
# rendered the whole draft as one block (giant yellow paragraph, no
# option rows, generic This/That) on every autonomous post. Parse the
# structure out of the copy when kwargs do not supply it; explicit
# kwargs always win. Parsers never invent content: no number/options
# in the copy -> the previous whole-text rendering.

_STAT_RE = re.compile(
    r"(?P<num>[$€£]?\s?\d(?:[\d,]*\d)?(?:\.\d+)?"
    r"(?:\s?(?:%|×)|\s?(?:x|k|M|B|million|billion|thousand|"
    r"millones|mil|milyon|milya)\b)?)",
    re.IGNORECASE)


def parse_stat_text(text: str) -> tuple[str, str, str]:
    """(hero, label, support) from draft copy. The first real number
    is the hero; the sentence around it becomes the label, later
    sentences the support. No number -> ("", "", "") and the caller
    keeps whole-text rendering."""
    body = " ".join((text or "").split())
    if not body:
        return "", "", ""
    m = _STAT_RE.search(body)
    if not m:
        return "", "", ""
    hero = m.group("num").strip()
    # A bare year is a date, not a stat hero ("in 2024, ...").
    if re.fullmatch(r"(?:19|20)\d{2}", hero):
        m2 = _STAT_RE.search(body, m.end())
        if not m2:
            return "", "", ""
        m, hero = m2, m2.group("num").strip()
    # Compact a very long grouped number so it never breaks mid-digit
    # ("1,250,000,0 / 00" in the Wave 39 stress sheet).
    digits = re.sub(r"[^\d.]", "", hero)
    if len(hero) > 12 and digits:
        try:
            value = float(digits)
            for div, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
                if value >= div:
                    hero = f"{value / div:.2f}".rstrip("0").rstrip(".") + suffix
                    break
        except ValueError:
            pass
    rest = (body[:m.start()] + " " + body[m.end():]).strip(" .—–-:")
    rest = re.sub(r"\s+", " ", rest)
    if not rest:
        return hero, "", ""
    sentences = re.split(r"(?<=[.!?])\s+", rest)
    label = sentences[0].strip()
    support = " ".join(sentences[1:]).strip()
    # Label reads as a fragment when the number sat mid-sentence;
    # capitalise it so the card does not look broken.
    label = re.sub(r"^(?:of|de)\s+", "", label, flags=re.IGNORECASE)
    # Wave 54: a long first sentence became a bold multi-line label
    # competing with the hero number. Keep the label short; the
    # overflow words lead the support line instead of vanishing.
    words = label.split()
    if len(words) > 9:
        overflow = " ".join(words[9:])
        label = " ".join(words[:9]).rstrip(",;:") + "."
        support = (overflow[:1].upper() + overflow[1:] +
                   (". " + support if support else ".")).strip()
    if label:
        label = label[:1].upper() + label[1:]
    return hero, label, support


_OPTION_LINE = re.compile(
    r"^(?:[A-Da-d][).:]|\d{1,2}[).:]|[-•*])\s*(.+)$")


def parse_question_text(text: str) -> tuple[str, list[str]]:
    """(question, options) from draft copy: newline list, A)/1. markers,
    or an inline "A, B or C?" tail. No list -> (text, [])."""
    raw = (text or "").strip()
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    if len(lines) >= 3:
        options = []
        for ln in lines[1:]:
            m = _OPTION_LINE.match(ln)
            options.append((m.group(1) if m else ln).strip())
        options = [o for o in options if o][:4]
        if len(options) >= 2:
            return lines[0], options
    # Inline markers: "Which wins? A) Sunrise B) Coffee C) Sleep"
    m = re.search(r"^(.*?\?)\s*(?:A[).:]\s*.+)$", raw, re.IGNORECASE | re.DOTALL)
    if m:
        tail = raw[m.start(1) + len(m.group(1)):]
        parts = re.split(r"\b[A-D][).:]\s*", tail)
        options = [p.strip(" .") for p in parts if p.strip(" .")][:4]
        if len(options) >= 2:
            return m.group(1).strip(), options
    return raw, []


_BINARY_PREFIX = re.compile(
    r"^[¿¡]?(?:would you rather|do you prefer|which (?:one )?do you prefer|"
    r"prefieres|qué prefieres|ki(?:sa)? ou prefere)\b[\s:,-]*",
    re.IGNORECASE)


def parse_binary_text(text: str) -> tuple[str, list[str]]:
    """(question, [left, right]) from "X or Y?" copy (EN/ES/HT).
    No or-pair -> (text, []) and the caller keeps This/That."""
    raw = " ".join((text or "").split()).strip()
    body = _BINARY_PREFIX.sub("", raw).strip()
    m = re.match(r"^(.{2,120}?)\s+(?:or|o|oswa|ou byen)\s+(.{2,120}?)\??$",
                 body, re.IGNORECASE)
    if not m:
        return raw, []
    left, right = m.group(1).strip(" .?,"), m.group(2).strip(" .?,")
    # A full sentence with an incidental "or" is not a binary choice.
    # Wave 54: the old 9-word cap rejected real long options
    # ("building quietly for six months with no audience at all or
    # posting every day in public while you learn?") and the card
    # fell back to generic This/That. The option boxes shrink to
    # fit, so allow 16 words a side — but a long copy only parses
    # when it is shaped like a question (ends "?" or a would-you-
    # rather prefix was stripped), never a stray "or" in prose.
    if len(left.split()) > 16 or len(right.split()) > 16:
        return raw, []
    if (len(body.split()) > 14 and not raw.endswith("?")
            and body == raw):
        return raw, []
    cap = lambda s: s[:1].upper() + s[1:]  # noqa: E731
    return raw, [cap(left), cap(right)]


def split_heading_body(text: str) -> tuple[str, str]:
    """(heading, body) from one block of slide copy (Wave 54).

    Autonomous/manual carousel copy often arrives as a paragraph, not
    heading+body. Rendering the whole paragraph as the bold heading
    and synthesising an echo body ("Most people rush past this, but
    habit 1: make the bed...") made every slide read duplicated.
    First sentence (or first clause when it is long) is the heading;
    the rest is the real body. One short sentence stays heading-only
    so the caller can synthesise a body for a true stub."""
    body = " ".join((text or "").split()).strip()
    if not body:
        return "", ""
    sentences = re.split(r"(?<=[.!?])\s+", body)
    if len(sentences) >= 2 and len(sentences[0]) <= 110:
        return sentences[0].strip(), " ".join(sentences[1:]).strip()
    # One long sentence: split at the first clause boundary that
    # leaves a substantive remainder.
    m = re.match(r"^(.{20,90}?)(?:,|;| — | – )\s+(.{40,})$", body)
    if m:
        return m.group(1).strip(), (m.group(2).strip()[:1].upper()
                                    + m.group(2).strip()[1:])
    return body, ""


# ---------------------------------------------------------------------------
# Phase 2 originals (kept, with colour params + the §9 X-card fix)
# ---------------------------------------------------------------------------

def render_quote_template(*, text: str, attribution: str | None = None, size=(1080, 1080), **kwargs) -> RenderResult:
    """Big serif quote, centred, dark card + emerald quote mark."""
    st = _style(kwargs, "quote")
    w, h = size
    img = Image.new("RGB", (w, h), st["background"])
    draw = ImageDraw.Draw(img)
    pad = max(60, w // 12)
    draw_text_mixed(draw, (pad, pad // 2), "\u201c", font=_bundled_font("serif", max(140, w // 6)), fill=st["accent"])
    reserve = 110 if attribution else 40
    quote_font, lines = _fit_block(draw, text or "", "serif", max(64, w // 13),
                                   w - 2 * pad, h - 2 * pad - reserve,
                                   min_size=34, weight=700)
    y = h // 2 - sum(_text_height(draw, ln, quote_font) for ln in lines) // 2
    for line in lines:
        bbox = text_bbox_mixed(draw, (0, 0), line, font=quote_font)
        x = (w - (bbox[2] - bbox[0])) // 2
        draw_text_mixed(draw, (x, y), line, font=quote_font, fill=st["text"])
        y += _text_height(draw, line, quote_font)
    if attribution:
        attr_font = _bundled_font("sans", max(26, w // 36))
        y += 30
        draw_text_mixed(draw, (pad, y), _ellipsize(draw, strip_unsupported_glyphs(_clean_attribution(attribution), attr_font), attr_font, w - 2 * pad), font=attr_font, fill=st["accent"])
    return _finish(img, f"quote template: {text[:120]}", kwargs, default_position="bottom-center")


def _render_x_post_image(*, text: str, display_name: str = "Influencer", handle: str = "@influencer",
                         size=(1200, 675), light: bool = False, **kwargs) -> Image.Image:
    """X screenshot card (DESIGN-SPECS §9). Fixed sizes at 1200 wide:
    name 30–34 px (was 24 px — below spec), handle/time 26–28 px,
    body 28–36 px, avatar 72–96 px. Light/dark variants share the layout."""
    st = _style(kwargs, "x_post_light" if light else "x_post")
    bg = st["background"] if light else (0, 0, 0)
    fg = st["text"]
    secondary = X_GREY if light else X_GREY_DARK
    w, h = size
    scale = w / 1200.0
    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)
    pad = max(48, int(60 * scale))
    r = max(36, int(40 * scale))  # avatar radius → 72–96 px diameter at 1200
    draw.ellipse([pad, pad, pad + 2 * r, pad + 2 * r], fill=st["accent"])
    display_name = strip_unsupported_glyphs(display_name) or "Influencer"
    handle = strip_unsupported_glyphs(handle) or "@influencer"
    initial = (display_name.strip()[:1] or "?").upper()
    f_init = _bundled_font("sans", max(28, int(32 * scale)), weight=700)
    ib = text_bbox_mixed(draw, (0, 0), initial, font=f_init)
    draw_text_mixed(draw, (pad + r - (ib[2] - ib[0]) // 2, pad + r - (ib[3] - ib[1]) // 2 - ib[1]),
              initial, font=f_init, fill=WHITE)
    name_font = _bundled_font("sans", max(30, int(32 * scale)), weight=700)  # §9: 30–34 px
    handle_font = _bundled_font("sans", max(26, int(27 * scale)))            # §9: 26–28 px
    tx = pad + 2 * r + 16
    draw_text_mixed(draw, (tx, pad + 4),
                    _ellipsize(draw, display_name, name_font, w - pad - tx),
                    font=name_font, fill=fg)
    draw_text_mixed(draw, (tx, pad + int(38 * scale)),
                    _ellipsize(draw, handle, handle_font, w - pad - tx),
                    font=handle_font, fill=secondary)
    y = pad + 2 * r + 24
    # Floor, not shrink-below-readable: at the floor, overflow copy is
    # truncated with a visible ellipsis (reserve the engagement row).
    body_floor = max(X_POST_BODY_MIN_FONT, int(X_POST_BODY_MIN_FONT * scale))
    body_max_h = h - y - pad - (56 if kwargs.get("engagement") else 20)
    # Wave 39: short copy sat tiny at the top of a mostly-empty card.
    # Start larger (the fit still shrinks long copy to the floor) and
    # centre the block in the space under the header.
    body_font, lines = _fit_block(draw, text or "", "sans", max(34, int(46 * scale)),
                                  w - 2 * pad, body_max_h, min_size=body_floor)
    lines = _truncate_lines(draw, lines, body_font, w - 2 * pad, body_max_h)
    _block_h = sum(_text_height(draw, ln, body_font) for ln in lines)
    if not kwargs.get("engagement"):
        y = y + max(0, (body_max_h - _block_h) // 2)
    for line in lines:
        draw_text_mixed(draw, (pad, y), line, font=body_font, fill=fg)
        y += _text_height(draw, line, body_font)
    engagement = kwargs.get("engagement") or {}
    if engagement:
        eng_font = _bundled_font("sans", max(24, int(26 * scale)))
        parts = []
        for label, key in (("Replies", "replies"), ("Reposts", "reposts"), ("Likes", "likes")):
            if key in engagement:
                parts.append(f"{label} {_compact_count(engagement[key])}")
        if parts:
            draw_text_mixed(draw, (pad, h - pad - 10), "   ".join(parts), font=eng_font, fill=secondary)
    return img


def render_x_post_template(*, text: str, display_name: str = "Influencer", handle: str = "@influencer",
                           size=(1200, 675), **kwargs) -> RenderResult:
    img = _render_x_post_image(text=text, display_name=display_name, handle=handle, size=size, **kwargs)
    return _finish(img, f"x_post template: {text[:120]}", kwargs)


def render_bold_type_template(*, text: str, accent: Tuple[int, int, int] = BRASS, size=(1080, 1080), **kwargs) -> RenderResult:
    """Huge bold sans type on a solid accent background."""
    st = _style(kwargs, "bold_type")
    bg = parse_color(kwargs.get("background"), st["background"])
    if "accent" not in kwargs and accent != BRASS:
        bg = accent
    w, h = size
    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)
    pad = max(60, w // 12)
    font, lines = _fit_block(draw, (text or "").upper(), "grotesque_black",
                             max(96, w // 9), w - 2 * pad, h - 2 * pad,
                             min_size=40)
    y = h // 2 - sum(_text_height(draw, ln, font) for ln in lines) // 2
    for line in lines:
        draw_text_mixed(draw, (pad, y), line, font=font, fill=st["text"])
        y += _text_height(draw, line, font)
    return _finish(img, f"bold_type template: {text[:120]}", kwargs)


def render_minimal_template(*, text: str, size=(1080, 1080), template_id: str = "minimal", **kwargs) -> RenderResult:
    """Small centred serif text on a light background, lots of air."""
    st = _style(kwargs, template_id)
    w, h = size
    img = Image.new("RGB", (w, h), st["background"])
    draw = ImageDraw.Draw(img)
    pad = max(80, w // 10)
    font, lines = _fit_block(draw, text or "", "serif", max(44, w // 22),
                              w - 2 * pad, h - 2 * pad - 90,
                              min_size=30, weight=600)
    y = h // 2 - sum(_text_height(draw, ln, font) for ln in lines) // 2
    y = _draw_centered(draw, lines, font, y, w, st["text"])
    rule = 120
    draw.rectangle([(w - rule) // 2, y + 40, (w + rule) // 2, y + 44], fill=st["accent"])
    return _finish(img, f"{template_id} template: {text[:120]}", kwargs, default_position="bottom-center")


def render_story_template(*, text: str, handle: str = "@influencer", size=(1080, 1920), **kwargs) -> RenderResult:
    """Vertical 9:16 story card: big centred text, handle footer inside the
    §8 safe zone (250 px top / 340 px bottom reserved)."""
    st = _style(kwargs, "story_9_16")
    w, h = size
    img = Image.new("RGB", (w, h), st["background"])
    draw = ImageDraw.Draw(img)
    pad = max(60, w // 12)
    draw.rectangle([0, 0, w, 12], fill=st["accent"])
    # Safe zone §8: 250 top / 340 bottom reserved; shrink, never truncate.
    font, lines = _fit_block(draw, text or "", "serif", max(72, w // 12),
                             w - 2 * pad, h - 260 - 450, min_size=36, weight=700)
    total_h = sum(_text_height(draw, ln, font) for ln in lines)
    # Never let the block reach the handle footer at h-380.
    y = min(max(260, h // 2 - total_h // 2), h - 450 - total_h)
    y = _draw_centered(draw, lines, font, y, w, st["text"])
    footer_font = _bundled_font("sans", max(28, w // 34))
    handle = _ellipsize(draw, strip_unsupported_glyphs(handle, footer_font),
                        footer_font, w - 2 * pad)
    fb = text_bbox_mixed(draw, (0, 0), handle, font=footer_font)
    draw_text_mixed(draw, ((w - (fb[2] - fb[0])) // 2, h - 380), handle, font=footer_font, fill=st["accent"])
    return _finish(img, f"story_9_16 template: {text[:120]}", kwargs, default_position="bottom-center")


# ---------------------------------------------------------------------------
# New templates
# ---------------------------------------------------------------------------

def render_serif_quote_template(*, text: str, attribution: str | None = None, size=(1080, 1080),
                                template_id: str = "serif_quote", **kwargs) -> RenderResult:
    """Classic quote card (§11 pattern 4): giant accent quote mark, centred
    serif quote 70–90 px, rule, bold author, handle bottom-centre."""
    st = _style(kwargs, template_id)
    w, h = size
    img = Image.new("RGB", (w, h), st["background"])
    draw = ImageDraw.Draw(img)
    pad = max(60, w // 12)
    mark_font = _bundled_font("serif", max(120, w // 7), weight=700)
    draw_text_mixed(draw, (pad, pad // 3), "\u201c", font=mark_font, fill=st["accent"])
    reserve = 120 if attribution else 40
    font, lines = _fit_block(draw, text or "", "serif2", max(70, w // 13),
                             w - 2 * pad, h - 2 * pad - reserve,
                             min_size=34, weight=600)
    y = h // 2 - sum(_text_height(draw, ln, font) for ln in lines) // 2
    y = _draw_centered(draw, lines, font, y, w, st["text"])
    if attribution:
        attr_font = _bundled_font("sans", max(32, w // 30), weight=700)
        y += 36
        y = _draw_centered(draw, [_ellipsize(draw, strip_unsupported_glyphs(_clean_attribution(attribution), attr_font), attr_font, w - 2 * pad)], attr_font, y, w, st["text"])
    return _finish(img, f"{template_id} template: {text[:120]}", kwargs, default_position="bottom-center")


def render_gradient_bar_template(*, text: str, size=(1080, 1080), template_id: str = "gradient_bar", **kwargs) -> RenderResult:
    """Pattern 1: solid background + vertical gradient bar on the left edge
    (16–32 px wide), headline 64–80 px, body 36–40 px."""
    st = _style(kwargs, template_id)
    w, h = size
    img = Image.new("RGB", (w, h), st["background"])
    draw = ImageDraw.Draw(img)
    pad = max(60, w // 12)
    bar_w = max(16, w // 40)
    c2 = parse_color(kwargs.get("accent2"), BRASS)
    _gradient_bar(draw, w, h, st["accent"], c2, vertical=True, x=0, y=0, w=bar_w, h=h)
    sub = kwargs.get("subtext") or kwargs.get("body")
    avail_w = w - pad - bar_w - 40
    body_font, body_lines = (None, [])
    if sub:
        body_font, body_lines = _fit_block(draw, sub, "sans", max(36, w // 28),
                                           avail_w, h // 3, min_size=28)
    body_h = sum(_text_height(draw, ln, body_font) for ln in body_lines) + (24 if body_lines else 0)
    head_font, lines = _fit_block(draw, text or "", "grotesque_black",
                                  max(64, w // 15), avail_w,
                                  h - 2 * pad - body_h, min_size=36)
    total_h = sum(_text_height(draw, ln, head_font) for ln in lines) + body_h
    y = h // 2 - total_h // 2
    for line in lines:
        draw_text_mixed(draw, (pad + bar_w, y), line, font=head_font, fill=st["text"])
        y += _text_height(draw, line, head_font)
    if body_lines:
        y += 24
        for line in body_lines:
            draw_text_mixed(draw, (pad + bar_w, y), line, font=body_font, fill=st["text"])
            y += _text_height(draw, line, body_font)
    return _finish(img, f"{template_id} template: {text[:120]}", kwargs)


def render_gradient_top_bar_template(*, text: str, size=(1080, 1080), **kwargs) -> RenderResult:
    """Pattern 1 top-bar variant: full-width gradient bar across the top."""
    st = _style(kwargs, "gradient_top_bar")
    w, h = size
    img = Image.new("RGB", (w, h), st["background"])
    draw = ImageDraw.Draw(img)
    pad = max(60, w // 12)
    c2 = parse_color(kwargs.get("accent2"), EMERALD)
    _gradient_bar(draw, w, h, st["accent"], c2, vertical=False, x=0, y=0, w=w, h=max(12, h // 90))
    sub = kwargs.get("subtext") or kwargs.get("body")
    body_font, body_lines = (None, [])
    if sub:
        body_font, body_lines = _fit_block(draw, sub, "sans", max(36, w // 28),
                                           w - 2 * pad, h // 3, min_size=28)
    body_h = sum(_text_height(draw, ln, body_font) for ln in body_lines) + (24 if body_lines else 0)
    head_font, lines = _fit_block(draw, text or "", "grotesque_black",
                                  max(64, w // 15), w - 2 * pad,
                                  h - 2 * pad - body_h, min_size=36)
    total_h = sum(_text_height(draw, ln, head_font) for ln in lines) + body_h
    y = h // 2 - total_h // 2
    for line in lines:
        draw_text_mixed(draw, (pad, y), line, font=head_font, fill=st["text"])
        y += _text_height(draw, line, head_font)
    if body_lines:
        y += 24
        for line in body_lines:
            draw_text_mixed(draw, (pad, y), line, font=body_font, fill=st["text"])
            y += _text_height(draw, line, body_font)
    return _finish(img, "gradient_top_bar template: " + text[:120], kwargs)


def render_stat_card_template(*, text: str, size=(1080, 1080), **kwargs) -> RenderResult:
    """Pattern 2: one enormous number (120–200 px), label, support line,
    source line. ``text`` IS the number; label/support/source are kwargs.
    The number must be true and sourced — render the source line whenever
    one is supplied (§11 pattern 2 guardrail)."""
    st = _style(kwargs, "stat_card")
    w, h = size
    img = Image.new("RGB", (w, h), st["background"])
    draw = ImageDraw.Draw(img)
    pad = max(60, w // 12)
    label = str(kwargs.get("label") or "")
    support = str(kwargs.get("support") or kwargs.get("body") or "")
    if not label and not support:
        # Wave 39: autonomous copy is a sentence, not a bare number.
        _hero, _label, _support = parse_stat_text(text or "")
        if _hero:
            text, label, support = _hero, _label, _support
    source = str(kwargs.get("source") or "")
    source_font = _bundled_font("sans", max(24, w // 42))
    # Shrink-to-fit BOTH dimensions: a short stat ("87%") keeps the
    # enormous display size, but long copy routed here (autonomous
    # quote text is not always a number) must shrink instead of
    # clipping off the bottom (QA round 3: text ran past the canvas).
    reserve = (h // 5 if label else 0) + (h // 3 if support else 0) \
        + (56 if source else 0) + 28
    num_font, num_lines = _fit_block(
        draw, text or "", "grotesque_black", max(160, w // 6),
        w - 2 * pad, max(120, h - 2 * pad - reserve), min_size=40)
    # Label/support wrap fully and shrink to fit — never 2-line truncated.
    blocks = [(num_lines, num_font, st["accent"])]
    if label:
        lf, ll = _fit_block(draw, label, "sans", max(36, w // 27),
                            w - 2 * pad, h // 5, min_size=28, weight=700)
        blocks.append((ll, lf, st["text"]))
    if support:
        sf, sl = _fit_block(draw, support, "sans", max(32, w // 30),
                            w - 2 * pad, h // 3, min_size=26)
        blocks.append((sl, sf, st["text"]))
    def _block_h(lines, f, first: bool) -> int:
        if first:  # display face glyphs extend below bbox; use font size
            return int(f.size * 1.08) * max(1, len(lines))
        return sum(_text_height(draw, ln, f) for ln in lines)
    total_h = sum(_block_h(l, f, i == 0) for i, (l, f, _) in enumerate(blocks)) + 28 * (len(blocks) - 1)
    y = max(pad, h // 2 - total_h // 2)
    for i, (lines, f, fill) in enumerate(blocks):
        for line in lines:
            bbox = text_bbox_mixed(draw, (0, 0), line, font=f)
            draw_text_mixed(draw, ((w - (bbox[2] - bbox[0])) // 2, y), line, font=f, fill=fill)
            y += _text_height(draw, line, f)
        y += 28 if i == 0 else 20
    source = _ellipsize(draw, strip_unsupported_glyphs(source, source_font),
                        source_font, w - 2 * pad)
    if source:
        sb = text_bbox_mixed(draw, (0, 0), source, font=source_font)
        draw_text_mixed(draw, ((w - (sb[2] - sb[0])) // 2, h - pad - 20), source, font=source_font, fill=MUTED)
    return _finish(img, f"stat_card template: {text[:120]}", kwargs)


def render_question_template(*, text: str, size=(1080, 1080), template_id: str = "question_card", **kwargs) -> RenderResult:
    """Pattern 3: question headline (64–80 px) + 2–4 answer rows with
    letter chips; 'Answer in the comments' footer."""
    st = _style(kwargs, template_id)
    w, h = size
    img = Image.new("RGB", (w, h), st["background"])
    draw = ImageDraw.Draw(img)
    pad = max(60, w // 12)
    options = [str(o) for o in (kwargs.get("options") or kwargs.get("choices") or []) if str(o).strip()][:4]
    if not options:
        text, options = parse_question_text(text or "")
    q_font, q_lines = _fit_block(draw, text or "", "grotesque_black",
                                 max(64, w // 15), w - 2 * pad,
                                 h - 2 * pad - len(options) * (max(72, w // 12) + 18) - 140,
                                 min_size=36)
    y = pad + 40
    for line in q_lines:
        draw_text_mixed(draw, (pad, y), line, font=q_font, fill=st["text"])
        y += _text_height(draw, line, q_font)
    y += 40
    # Wave 20: long question + 4 options ran off the canvas over the
    # footer. Keep only rows that fit above the footer reserve.
    _row_h = max(72, w // 12)
    _avail_rows = max(0, (h - pad - 70 - y) // (_row_h + 18))
    options = options[:_avail_rows]
    opt_font = _bundled_font("sans", max(32, w // 30))
    chip_font = _bundled_font("sans", max(28, w // 36), weight=700)
    for idx, opt in enumerate(options):
        row_h = max(72, w // 12)
        draw.rounded_rectangle([pad, y, w - pad, y + row_h], radius=18,
                               fill=(255, 255, 255) if st["background"] != WHITE else BONE,
                               outline=st["accent"], width=2)
        cx, cy = pad + 28, y + row_h // 2
        draw.ellipse([cx, cy - 22, cx + 44, cy + 22], fill=st["accent"])
        letter = "ABCD"[idx]
        lb = text_bbox_mixed(draw, (0, 0), letter, font=chip_font)
        draw_text_mixed(draw, (cx + 22 - (lb[2] - lb[0]) // 2, cy - (lb[3] - lb[1]) // 2 - lb[1]),
                  letter, font=chip_font, fill=WHITE)
        of, olines = _fit_block(draw, opt, "sans", opt_font.size,
                                w - 2 * pad - 120, row_h - 12, min_size=24)
        oy = y + (row_h - sum(_text_height(draw, ln, of) for ln in olines)) // 2
        for ln in olines:
            draw_text_mixed(draw, (pad + 92, oy), ln, font=of, fill=st["text"])
            oy += _text_height(draw, ln, of)
        y += row_h + 18
    footer_font = _bundled_font("sans", max(28, w // 36))
    draw_text_mixed(draw, (pad, h - pad - 10), _chrome(kwargs)["answer"], font=footer_font, fill=MUTED)
    return _finish(img, f"{template_id} template: {text[:120]}", kwargs)


def render_question_binary_template(*, text: str, size=(1080, 1080), **kwargs) -> RenderResult:
    """Pattern 3 binary variant: two halves, two colours, question on top."""
    st = _style(kwargs, "question_binary")
    w, h = size
    img = Image.new("RGB", (w, h), st["background"])
    draw = ImageDraw.Draw(img)
    pad = max(60, w // 12)
    options = [str(o) for o in (kwargs.get("options") or kwargs.get("choices") or []) if str(o).strip()][:2]
    if len(options) < 2:
        _q, _parsed = parse_binary_text(text or "")
        if _parsed:
            options = _parsed
    while len(options) < 2:
        options.append(_chrome(kwargs)["this"] if len(options) == 0 else _chrome(kwargs)["that"])
    q_font, q_lines = _fit_block(draw, text or "", "grotesque_black",
                                 max(64, w // 15), w - 2 * pad, h // 4,
                                 min_size=36)
    y = pad + 40
    for line in q_lines:
        bbox = text_bbox_mixed(draw, (0, 0), line, font=q_font)
        draw_text_mixed(draw, ((w - (bbox[2] - bbox[0])) // 2, y), line, font=q_font, fill=st["text"])
        y += _text_height(draw, line, q_font)
    half_h = (h - y - pad - 80) // 2
    opt_font = _bundled_font("grotesque_black", max(48, w // 20))
    colours = [st["accent"], parse_color(kwargs.get("accent2"), BRASS)]
    for i, (opt, col) in enumerate(zip(options, colours)):
        top = y + 40 + i * (half_h + 16)
        draw.rounded_rectangle([pad, top, w - pad, top + half_h], radius=20, fill=col)
        of, lines = _fit_block(draw, opt, "grotesque_black", opt_font.size,
                               w - 2 * pad - 40, half_h - 24, min_size=30)
        ly = top + half_h // 2 - sum(_text_height(draw, ln, of) for ln in lines) // 2
        for line in lines:
            bbox = text_bbox_mixed(draw, (0, 0), line, font=of)
            fg = INK if contrast_ratio(INK, col) >= contrast_ratio(WHITE, col) else WHITE
            draw_text_mixed(draw, ((w - (bbox[2] - bbox[0])) // 2, ly), line, font=of, fill=fg)
            ly += _text_height(draw, line, of)
    footer_font = _bundled_font("sans", max(28, w // 36))
    fb = text_bbox_mixed(draw, (0, 0), _chrome(kwargs)["answer"], font=footer_font)
    draw_text_mixed(draw, ((w - (fb[2] - fb[0])) // 2, h - pad - 10), _chrome(kwargs)["answer"],
              font=footer_font, fill=MUTED)
    return _finish(img, f"question_binary template: {text[:120]}", kwargs)


def render_carousel_cover_template(*, text: str, size=(1080, 1350), **kwargs) -> RenderResult:
    """Carousel slide 1 (§7): the hook — short headline, swipe cue, count."""
    st = _style(kwargs, "carousel_cover")
    w, h = size
    img = Image.new("RGB", (w, h), st["background"])
    draw = ImageDraw.Draw(img)
    pad = max(60, w // 12)
    total = int(kwargs.get("total_slides") or kwargs.get("total") or 7)
    # Body is real content (QA 2026-12-17): cover used to DROP it, so a
    # slide with copy still rendered title-only. Accept body kwarg or
    # "heading\n\nbody" text (the adapt/graph path passes the latter).
    heading, body = text or "", str(kwargs.get("body") or kwargs.get("subtext") or "")
    if not body and "\n\n" in heading:
        heading, body = heading.split("\n\n", 1)
    body_font, body_lines = (None, [])
    if body.strip():
        body_font, body_lines = _fit_block(draw, body, "sans", max(38, w // 26),
                                           w - 2 * pad, h // 4, min_size=30)
    body_h = sum(_text_height(draw, ln, body_font) for ln in body_lines) + (32 if body_lines else 0)
    head_font, lines = _fit_block(draw, heading, "grotesque_black",
                                  max(72, w // 13), w - 2 * pad,
                                  h - 2 * pad - 160 - body_h, min_size=44)
    total_h = sum(_text_height(draw, ln, head_font) for ln in lines) + body_h
    y = h // 2 - total_h // 2
    for line in lines:
        draw_text_mixed(draw, (pad, y), line, font=head_font, fill=st["text"])
        y += _text_height(draw, line, head_font)
    if body_lines:
        y += 32
        for line in body_lines:
            draw_text_mixed(draw, (pad, y), line, font=body_font, fill=st["text"])
            y += _text_height(draw, line, body_font)
    cue_font = _bundled_font("sans", max(28, w // 36), weight=700)
    draw_text_mixed(draw, (pad, h - pad - 60), _chrome(kwargs)["swipe"], font=cue_font, fill=st["accent"])
    count_font = _bundled_font("sans", max(28, w // 36))
    count = f"1/{total}"
    cb = text_bbox_mixed(draw, (0, 0), count, font=count_font)
    draw_text_mixed(draw, (w - pad - (cb[2] - cb[0]), h - pad - 60), count, font=count_font, fill=MUTED)
    # progress bar
    draw.rectangle([pad, h - pad - 110, w - pad, h - pad - 104], fill=(60, 60, 60))
    draw.rectangle([pad, h - pad - 110, pad + (w - 2 * pad) // total, h - pad - 104], fill=st["accent"])
    return _finish(img, f"carousel_cover template: {text[:120]}", kwargs)


def render_carousel_body_template(*, text: str, size=(1080, 1350), **kwargs) -> RenderResult:
    """Carousel body slide (§7): one idea — heading + 1–2 sentences, number
    in the same bottom-left spot on every slide. ``text`` is the heading;
    ``body`` (or text after a blank line) is the copy."""
    st = _style(kwargs, "carousel_body")
    w, h = size
    img = Image.new("RGB", (w, h), st["background"])
    draw = ImageDraw.Draw(img)
    pad = max(60, w // 12)
    heading, body = text or "", str(kwargs.get("body") or "")
    if not body and "\n\n" in (text or ""):
        heading, body = (text or "").split("\n\n", 1)
    if not body.strip():
        # Wave 54: paragraph copy with no blank line rendered as one
        # giant bold heading (no heading/body hierarchy at all).
        heading, body = split_heading_body(heading)
    # Heading + body fitted as one block and vertically centred in the
    # slide (was top-anchored with a 6-line cap: title-only look + huge
    # empty bottom). Body is larger (44px at 1080) for phone reading.
    body_font, body_lines = (None, [])
    if body.strip():
        body_font, body_lines = _fit_block(draw, body, "sans", max(44, w // 24),
                                           w - 2 * pad, h // 2, min_size=32)
    body_h = sum(_text_height(draw, ln, body_font) for ln in body_lines) + (36 if body_lines else 0)
    head_font, head_lines = _fit_block(draw, heading, "grotesque_black",
                                       max(64, w // 16), w - 2 * pad,
                                       h - 2 * pad - 120 - body_h, min_size=40)
    total_h = sum(_text_height(draw, ln, head_font) for ln in head_lines) + body_h
    y = max(pad + 40, (h - total_h) // 2)
    for line in head_lines:
        draw_text_mixed(draw, (pad, y), line, font=head_font, fill=st["text"])
        y += _text_height(draw, line, head_font)
    if body_lines:
        y += 36
        # Accent rule between heading and body.
        draw.rectangle([pad, y - 18, pad + 72, y - 12], fill=st["accent"])
        for line in body_lines:
            draw_text_mixed(draw, (pad, y), line, font=body_font, fill=st["text"])
            y += _text_height(draw, line, body_font)
    num = int(kwargs.get("slide_number") or 2)
    total = int(kwargs.get("total_slides") or kwargs.get("total") or 7)
    num_font = _bundled_font("sans", max(26, w // 38))
    draw_text_mixed(draw, (pad, h - pad - 40), f"{num}/{total}", font=num_font, fill=MUTED)
    return _finish(img, f"carousel_body template: {text[:120]}", kwargs)


def render_carousel_end_template(*, text: str, size=(1080, 1350), **kwargs) -> RenderResult:
    """Carousel last slide (§7): one clear ask. ``text`` is the CTA."""
    st = _style(kwargs, "carousel_end")
    w, h = size
    img = Image.new("RGB", (w, h), st["background"])
    draw = ImageDraw.Draw(img)
    pad = max(60, w // 12)
    # End body is content too: subtext kwarg, body kwarg, or the part
    # after a blank line in text. An explicit empty subtext (the old
    # "exactly one ask" guard) must not erase a real body.
    heading, body = text or "", str(kwargs.get("body") or "")
    if "\n\n" in heading:
        heading, text_body = heading.split("\n\n", 1)
        body = body or text_body
    sub = str(kwargs.get("subtext") or "") or body
    if "subtext" not in kwargs and not sub:
        sub = _chrome(kwargs)["follow"]
    sub_font, sub_lines = (None, [])
    if sub.strip():
        sub_font, sub_lines = _fit_block(draw, sub, "sans", max(38, w // 26),
                                         w - 2 * pad, h // 4, min_size=30)
    sub_h = sum(_text_height(draw, ln, sub_font) for ln in sub_lines) + (36 if sub_lines else 0)
    head_font, lines = _fit_block(draw, heading, "grotesque_black",
                                  max(72, w // 13), w - 2 * pad,
                                  h - 2 * pad - sub_h, min_size=44)
    total_h = sum(_text_height(draw, ln, head_font) for ln in lines) + sub_h
    y = h // 2 - total_h // 2
    for line in lines:
        bbox = text_bbox_mixed(draw, (0, 0), line, font=head_font)
        draw_text_mixed(draw, ((w - (bbox[2] - bbox[0])) // 2, y), line, font=head_font, fill=st["text"])
        y += _text_height(draw, line, head_font)
    if sub_lines:
        y += 36
        for line in sub_lines:
            sb = text_bbox_mixed(draw, (0, 0), line, font=sub_font)
            draw_text_mixed(draw, ((w - (sb[2] - sb[0])) // 2, y), line, font=sub_font, fill=st["accent"])
            y += _text_height(draw, line, sub_font)
    return _finish(img, f"carousel_end template: {text[:120]}", kwargs, default_position="bottom-center")


def render_mono_type_template(*, text: str, size=(1080, 1080), **kwargs) -> RenderResult:
    """Typewriter mono card: left-aligned IBM Plex Mono, accent cursor block."""
    st = _style(kwargs, "mono_type")
    w, h = size
    img = Image.new("RGB", (w, h), st["background"])
    draw = ImageDraw.Draw(img)
    pad = max(60, w // 12)
    font, lines = _fit_block(draw, text or "", "mono", max(40, w // 24),
                             w - 2 * pad, h - 2 * pad, min_size=28)
    y = h // 2 - sum(_text_height(draw, ln, font) for ln in lines) // 2
    for line in lines:
        draw_text_mixed(draw, (pad, y), line, font=font, fill=st["text"])
        y += _text_height(draw, line, font)
    # cursor block after the last line
    last = lines[-1] if lines else ""
    cx = pad + int(text_length_mixed(draw, last, font=font)) + 8
    draw.rectangle([cx, y - _text_height(draw, last or "M", font) + 6, cx + 22, y - 6], fill=st["accent"])
    return _finish(img, f"mono_type template: {text[:120]}", kwargs)


def render_story_headline_template(*, text: str, size=(1080, 1920), **kwargs) -> RenderResult:
    """Story headline (§8): headline in the top third of the safe zone
    (250–830 px), support line mid-canvas, handle bottom-centre above the
    340 px reply-bar reserve."""
    st = _style(kwargs, "story_headline")
    w, h = size
    img = Image.new("RGB", (w, h), st["background"])
    draw = ImageDraw.Draw(img)
    pad = max(60, w // 12)
    # Wave 54: multi-sentence copy squeezed into the 520px headline
    # box truncated mid-thought while the support zone sat empty.
    # First sentence is the headline, the rest is the support copy
    # (explicit subtext/body kwargs still win).
    head_text = text or ""
    sub = str(kwargs.get("subtext") or kwargs.get("body") or "")
    if not sub and len(head_text.split()) > 15:
        split_h, split_b = split_heading_body(head_text)
        if split_b:
            head_text, sub = split_h, split_b
    head_font, lines = _fit_block(draw, head_text, "grotesque_black",
                                  max(72, w // 13), w - 2 * pad, 520,
                                  min_size=44)
    y = 300  # inside the safe block, top third
    for line in lines:
        bbox = text_bbox_mixed(draw, (0, 0), line, font=head_font)
        draw_text_mixed(draw, ((w - (bbox[2] - bbox[0])) // 2, y), line, font=head_font, fill=st["text"])
        y += _text_height(draw, line, head_font)
    if sub:
        # Body fits between mid-canvas and the 340px reply-bar reserve.
        body_font, body_lines = _fit_block(draw, sub, "sans", max(40, w // 26),
                                           w - 2 * pad, h - 340 - 900 - 80,
                                           min_size=30)
        y = 900
        for line in body_lines:
            bbox = text_bbox_mixed(draw, (0, 0), line, font=body_font)
            draw_text_mixed(draw, ((w - (bbox[2] - bbox[0])) // 2, y), line, font=body_font, fill=st["text"])
            y += _text_height(draw, line, body_font)
    handle = str(kwargs.get("handle") or "@influencer")
    hf = _bundled_font("sans", max(30, w // 34))
    handle = _ellipsize(draw, strip_unsupported_glyphs(handle, hf), hf,
                        w - 2 * pad)
    hb = text_bbox_mixed(draw, (0, 0), handle, font=hf)
    draw_text_mixed(draw, ((w - (hb[2] - hb[0])) // 2, h - 380), handle, font=hf, fill=st["accent"])
    return _finish(img, f"story_headline template: {text[:120]}", kwargs, default_position="bottom-center")


def render_carousel_full_set(*, slides: list, **kwargs) -> list[RenderResult]:
    """Render a full P2 carousel from slide specs.

    ``slides`` is a list of ``{"role": ..., "heading": ..., "body": ...}``
    dicts (see ``backend/orchestrator/carousel.py:build_carousel``).
    Roles map to templates: ``cover`` -> carousel_cover, ``end`` ->
    carousel_end, every other role (second_hook, stake, body, proof,
    summary) -> carousel_body, so the whole set shares one visual system
    (same palette, same heading/body/page-number positions). The end
    slide renders with no subtext unless the slide spec carries one —
    a keyword CTA end slide must carry exactly one ask, never a second
    "Follow for more." line. Every slide is 1080x1350.
    """
    if not slides:
        raise ValueError("Carousel rendering requires at least one slide")
    total = len(slides)
    results: list[RenderResult] = []
    for i, slide in enumerate(slides, start=1):
        role = str((slide or {}).get("role") or "body")
        heading = str((slide or {}).get("heading") or (slide or {}).get("text") or "")
        body = str((slide or {}).get("body") or "")
        if role == "cover":
            results.append(render_carousel_cover_template(
                text=heading, body=body, total_slides=total, **kwargs))
        elif role == "end":
            end_kwargs = dict(kwargs)
            # Body is the end slide's copy; only an explicit non-empty
            # subtext overrides it. (Old code forced subtext="" and the
            # body was dropped — title-only end slide.)
            subtext = str((slide or {}).get("subtext") or "")
            if subtext:
                end_kwargs["subtext"] = subtext
            results.append(render_carousel_end_template(
                text=heading, body=body, total_slides=total, **end_kwargs))
        else:
            results.append(render_carousel_body_template(
                text=heading, body=body, slide_number=i,
                total_slides=total, **kwargs))
    return results


def render_carousel_set(*, title: str, items: list, cta: str = "Save this for later.",
                        **kwargs) -> list[RenderResult]:
    """Render a whole carousel as a set: cover + one body slide per item +
    end/CTA slide. ``items`` are strings or {"heading":..., "body":...} dicts.
    Every slide shares the palette/watermark kwargs."""
    if not (title or "").strip():
        raise ValueError("Carousel rendering requires a title")
    if not items:
        raise ValueError("Carousel rendering requires at least one body item")
    total = len(items) + 2
    from backend.orchestrator.carousel import body_is_substantive, synthesize_body

    cover_body = str(kwargs.pop("cover_body", "") or
                     f"A practical walkthrough of {title.strip()}, step by step, "
                     "with the key detail on every slide.")
    results = [render_carousel_cover_template(text=title, body=cover_body,
                                              total_slides=total, **kwargs)]
    for i, item in enumerate(items, start=2):
        if isinstance(item, dict):
            heading = str(item.get("heading") or item.get("title") or "")
            body = str(item.get("body") or item.get("text") or "")
        else:
            heading, body = str(item), ""
        if not body_is_substantive(body):
            # Wave 54: a paragraph item carries its own body after
            # the first sentence; only a true stub needs synthesis,
            # and synthesis then echoes a short heading, not the
            # whole paragraph truncated mid-thought.
            split_h, split_b = split_heading_body(heading)
            if split_b:
                heading, body = split_h, split_b
        if not body_is_substantive(body):
            # Heading-only item: formula body, never a title-only slide.
            body = synthesize_body(heading, title, i)
        results.append(render_carousel_body_template(text=heading, body=body,
                                                     slide_number=i, total_slides=total, **kwargs))
    end_kwargs = dict(kwargs)
    end_kwargs.setdefault("body", "Keep these steps handy the next time you "
                                  "sit down to do it, in the same order.")
    results.append(render_carousel_end_template(text=cta, **end_kwargs))
    return results


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------

def render_template(template_id: str, *, text: str, **kwargs) -> RenderResult:
    """Render one of the template-bank templates to PNG bytes.

    Unknown ids raise ValueError (callers surface a clear error, never a
    silent fallback to a different look). ``text`` is required.
    """
    template_id = TEMPLATE_ALIASES.get(str(template_id), str(template_id))
    spec = TEMPLATES.get(template_id)
    if spec is None:
        raise ValueError(
            f"Unknown template {template_id!r}; known templates: {sorted(TEMPLATES)}"
        )
    if not (text or "").strip():
        raise ValueError("Template rendering requires text")
    size = tuple(spec["size"])
    if template_id == "quote":
        kw = dict(kwargs); kw.pop("attribution", None)
        return render_quote_template(text=text, attribution=kwargs.get("attribution"), size=size, **kw)
    if template_id == "x_post":
        kw = dict(kwargs)
        for _k in ("display_name", "handle"):
            kw.pop(_k, None)
        return render_x_post_template(
            text=text,
            display_name=str(kwargs.get("display_name") or "Influencer"),
            handle=str(kwargs.get("handle") or "@influencer"),
            size=size, **kw,
        )
    if template_id == "x_post_light":
        kw = dict(kwargs)
        for _k in ("display_name", "handle"):
            kw.pop(_k, None)
        img = _render_x_post_image(text=text, display_name=str(kwargs.get("display_name") or "Influencer"),
                                   handle=str(kwargs.get("handle") or "@influencer"), size=size, light=True, **kw)
        return _finish(img, f"x_post_light template: {text[:120]}", kwargs)
    if template_id == "x_post_square":
        kw = dict(kwargs)
        for _k in ("display_name", "handle"):
            kw.pop(_k, None)
        img = _render_x_post_image(text=text, display_name=str(kwargs.get("display_name") or "Influencer"),
                                   handle=str(kwargs.get("handle") or "@influencer"), size=size, **kw)
        return _finish(img, f"x_post_square template: {text[:120]}", kwargs)
    if template_id == "bold_type":
        return render_bold_type_template(text=text, size=size, **kwargs)
    if template_id in ("minimal", "minimal_dark", "minimal_white"):
        return render_minimal_template(text=text, size=size, template_id=template_id, **kwargs)
    if template_id in ("serif_quote", "portrait_quote"):
        kw = dict(kwargs); kw.pop("attribution", None)
        return render_serif_quote_template(text=text, attribution=kwargs.get("attribution"),
                                           size=size, template_id=template_id, **kw)
    if template_id == "news_headline":
        return render_headline_card(
            title=kwargs.get("kicker") or "",
            text=text,
            size=size,
            kicker=kwargs.get("kicker"),
            **{k: v for k, v in kwargs.items() if k in ("background", "text_color", "accent",
                                                       "subtext", "body",
                                                       "watermark", "watermark_text", "watermark_enabled",
                                                       "watermark_position", "watermark_opacity", "watermark_logo")},
        )
    if template_id == "story_9_16":
        kw = dict(kwargs); kw.pop("handle", None)
        return render_story_template(
            text=text, handle=str(kwargs.get("handle") or "@influencer"), size=size, **kw
        )
    if template_id == "story_headline":
        return render_story_headline_template(text=text, size=size, **kwargs)
    if template_id == "gradient_bar":
        return render_gradient_bar_template(text=text, size=size, **kwargs)
    if template_id == "gradient_top_bar":
        return render_gradient_top_bar_template(text=text, size=size, **kwargs)
    if template_id == "stat_card":
        return render_stat_card_template(text=text, size=size, **kwargs)
    if template_id == "question_card":
        return render_question_template(text=text, size=size, **kwargs)
    if template_id == "question_binary":
        return render_question_binary_template(text=text, size=size, **kwargs)
    if template_id == "carousel_cover":
        return render_carousel_cover_template(text=text, size=size, **kwargs)
    if template_id == "carousel_body":
        return render_carousel_body_template(text=text, size=size, **kwargs)
    if template_id == "carousel_end":
        return render_carousel_end_template(text=text, size=size, **kwargs)
    if template_id == "mono_type":
        return render_mono_type_template(text=text, size=size, **kwargs)
    raise ValueError(f"Template {template_id!r} has no renderer")


def style_kwargs_for_agent(agent) -> dict:
    """Per-influencer render kwargs from an Agent: palette override +
    watermark (default ON, subtle, bottom-right — DESIGN-SPECS §6b).

    ``agent`` may be any object with the Phase-3 fields (``template_colors``,
    ``watermark_enabled``, ``watermark_text``, ``watermark_position``,
    ``watermark_logo``) or a plain dict with the same keys.
    """
    def _get(key, default=None):
        if isinstance(agent, dict):
            return agent.get(key, default)
        return getattr(agent, key, default)
    colors = dict(_get("template_colors") or {})
    persona = dict(_get("persona") or {})
    handle = (_get("watermark_text") or persona.get("username")
              or f"@{(_get('name') or 'influencer')}")
    kwargs: dict = {
        "language": str(_get("caption_language") or _get("language")
                        or "en"),
        "watermark_enabled": bool(_get("watermark_enabled", True)),
        "watermark_text": str(handle or ""),
        "watermark_position": str(_get("watermark_position") or "bottom-right"),
        "watermark_opacity": 0.5,
    }
    if colors.get("background"):
        kwargs["background"] = colors["background"]
    if colors.get("text") or colors.get("text_color"):
        kwargs["text_color"] = colors.get("text") or colors.get("text_color")
    if colors.get("accent"):
        kwargs["accent"] = colors["accent"]
    logo = _get("watermark_logo")
    if logo:
        # Wave 114: the stored value is user input — only an own-media
        # key may render (legacy rows with a raw local path or another
        # tenant's key silently lose the logo, never leak the file).
        # Bytes are read through the media store so DB/S3-backed logos
        # work too; draw_watermark re-confines string keys as a backstop.
        try:
            from backend.security.media import read_media, validate_watermark_logo
            key = validate_watermark_logo(
                logo, user_id=int(_get("user_id")), agent_id=_get("id"))
            data, _mime = read_media(key)
            if len(data) <= 10 * 1024 * 1024:
                kwargs["watermark_logo"] = data
        except Exception:
            pass
    return kwargs


def render_headline_card(
    *,
    title: str,
    text: str,
    size: Tuple[int, int],
    kicker: str | None = None,
    accent: Tuple[int, int, int] = EMERALD,
    **kwargs,
) -> RenderResult:
    """Big serif headline + subtext, dark card with an accent bar.

    ``title`` is the kicker/eyebrow (e.g. "MARKET UPDATE"), ``text`` is the
    headline. Attribution/footer is the influencer handle, passed as text
    suffix by the caller if wanted.
    """
    st = _style(kwargs, "news_headline")
    if "accent" not in kwargs and accent != EMERALD:
        st["accent"] = accent
    w, h = size
    img = Image.new("RGB", (w, h), st["background"])
    draw = ImageDraw.Draw(img)
    pad = max(40, w // 16)
    # Accent bar top-left.
    draw.rectangle([pad, pad, pad + max(60, w // 12), pad + 10], fill=st["accent"])
    y = pad + 28
    if kicker or title:
        kicker_font = _bundled_font("sans", max(20, w // 42), weight=700)
        kicker_text = strip_unsupported_glyphs((kicker or title or "").upper(), kicker_font)
        for kline in _wrap_text(draw, kicker_text, kicker_font, w - 2 * pad):
            draw_text_mixed(draw, (pad, y), kline, font=kicker_font, fill=st["accent"])
            y += max(30, w // 28)
    # Body/subtext is content: it used to be accepted and never drawn.
    sub = str(kwargs.get("subtext") or kwargs.get("body") or "")
    body_font, body_lines = (None, [])
    if sub.strip():
        body_font, body_lines = _fit_block(draw, sub, "sans", max(36, w // 28),
                                           w - 2 * pad, h // 3, min_size=28)
    body_h = sum(_text_height(draw, ln, body_font) for ln in body_lines) + (36 if body_lines else 0)
    headline_font, lines = _fit_block(draw, text or "", "serif",
                                      max(56, w // 15), w - 2 * pad,
                                      h - y - pad - body_h, min_size=36,
                                      weight=700)
    for line in lines:
        draw_text_mixed(draw, (pad, y), line, font=headline_font, fill=st["text"])
        y += _text_height(draw, line, headline_font)
    if body_lines:
        y += 36
        draw.rectangle([pad, y - 20, pad + 72, y - 14], fill=st["accent"])
        for line in body_lines:
            draw_text_mixed(draw, (pad, y), line, font=body_font, fill=st["text"])
            y += _text_height(draw, line, body_font)
    return _finish(img, f"headline_card: {text[:120]}", kwargs)


def render_list_card(
    *,
    title: str | None,
    items: list[str],
    size: Tuple[int, int],
    accent: Tuple[int, int, int] = BRASS,
) -> RenderResult:
    """Numbered tips list — up to 5 items, each with an accent number circle."""
    w, h = size
    img = Image.new("RGB", (w, h), INK)
    draw = ImageDraw.Draw(img)
    pad = max(40, w // 16)
    y = pad
    if title:
        title_font = _bundled_font("serif", max(40, w // 18), weight=700)
        for line in _wrap_text(draw, title, title_font, w - 2 * pad)[:2]:
            draw_text_mixed(draw, (pad, y), line, font=title_font, fill=BONE)
            bbox = text_bbox_mixed(draw, (0, 0), line, font=title_font)
            y += (bbox[3] - bbox[1]) + 10
        y += 10
    shown = [i for i in (items or []) if str(i).strip()][:5]
    # Shrink item type until every item fits above the bottom pad
    # (long items used to run off the canvas, QA round 7).
    item_size = max(26, w // 34)
    while item_size > 20:
        probe = _bundled_font("sans", item_size)
        need = y
        for item in shown:
            ls = _wrap_text(draw, str(item), probe, w - (pad + 2 * max(22, w // 44) + 20) - pad)
            need += sum((text_bbox_mixed(draw, (0, 0), ln, font=probe)[3]) + 6 for ln in ls) + 14
        if need <= h - pad:
            break
        item_size -= 2
    item_font = _bundled_font("sans", item_size)
    num_font = _bundled_font("sans", max(24, w // 36), weight=700)
    for idx, item in enumerate(shown, start=1):
        r = max(22, w // 44)
        cy = y + r
        draw.ellipse([pad, cy - r, pad + 2 * r, cy + r], fill=accent)
        num = str(idx)
        nb = text_bbox_mixed(draw, (0, 0), num, font=num_font)
        draw_text_mixed(draw, 
            (pad + r - (nb[2] - nb[0]) // 2, cy - (nb[3] - nb[1]) // 2 - nb[1]),
            num,
            font=num_font,
            fill=INK,
        )
        text_x = pad + 2 * r + 20
        lines = _wrap_text(draw, str(item), item_font, w - text_x - pad)
        for line in lines:
            draw_text_mixed(draw, (text_x, y), line, font=item_font, fill=BONE)
            bbox = text_bbox_mixed(draw, (0, 0), line, font=item_font)
            y += (bbox[3] - bbox[1]) + 6
        y += 14
    return _to_png(img, prompt=f"list_card: {title or ''} ({len(shown)} items)")
