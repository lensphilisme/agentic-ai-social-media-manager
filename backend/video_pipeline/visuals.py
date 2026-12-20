"""Visual supply chain + caption-only QA gate for video templates.

Why this module exists (user report, 2026-12-17): a What-If render came
back as narration + captions over a flat dark colour — "NO video visual,
only captions — unable to use." Root cause: every shipped template's
pipeline ``render_style`` is ``"moneyprinter"``, and that path's local
media pool was per-sentence *solid-colour* base segments (no stock key,
no AI-video key). The script judge and the post-render score only ever
looked at text, so a caption-only video passed QA and was publishable.

The finished-video rule is: silent visual + our narration + our
captions. This module owns the visual layer for the local/free paths:

Supply chain, in priority order (never caption-only, never black):

a. **Muse gateway image** (free) — when a DB session is supplied and
   ``AI_PROVIDER=muse`` (the gateway is the configured provider), one
   ``kind="image"`` gateway request per scene; the returned still gets
   a slow Ken Burns move so it is a moving visual, not a frozen card.
b. **Locally generated motion art** — deterministic PIL scene art
   (template palette + topic motif: planet, waves, bars, sunrise,
   evidence card, blocks, spotlight…) rendered per sentence and moved
   with ffmpeg zoompan (slow push-in / drift). No key, no network, $0.
   The focal subject sits in the upper-middle of the frame and the
   lower third is kept calm/dark so burned captions stay readable and
   never cover the focal point.
c. **Honest fail** — if even local generation cannot run (no ffmpeg /
   Pillow), :class:`VisualSupplyError` is raised. A solid-colour or
   black segment is never substituted silently.

QA gate: :func:`analyze_video_visuals` samples frames and measures
dominant-colour coverage, significant-colour count, luminance spread
and inter-frame motion. A solid background with only caption text on
it (dominant colour >= 86% of pixels, <= 10 significant colours) is
``caption_only`` and fails; a near-black frame fails as ``blank``.
:func:`assert_visual_layer` raises :class:`CaptionOnlyVideoError`.
The judge (``backend/orchestrator/judge.py`` ``visual_qa=``), the
autonomous wire (``backend/orchestrator/motion_video.py``) and the
publish path (``backend/publishing.py``) all hard-fail on it.
"""
from __future__ import annotations

import hashlib
import logging
import math
import os
import random
import re
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

logger = logging.getLogger(__name__)

# Small hosts (Render free, 512 MB) render 720x1280 — 1080x1920
# multi-pass encodes OOM-kill the web process. VIDEO_CANVAS=1080
# forces full size anywhere.
CANVAS_W, CANVAS_H = ((720, 1280) if os.environ.get("RENDER")
                      and os.environ.get("VIDEO_CANVAS") != "1080"
                      else (1080, 1920))

#: Visual sources, in supply-chain priority order.
SOURCE_GATEWAY = "muse_gateway_image"
SOURCE_LOCAL = "local_motion_art"


class VisualSupplyError(RuntimeError):
    """No visual could be supplied — the render must fail, not go blank."""


class CaptionOnlyVideoError(RuntimeError):
    """The finished video has no visual layer (captions on flat colour)."""


# ---------------------------------------------------------------------------
# Palettes + motifs per template (from each template's visual grammar)
# ---------------------------------------------------------------------------

# (bg_top, bg_bottom, accent, accent2, focal_light)
_PALETTES: dict[str, list[tuple]] = {
    "zack-d-style": [  # flat teal/cyan studio + warm earthy contrast
        ((16, 92, 110), (8, 44, 66), (255, 166, 66), (255, 214, 120), (225, 245, 248)),
        ((20, 110, 128), (10, 52, 84), (255, 120, 70), (255, 196, 96), (235, 250, 250)),
        ((14, 70, 120), (6, 30, 62), (120, 210, 255), (255, 170, 90), (230, 244, 255)),
    ],
    "crayo-style": [  # saturated gameplay: lava / ice / sandstone / sky
        ((38, 120, 200), (16, 60, 130), (255, 122, 26), (120, 230, 160), (240, 250, 255)),
        ((24, 150, 160), (12, 70, 96), (255, 180, 40), (255, 110, 80), (238, 252, 248)),
        ((70, 90, 210), (30, 36, 120), (255, 150, 40), (140, 240, 200), (240, 246, 255)),
    ],
    "documentary-style": [  # one saturated ground + complementary accent
        ((18, 24, 84), (10, 12, 48), (255, 92, 168), (255, 214, 64), (238, 240, 255)),
        ((96, 32, 140), (48, 16, 84), (255, 214, 64), (96, 230, 220), (248, 240, 255)),
        ((10, 110, 130), (6, 54, 76), (255, 120, 90), (255, 224, 110), (236, 250, 250)),
    ],
    "motivation-style": [  # dark field, warm skin/light, crushed blacks
        ((26, 20, 18), (8, 6, 6), (255, 176, 84), (255, 214, 150), (255, 238, 214)),
        ((30, 22, 34), (10, 8, 16), (255, 160, 90), (200, 170, 255), (250, 238, 226)),
        ((18, 26, 30), (6, 10, 14), (255, 190, 100), (130, 220, 220), (246, 244, 232)),
    ],
    "finance-authority-style": [  # muted documentary + one saturated accent
        ((44, 40, 36), (20, 18, 16), (232, 184, 64), (120, 220, 140), (244, 240, 230)),
        ((36, 40, 48), (16, 18, 24), (240, 196, 72), (255, 120, 90), (240, 242, 246)),
        ((52, 38, 30), (24, 17, 13), (238, 190, 70), (140, 210, 170), (246, 240, 230)),
    ],
    "story-style": [  # archival grey/sepia, evidence-first
        ((52, 50, 48), (22, 21, 20), (255, 150, 60), (214, 204, 188), (240, 236, 226)),
        ((48, 44, 40), (20, 18, 16), (255, 160, 70), (190, 200, 214), (238, 234, 224)),
        ((40, 46, 52), (17, 20, 24), (255, 150, 60), (205, 214, 226), (238, 240, 244)),
    ],
}
_DEFAULT_PALETTES = _PALETTES["zack-d-style"]

_TEMPLATE_MOTIF = {
    "zack-d-style": "planet",
    "crayo-style": "blocks",
    "documentary-style": "planet",
    "motivation-style": "spotlight",
    "finance-authority-style": "bars",
    "story-style": "document",
}

_MOTIF_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("planet", ("moon", "planet", "earth", "space", "orbit", "star", "sun vanished",
                "gravity", "asteroid", "mars", "universe", "cosmos")),
    ("waves", ("ocean", "tide", "sea", "water", "flood", "wave", "river", "rain")),
    ("bars", ("money", "company", "debt", "bank", "budget", "dollar", "$", "empire",
              "bought", "price", "cost", "saved", "income", "finance", "market")),
    ("document", ("tape", "interrogation", "detective", "suspect", "evidence",
                  "silence", "record", "document", "photo", "case", "crime")),
    ("sunrise", ("waiting", "start", "life", "morning", "journey", "future",
                 "habit", "discipline", "dream", "goal")),
    ("blocks", ("game", "run", "jump", "level", "parkour", "play")),
]


#: Templates whose visual identity IS the motif (gameplay run, talking
#: head, evidence card, finance bars) — topic keywords do not override.
_IDENTITY_MOTIF_TEMPLATES = {
    "crayo-style", "motivation-style", "finance-authority-style", "story-style",
}


def motif_for(text: str, template_key: str | None = None) -> str:
    """Pick the scene motif.

    Identity templates keep their motif; What-If / documentary scenes
    follow topic keywords (planet, waves, bars…) so the visual tracks
    the idea being narrated.
    """
    if template_key in _IDENTITY_MOTIF_TEMPLATES:
        return _TEMPLATE_MOTIF[template_key]
    low = (text or "").lower()
    for motif, words in _MOTIF_KEYWORDS:
        for w in words:
            if w == "$":
                if "$" in low:
                    return motif
            elif re.search(rf"\b{re.escape(w)}\b", low):
                return motif
    return _TEMPLATE_MOTIF.get(template_key or "", "planet")


def split_scenes(script: str) -> list[str]:
    """One scene per sentence (mirrors the moneyprinter sentence split)."""
    text = re.sub(r"\[pause:\s*[\d.]+s\]", "", script or "").strip()
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+|\n+", text) if p.strip()]
    return parts or ([text] if text else [])


def _tags(sentence: str) -> list[str]:
    stop = {"the", "a", "an", "and", "or", "of", "to", "in", "on", "for",
            "with", "at", "by", "is", "are", "was", "were", "it", "its",
            "this", "that", "you", "your", "what", "how", "why", "would",
            "could", "every", "than", "then", "from", "into", "over"}
    return [w for w in re.findall(r"[A-Za-z][A-Za-z'-]{2,}|\$?\d[\d,.]*%?",
                                  sentence or "")
            if w.lower() not in stop][:12]


# ---------------------------------------------------------------------------
# Local scene art (PIL) — intentional, topic-aware, caption-safe
# ---------------------------------------------------------------------------

def _lerp(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _gradient(w: int, h: int, top: tuple, bottom: tuple):
    from PIL import Image

    col = Image.new("RGB", (1, h))
    for y in range(h):
        col.putpixel((0, y), _lerp(top, bottom, y / max(1, h - 1)))
    return col.resize((w, h))


def _glow(img, cx: int, cy: int, radius: int, colour: tuple, alpha: int = 110):
    from PIL import Image, ImageDraw, ImageFilter

    # Half-size layer + blur, upscaled: a full-frame RGBA layer plus a
    # radius-280 Gaussian blur is a needless ~30MB transient on 512MB hosts.
    small = Image.new("RGBA", (max(1, img.width // 2), max(1, img.height // 2)),
                      (0, 0, 0, 0))
    d = ImageDraw.Draw(small)
    r2 = radius // 2
    d.ellipse([cx // 2 - r2, cy // 2 - r2, cx // 2 + r2, cy // 2 + r2],
              fill=colour + (alpha,))
    img.alpha_composite(
        small.filter(ImageFilter.GaussianBlur(max(1, radius // 4)))
        .resize(img.size))


def _particles(d, rng: random.Random, w: int, h: int, colour: tuple, n: int = 130):
    for _ in range(n):
        x, y = rng.uniform(0, w), rng.uniform(0, h * 0.78)
        r = rng.uniform(1.2, 4.2)
        a = rng.randint(70, 220)
        d.ellipse([x - r, y - r, x + r, y + r], fill=colour + (a,))


def _planet(img, d, cx, cy, r, pal, rng, phase: float):
    top, bottom, accent, accent2, light = pal
    # Orbit rings behind the planet.
    for i, rr in enumerate((1.35, 1.62)):
        box = [cx - r * rr, cy - r * rr * 0.42, cx + r * rr, cy + r * rr * 0.42]
        d.arc(box, start=195, end=345, fill=accent2 + (150 - i * 50,), width=5)
    # Sphere: smooth vertical gradient clipped to the circle.
    from PIL import Image, ImageDraw as _ID

    sphere = _gradient(2 * r, 2 * r, light, _lerp(accent, bottom, 0.25))
    mask = Image.new("L", (2 * r, 2 * r), 0)
    _ID.Draw(mask).ellipse([0, 0, 2 * r, 2 * r], fill=255)
    img.paste(sphere, (cx - r, cy - r), mask)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=light + (200,), width=4)
    # Craters / surface detail.
    for _ in range(14):
        ang, dist = rng.uniform(0, 6.28), rng.uniform(0, 0.78) * r
        x, y = cx + dist * math.cos(ang), cy + dist * math.sin(ang) * 0.92
        cr = rng.uniform(10, 42)
        d.ellipse([x - cr, y - cr * 0.8, x + cr, y + cr * 0.8],
                  fill=_lerp(accent, bottom, 0.45) + (120,))
    # Terminator shadow sweeping with scene phase (transformation in place).
    sx = cx + (phase - 0.5) * 1.1 * r
    d.ellipse([sx - r * 0.78, cy - r, sx + r * 0.78, cy + r],
              fill=bottom + (64,))
    # Ring in front + small companion moon.
    box = [cx - r * 1.5, cy - r * 0.62, cx + r * 1.5, cy + r * 0.62]
    d.arc(box, start=15, end=165, fill=accent2 + (230,), width=10)
    mx, my, mr = cx + r * 1.25, cy - r * 1.15, r * 0.24
    d.ellipse([mx - mr, my - mr, mx + mr, my + mr], fill=light + (255,))
    d.ellipse([mx - mr * 0.3, my - mr * 0.4, mx + mr * 0.5, my + mr * 0.4],
              fill=_lerp(light, bottom, 0.35) + (160,))


def _waves(img, d, w, h, pal, rng, phase: float):
    top, bottom, accent, accent2, light = pal
    cx, cy, r = w // 2, int(h * 0.34), 190
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=accent2 + (255,))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=light + (160,), width=4)
    for layer in range(5):
        base = h * (0.52 + layer * 0.085)
        amp = 34 + layer * 9
        pts = [(0, h)]
        for x in range(0, w + 24, 24):
            y = base + amp * math.sin(x / 150.0 + phase * 6.28 + layer * 1.1)
            pts.append((x, y))
        pts.append((w, h))
        colour = _lerp(accent, bottom, layer / 5.5)
        d.polygon(pts, fill=colour + (235,))
        crest = [(x, base + amp * math.sin(x / 150.0 + phase * 6.28 + layer * 1.1))
                 for x in range(0, w + 24, 24)]
        d.line(crest, fill=light + (170 - layer * 22,), width=5)


def _bars(img, d, w, h, pal, rng, phase: float):
    top, bottom, accent, accent2, light = pal
    base_y, n = int(h * 0.66), 6
    bw, gap = 118, 34
    x0 = (w - (n * bw + (n - 1) * gap)) // 2
    tops = []
    for i in range(n):
        frac = 0.22 + 0.13 * i + rng.uniform(-0.03, 0.05)
        bh = int(h * 0.42 * frac)
        x = x0 + i * (bw + gap)
        colour = accent if i == n - 1 else _lerp(accent2, bottom, 0.25 + i * 0.06)
        d.rounded_rectangle([x, base_y - bh, x + bw, base_y], radius=16,
                            fill=colour + (255,))
        d.rounded_rectangle([x, base_y - bh, x + bw, base_y - bh + 22], radius=10,
                            fill=light + (120,))
        tops.append((x + bw // 2, base_y - bh - 46))
    d.line(tops, fill=light + (255,), width=9, joint="curve")
    for (x, y) in tops:
        d.ellipse([x - 17, y - 17, x + 17, y + 17], fill=accent + (255,),
                  outline=light + (255,), width=5)
    # Coins.
    for i in range(4):
        x = int(w * (0.2 + 0.2 * i)) + rng.randint(-30, 30)
        y = int(h * 0.2) + rng.randint(-36, 36)
        r = rng.randint(44, 72)
        d.ellipse([x - r, y - r, x + r, y + r], fill=accent + (255,),
                  outline=light + (220,), width=6)
        d.ellipse([x - r * 0.62, y - r * 0.62, x + r * 0.62, y + r * 0.62],
                  outline=_lerp(accent, bottom, 0.4) + (255,), width=7)
    d.line([x0 - 30, base_y + 4, w - x0 + 30, base_y + 4], fill=light + (200,), width=6)


def _sunrise(img, d, w, h, pal, rng, phase: float):
    top, bottom, accent, accent2, light = pal
    cx, horizon, r = w // 2, int(h * 0.58), 250
    for i in range(9):  # rays
        ang = math.pi * (0.08 + 0.105 * i)
        x1, y1 = cx + (r + 40) * math.cos(ang), horizon - (r + 40) * math.sin(ang)
        x2, y2 = cx + (r + 150) * math.cos(ang), horizon - (r + 150) * math.sin(ang)
        d.line([x1, y1, x2, y2], fill=accent2 + (200,), width=13)
    d.pieslice([cx - r, horizon - r, cx + r, horizon + r], start=180, end=360,
               fill=accent + (255,))
    d.pieslice([cx - r * 0.72, horizon - r * 0.72, cx + r * 0.72, horizon + r * 0.72],
               start=180, end=360, fill=accent2 + (255,))
    # Hills + path to the horizon.
    d.polygon([(0, h), (0, horizon + 60), (w * 0.42, horizon - 30),
               (w * 0.58, horizon - 30), (w, horizon + 60), (w, h)],
              fill=_lerp(bottom, accent, 0.22) + (255,))
    d.polygon([(cx - 46, horizon), (cx + 46, horizon),
               (cx + 300, h), (cx - 300, h)], fill=light + (215,))
    for i in range(5):
        y = horizon + 90 + i * 130
        half = 60 + i * 52
        d.line([cx - half, y, cx + half, y], fill=_lerp(accent, bottom, 0.3) + (200,),
               width=10)


def _document(img, d, w, h, pal, rng, phase: float):
    top, bottom, accent, accent2, light = pal
    x0, y0, x1, y1 = int(w * 0.17), int(h * 0.13), int(w * 0.83), int(h * 0.55)
    d.rounded_rectangle([x0 + 18, y0 + 22, x1 + 18, y1 + 22], radius=26,
                        fill=(0, 0, 0, 130))
    d.rounded_rectangle([x0, y0, x1, y1], radius=26, fill=light + (255,))
    d.rectangle([x0, y0, x1, y0 + 92], fill=accent + (255,))  # header band
    # Evidence lines (bars, never fake text) + one highlighted line.
    for i in range(9):
        y = y0 + 150 + i * 74
        if y > y1 - 60:
            break
        length = rng.uniform(0.45, 0.92) * (x1 - x0 - 110)
        colour = accent if i == 4 else _lerp(bottom, light, 0.35)
        d.rounded_rectangle([x0 + 55, y, x0 + 55 + length, y + 30], radius=15,
                            fill=colour + (255,))
    # Waveform strip under the card (the tape).
    wy = int(h * 0.615)  # above the caption band
    for i in range(28):
        x = int(w * 0.14) + i * int(w * 0.026)
        bh = 26 + 120 * abs(math.sin(i * 0.9 + phase * 6.28)) * rng.uniform(0.6, 1.0)
        if i == 17:  # the pause
            bh = 10
        d.rounded_rectangle([x, wy - bh / 2, x + 15, wy + bh / 2], radius=7,
                            fill=(accent if i == 17 else accent2) + (255,))


def _blocks(img, d, w, h, pal, rng, phase: float):
    top, bottom, accent, accent2, light = pal
    # First-person forward run: a block path converging to the horizon,
    # saturated cubes stacked either side, lava strip below.
    horizon = int(h * 0.4)
    cx = w // 2
    d.rectangle([0, horizon, w, h], fill=_lerp(bottom, accent2, 0.22) + (255,))
    # Lava glow at the bottom of the run.
    d.rectangle([0, int(h * 0.8), w, h], fill=(255, 96, 40, 90))
    # Central path (trapezoid) with step bands rushing toward camera.
    d.polygon([(cx - 70, horizon), (cx + 70, horizon),
               (cx + 430, h), (cx - 430, h)],
              fill=_lerp(accent2, light, 0.25) + (255,))
    for row in range(8):
        t0, t1 = row / 8, (row + 0.55) / 8
        y0 = horizon + int(t0 ** 1.6 * (h - horizon))
        y1 = horizon + int(t1 ** 1.6 * (h - horizon))
        half0 = 70 + t0 * 360
        half1 = 70 + t1 * 360
        colour = accent if row % 2 == 0 else _lerp(accent2, bottom, 0.15)
        d.polygon([(cx - half0, y0), (cx + half0, y0),
                   (cx + half1, y1), (cx - half1, y1)],
                  fill=colour + (255,))
    # Side cube stacks, bigger near the camera.
    for side in (-1, 1):
        for row in range(6):
            t = row / 5
            y = horizon + int(t ** 1.5 * h * 0.42)
            s = int(60 + t * 210)
            x = cx + side * int(150 + t * 330)
            colour = [accent, accent2, _lerp(accent, light, 0.3),
                      (255, 96, 40)][(row + (side > 0)) % 4]
            d.rectangle([x - s // 2, y - s, x + s // 2, y],
                        fill=colour + (255,), outline=bottom + (170,), width=5)
            d.polygon([(x - s // 2, y - s), (x - s // 2 + s // 3, y - s - s // 3),
                       (x + s // 2 + s // 3, y - s - s // 3), (x + s // 2, y - s)],
                      fill=_lerp(colour, light, 0.45) + (255,))
            d.rectangle([x - s // 2, y - s, x + s // 2, y - s + max(10, s // 5)],
                        fill=light + (100,))
    # Floating cubes in the sky.
    for _ in range(6):
        x, y = rng.uniform(w * 0.06, w * 0.86), rng.uniform(h * 0.08, h * 0.3)
        s = rng.uniform(54, 120)
        colour = [accent, accent2, light][rng.randrange(3)]
        d.rectangle([x, y, x + s, y + s], fill=colour + (235,),
                    outline=bottom + (180,), width=4)
        d.polygon([(x, y), (x + s * 0.4, y - s * 0.4), (x + s * 1.4, y - s * 0.4),
                   (x + s, y)], fill=_lerp(colour, light, 0.4) + (235,))


def _spotlight(img, d, w, h, pal, rng, phase: float):
    top, bottom, accent, accent2, light = pal
    cx = w // 2
    # Light cone + speaker silhouette (head/shoulders, warm rim).
    d.polygon([(cx - 90, 60), (cx + 90, 60), (cx + 470, int(h * 0.72)),
               (cx - 470, int(h * 0.72))], fill=accent2 + (34,))
    d.ellipse([cx - 120, 30, cx + 120, 110], fill=accent2 + (220,))
    head_r, head_y = 215, int(h * 0.36)
    d.ellipse([cx - head_r - 14, head_y - head_r - 14, cx + head_r + 14,
               head_y + head_r + 14], outline=accent + (255,), width=12)
    d.ellipse([cx - head_r, head_y - head_r, cx + head_r, head_y + head_r],
              fill=_lerp(bottom, accent, 0.38) + (255,))
    d.pieslice([cx - 430, int(h * 0.44), cx + 430, int(h * 0.44) + 860],
               start=180, end=360, fill=_lerp(bottom, accent, 0.3) + (255,))
    d.arc([cx - 430, int(h * 0.44), cx + 430, int(h * 0.44) + 860],
          start=180, end=360, fill=accent + (255,), width=12)
    # Desk line + mic.
    desk_y = int(h * 0.68)
    d.rectangle([int(w * 0.08), desk_y, int(w * 0.92), desk_y + 26],
                fill=_lerp(bottom, light, 0.25) + (255,))
    mx = cx + 330
    d.line([mx, desk_y, mx - 60, desk_y - 300], fill=light + (255,), width=16)
    d.rounded_rectangle([mx - 118, desk_y - 430, mx - 6, desk_y - 270], radius=56,
                        fill=_lerp(bottom, light, 0.2) + (255,),
                        outline=accent + (255,), width=8)


_MOTIF_DRAW = {
    "planet": lambda img, d, w, h, pal, rng, ph: _planet(
        img, d, w // 2, int(h * 0.4), 320, pal, rng, ph),
    "waves": _waves,
    "bars": _bars,
    "sunrise": _sunrise,
    "document": _document,
    "blocks": _blocks,
    "spotlight": _spotlight,
}


def render_scene_art(*, topic: str, sentence: str, template_key: str | None,
                     scene_index: int, out_path: str | Path,
                     size: tuple[int, int] = (CANVAS_W, CANVAS_H)) -> Path:
    """Render one deterministic scene still (PNG) for a script sentence.

    Focal subject in the upper-middle; the lower ~35% is darkened so
    burned captions (lower third / centre-low) stay readable and never
    cover the focal point. No text is drawn — captions are added by
    the caption burn, never by the visual generator.
    """
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:  # honest fail, never a blank substitute
        raise VisualSupplyError(
            "Pillow is not installed — local visual generation cannot run "
            "and no blank/caption-only video will be substituted."
        ) from exc
    w, h = size
    palettes = _PALETTES.get(template_key or "", _DEFAULT_PALETTES)
    seed_src = f"{template_key}|{topic}|{sentence}|{scene_index}"
    seed = int(hashlib.sha256(seed_src.encode()).hexdigest()[:12], 16)
    rng = random.Random(seed)
    pal = palettes[scene_index % len(palettes)]
    top, bottom, accent, accent2, light = pal
    img = _gradient(w, h, top, bottom).convert("RGBA")
    _glow(img, w // 2, int(h * 0.4), 560, accent, alpha=86)
    # Motif draws on a transparent overlay composited over the ground:
    # ImageDraw replaces (not blends) alpha, so drawing translucent
    # shapes straight onto the image would turn them solid.
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay, "RGBA")
    _particles(d, rng, w, h, light)
    motif = motif_for(f"{topic} {sentence}", template_key)
    phase = (scene_index % 4) / 3.0
    _MOTIF_DRAW[motif](overlay, d, w, h, pal, rng, phase)
    img.alpha_composite(overlay)
    # Caption-safe lower third: calm dark falloff, focal stays above it.
    shade = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    y_start = int(h * 0.62)
    for y in range(y_start, h):
        a = int(150 * (y - y_start) / max(1, h - y_start))
        sd.line([(0, y), (w, y)], fill=(4, 6, 10, a))
    img.alpha_composite(shade)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out, "PNG")
    return out


# ---------------------------------------------------------------------------
# Motion: Ken Burns over a still (gateway image or local art)
# ---------------------------------------------------------------------------

def render_motion_clip(image_path: str | Path, out_path: str | Path, *,
                       duration_s: float = 12.0, variant: int = 0,
                       ffmpeg: str = "ffmpeg") -> Path:
    """Slow drift over a still -> silent canvas-size MP4 segment.

    Animated crop window over a 12%-overscaled still (see below for
    why not zoompan). Variants alternate drift direction so
    consecutive scenes do not move identically.
    """
    if shutil.which(ffmpeg) is None:
        raise VisualSupplyError(
            "ffmpeg is not installed — no visual segment can be rendered "
            "and no blank/caption-only video will be substituted."
        )
    dur = max(1.0, float(duration_s))
    # Crop-drift over a 12%-overscaled still instead of zoompan:
    # zoompan buffers/scales every frame at supersample size and was a
    # top memory/time cost on the 512MB free tier; an animated crop
    # window gives the same slow push/drift feel for a fraction of the
    # RAM. Variants alternate drift direction / diagonal.
    big_w = int(CANVAS_W * 1.12) // 2 * 2
    big_h = int(CANVAS_H * 1.12) // 2 * 2
    if variant % 3 == 1:
        x = f"(in_w-out_w)*(1-t/{dur:.2f})"
        y = "(in_h-out_h)/2"
    elif variant % 3 == 2:
        x = f"(in_w-out_w)*(t/{dur:.2f})"
        y = f"(in_h-out_h)*(1-t/{dur:.2f})"
    else:
        x = f"(in_w-out_w)*(t/{dur:.2f})"
        y = "(in_h-out_h)/2"
    vf = (
        f"scale={big_w}:{big_h}:force_original_aspect_ratio=increase,"
        f"crop={big_w}:{big_h},fps=24,"
        f"crop={CANVAS_W}:{CANVAS_H}:x='{x}':y='{y}',"
        f"setsar=1,format=yuv420p"
    )
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    # -g 24: a keyframe every second so the assembly step can
    # stream-copy trim segments instead of re-encoding them.
    cmd = [ffmpeg, "-y", "-filter_threads", "1", "-loop", "1", "-i", str(image_path),
           "-vf", vf, "-t", f"{dur:.2f}", "-an",
           "-c:v", "libx264", "-preset", "ultrafast", "-threads", "1",
           "-crf", "26", "-g", "24", str(out)]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if result.returncode != 0 or not out.exists() or out.stat().st_size == 0:
        raise VisualSupplyError(
            f"ffmpeg failed rendering visual segment {out.name} "
            f"(exit {result.returncode}): {(result.stderr or '').strip()[-600:]}"
        )
    return out


# ---------------------------------------------------------------------------
# Supply chain (a) Muse gateway image -> (b) local motion art -> (c) fail
# ---------------------------------------------------------------------------

def gateway_image_prompt(*, topic: str, sentence: str,
                         template_key: str | None) -> str:
    """Prompt for one silent, text-free scene still via the gateway."""
    visual = ""
    if template_key:
        try:
            from backend.video_pipeline.video_templates import get_video_template

            block = get_video_template(template_key).prompt_block
            visual = block.split("\nSCRIPT:", 1)[0].strip()[:1100]
        except Exception:  # noqa: BLE001 - prompt enrichment is optional
            visual = ""
    return (
        "Generate one vertical 9:16 still image (no text, no captions, no "
        "words, no letters, no watermark) as the visual for this scene of "
        f"a short video about {topic or 'the topic'}. Scene: {sentence} "
        "One clear focal subject in the upper-middle of the frame, calm "
        "darker lower third (captions are added separately). "
        + visual
    ).strip()


def fetch_gateway_scene_image(db, *, user_id: int | None, prompt: str,
                              out_path: str | Path,
                              timeout_s: float | None = None) -> Path | None:
    """One ``kind="image"`` Muse gateway request -> local image file.

    Returns None (caller falls back to local art) on any gateway
    failure/timeout — the gateway is the preferred free source, never
    a single point of failure that blanks the video.
    """
    try:
        from backend.gateway import service as gateway

        row = gateway.enqueue(
            db, kind="image",
            prompt={"prompt": prompt},
            params={"aspect_ratio": "9:16", "purpose": "video_scene_visual"},
            user_id=user_id,
        )
        done = gateway.wait_for_result(db, request_id=row.id,
                                       timeout_s=timeout_s)
        media_url = (done.media_url or "").strip()
        if not media_url:
            logger.warning("gateway image request %s returned no media", row.id)
            return None
        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        if media_url.startswith("/media-files/"):
            from backend.media_engine.storage import get_media_storage

            got = get_media_storage().get_bytes(
                key=media_url[len("/media-files/"):])
            if not got:
                return None
            out.write_bytes(got[0])
        elif media_url.startswith(("https://", "http://")):
            req = urllib.request.Request(media_url, method="GET")
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = resp.read(25 * 1024 * 1024 + 1)
            if len(data) > 25 * 1024 * 1024:
                logger.warning("gateway image too large; using local art")
                return None
            out.write_bytes(data)
        else:
            return None
        if out.stat().st_size == 0:
            return None
        # Validate + downscale before it becomes the visual: gateway
        # stills can be multi-megapixel PNGs whose full decode (plus
        # ffmpeg scale) spikes RAM on 512MB hosts. Cap at 1.5x canvas.
        from PIL import Image

        with Image.open(out) as im:
            im.verify()
        with Image.open(out) as im:
            im = im.convert("RGB")
            im.thumbnail((CANVAS_W * 3 // 2, CANVAS_H * 3 // 2))
            im.save(out, "JPEG", quality=88)
        return out
    except Exception as exc:  # noqa: BLE001 - fall back to local art, logged
        logger.warning("gateway scene image unavailable (%s); "
                       "using local motion art", exc)
        return None


def _gateway_enabled(db) -> bool:
    if db is None:
        return False
    try:
        from config.settings import settings

        return (settings.ai_provider or "").strip().lower() == "muse"
    except Exception:  # noqa: BLE001
        return False


def build_visual_segments(script: str, out_dir: str | Path, *,
                          topic: str | None = None,
                          template_key: str | None = None,
                          db=None, user_id: int | None = None,
                          use_gateway: bool | None = None,
                          gateway_timeout_s: float | None = None,
                          image_provider=None,
                          segment_seconds: float = 8.0) -> list[dict]:
    """One moving visual segment per script sentence (media-pool clips).

    Drop-in replacement for the old solid-colour base segments: each
    clip dict carries ``path`` + ``tags`` for ``match_footage`` plus
    ``visual_layer=True``, ``visual_source`` (gateway vs local art)
    and ``generated_base=False`` — these are real visuals, labelled
    honestly, never presented as stock/AI footage they are not.

    ``image_provider(prompt, out_path) -> Path | None`` is injectable
    for tests; by default the Muse gateway is used when ``db`` is
    given and ``AI_PROVIDER=muse`` (``use_gateway`` overrides).
    """
    scenes = split_scenes(script)
    if not scenes:
        raise VisualSupplyError("No script sentences — no visual scenes to build.")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    topic = (topic or "").strip()
    gateway_on = _gateway_enabled(db) if use_gateway is None else bool(use_gateway)
    clips: list[dict] = []
    for i, sentence in enumerate(scenes):
        still: Path | None = None
        source = SOURCE_LOCAL
        if image_provider is not None or gateway_on:
            prompt = gateway_image_prompt(topic=topic, sentence=sentence,
                                          template_key=template_key)
            candidate = out_dir / f"visual-scene-{i + 1}-gateway.png"
            if image_provider is not None:
                try:
                    still = image_provider(prompt, candidate)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("scene image provider failed (%s); "
                                   "using local motion art", exc)
                    still = None
            else:
                still = fetch_gateway_scene_image(
                    db, user_id=user_id, prompt=prompt, out_path=candidate,
                    timeout_s=gateway_timeout_s)
            if still is not None and Path(still).is_file():
                source = SOURCE_GATEWAY
            else:
                still = None
        if still is None:
            still = render_scene_art(
                topic=topic, sentence=sentence, template_key=template_key,
                scene_index=i, out_path=out_dir / f"visual-scene-{i + 1}.png")
            source = SOURCE_LOCAL
        clip_path = render_motion_clip(
            still, out_dir / f"visual-seg-{i + 1}.mp4",
            duration_s=segment_seconds, variant=i)
        clips.append({
            "path": str(clip_path),
            "tags": _tags(sentence),
            "generated_base": False,
            "visual_layer": True,
            "visual_source": source,
            "scene_index": i,
            "sentence": sentence,
            "still_path": str(still),
        })
    return clips


def visual_source_summary(clips: list[dict]) -> dict:
    """Render-result visual flag: present + where each scene came from."""
    sources = [c.get("visual_source") for c in clips or []]
    return {
        "visual_layer": bool(clips) and all(c.get("visual_layer") for c in clips),
        "visual_sources": sources,
        "gateway_scenes": sources.count(SOURCE_GATEWAY),
        "local_scenes": sources.count(SOURCE_LOCAL),
    }


# ---------------------------------------------------------------------------
# QA gate: caption-only / blank detection
# ---------------------------------------------------------------------------

#: A frame whose pixels are >=86% one colour with <=10 significant
#: colours is a flat background with (at most) caption text on it.
CAPTION_ONLY_DOMINANT = 0.86
CAPTION_ONLY_MAX_COLOURS = 10


def analyze_frame(image_path: str | Path) -> dict:
    """Pixel metrics for one frame: is there a visual, or just captions?"""
    from PIL import Image, ImageStat

    with Image.open(image_path) as im:
        small = im.convert("RGB").resize((180, 320))
    colours = small.getcolors(maxcolors=180 * 320) or []
    total = 180 * 320
    colours.sort(reverse=True)
    dominant = colours[0][0] / total if colours else 1.0
    significant = sum(1 for count, _ in colours if count / total >= 0.002)
    stat = ImageStat.Stat(small.convert("L"))
    mean, std = float(stat.mean[0]), float(stat.stddev[0])
    blank = (mean <= 14 and std <= 12) or dominant >= 0.985
    caption_only = bool(
        not blank
        and dominant >= CAPTION_ONLY_DOMINANT
        and significant <= CAPTION_ONLY_MAX_COLOURS
    )
    return {
        "dominant_coverage": round(dominant, 4),
        "significant_colours": significant,
        "mean_luma": round(mean, 1),
        "std_luma": round(std, 1),
        "blank": bool(blank),
        "caption_only": caption_only,
        "has_visual": not (blank or caption_only),
    }


def _probe_duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, timeout=60)
    try:
        return float((result.stdout or "").strip())
    except ValueError:
        return 0.0


def _extract_frame(video: Path, at_s: float, out: Path) -> Path | None:
    result = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-ss", f"{max(0.0, at_s):.2f}",
         "-i", str(video), "-frames:v", "1", "-vf", "scale=360:640",
         str(out)],
        capture_output=True, text=True, timeout=120)
    if result.returncode != 0 or not out.exists() or out.stat().st_size == 0:
        return None
    return out


def _changed_fraction(a: Path, b: Path) -> float:
    """Fraction of pixels that visibly changed between two frames."""
    from PIL import Image, ImageChops

    with Image.open(a) as ia, Image.open(b) as ib:
        diff = ImageChops.difference(
            ia.convert("L").resize((180, 320)),
            ib.convert("L").resize((180, 320)))
    hist = diff.histogram()
    changed = sum(hist[16:])  # luma delta > 15
    return round(changed / float(180 * 320), 4)


def analyze_video_visuals(video_path: str | Path, *,
                          samples: int = 3) -> dict:
    """Sample frames across a finished video and judge the visual layer.

    Passes only when a majority of sampled frames carry a real visual
    (not blank, not caption-only flat colour). Motion (changed-pixel
    fraction between two frames 0.6 s apart mid-video) is measured and
    reported; a rich but static visual still passes, a moving caption
    on flat colour does not.
    """
    video = Path(video_path)
    if not video.is_file():
        return {"passed": False, "visual_layer": False, "caption_only": False,
                "blank": True, "frames": [], "motion": None,
                "reasons": [f"video file missing: {video}"]}
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        return {"passed": False, "visual_layer": False, "caption_only": False,
                "blank": False, "frames": [], "motion": None,
                "reasons": ["ffmpeg/ffprobe unavailable — visual QA cannot run"]}
    duration = _probe_duration(video)
    if duration <= 0:
        return {"passed": False, "visual_layer": False, "caption_only": False,
                "blank": True, "frames": [], "motion": None,
                "reasons": ["video has no playable duration"]}
    fractions = [0.15, 0.5, 0.85][:max(1, samples)] if samples <= 3 else \
        [0.1 + 0.8 * i / (samples - 1) for i in range(samples)]
    frames: list[dict] = []
    motion = None
    with tempfile.TemporaryDirectory(prefix="visual-qa-") as tmp:
        tmpdir = Path(tmp)
        for i, frac in enumerate(fractions):
            at = min(duration - 0.05, max(0.05, duration * frac))
            frame = _extract_frame(video, at, tmpdir / f"f{i}.jpg")
            if frame is None:
                frames.append({"at_s": round(at, 2), "error": "extract failed",
                               "has_visual": False, "caption_only": False,
                               "blank": True})
                continue
            frames.append({"at_s": round(at, 2), **analyze_frame(frame)})
        mid = duration * 0.5
        fa = _extract_frame(video, mid, tmpdir / "m1.jpg")
        fb = _extract_frame(video, min(duration - 0.05, mid + 0.6),
                            tmpdir / "m2.jpg")
        if fa is not None and fb is not None:
            changed = _changed_fraction(fa, fb)
            motion = {"changed_fraction": changed, "moving": changed >= 0.02}
    visual_frames = sum(1 for f in frames if f.get("has_visual"))
    caption_frames = sum(1 for f in frames if f.get("caption_only"))
    blank_frames = sum(1 for f in frames if f.get("blank"))
    passed = visual_frames > len(frames) / 2
    reasons: list[str] = []
    if not passed:
        if caption_frames:
            reasons.append(
                "caption-only video: sampled frames are flat colour with "
                "only caption text (no visual layer) — unusable, regenerate "
                "with a visual")
        if blank_frames:
            reasons.append("blank/black frames: no visual layer")
        if not reasons:
            reasons.append("no visual layer detected in sampled frames")
    return {
        "passed": bool(passed),
        "visual_layer": bool(passed),
        "caption_only": bool(caption_frames and not passed),
        "blank": bool(blank_frames and not passed),
        "duration_s": round(duration, 2),
        "frames": frames,
        "motion": motion,
        "reasons": reasons,
    }


def measured_caption_only(qa: dict) -> bool:
    """True only when frames were actually sampled and found wanting.

    An unprobeable/missing file is a different failure (owned by the
    mux/storage steps, which fail loudly) — gates that must not invent
    a verdict check this before refusing.
    """
    return bool(qa.get("frames")) and not qa.get("passed")


def assert_visual_layer(video_path: str | Path) -> dict:
    """QA gate: return the analysis, or raise CaptionOnlyVideoError."""
    qa = analyze_video_visuals(video_path)
    if not qa["passed"]:
        raise CaptionOnlyVideoError(
            "Video has no visual layer (caption-only/blank) — refusing to "
            "publish or queue it. " + "; ".join(qa["reasons"]))
    return qa


__all__ = [
    "CANVAS_W", "CANVAS_H",
    "SOURCE_GATEWAY", "SOURCE_LOCAL",
    "VisualSupplyError", "CaptionOnlyVideoError",
    "motif_for", "split_scenes",
    "render_scene_art", "render_motion_clip",
    "gateway_image_prompt", "fetch_gateway_scene_image",
    "build_visual_segments", "visual_source_summary",
    "analyze_frame", "analyze_video_visuals", "assert_visual_layer",
    "measured_caption_only",
]
