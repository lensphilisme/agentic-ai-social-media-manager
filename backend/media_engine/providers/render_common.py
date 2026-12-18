from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

_FONT_DIR = Path(__file__).resolve().parent / "fonts"
# Second font dir: the full template-bank collection (see
# backend/media_engine/fonts/README.md). Searched after providers/fonts/.
_FONT_DIR_BANK = Path(__file__).resolve().parents[1] / "fonts"

FONT_DIRS: list[Path] = [_FONT_DIR, _FONT_DIR_BANK]

_BUNDLED_FONTS = {
    "serif": "PlayfairDisplay.ttf",
    "sans": "Montserrat.ttf",
    "condensed": "Oswald.ttf",
    "hand": "Caveat.ttf",
    # Template-bank additions (backend/media_engine/fonts/).
    "grotesque": "Archivo[wdth,wght].ttf",
    "grotesque_black": "ArchivoBlack-Regular.ttf",
    "inter": "Inter[opsz,wght].ttf",
    "mono": "IBMPlexMono-Regular.ttf",
    "mono_bold": "IBMPlexMono-Bold.ttf",
    "serif2": "SourceSerif4[opsz,wght].ttf",
    "serif_italic": "SourceSerif4-Italic[opsz,wght].ttf",
}


def font_path(key: str) -> Path | None:
    """Local path of a bundled font, or None if it is not on disk.

    Renderers must resolve fonts through this — never a network fetch.
    """
    fname = _BUNDLED_FONTS.get(key)
    if not fname:
        return None
    for d in FONT_DIRS:
        p = d / fname
        if p.exists():
            return p
    return None


def _default_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    # QA 2026-12-17: this used to try Windows font names and fall back to
    # ImageFont.load_default(), which IGNORES size (10px bitmap) — every
    # twitter-card render on Linux had microscopic body text. Use the
    # bundled sans at the requested size.
    path = font_path("inter") or font_path("sans")
    if path is not None:
        try:
            font = ImageFont.truetype(str(path), size=size)
            _apply_weight(font, 400)
            return font
        except Exception:
            pass
    return ImageFont.load_default()


def _default_font_bold(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = font_path("inter") or font_path("sans")
    if path is not None:
        try:
            font = ImageFont.truetype(str(path), size=size)
            _apply_weight(font, 700)
            return font
        except Exception:
            pass
    return ImageFont.load_default()


def _apply_weight(font: ImageFont.FreeTypeFont, weight: int | None) -> None:
    """Set the wght axis of a variable font in place (no-op for static fonts)."""
    if weight is None:
        return
    try:
        axes = font.get_variation_axes()
    except Exception:
        return  # static font (e.g. Archivo Black, IBM Plex Mono) — nothing to set
    values = []
    for ax in axes:
        name = bytes(ax.get("name") or b"").decode("latin-1").lower()
        if "weight" in name or name == "wght":
            values.append(max(int(ax["minimum"]), min(int(ax["maximum"]), int(weight))))
        else:
            values.append(ax["default"])
    try:
        font.set_variation_by_axes(values)
    except Exception:
        pass


def _bundled_font(key: str, size: int, weight: int | None = None) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = font_path(key)
    if path is not None:
        try:
            font = ImageFont.truetype(str(path), size=size)
            # Variable fonts do NOT all default to Regular: Montserrat's
            # default wght axis is 100 (Thin), so an unset weight renders
            # hairline text. Always pin the wght axis — 400 unless asked.
            _apply_weight(font, 400 if weight is None else weight)
            return font
        except Exception:
            pass
    return _default_font(size)


def _bundled_font_bold(key: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    # Variable fonts carry real weights; ask for 700 instead of faking bold.
    return _bundled_font(key, size, weight=700)


# ---------------------------------------------------------------------------
# Colours — per-render parameters (never hardcoded in a template).
# ---------------------------------------------------------------------------

def parse_color(value, default: tuple[int, int, int]) -> tuple[int, int, int]:
    """Accept '#RRGGBB', 'RRGGBB', or an (r, g, b) tuple/list; else default."""
    if value is None:
        return tuple(default)  # type: ignore[return-value]
    if isinstance(value, (tuple, list)) and len(value) == 3:
        try:
            return tuple(int(max(0, min(255, int(c)))) for c in value)  # type: ignore[return-value]
        except Exception:
            return tuple(default)  # type: ignore[return-value]
    if isinstance(value, str):
        h = value.strip().lstrip("#")
        if len(h) == 6 and all(c in "0123456789abcdefABCDEF" for c in h):
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    return tuple(default)  # type: ignore[return-value]


def hex_color(rgb: tuple[int, int, int]) -> str:
    return "#%02X%02X%02X" % (int(rgb[0]), int(rgb[1]), int(rgb[2]))


def _luminance(rgb: tuple[int, int, int]) -> float:
    def chan(c: int) -> float:
        v = c / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (chan(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(fg, bg) -> float:
    """WCAG contrast ratio between two colours (see DESIGN-SPECS.md §5)."""
    fg_rgb = parse_color(fg, (255, 255, 255))
    bg_rgb = parse_color(bg, (0, 0, 0))
    l1, l2 = sorted((_luminance(fg_rgb), _luminance(bg_rgb)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


# ---------------------------------------------------------------------------
# Watermark — DESIGN-SPECS.md §6b.
# Default: bottom-right, 3–5% of width, 40–60% opacity, 2–3% margin;
# bottom-centre for quotes/stories. Applied as a semi-transparent overlay
# so the underlying pixels actually change (tests assert on pixels).
# ---------------------------------------------------------------------------

WATERMARK_POSITIONS = ("bottom-right", "bottom-center", "bottom-left", "top-right", "top-left")


def draw_watermark(
    img: Image.Image,
    text: str,
    *,
    position: str = "bottom-right",
    opacity: float = 0.5,
    size_frac: float = 0.037,
    margin_frac: float = 0.025,
    logo_path: str | Path | None = None,
) -> Image.Image:
    """Draw a handle watermark (and optional logo) onto ``img`` in place.

    ``text`` empty → no-op. ``opacity`` 0–1 (spec: 0.4–0.6 standard).
    """
    if not (text or "").strip() and not logo_path:
        return img
    w, h = img.size
    margin = max(8, int(w * margin_frac))
    font_size = max(24, int(w * size_frac))
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    alpha = max(0, min(255, int(float(opacity) * 255)))
    # Light text with dark text both readable: pick by background brightness
    # at the watermark corner (sample the corner pixel).
    corner = img.convert("RGB").getpixel((w - 10, h - 10)) if position.startswith("bottom") else img.convert("RGB").getpixel((10, 10))
    bright = sum(corner) > 382
    fill = (15, 20, 25, alpha) if bright else (255, 255, 255, alpha)
    font = _bundled_font("sans", font_size, weight=600)
    label = (text or "").strip()
    tw = th = 0
    if label:
        bbox = od.textbbox((0, 0), label, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    logo_w = 0
    logo_img = None
    if logo_path:
        try:
            logo_img = Image.open(str(logo_path)).convert("RGBA")
            target_w = max(120, min(180, int(w * 0.15)))
            scale = target_w / logo_img.width
            logo_img = logo_img.resize((target_w, max(1, int(logo_img.height * scale))))
            logo_w = target_w
        except Exception:
            logo_img = None
    total_w = tw + (logo_w + 12 if logo_img and label else logo_w)
    if position == "bottom-right":
        x, y = w - margin - total_w, h - margin - max(th, logo_img.height if logo_img else 0)
    elif position == "bottom-center":
        x, y = (w - total_w) // 2, h - margin - max(th, logo_img.height if logo_img else 0)
    elif position == "bottom-left":
        x, y = margin, h - margin - max(th, logo_img.height if logo_img else 0)
    elif position == "top-right":
        x, y = w - margin - total_w, margin
    else:  # top-left
        x, y = margin, margin
    if logo_img:
        # Paste with its own alpha scaled by the watermark opacity.
        if alpha < 255:
            a = logo_img.split()[3].point(lambda v: v * alpha // 255)
            logo_img.putalpha(a)
        overlay.paste(logo_img, (x, y), logo_img)
        x += logo_w + 12
    if label:
        od.text((x, y), label, font=font, fill=fill)
    img.paste(Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB"), (0, 0))
    return img


# Bundled fonts have no colour-emoji / pictograph glyphs: an emoji in
# copy rendered as a tofu box on every template (QA 2026-12-17). Strip
# pictographs (and joiners/variation selectors) before drawing; the
# words around them carry the meaning. Arrows like → are in Montserrat
# and stay.
_UNSUPPORTED_GLYPHS = re.compile(
    "[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D\u20E3]"
)


def strip_unsupported_glyphs(text: str) -> str:
    cleaned = _UNSUPPORTED_GLYPHS.sub("", text or "")
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip()


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    words = re.split(r"\s+", strip_unsupported_glyphs(text))
    lines: list[str] = []
    current: list[str] = []

    def _fits(s: str) -> bool:
        return draw.textbbox((0, 0), s, font=font)[2] <= max_width

    for w in words:
        if not w:
            continue
        # A single word wider than the column (long hashtag/URL) is
        # split by characters instead of overflowing the canvas edge.
        while w and not _fits(w):
            if current:
                lines.append(" ".join(current))
                current = []
            cut = max(1, len(w) - 1)
            while cut > 1 and not _fits(w[:cut]):
                cut -= 1
            lines.append(w[:cut])
            w = w[cut:]
        if not w:
            continue
        trial = " ".join(current + [w]).strip()
        if _fits(trial):
            current.append(w)
        else:
            if current:
                lines.append(" ".join(current))
            current = [w]
    if current:
        lines.append(" ".join(current))
    return lines


@dataclass(frozen=True)
class RenderResult:
    png_bytes: bytes
    prompt_used: str
