"""Gradient caption rendering — Pillow PNG overlays for FFmpeg.

libass (ASS) has no gradient fill: a caption's fill and outline are each
one solid colour. When the user turns a gradient on, the caption layer is
rendered as PNGs with Pillow instead and composited over the video with
FFmpeg ``overlay`` (one PNG per caption group, ``enable='between(t,s,e)'``
— see ``backend/captions/burn.py``).

What the PNG path does, exactly:
- The same word grouping (``group_words``) and the same keyword rule
  (``pick_keyword``) as the ASS path, so the highlight word is identical.
- Fill: a two-colour linear gradient (vertical / horizontal / diagonal)
  spanning the whole caption block, or the solid fill colour.
- Stroke (outline): solid, or a gradient applied to the outline ring
  (the silhouette minus the glyph faces).
- The keyword word is always the solid highlight colour — a gradient
  across one word would hide which word is the highlight.
- Font/size/position come from the effective template (the override
  already applied — see ``backend/captions/style_override.py``).

What it does NOT do (documented limitation): the PNG path is static per
group — no per-word pop/scale animation and no karaoke sweep. Gradient
styles trade the animation for the gradient. Solid-colour overrides keep
the full ASS path with animations.
"""
from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from backend.captions.ass_templates import REFERENCE_HEIGHT, CaptionTemplate
from backend.captions.style_override import CaptionStyleOverride

#: Supersampling for smooth text edges (render at 2x, downscale).
_SS = 2


@dataclass
class CaptionBlock:
    """One rendered caption group: PNG bytes + top-left position in video coords."""

    png_bytes: bytes
    x: int
    y: int
    width: int
    height: int


def _hex_rgb(colour: str) -> tuple[int, int, int]:
    value = colour.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _gradient_image(width: int, height: int, color1: str, color2: str,
                    direction: str) -> Image.Image:
    """A two-colour linear gradient as an RGB image (numpy interpolation)."""
    c1 = np.array(_hex_rgb(color1), dtype=np.float32)
    c2 = np.array(_hex_rgb(color2), dtype=np.float32)
    if direction == "horizontal":
        arr = c1 + (c2 - c1) * np.broadcast_to(
            np.linspace(0, 1, max(width, 1), dtype=np.float32)[None, :, None],
            (height, width, 1),
        )
    elif direction == "diagonal":
        xs = np.linspace(0, 1, max(width, 1), dtype=np.float32)[None, :, None]
        ys = np.linspace(0, 1, max(height, 1), dtype=np.float32)[:, None, None]
        t = (xs + ys) / 2.0
        arr = c1 + (c2 - c1) * np.broadcast_to(t, (height, width, 1))
    else:  # vertical
        arr = c1 + (c2 - c1) * np.broadcast_to(
            np.linspace(0, 1, max(height, 1), dtype=np.float32)[:, None, None],
            (height, width, 1),
        )
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")


def _load_font(template: CaptionTemplate, size_px: int) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(template.font_path), size_px)
    if template.bold:
        # Variable fonts ship the default (Regular) instance; ask for a
        # heavy weight when the template wants bold. Static fonts ignore
        # this (no variation axes) — the try/except keeps them working.
        try:
            font.set_variation_by_axes([800])
        except Exception:
            try:
                font.set_variation_by_name("Bold")
            except Exception:
                pass
    return font


def _wrap_lines(words: list[str], font: ImageFont.FreeTypeFont,
                max_width: int) -> list[list[str]]:
    """Greedy word wrap (ASS wraps the same way at the margin)."""
    lines: list[list[str]] = []
    current: list[str] = []
    current_w = 0
    space_w = font.getlength(" ")
    for word in words:
        w = font.getlength(word)
        add = w if not current else space_w + w
        if current and current_w + add > max_width:
            lines.append(current)
            current, current_w = [word], w
        else:
            current.append(word)
            current_w += add
    if current:
        lines.append(current)
    return lines


def render_caption_block(
    words: list[str],
    template: CaptionTemplate,
    override: CaptionStyleOverride | None,
    *,
    keyword_index: int | None = None,
    width: int,
    height: int,
) -> CaptionBlock:
    """Render one caption group as a transparent PNG + its video position.

    ``words`` are the display words (already upper-cased per the template);
    ``keyword_index`` marks the highlight word (or None). The PNG is the
    tight text block; ``x``/``y`` place it per the template position.
    """
    override = override or CaptionStyleOverride()
    scale = height / REFERENCE_HEIGHT
    size_px = max(8, round(height * template.size_ratio))
    font = _load_font(template, size_px * _SS)
    # Word-by-word highlight layout is LTR-only: drop emoji/RTL/
    # unsupported glyphs per-font instead of burning tofu (QA
    # round 7; keep_rtl=False — Wave 11 RTL is Pillow-card only,
    # burned ASS captions keep RTL via libass). Latin
    # diacritics (è ò á ñ ü) are in every caption face and stay.
    from backend.media_engine.providers.render_common import (
        strip_unsupported_glyphs)

    words = [w for w in (strip_unsupported_glyphs(w, font, keep_rtl=False) for w in words) if w]
    if keyword_index is not None and keyword_index >= len(words):
        keyword_index = None
    if not words:
        buf = BytesIO()
        Image.new("RGBA", (1, 1), (0, 0, 0, 0)).save(buf, format="PNG")
        return CaptionBlock(png_bytes=buf.getvalue(), x=0, y=0, width=1, height=1)
    stroke_px = max(0, round(template.outline_width * scale)) * _SS
    margin_x = round(width * 0.03)
    max_w = (width - 2 * margin_x) * _SS
    # Wave 118: a single very long word cannot wrap, so the block
    # grew wider than the frame and clipped at both edges. Shrink
    # the face until the widest word fits (floor 45% for
    # readability); past the floor, hard-break the word into
    # fitting chunks on their own lines.
    widest = max(font.getlength(w) for w in words)
    if widest > max_w - 2 * stroke_px:
        floor_px = max(10, round(size_px * 0.45))
        size_px = max(floor_px,
                      int(size_px * (max_w - 2 * stroke_px) / widest))
        font = _load_font(template, size_px * _SS)
        widest = max(font.getlength(w) for w in words)
        if widest > max_w - 2 * stroke_px:
            broken: list[str] = []
            new_keyword = keyword_index
            for i, word in enumerate(words):
                if font.getlength(word) <= max_w - 2 * stroke_px:
                    broken.append(word)
                    continue
                chunks, current = [], ""
                for ch in word:
                    if current and font.getlength(current + ch) \
                            > max_w - 2 * stroke_px:
                        chunks.append(current)
                        current = ch
                    else:
                        current += ch
                if current:
                    chunks.append(current)
                if keyword_index is not None and i < keyword_index:
                    new_keyword += len(chunks) - 1
                broken.extend(chunks)
            words, keyword_index = broken, new_keyword
    space_w = font.getlength(" ")

    lines = _wrap_lines(words, font, max_w)
    line_h = round(size_px * 1.2) * _SS
    line_widths: list[int] = []
    for line in lines:
        w = sum(font.getlength(wd) for wd in line) + space_w * max(0, len(line) - 1)
        line_widths.append(round(w))
    inner_w = max(line_widths) if line_widths else 1
    # Some fonts (Anton: ascent+descent = 1.51x size) overflow the 1.2x
    # line height — without bottom padding the last line's descenders
    # clip, turning "$40,000" into "$40.000" (comma tail cut off).
    ascent, descent = font.getmetrics()
    pad_bottom = max(0, ascent + descent - line_h) + stroke_px
    pad_x = stroke_px
    block_w = inner_w + 2 * pad_x
    block_h = line_h * len(lines) + pad_bottom

    # --- Masks: one silhouette (glyphs + stroke) and one face mask per word.
    silhouette = Image.new("L", (block_w, block_h), 0)
    face_masks: list[tuple[Image.Image, int, int]] = []  # (mask, x, y)
    draw_sil = ImageDraw.Draw(silhouette)
    word_index = 0
    for li, line in enumerate(lines):
        y = li * line_h
        x = pad_x + (inner_w - line_widths[li]) // 2
        for word in line:
            face = Image.new("L", (block_w, block_h), 0)
            draw_face = ImageDraw.Draw(face)
            draw_face.text((x, y), word, font=font, fill=255)
            draw_sil.text(
                (x, y), word, font=font, fill=255,
                stroke_width=stroke_px, stroke_fill=255,
            )
            face_masks.append((face, x, y))
            x += round(font.getlength(word)) + round(space_w)
            word_index += 1

    # --- Colour layers over the whole block.
    block = Image.new("RGBA", (block_w, block_h), (0, 0, 0, 0))
    if override.fill_gradient.enabled:
        fill_layer = _gradient_image(
            block_w, block_h,
            override.fill_gradient.color1, override.fill_gradient.color2,
            override.fill_gradient.direction,
        ).convert("RGBA")
    else:
        fill_layer = Image.new(
            "RGBA", (block_w, block_h), _hex_rgb(template.primary) + (255,)
        )
    if override.stroke_gradient.enabled:
        stroke_layer = _gradient_image(
            block_w, block_h,
            override.stroke_gradient.color1, override.stroke_gradient.color2,
            override.stroke_gradient.direction,
        ).convert("RGBA")
    else:
        stroke_layer = Image.new(
            "RGBA", (block_w, block_h), _hex_rgb(template.outline) + (255,)
        )

    # Outline ring = silhouette minus faces (dilate the faces so the ring
    # keeps the stroke width even where glyphs touch).
    faces_union = Image.new("L", (block_w, block_h), 0)
    for face, _, _ in face_masks:
        faces_union = Image.composite(face, faces_union, face)
    if stroke_px > 0:
        ring = Image.composite(
            silhouette,
            Image.new("L", (block_w, block_h), 0),
            Image.eval(faces_union, lambda v: 255 - v),
        )
        block = Image.composite(stroke_layer, block, ring)
    # Faces: each word in its own colour (keyword = highlight, rest = fill).
    for index, (face, _, _) in enumerate(face_masks):
        if keyword_index is not None and index == keyword_index and template.accent:
            colour = Image.new(
                "RGBA", (block_w, block_h), _hex_rgb(template.accent) + (255,)
            )
        else:
            colour = fill_layer
        block = Image.composite(colour, block, face)

    # Downscale to video resolution and place per the template position.
    block = block.resize(
        (max(1, block_w // _SS), max(1, block_h // _SS)), Image.LANCZOS
    )
    bw, bh = block.size
    x = (width - bw) // 2
    margin_v = round(height * template.margin_v_ratio)
    if template.position == "center":
        y = (height - bh) // 2
    elif template.position == "top":
        y = margin_v
    else:  # lower_middle | bottom — block bottom sits margin_v above the edge
        y = height - margin_v - bh
    buf = BytesIO()
    block.save(buf, format="PNG")
    return CaptionBlock(png_bytes=buf.getvalue(), x=x, y=max(0, y), width=bw, height=bh)


def render_preview(
    text: str,
    template: CaptionTemplate,
    override: CaptionStyleOverride | None,
    *,
    width: int = 1080,
    height: int = 1920,
    background: str = "#0B0F0E",
) -> bytes:
    """A full-frame preview PNG: sample text as it will look on video.

    The same Pillow renderer as the gradient path (same font, size,
    colours, stroke) on a dark frame, so the editor preview is exact for
    gradient styles and near-exact for solid styles — the real ASS burn
    differs only in the per-word pop animation, which a still cannot show.
    The first number/money word is highlighted, mirroring pick_keyword
    rule 1, so the highlight colour is visible in the preview.
    """
    from backend.captions.ass_templates import pick_keyword
    from backend.captions.models import Word

    words = [w for w in (text or "What if the Moon vanished tonight?").split() if w]
    display = [w.upper() if template.all_caps else w for w in words]
    fake = [Word(text=w, start=i * 0.4, end=i * 0.4 + 0.35, probability=1.0)
            for i, w in enumerate(words)]
    keyword_index, _rule = pick_keyword(fake)
    block = render_caption_block(
        display, template, override,
        keyword_index=keyword_index, width=width, height=height,
    )
    frame = Image.new("RGB", (width, height), _hex_rgb(background))
    overlay = Image.open(BytesIO(block.png_bytes)).convert("RGBA")
    frame.paste(overlay, (block.x, block.y), overlay)
    buf = BytesIO()
    frame.save(buf, format="PNG")
    return buf.getvalue()
