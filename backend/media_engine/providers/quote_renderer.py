from __future__ import annotations

import io
from typing import Tuple

from PIL import Image, ImageDraw, ImageFilter

from backend.media_engine.providers.render_common import (
    RenderResult,
    _bundled_font,
    _bundled_font_bold,
    _wrap_text,
    strip_unsupported_glyphs,
    draw_text_mixed,
    text_bbox_mixed,
    text_length_mixed,
)

# tpl -> (font_key, bold, fill, align, y_start_frac, start_size, width_frac, upper)
_LAYOUTS = {
    "quote_1_black_serif_big": ("serif", False, (245, 245, 245), "center", 0.28, 54, 0.92, False),
    "quote_2_white_minimal_left": ("sans", False, (20, 20, 20), "left", 0.30, 38, 0.70, False),
    "quote_3_photo_bold_center": ("condensed", True, (255, 255, 255), "center", 0.42, 62, 0.90, True),
    "quote_4_photo_bottom_center": ("sans", True, (245, 245, 245), "center", 0.62, 44, 0.86, True),
    "quote_5_paper_angle": ("serif", False, (10, 10, 10), "left", 0.24, 52, 0.78, False),
    "quote_6_sunset_serif": ("serif", False, (245, 245, 245), "center", 0.26, 46, 0.86, False),
    "quote_7_handdrawn": ("hand", False, (20, 40, 120), "center", 0.22, 56, 0.78, False),
    "quote_9_white_center": ("serif", False, (10, 10, 10), "center", 0.36, 52, 0.86, False),
    "quote_8_black_center": ("serif", False, (245, 245, 245), "center", 0.36, 52, 0.86, False),
}


def _fit(draw, text, font_key, bold, start_size, max_w, max_h, min_size=26):
    """Shrink until every wrapped line fits max_h (never truncate)."""
    size = start_size
    while True:
        font = (_bundled_font_bold if bold else _bundled_font)(font_key, size)
        lines = _wrap_text(draw, text, font, max_w)
        line_h = text_bbox_mixed(draw, (0, 0), "Ag", font=font)[3]
        total = len(lines) * int(line_h * 1.28)
        if total <= max_h or size <= min_size:
            return font, lines, int(line_h * 1.28), total
        size -= 3


def render_quote_image_v2(
    *,
    text: str,
    attribution: str | None,
    size: Tuple[int, int],
    template: str | None,
    background: Image.Image | None,
) -> RenderResult:
    w, h = size
    tpl = (template or "quote_8_black_center").strip().lower()
    # Wave 54: twitter_* are legacy quote ids but render through the
    # twitter card renderer. Falling through here paired the white
    # default background with quote_8's white text — an invisible
    # post. Delegate; any other unknown id normalises to quote_8 so
    # background and text colour always agree.
    if tpl in {"twitter_light", "twitter_dark", "text_only"}:
        from backend.media_engine.providers.twitter_renderer import (
            render_twitter_style_v4,
        )
        return render_twitter_style_v4(
            text=text, title=None, template=tpl, size=size)
    if tpl not in _LAYOUTS:
        tpl = "quote_8_black_center"
    paper = None

    if tpl in {"quote_3_photo_bold_center", "quote_4_photo_bottom_center", "quote_6_sunset_serif"}:
        if background is None:
            bg = Image.new("RGB", (w, h), (20, 20, 20))
            gd = ImageDraw.Draw(bg)
            for yy in range(h):
                a = yy / max(1, h - 1)
                c = int(25 + 45 * a)
                gd.line((0, yy, w, yy), fill=(c, c, c))
            background = bg
        bg2 = background.convert("RGB").resize((w, h))
        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 120))
        img = Image.alpha_composite(bg2.convert("RGBA"), overlay).convert("RGB")
    elif tpl == "quote_5_paper_angle":
        img = Image.new("RGB", (w, h), (20, 16, 12))
        paper = Image.new("RGB", (int(w * 0.82), int(h * 0.78)), (244, 241, 232))
        pd = ImageDraw.Draw(paper)
        for yy in range(0, paper.height, 4):
            pd.line((0, yy, paper.width, yy), fill=(242, 238, 228))
    elif tpl == "quote_7_handdrawn":
        img = Image.new("RGB", (w, h), (248, 246, 238))
        d = ImageDraw.Draw(img)
        d.rectangle((24, 24, w - 24, h - 24), outline=(220, 220, 220), width=4)
        for i in range(10):
            x = 60 + i * 26
            y = h - 120 + (i % 3) * 8
            d.ellipse((x, y, x + 10, y + 10), fill=(30, 140, 80))
        d.rounded_rectangle((54, 70, w - 54, h - 70), radius=26, outline=(220, 220, 220), width=2)
    else:
        img = Image.new("RGB", (w, h), (15, 15, 15) if tpl in {"quote_1_black_serif_big", "quote_8_black_center"} else (250, 250, 250))

    quote_text = strip_unsupported_glyphs(text or "")
    quote_text = quote_text.replace("\u201c", '"').replace("\u201d", '"')
    quote_text = quote_text.replace("\u2019", "'").replace("\u2018", "'")
    quote_text = quote_text.strip().strip('"')
    if tpl == "quote_5_paper_angle":
        quote_text = f'"{quote_text}"'

    font_key, bold, fill, align, y_frac, start_size, width_frac, upper = _LAYOUTS.get(
        tpl, _LAYOUTS["quote_8_black_center"])
    display = quote_text.upper() if upper else quote_text
    margin = int(w * 0.08)
    attr_reserve = 70 if attribution else 30

    if paper is not None:
        # Draw the text ON the paper, then rotate paper+text together.
        # (Was: axis-aligned text over rotated paper, clipped at the edge.)
        pd = ImageDraw.Draw(paper)
        inset = int(paper.width * 0.10)
        font, lines, step, total = _fit(
            pd, display, font_key, bold, start_size,
            paper.width - 2 * inset, paper.height - 2 * inset - attr_reserve)
        y = max(inset, (paper.height - total) // 2)
        for line in lines:
            draw_text_mixed(pd, (inset, y), line, font=font, fill=fill)
            y += step
        rotated = paper.rotate(-12, resample=Image.BICUBIC, expand=True,
                               fillcolor=(20, 16, 12))
        shadow = Image.new("RGBA", rotated.size, (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadow)
        sd.rectangle((10, 10, rotated.size[0] - 10, rotated.size[1] - 10),
                     fill=(0, 0, 0, 110))
        shadow = shadow.filter(ImageFilter.GaussianBlur(18))
        base = img.convert("RGBA")
        px = (w - rotated.size[0]) // 2
        py = (h - rotated.size[1]) // 2
        base.alpha_composite(shadow, (px, py))
        base.alpha_composite(rotated.convert("RGBA"), (px, py))
        img = base.convert("RGB")
    else:
        draw = ImageDraw.Draw(img)
        max_w = int((w - 2 * margin) * width_frac)
        # Available height: from the design anchor to the bottom margin;
        # long copy also recentres upward instead of running off-canvas.
        avail_h = h - margin - attr_reserve - int(h * min(y_frac, 0.30))
        font, lines, step, total = _fit(draw, display, font_key, bold,
                                        start_size, max_w, avail_h)
        y = int(h * y_frac)
        if y + total > h - margin - attr_reserve:
            y = max(margin, (h - attr_reserve - total) // 2)
        for line in lines:
            bbox = text_bbox_mixed(draw, (0, 0), line, font=font)
            x = margin if align == "left" else margin + max(0, ((w - 2 * margin) - bbox[2]) // 2)
            draw_text_mixed(draw, (x, y), line, font=font, fill=fill)
            y += step

    if attribution:
        draw = ImageDraw.Draw(img)
        attr_font = _bundled_font("sans", 28)
        attr = strip_unsupported_glyphs(attribution, attr_font).strip()
        # Wave 39: a long attribution ran off BOTH edges (right-aligned
        # past the left margin). Ellipsize to the margin box, and keep
        # one dash whoever supplied it.
        import re as _re
        attr = _re.sub(r"^[\s\-—–·]+", "", attr)
        if attr:
            attr = "— " + attr
            max_attr_w = w - 2 * margin
            while attr and text_length_mixed(draw, attr, font=attr_font) > max_attr_w:
                attr = attr[:-2].rstrip() + "…" if len(attr) > 2 else ""
            bbox = text_bbox_mixed(draw, (0, 0), attr, font=attr_font)
            dark_bg = img.getpixel((10, 10))[0] < 80
            # quote_7's decorative dots live bottom-left at h-120; the
            # attribution sits above them instead of through them.
            attr_y = h - margin - bbox[3] - (56 if tpl == "quote_7_handdrawn" else 0)
            draw_text_mixed(draw,
                (w - margin - bbox[2], attr_y),
                attr,
                font=attr_font,
                fill=(200, 200, 200) if dark_bg else (80, 80, 80),
            )

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return RenderResult(png_bytes=buf.getvalue(), prompt_used=f"render_quote_image:{tpl}")
