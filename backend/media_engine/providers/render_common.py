from __future__ import annotations

import os
import re
import unicodedata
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
    label = strip_unsupported_glyphs(text or "", font)
    tw = th = 0
    if label:
        bbox = text_bbox_mixed(od, (0, 0), label, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    logo_w = 0
    logo_img = None
    if logo_path:
        try:
            # Wave 114: never Image.open a caller-supplied filesystem
            # path — a stored watermark_logo was an arbitrary local
            # file read (another tenant's media pasted into the
            # attacker's render). Bytes come from the owner-checked
            # media store (style_kwargs_for_agent); a string is a media
            # KEY confined under the media root. File/pixel caps stop
            # a decompression bomb being decoded at full size just to
            # shrink it to ~150px.
            if isinstance(logo_path, (bytes, bytearray)):
                if len(logo_path) > 10 * 1024 * 1024:
                    raise ValueError("logo too large")
                import io as _io
                source = _io.BytesIO(bytes(logo_path))
            else:
                from config.settings import settings as _settings
                root = Path(_settings.media_local_dir).resolve()
                candidate = (root / str(logo_path)).resolve()
                if root not in candidate.parents or not candidate.is_file() \
                        or candidate.stat().st_size > 10 * 1024 * 1024:
                    raise ValueError("logo outside media storage")
                source = candidate
            with Image.open(source) as _opened:
                if _opened.width * _opened.height > 16_777_216:
                    raise ValueError("logo dimensions too large")
                _opened.load()
                logo_img = _opened.convert("RGBA")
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
        draw_text_mixed(od, (x, y), label, font=font, fill=fill)
    img.paste(Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB"), (0, 0))
    return img


# Bundled fonts cover Latin incl. Haitian Creole / Spanish diacritics
# (è ò á ñ ü ¡ ¿ — verified per-font, QA round 7) but have NO colour
# emoji, Arabic or Hebrew glyphs, and Pillow does no font fallback:
# those characters rendered as tofu boxes (emoji QA 2026-12-17; RTL
# QA round 7, every template incl. handles/watermarks/attributions).
#
# Wave 11 (bundle-free RTL): font binaries cannot ride the text-only
# push, and no runtime download is allowed to block a render, so RTL
# runs are drawn per-run with SYSTEM fonts discovered at runtime.
# The Docker image already installs Debian ``fonts-noto-core``
# (backend/Dockerfile), which ships Noto Sans Arabic + Noto Sans
# Hebrew (Regular/Bold) under /usr/share/fonts — the same package
# libass uses for burned captions. Pillow's wheel bundles libraqm,
# which shapes/joins Arabic and orders bidi runs; Hebrew also works
# without raqm (non-joining: clusters are reversed manually).
# ``AGENTIC_SYSTEM_FONT_DIRS`` (os.pathsep-separated) overrides the
# search dirs, e.g. for a host with fonts elsewhere.
#
# Honest fallback: when no usable system font (or, for Arabic, no
# raqm) is present, RTL runs are stripped exactly as in Wave 10 —
# surrounding copy keeps its layout, nothing crashes, no tofu ships.
# Callers that cannot draw mixed runs (FFmpeg drawtext watermark,
# gradient caption block) pass ``keep_rtl=False`` to force that strip
# even when fonts exist. Burned ASS captions keep RTL via libass.
# With ``font`` given, any other character the font lacks (e.g. →
# in Caveat/Oswald, ♥/★ in most faces) is dropped per-font by
# comparing its mask to the font's .notdef mask; supported symbols
# (→ in Montserrat, ✓ in IBM Plex Mono) stay. See docs/RTL-TEXT.md.
_EMOJI_GLYPHS = re.compile(
    "[\U0001F000-\U0001FAFF\uFE0F\u20E3]"
)
# Bidi controls / marks / isolates + zero-width + BOM: never drawn —
# they reorder or hide surrounding copy (layout spoofing) in any path.
# ZWNJ/ZWJ are the exception BETWEEN Arabic letters, where they are
# real joining controls (Persian/Urdu words), not spoofing.
_BIDI_CONTROLS = set(
    chr(c) for c in (
        list(range(0x200B, 0x2010)) + list(range(0x202A, 0x202F))
        + list(range(0x2060, 0x2065)) + list(range(0x2066, 0x206A))
        + [0xFEFF, 0x00AD]
    )
)
_JOINERS = {"\u200C", "\u200D"}
# Hebrew, Arabic (+ supplements/presentation forms): no bundled glyphs.
_RTL_GLYPHS = re.compile(
    "[\u0590-\u05FF\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF"
    "\uFB1D-\uFDFF\uFE70-\uFEFF]"
)
# Dingbats/misc symbols: unsupported in bundled faces except a few
# (mono ✓); stripped when no font is given to check against.
_SYMBOL_GLYPHS = re.compile("[\u2600-\u27BF]")

_RTL_FONT_CANDIDATES = {
    "arabic": ("NotoSansArabic", "NotoNaskhArabic", "NotoKufiArabic"),
    "hebrew": ("NotoSansHebrew", "NotoSerifHebrew", "NotoRashiHebrew"),
    # Wave 39: CJK copy was stripped to nothing (no script, bundled
    # faces lack the glyphs). Same runtime-discovered system-font
    # path as RTL; .ttc collections included.
    "cjk": ("NotoSansCJK", "NotoSerifCJK", "NotoSansSC", "NotoSansJP",
            "NotoSansKR", "NotoSansTC"),
}
_RTL_SAMPLE = {"arabic": "\u0645", "hebrew": "\u05E9", "cjk": "\u6c49"}  # م / ש
_rtl_font_path_cache: dict = {}
_rtl_font_cache: dict = {}


def _script_of(ch: str) -> str | None:
    o = ord(ch)
    if 0x0590 <= o <= 0x05FF or 0xFB1D <= o <= 0xFB4F:
        return "hebrew"
    if (0x0600 <= o <= 0x06FF or 0x0750 <= o <= 0x077F
            or 0x08A0 <= o <= 0x08FF or 0xFB50 <= o <= 0xFDFF
            or 0xFE70 <= o <= 0xFEFF):
        return "arabic"
    if (0x3040 <= o <= 0x30FF or 0x3400 <= o <= 0x4DBF
            or 0x4E00 <= o <= 0x9FFF or 0xAC00 <= o <= 0xD7AF
            or 0xF900 <= o <= 0xFAFF):
        return "cjk"
    return None


def _raqm_available() -> bool:
    try:
        from PIL import features

        return bool(features.check("raqm"))
    except Exception:
        return False


def _system_font_dirs() -> tuple[Path, ...]:
    override = os.environ.get("AGENTIC_SYSTEM_FONT_DIRS")
    if override is not None:
        return tuple(Path(p) for p in override.split(os.pathsep) if p)
    home = Path.home()
    return (
        Path("/usr/share/fonts"),
        Path("/usr/local/share/fonts"),
        home / ".local" / "share" / "fonts",
        home / ".fonts",
    )


def _font_has_glyph(path: Path, ch: str) -> bool:
    try:
        font = ImageFont.truetype(str(path), size=32)
        mask = font.getmask(ch)
        notdef = font.getmask("\uFFFD")
        return (mask.size, bytes(mask)) != (notdef.size, bytes(notdef))
    except Exception:
        return False


def _find_system_font(script: str, bold: bool = False) -> Path | None:
    """Runtime-discovered Noto Arabic/Hebrew face, or None.

    Never downloads and never raises: a missing font means the
    honest strip fallback, not a failed render.
    """
    dirs = _system_font_dirs()
    key = (dirs, script, bold)
    if key in _rtl_font_path_cache:
        return _rtl_font_path_cache[key]
    found: Path | None = None
    styles = ("Bold", "Regular") if bold else ("Regular", "Bold")
    for family in _RTL_FONT_CANDIDATES.get(script, ()):
        for style in styles:
            for d in dirs:
                if not d.is_dir():
                    continue
                for pattern in (f"**/{family}-{style}.ttf",
                                f"**/{family}-{style}.otf",
                                f"**/{family}-{style}.ttc",
                                f"**/{family}.ttf", f"**/{family}.otf",
                                f"**/{family}.ttc"):
                    for candidate in sorted(d.glob(pattern)):
                        if _font_has_glyph(candidate, _RTL_SAMPLE[script]):
                            found = candidate
                            break
                    if found:
                        break
                if found:
                    break
            if found:
                break
        if found:
            break
    _rtl_font_path_cache[key] = found
    return found


def _clear_rtl_font_cache() -> None:
    """Test hook: forget discovered fonts (env/dir changes)."""
    _rtl_font_path_cache.clear()
    _rtl_font_cache.clear()


def rtl_font_support() -> dict:
    """What RTL the Pillow path can really draw on this host.

    ``arabic`` needs a system Arabic font AND libraqm (joining);
    ``hebrew`` needs only the font. Font values are basenames only.
    """
    arabic = _find_system_font("arabic")
    hebrew = _find_system_font("hebrew")
    raqm = _raqm_available()
    return {
        "arabic": bool(arabic and raqm),
        "hebrew": bool(hebrew),
        "raqm": raqm,
        "arabic_font": arabic.name if arabic else None,
        "hebrew_font": hebrew.name if hebrew else None,
    }


def _rtl_supported(script: str | None) -> bool:
    if script == "arabic":
        return _raqm_available() and _find_system_font("arabic") is not None
    if script == "hebrew":
        return _find_system_font("hebrew") is not None
    if script == "cjk":
        return _find_system_font("cjk") is not None
    return False


_CJK_GLYPHS = re.compile(
    "[\u3040-\u30FF\u3400-\u4DBF\u4E00-\u9FFF\uAC00-\uD7AF\uF900-\uFAFF]")


def _contains_rtl(text: str) -> bool:
    """Text needing per-run script fonts (RTL or CJK)."""
    return bool(_RTL_GLYPHS.search(text or "")
                or _CJK_GLYPHS.search(text or ""))


def strip_unsupported_glyphs(text: str, font=None, *, keep_rtl: bool = True) -> str:
    # NFC first: decomposed è (e + combining grave) must compose to
    # the precomposed glyph every bundled font carries.
    cleaned = unicodedata.normalize("NFC", text or "")
    cleaned = cleaned.replace("\u00A0", " ")
    cleaned = _EMOJI_GLYPHS.sub("", cleaned)
    kept_chars: list[str] = []
    for i, ch in enumerate(cleaned):
        if ch in _JOINERS:
            prev = cleaned[i - 1] if i else ""
            nxt = cleaned[i + 1] if i + 1 < len(cleaned) else ""
            if (_script_of(prev) == "arabic"
                    and _script_of(nxt) == "arabic"):
                kept_chars.append(ch)
            continue
        if ch in _BIDI_CONTROLS:
            continue
        script = _script_of(ch)
        if script is not None and not (keep_rtl and _rtl_supported(script)):
            continue  # no usable system font: honest strip, no tofu
        kept_chars.append(ch)
    cleaned = "".join(kept_chars)
    if font is not None:
        try:
            notdef = font.getmask("\uFFFD")
            notdef_sig = (notdef.size, bytes(notdef))
        except Exception:
            notdef_sig = None
        if notdef_sig is not None:
            kept: list[str] = []
            cache: dict[str, bool] = {}
            for ch in cleaned:
                # Kept RTL/joiners are drawn with the system font,
                # not ``font`` — never .notdef-check them against it.
                if ch in " \t\n" or ch in _JOINERS or _script_of(ch):
                    kept.append(ch)
                    continue
                ok = cache.get(ch)
                if ok is None:
                    try:
                        mask = font.getmask(ch)
                        ok = (mask.size, bytes(mask)) != notdef_sig
                    except Exception:
                        ok = False
                    cache[ch] = ok
                if ok:
                    kept.append(ch)
                elif ch == "\u2192":  # → missing (Caveat/Oswald): ASCII arrow
                    kept.append("->")
            cleaned = "".join(kept)
    else:
        cleaned = _SYMBOL_GLYPHS.sub("", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r" +([,.!?;:])", r"\1", cleaned)
    return cleaned.strip()


def bidi_runs(text: str) -> list[tuple[str, str, str | None]]:
    """Visual-order runs: ``[(run_text, "ltr"|"rtl", script|None)]``.

    Simplified UAX #9 for card copy: strong L/R/AL set direction,
    European digits are an LTR run, Arabic-Indic digits stay in the
    Arabic run (the Latin face lacks them), combining marks attach
    to the previous character, and neutrals (spaces/punctuation)
    take the surrounding direction when both sides agree, else the
    paragraph base direction (first strong character). An RTL-base
    line's runs are reversed into visual order; each RTL run is
    then shaped/ordered by libraqm (or cluster-reversed Hebrew).
    """
    if not text:
        return []
    # Classify: (direction|None for neutral, script|None)
    classes: list[tuple[str | None, str | None]] = []
    for ch in text:
        script = _script_of(ch)
        if script == "cjk":
            classes.append(("ltr", script))
        elif script:
            classes.append(("rtl", script))
        elif ch in _JOINERS or unicodedata.combining(ch):
            classes.append(classes[-1] if classes else (None, None))
        elif ch.isdigit():
            classes.append(("ltr", None))
        elif unicodedata.category(ch).startswith("L"):
            classes.append(("ltr", None))
        else:
            classes.append((None, None))
    base = next((d for d, _ in classes if d), "ltr")
    base_script = next((s for d, s in classes if d == "rtl"), None)
    resolved: list[tuple[str, str | None]] = []
    for i, (direction, script) in enumerate(classes):
        if direction:
            resolved.append((direction, script))
            continue
        prev = next((classes[j] for j in range(i - 1, -1, -1)
                     if classes[j][0]), (None, None))
        nxt = next((classes[j] for j in range(i + 1, len(classes))
                    if classes[j][0]), (None, None))
        if prev[0] and prev[0] == nxt[0]:
            resolved.append((prev[0], prev[1] or nxt[1]))
        elif prev[1] == "cjk" or nxt[1] == "cjk":
            resolved.append(("ltr", "cjk"))
        elif base == "rtl":
            resolved.append(("rtl", prev[1] or nxt[1] or base_script))
        else:
            resolved.append(("ltr", None))
    runs: list[list] = []
    for ch, (direction, script) in zip(text, resolved):
        if runs and runs[-1][1] == direction and runs[-1][2] == script:
            runs[-1][0] += ch
        else:
            runs.append([ch, direction, script])
    ordered = [(t, d, s) for t, d, s in runs]
    if base == "rtl":
        ordered.reverse()
    return ordered


def _run_font(base_font, script: str | None):
    if script is None:
        return base_font
    size = int(getattr(base_font, "size", 32) or 32)
    bold = False
    try:
        bold = "bold" in (base_font.getname()[1] or "").lower()
    except Exception:
        pass
    path = _find_system_font(script, bold=bold)
    if path is None:
        return base_font
    key = (str(path), size)
    if key not in _rtl_font_cache:
        try:
            _rtl_font_cache[key] = ImageFont.truetype(str(path), size=size)
        except Exception:
            return base_font
    return _rtl_font_cache[key]


def _run_draw_text(run: str, direction: str, script: str | None):
    """(text, kwargs) for one run; Hebrew reverses without raqm."""
    if direction != "rtl":
        return run, {}
    if _raqm_available():
        return run, {"direction": "rtl",
                     "language": "ar" if script == "arabic" else "he"}
    # Hebrew is non-joining: reverse base+combining-mark clusters.
    clusters: list[str] = []
    for ch in run:
        if clusters and (unicodedata.combining(ch) or ch in _JOINERS):
            clusters[-1] += ch
        else:
            clusters.append(ch)
    return "".join(reversed(clusters)), {}


def _ascent(font) -> int:
    try:
        return int(font.getmetrics()[0])
    except Exception:
        return int(getattr(font, "size", 32) or 32)


_glyph_support_cache: dict = {}


def _font_supports(font, ch: str) -> bool:
    try:
        key = (font.getname(), getattr(font, "size", None), ch)
    except Exception:
        return True
    if key not in _glyph_support_cache:
        try:
            mask = font.getmask(ch)
            notdef = font.getmask("\uFFFD")
            _glyph_support_cache[key] = (
                (mask.size, bytes(mask)) != (notdef.size, bytes(notdef)))
        except Exception:
            _glyph_support_cache[key] = False
    return _glyph_support_cache[key]


def _mixed_runs(text: str, font) -> list[tuple[str, str, str | None, object]]:
    cleaned = strip_unsupported_glyphs(text or "", font)
    runs = []
    for run, direction, script in bidi_runs(cleaned):
        run_font = _run_font(font, script)
        if script is None or run_font is font:
            runs.append((run, direction, script, run_font))
            continue
        # Neutrals absorbed into an RTL run (ASCII comma/period/…)
        # may not exist in the Noto RTL face — that was a tofu box
        # in QA. Split glyphs the RTL font lacks into Latin-font
        # segments at the same visual position.
        segments: list[tuple[str, str, str | None, object]] = []
        segment = ""
        segment_ok: bool | None = None
        for ch in run:
            ok = ch in _JOINERS or _font_supports(run_font, ch)
            if segment_ok is None or ok == segment_ok:
                segment += ch
                segment_ok = ok
            else:
                segments.append((segment, direction,
                                 script if segment_ok else None,
                                 run_font if segment_ok else font))
                segment, segment_ok = ch, ok
        if segment:
            segments.append((segment, direction,
                             script if segment_ok else None,
                             run_font if segment_ok else font))
        # Segments were split in logical order; an RTL run is laid
        # out right-to-left, so its segments reverse visually.
        if direction == "rtl":
            segments.reverse()
        runs.extend(segments)
    return runs


def text_length_mixed(draw, text: str, font=None) -> float:
    """``draw.textlength`` that measures RTL runs in their own font.

    Pure-LTR text takes the exact old path (no stripping)."""
    if not _contains_rtl(text or ""):
        return draw.textlength(text, font=font)
    total = 0.0
    for run, direction, script, run_font in _mixed_runs(text, font):
        draw_text, kwargs = _run_draw_text(run, direction, script)
        total += draw.textlength(draw_text, font=run_font, **kwargs)
    return total


def text_bbox_mixed(draw, xy, text: str, font=None, **kwargs) -> tuple:
    """``draw.textbbox`` union over per-run fonts (LTR: exact old)."""
    if not _contains_rtl(text or ""):
        return draw.textbbox(xy, text, font=font, **kwargs)
    x, y = xy
    cursor = float(x)
    boxes = []
    for run, direction, script, run_font in _mixed_runs(text, font):
        draw_text, run_kwargs = _run_draw_text(run, direction, script)
        y_off = _ascent(font) - _ascent(run_font)
        box = draw.textbbox((cursor, y + y_off), draw_text,
                            font=run_font, **run_kwargs)
        boxes.append(box)
        cursor += draw.textlength(draw_text, font=run_font, **run_kwargs)
    if not boxes:
        return (x, y, x, y)
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def draw_text_mixed(draw, xy, text: str, font=None, fill=None, **kwargs) -> float:
    """``draw.text`` with per-run Arabic/Hebrew system-font drawing.

    Pure-LTR text takes the exact old path. Mixed text is stripped
    of emoji/bidi controls/unsupported runs first, split into
    visual-order bidi runs, and each RTL run is drawn in its Noto
    system font at the same size, baseline-aligned to ``font``.
    Returns the total advance width. Only the default (``la``)
    anchor plus horizontal ``m``/``r`` anchors are honoured.
    """
    if not _contains_rtl(text or ""):
        draw.text(xy, text, font=font, fill=fill, **kwargs)
        try:
            return float(draw.textlength(text, font=font))
        except Exception:
            return 0.0
    anchor = kwargs.pop("anchor", None)
    runs = _mixed_runs(text, font)
    widths = []
    for run, direction, script, run_font in runs:
        draw_text, run_kwargs = _run_draw_text(run, direction, script)
        widths.append(draw.textlength(draw_text, font=run_font, **run_kwargs))
    total = sum(widths)
    x, y = xy
    if anchor and anchor[0] == "m":
        x -= total / 2
    elif anchor and anchor[0] == "r":
        x -= total
    cursor = float(x)
    for (run, direction, script, run_font), width in zip(runs, widths):
        draw_text, run_kwargs = _run_draw_text(run, direction, script)
        y_off = _ascent(font) - _ascent(run_font)
        draw.text((cursor, y + y_off), draw_text, font=run_font,
                  fill=fill, **run_kwargs, **kwargs)
        cursor += width
    return total


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    words = re.split(r"\s+", strip_unsupported_glyphs(text, font))
    lines: list[str] = []
    current: list[str] = []

    def _fits(s: str) -> bool:
        return text_bbox_mixed(draw, (0, 0), s, font=font)[2] <= max_width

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
