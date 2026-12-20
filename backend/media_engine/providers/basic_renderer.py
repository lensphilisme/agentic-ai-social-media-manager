from __future__ import annotations

import io
from typing import Tuple

from PIL import Image, ImageDraw

from backend.media_engine.providers.render_common import (
    RenderResult, _default_font, _wrap_text, strip_unsupported_glyphs,
    draw_text_mixed, text_bbox_mixed, text_length_mixed)


def render_carousel_slide(*, title: str | None, text: str, size: Tuple[int, int]) -> RenderResult:
    w, h = size
    img = Image.new("RGB", (w, h), color=(12, 18, 28))
    draw = ImageDraw.Draw(img)

    margin = int(w * 0.08)
    max_w = w - 2 * margin
    y = margin

    if title:
        # Wrap + shrink: a long title used to run off the canvas edge.
        size = 46
        while size > 26:
            title_font = _default_font(size)
            tlines = _wrap_text(draw, title.strip(), title_font, max_w)
            if len(tlines) * int(size * 1.35) <= h // 3:
                break
            size -= 4
        title_font = _default_font(size)
        for line in _wrap_text(draw, title.strip(), title_font, max_w):
            draw_text_mixed(draw, (margin, y), line, font=title_font, fill=(240, 240, 240))
            y += int(size * 1.35)
        y += 16

    size = 42
    while size > 24:
        body_font = _default_font(size)
        lines = _wrap_text(draw, (text or "").strip(), body_font, max_w)
        if y + len(lines) * int(size * 1.43) <= h - margin:
            break
        size -= 3
    body_font = _default_font(size)
    for line in _wrap_text(draw, (text or "").strip(), body_font, max_w):
        draw_text_mixed(draw, (margin, y), line, font=body_font, fill=(240, 240, 240))
        y += int(size * 1.43)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return RenderResult(png_bytes=buf.getvalue(), prompt_used="render_carousel_slide")


def render_infographic(*, title: str | None, text: str, size: Tuple[int, int]) -> RenderResult:
    """
    Simple infographic-style layout: header + 3-5 blocks.
    """
    w, h = size
    img = Image.new("RGB", (w, h), color=(250, 250, 252))
    draw = ImageDraw.Draw(img)

    margin = int(w * 0.07)
    y = margin

    if title:
        size = 48
        while size > 26:
            title_font = _default_font(size)
            if len(_wrap_text(draw, title.strip(), title_font, w - 2 * margin)) * int(size * 1.35) <= h // 4:
                break
            size -= 4
        title_font = _default_font(size)
        for line in _wrap_text(draw, title.strip(), title_font, w - 2 * margin):
            draw_text_mixed(draw, (margin, y), line, font=title_font, fill=(10, 10, 10))
            y += int(size * 1.35)
        y += 16

    raw = [p.strip() for p in (text or "").replace(";", "\n").splitlines() if p.strip()]
    blocks = raw[:5] if raw else [(text or "").strip()]

    box_w = w - 2 * margin
    box_h = int((h - y - margin) / max(1, len(blocks))) - 14
    cur_y = y
    for i, b in enumerate(blocks):
        x0 = margin
        x1 = margin + box_w
        y0 = cur_y
        y1 = cur_y + box_h
        draw.rounded_rectangle((x0, y0, x1, y1), radius=18, fill=(255, 255, 255), outline=(220, 220, 225), width=2)
        bsize = 34
        while bsize > 20:
            body_font = _default_font(bsize)
            lines = _wrap_text(draw, b, body_font, box_w - 40)
            if len(lines) * int(bsize * 1.3) <= box_h - 28:
                break
            bsize -= 2
        body_font = _default_font(bsize)
        ty = y0 + 14
        for ln in _wrap_text(draw, b, body_font, box_w - 40):
            draw_text_mixed(draw, (x0 + 20, ty), ln, font=body_font, fill=(20, 20, 20))
            ty += int(bsize * 1.3)
        cur_y = y1 + 14

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return RenderResult(png_bytes=buf.getvalue(), prompt_used="render_infographic")


def render_meme(
    *,
    top_text: str | None,
    bottom_text: str | None,
    text: str | None,
    size: Tuple[int, int],
) -> RenderResult:
    w, h = size
    img = Image.new("RGB", (w, h), color=(25, 25, 28))
    draw = ImageDraw.Draw(img)
    margin = int(w * 0.06)

    def _fit_meme(text, start, max_h):
        size = start
        while size > 26:
            f = _default_font(size)
            ls = _wrap_text(draw, text, f, w - 2 * margin)
            if sum(text_bbox_mixed(draw, (0, 0), ln, font=f)[3] + 10 for ln in ls) <= max_h:
                return f, ls
            size -= 4
        f = _default_font(26)
        return f, _wrap_text(draw, text, f, w - 2 * margin)

    if top_text and top_text.strip():
        font, lines = _fit_meme(top_text.strip().upper(), 64, h // 3)
        y = margin
        for ln in lines:
            bbox = text_bbox_mixed(draw, (0, 0), ln, font=font)
            x = (w - bbox[2]) // 2
            draw_text_mixed(draw, (x, y), ln, font=font, fill=(255, 255, 255))
            y += bbox[3] + 10

    if bottom_text and bottom_text.strip():
        font, lines = _fit_meme(bottom_text.strip().upper(), 64, h // 3)
        total_h = sum(text_bbox_mixed(draw, (0, 0), ln, font=font)[3] + 10 for ln in lines)
        y = h - margin - total_h
        for ln in lines:
            bbox = text_bbox_mixed(draw, (0, 0), ln, font=font)
            x = (w - bbox[2]) // 2
            draw_text_mixed(draw, (x, y), ln, font=font, fill=(255, 255, 255))
            y += bbox[3] + 10

    if text and text.strip() and not (top_text and bottom_text):
        small, lines = _fit_meme(text.strip(), 38, h // 2 - margin)
        y = h // 2
        for ln in lines:
            bbox = text_bbox_mixed(draw, (0, 0), ln, font=small)
            x = (w - bbox[2]) // 2
            draw_text_mixed(draw, (x, y), ln, font=small, fill=(220, 220, 220))
            y += bbox[3] + 8

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return RenderResult(png_bytes=buf.getvalue(), prompt_used="render_meme")

