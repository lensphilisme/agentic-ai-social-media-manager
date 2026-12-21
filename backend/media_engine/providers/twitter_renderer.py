from __future__ import annotations

import io
import re
from datetime import datetime
from typing import Tuple

from PIL import Image, ImageDraw, ImageFilter

from backend.media_engine.providers.render_common import (
    RenderResult,
    _bundled_font,
    _default_font,
    _default_font_bold,
    _wrap_text,
    strip_unsupported_glyphs,
    draw_text_mixed,
    text_bbox_mixed,
    text_length_mixed,
)


def render_twitter_style_v4(
    *,
    text: str,
    title: str | None,
    display_name: str | None = None,
    handle: str | None = None,
    verified: bool | None = None,
    template: str | None = None,
    timestamp_text: str | None = None,
    size: Tuple[int, int],
    _embed_story: bool = True,
) -> RenderResult:
    """
    Twitter card (light/dark) tuned to match the provided reference image:
    - No Follow pill
    - Blue verified check next to name (always shown)
    - Blue-gray outer background
    - Bottom icon row (reply/retweet/heart/share) with no counts
    - Date line (no views)

    Guard: refuse to render if body wraps beyond 5 lines or collides with footer.
    """
    # Wave 111: empty text rendered a blank story/card (text_only was
    # a fully blank frame). The engine guards its kinds; refuse here
    # too so no caller can produce a blank post image.
    if not (text or "").strip():
        raise ValueError("twitter/text_only rendering requires text")
    w, h = size
    theme = (template or "").strip().lower()
    dark = "dark" in theme

    if theme == "text_only":
        # QA 2026-12-17: "Text only" story rendered as a tiny light
        # twitter card. It is a plain big-text story: dark canvas, text
        # fitted inside the story safe zone, handle footer.
        img = Image.new("RGB", (w, h), (11, 15, 14))
        d = ImageDraw.Draw(img)
        pad = max(60, w // 12)
        top_reserve = 250 if h > w else pad
        bottom_reserve = 420 if h > w else pad + 60
        body = strip_unsupported_glyphs(text or "")
        size_px = max(56, w // 14)
        while size_px > 32:
            font = _bundled_font("sans", size_px, weight=700)
            lines = _wrap_text(d, body, font, w - 2 * pad)
            line_h = text_bbox_mixed(d, (0, 0), "Ag", font=font)[3] + 10
            if len(lines) * line_h <= h - top_reserve - bottom_reserve:
                break
            size_px -= 4
        font = _bundled_font("sans", size_px, weight=700)
        lines = _wrap_text(d, body, font, w - 2 * pad)
        line_h = text_bbox_mixed(d, (0, 0), "Ag", font=font)[3] + 10
        y = max(top_reserve, (h - len(lines) * line_h) // 2)
        for line in lines:
            bbox = text_bbox_mixed(d, (0, 0), line, font=font)
            draw_text_mixed(d, ((w - (bbox[2] - bbox[0])) // 2, y), line, font=font,
                   fill=(247, 244, 236))
            y += line_h
        handle_text = strip_unsupported_glyphs(handle or "")
        _hf_tmp = _bundled_font("sans", max(28, w // 34))
        while handle_text and text_length_mixed(d, handle_text, font=_hf_tmp) > w - 2 * pad:
            handle_text = handle_text[:-2].rstrip() + "…" if len(handle_text) > 2 else ""
        if handle_text:
            hf = _bundled_font("sans", max(28, w // 34))
            hb = text_bbox_mixed(d, (0, 0), handle_text, font=hf)
            draw_text_mixed(d, ((w - (hb[2] - hb[0])) // 2, h - bottom_reserve + 40),
                   handle_text, font=hf, fill=(0, 208, 158))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return RenderResult(png_bytes=buf.getvalue(),
                            prompt_used="render_twitter_style_v4_text_only")

    # Stories are portrait. We want the *exact same* card layout/line breaks as the normal
    # twitter card, so we render a standard landscape snapshot first, then scale/center it
    # into a portrait canvas (no reflow).
    if _embed_story and h > int(w * 1.15):
        # Wave 39: a 16:9 snapshot scaled to story width left a tiny
        # unreadable card in a sea of slate. A square snapshot keeps
        # the same card layout and fills ~45% of the story height.
        base_w, base_h = 1200, 1200
        base = render_twitter_style_v4(
            text=text,
            title=title,
            display_name=display_name,
            handle=handle,
            verified=verified,
            template=template,
            timestamp_text=timestamp_text,
            size=(base_w, base_h),
            _embed_story=False,
        )
        snap = Image.open(io.BytesIO(base.png_bytes)).convert("RGB")

        # Crop around the card (avoid double outer background inside the story).
        card_w = int(base_w * 0.86)
        card_h = int(base_h * 0.70)
        card_x = (base_w - card_w) // 2
        card_y = (base_h - card_h) // 2
        margin = int(min(base_w, base_h) * 0.07)
        x0 = max(0, card_x - margin)
        y0 = max(0, card_y - margin)
        x1 = min(base_w, card_x + card_w + margin)
        y1 = min(base_h, card_y + card_h + margin)
        snap = snap.crop((x0, y0, x1, y1))

        # Rebuild the same slate background at portrait size.
        bg = Image.new("RGB", (w, h), color=(104, 121, 135))
        bgd = ImageDraw.Draw(bg)
        for yy in range(h):
            a = yy / max(1, h - 1)
            r0 = int(112 * (1 - a) + 92 * a)
            g0 = int(129 * (1 - a) + 109 * a)
            b0 = int(142 * (1 - a) + 124 * a)
            bgd.line((0, yy, w, yy), fill=(r0, g0, b0))

        # Scale the snapshot to fit nicely without distortion.
        max_w = int(w * 0.92)
        max_h = int(h * 0.78)
        sw, sh = snap.size
        scale = min(max_w / max(1, sw), max_h / max(1, sh))
        new_w = max(1, int(sw * scale))
        new_h = max(1, int(sh * scale))
        snap = snap.resize((new_w, new_h), Image.Resampling.LANCZOS)

        px = (w - new_w) // 2
        py = (h - new_h) // 2
        bg.paste(snap, (px, py))

        buf = io.BytesIO()
        bg.save(buf, format="PNG")
        return RenderResult(png_bytes=buf.getvalue(), prompt_used="render_twitter_style_v4_story_embed")

    # Outer background (blue-gray)
    bg = Image.new("RGB", (w, h), color=(104, 121, 135))
    bgd = ImageDraw.Draw(bg)
    for yy in range(h):
        a = yy / max(1, h - 1)
        r0 = int(112 * (1 - a) + 92 * a)
        g0 = int(129 * (1 - a) + 109 * a)
        b0 = int(142 * (1 - a) + 124 * a)
        bgd.line((0, yy, w, yy), fill=(r0, g0, b0))

    # Card geometry (matches the "both cards on a slate background" reference)
    card_w = int(w * 0.86)
    card_h = int(h * 0.70)
    card_x = (w - card_w) // 2
    card_y = (h - card_h) // 2
    radius = max(24, int(min(w, h) * 0.04))

    # Shadow
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle(
        (card_x + 10, card_y + 14, card_x + card_w + 10, card_y + card_h + 14),
        radius=radius + 6,
        fill=(0, 0, 0, 125 if dark else 75),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=18))
    canvas = Image.alpha_composite(bg.convert("RGBA"), shadow)

    # Card fill
    card = Image.new("RGBA", (card_w, card_h), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card)
    if dark:
        top = (23, 36, 48, 255)
        bot = (17, 28, 38, 255)
    else:
        top = (255, 255, 255, 255)
        bot = (252, 252, 252, 255)
    for yy in range(card_h):
        a = yy / max(1, card_h - 1)
        c = tuple(int(top[i] * (1 - a) + bot[i] * a) for i in range(4))
        cd.line((0, yy, card_w, yy), fill=c)

    mask = Image.new("L", (card_w, card_h), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle((0, 0, card_w, card_h), radius=radius, fill=255)

    card_full = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    card_full.paste(card, (card_x, card_y), mask=mask)
    canvas = Image.alpha_composite(canvas, card_full)
    draw = ImageDraw.Draw(canvas)

    # Theme
    text_primary = (245, 247, 250, 255) if dark else (18, 18, 18, 255)
    text_muted = (140, 150, 160, 255) if dark else (120, 125, 132, 255)
    accent = (29, 155, 240, 255)
    icon_muted = (92, 110, 124, 255) if dark else (140, 148, 156, 255)

    # Slightly tighter padding helps keep the hashtag inline like the reference.
    pad_x = int(card_w * 0.045)
    # Pad Y scales from height, but clamp for portrait so we don't waste vertical space.
    pad_y = min(int(card_h * 0.085), int(card_w * 0.07))
    x0 = card_x + pad_x
    x1 = card_x + card_w - pad_x
    y0 = card_y + pad_y

    # Typography: scale mostly from width so the template works for both 16:9 and 9:16 renders.
    name_font = _default_font_bold(max(18, int(card_w * 0.033)))
    handle_font = _default_font(max(16, int(card_w * 0.027)))
    # Body text needs to fit comfortably within the 5-line guard across sizes.
    body_font = _default_font(max(18, int(card_w * 0.043)))
    meta_font = _default_font(max(14, int(card_w * 0.024)))

    # Header
    avatar_d = int(card_w * 0.082)
    av_x = x0
    av_y = y0
    draw.ellipse((av_x, av_y, av_x + avatar_d, av_y + avatar_d), fill=(95, 110, 122, 255))

    dn = strip_unsupported_glyphs(display_name or title or "Agent", name_font) or "Agent"
    hdl = strip_unsupported_glyphs(handle or "", handle_font)
    if hdl and not hdl.startswith("@"):
        hdl = "@" + hdl
    if not hdl:
        slug = re.sub(r"[^a-zA-Z0-9_]+", "", dn.replace(" ", ""))[:15]
        hdl = "@" + (slug.lower() if slug else "agent")

    header_x = av_x + avatar_d + int(pad_x * 0.6)
    name_y = av_y + int(avatar_d * 0.05)
    # Wave 39: long names/handles ran past the card edge (verified
    # check off-card). Ellipsize both to the header box.
    _tmp = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    def _ellipsize(text, font, max_w):
        if text_length_mixed(_tmp, text, font=font) <= max_w:
            return text
        while text and text_length_mixed(_tmp, text + "…", font=font) > max_w:
            text = text[:-1]
        return (text.rstrip() + "…") if text else "…"
    dn = _ellipsize(dn, name_font, x1 - header_x - int(pad_x * 1.2))
    hdl = _ellipsize(hdl, handle_font, x1 - header_x)
    draw_text_mixed(draw, (header_x, name_y), dn, font=name_font, fill=text_primary)
    name_bbox = text_bbox_mixed(draw, (0, 0), dn, font=name_font)

    # Verified check (always)
    vx = header_x + name_bbox[2] + int(pad_x * 0.22)
    vy = name_y + int(name_bbox[3] * 0.18)
    vr = int(name_bbox[3] * 0.28)
    draw.ellipse((vx, vy, vx + vr * 2, vy + vr * 2), fill=accent)

    # Draw a crisp "verified" checkmark with rounded stroke caps.
    # (Two segments: short downstroke then long upstroke.)
    stroke = max(2, int(vr * 0.38))
    p1 = (vx + int(vr * 0.55), vy + int(vr * 1.10))
    p2 = (vx + int(vr * 0.85), vy + int(vr * 1.40))
    p3 = (vx + int(vr * 1.55), vy + int(vr * 0.65))
    draw.line([p1, p2], fill=(255, 255, 255, 255), width=stroke)
    draw.line([p2, p3], fill=(255, 255, 255, 255), width=stroke)
    cap_r = max(1, stroke // 2)
    for (px, py) in (p1, p2, p3):
        draw.ellipse((px - cap_r, py - cap_r, px + cap_r, py + cap_r), fill=(255, 255, 255, 255))

    handle_y = name_y + name_bbox[3] + int(card_h * 0.02)
    draw_text_mixed(draw, (header_x, handle_y), hdl, font=handle_font, fill=text_muted)
    handle_bbox = text_bbox_mixed(draw, (0, 0), hdl, font=handle_font)

    # Footer layout: date only (icons removed; user requested removing bottom UI)
    meta_h = text_bbox_mixed(draw, (0, 0), "Ag", font=meta_font)[3]
    footer_bottom = card_y + card_h - pad_y
    meta_y = footer_bottom - meta_h
    body_max_y = meta_y - int(card_h * 0.03)

    # Body: rich wrap + inline hashtag coloring
    max_body_w = x1 - x0
    tmp = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    space_w = text_bbox_mixed(tmp, (0, 0), " ", font=body_font)[2]

    def tw(s: str) -> int:
        return text_bbox_mixed(tmp, (0, 0), s, font=body_font)[2]

    def wrap_rich(par: str) -> list[list[tuple[str, bool]]]:
        tokens = re.split(r"(\s+)", (par or "").strip())
        lines: list[list[tuple[str, bool]]] = []
        cur: list[tuple[str, bool]] = []
        cur_w = 0

        expanded: list[str] = []
        for tok in tokens:
            while tok and not tok.isspace() and tw(tok) > max_body_w:
                cut = max(1, len(tok) - 1)
                while cut > 1 and tw(tok[:cut]) > max_body_w:
                    cut -= 1
                expanded.append(tok[:cut])
                tok = tok[cut:]
            expanded.append(tok)
        for tok in expanded:
            if tok == "" or tok.isspace():
                continue
            is_hash = tok.startswith("#")
            w_tok = tw(tok)
            w_trial = cur_w + (space_w if cur else 0) + w_tok
            if cur and w_trial > max_body_w:
                lines.append(cur)
                cur = [(tok, is_hash)]
                cur_w = w_tok
            else:
                if cur:
                    cur.append((" ", False))
                    cur_w += space_w
                cur.append((tok, is_hash))
                cur_w += w_tok

        if cur:
            lines.append(cur)
        return lines

    paragraphs = [p for p in strip_unsupported_glyphs(text or "").replace("\r", "").split("\n") if p.strip()]
    header_bottom = max(av_y + avatar_d, handle_y + handle_bbox[3])
    body_top_y = header_bottom + int(card_h * 0.07)
    # Shrink the body font until the copy fits the card (QA 2026-12-17:
    # long copy used to raise text_too_long and produce NO image).
    # wrap_rich/tw read body_font from the enclosing scope.
    while True:
        rich_lines = []
        for p in paragraphs:
            rich_lines.extend(wrap_rich(p))
        line_h = text_bbox_mixed(tmp, (0, 0), "Ag", font=body_font)[3]
        gap = int(line_h * 0.10)
        needed = len(rich_lines) * (line_h + gap)
        if body_top_y + needed <= body_max_y or body_font.size <= 22:
            break
        body_font = _default_font(max(22, body_font.size - 3))
    if body_top_y + len(rich_lines) * (line_h + gap) > body_max_y:
        # Extreme copy at minimum size: keep what fits, mark the cut.
        max_lines = max(1, int((body_max_y - body_top_y) // max(1, line_h + gap)))
        rich_lines = rich_lines[:max_lines]
        if rich_lines:
            rich_lines[-1] = rich_lines[-1] + [(" \u2026", False)]
    y = body_top_y
    for parts in rich_lines:
        xx = x0
        for tok, is_hash in parts:
            draw_text_mixed(draw, (xx, y), tok, font=body_font, fill=accent if is_hash else text_primary)
            xx += tw(tok)
        y += line_h + gap


    def _default_date() -> str:
        return datetime.now().strftime("%d %b %Y").lstrip("0").replace(" 0", " ")

    # Date (no views)
    ts = strip_unsupported_glyphs(timestamp_text or "", meta_font) or _default_date()
    draw_text_mixed(draw, (x0, meta_y), ts, font=meta_font, fill=text_muted)

    out = canvas.convert("RGB")
    buf = io.BytesIO()
    out.save(buf, format="PNG")
    return RenderResult(png_bytes=buf.getvalue(), prompt_used="render_twitter_style_v4")
