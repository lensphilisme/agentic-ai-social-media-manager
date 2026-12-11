#!/usr/bin/env python3
"""Vector motif library for the mindsetvibrations template (v3, 2026-10-31).

THE ENGINE DRAWS; IT DOES NOT FETCH. Every motif is an original thin
gold/teal line-art diagram built as SVG on the dark void, animated with
seek-safe GSAP (real tweens / tl.set only, initial states baked at
creation, deterministic seeded geometry, NO live SVG filters, no
Math.random in JS).

Measured linework (VECTOR_GRAMMAR.md):
- Canvas flat #060809. No grain, no vignette, no camera moves.
- Flat gold #D3C46A strokes, 5px core + white-hot #FFF4C5 2px center line.
- Signature glow = HALFTONE DOT HALO: discrete gold dots in a ~25px band
  around strokes, denser/brighter near the stroke (BAKED geometry here).
- Two-hue code: gold = human/truth, teal #6CB2A3 = machine/copy.
- Instruments as characters: line-art PEN (human) and teal drafting
  COMPASS (machine); nib tracks the dash frontier at ~275 px/s,
  timeline-fixed, NOT VO-synced.
- Draw-on = stroke-dash draw-on with pathLength=1, baked hidden states.

Import via template (builders attach to Film). All builders append SVG
into the currently open film.scene() and register their own timeline
statements via film.js().
"""
import math
import random

from PIL import Image, ImageDraw, ImageFont

from template import Film

# ---------------- palette ----------------
BG = "#060809"
GOLD = "#D3C46A"
GOLD_HOT = "#FFF4C5"
GOLD_DIM = "#6E6A3C"
GOLD_DIM2 = "#756E4C"
TEAL = "#6CB2A3"
WHITE_T = "#EDEDEB"
DIM_GRAY = "#4A4A48"
WAVE_WHITE = "#E8E8E8"
SEG_GRAY = "#8E938E"
STAR_BLUE = "#BACED9"

DRAW_V = 275.0  # px/s, measured constant draw velocity


# ---------------- geometry helpers ----------------
def _wobble_circle_pts(cx, cy, r, amp=25, seed=1, n=360):
    """Hand-drawn circle: radius wobbles with 2-3 low-freq harmonics."""
    rng = random.Random(seed)
    p1, p2, p3 = (rng.random() * 6.283 for _ in range(3))
    pts = []
    for i in range(n):
        th = 2 * math.pi * i / n
        rr = r + amp * (0.5 * math.sin(2 * th + p1)
                        + 0.3 * math.sin(3 * th + p2)
                        + 0.2 * math.sin(5 * th + p3))
        pts.append((cx + rr * math.cos(th), cy + rr * math.sin(th)))
    return pts


def _poly_len(pts, close=True):
    L = 0.0
    seq = pts + [pts[0]] if close else pts
    for a, b in zip(seq, seq[1:]):
        L += math.hypot(b[0] - a[0], b[1] - a[1])
    return L


def _pts_to_d(pts, close=True):
    d = "M {:.1f} {:.1f}".format(*pts[0])
    for x, y in pts[1:]:
        d += " L {:.1f} {:.1f}".format(x, y)
    return d + " Z" if close else d


def _resample(pts, m, close=True):
    """Resample polyline to m points evenly spaced by arc length."""
    seq = pts + [pts[0]] if close else pts
    cum = [0.0]
    for a, b in zip(seq, seq[1:]):
        cum.append(cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    total = cum[-1]
    out, j = [], 0
    for k in range(m):
        target = total * k / (m - 1) if m > 1 else 0
        while j < len(cum) - 2 and cum[j + 1] < target:
            j += 1
        a, b = seq[j], seq[j + 1]
        seg = cum[j + 1] - cum[j]
        f = (target - cum[j]) / seg if seg > 0 else 0
        out.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))
    return out


def _normals(pts, close=True):
    n = len(pts)
    out = []
    for i in range(n):
        a = pts[i - 1]
        if close:
            b = pts[(i + 1) % n]
        else:
            b = pts[i + 1] if i < n - 1 else pts[i]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy) or 1.0
        out.append((-dy / L, dx / L))
    return out


# ---------------- signature stroke: gold + hot core + halftone dot halo ----
def _halo_dots(p, pts, seed=1, close=True, color=GOLD, max_d=27, K=12):
    """Bake the halftone dot halo: discrete dots in a band around the
    path, denser/brighter near the stroke. Dots are grouped into K bins
    along the draw order so each bin can ignite as the nib passes."""
    rng = random.Random(seed)
    nrms = _normals(pts, close)
    n = len(pts)
    bins = [[] for _ in range(K)]
    for i, ((x, y), (nx, ny)) in enumerate(zip(pts, nrms)):
        for d in (10, 17, 24):
            for side in (-1, 1):
                keep = 0.9 * (1 - d / 32.0)
                if rng.random() > keep:
                    continue
                alpha = round(0.85 * (1 - d / 30.0), 2)
                r = 2.4 if d <= 12 else 2.0
                jx, jy = rng.uniform(-2, 2), rng.uniform(-2, 2)
                bins[int(i / n * K)].append(
                    (x + nx * d * side + jx, y + ny * d * side + jy,
                     r, alpha))
    parts = []
    for k, dots in enumerate(bins):
        if not dots:
            continue
        circles = "".join(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{color}" '
            f'opacity="{a}"/>' for x, y, r, a in dots)
        parts.append(f'<g class="hb{k}" opacity="0">{circles}</g>')
    return f'<g id="{p}_halo">{"".join(parts)}</g>'


def _stroke(self, p, pts, close=True, t0=None, dur=None, color=GOLD,
            hot=True, halo=True, w=5, seed=1, dash_static=False):
    """The signature stroke builder. t0=None -> static visible stroke.
    t0 given -> stroke-dash draw-on at constant DRAW_V (dur = len/275
    unless given), halo bins ignite along the frontier."""
    d = _pts_to_d(pts, close)
    L = _poly_len(pts, close)
    if dur is None:
        dur = L / DRAW_V
    svg = ""
    if halo and color == GOLD:
        svg += _halo_dots(p, pts, seed=seed, close=close)
    if t0 is None or dash_static:
        dash = 'stroke-dasharray="1" stroke-dashoffset="0"'
        cap = 'stroke-linecap="round"'
    else:
        # butt cap while hidden: a round cap on a zero-length dash paints
        # a stray dot in Chrome (hyperframes svg_round_cap_hidden_dash).
        # The cap flips to round exactly when the draw starts (tl.set).
        dash = 'stroke-dasharray="1" stroke-dashoffset="1"'
        cap = 'stroke-linecap="butt"'
    svg += (f'<path id="{p}_s" d="{d}" fill="none" stroke="{color}" '
            f'stroke-width="{w}" {cap} '
            f'stroke-linejoin="round" pathLength="1" {dash}/>')
    if hot:
        svg += (f'<path id="{p}_c" d="{d}" fill="none" stroke="{GOLD_HOT}" '
                f'stroke-width="2" {cap} pathLength="1" '
                f'{dash}/>')
    if t0 is not None and not dash_static:
        tgt = f'["#{p}_s", "#{p}_c"]' if hot else f'"#{p}_s"'
        self.js(f'tl.set({tgt}, {{attr: {{"stroke-linecap": "round"}}}}, '
                f'{t0:.3f});')
        self.js(f'tl.to({tgt}, {{attr: {{"stroke-dashoffset": 0}}, '
                f'duration: {dur:.3f}, ease: "none"}}, {t0:.3f});')
        if halo and color == GOLD:
            K = 12
            for k in range(K):
                tk = t0 + dur * (k + 0.5) / K
                self.js(f'tl.to("#{p}_halo .hb{k}", {{opacity: 1, '
                        f'duration: 0.25, ease: "none"}}, {tk:.3f});')
    self._cur["parts"].append(svg)
    return dur


# ---------------- instruments ----------------
def _pen_art():
    """Line-art pen, nib at local (0,0), body up-right at ~45 deg."""
    c = "#C9CDD2"
    return (
        f'<line x1="-7" y1="3" x2="55" y2="-59" stroke="{c}" '
        f'stroke-width="1.5"/>'
        f'<line x1="3" y1="-7" x2="65" y2="-49" stroke="{c}" '
        f'stroke-width="1.5"/>'
        f'<line x1="55" y1="-59" x2="65" y2="-49" stroke="{c}" '
        f'stroke-width="1.5"/>'
        f'<line x1="-2" y1="-14" x2="40" y2="-56" stroke="{c}" '
        f'stroke-width="1" stroke-dasharray="2 4" opacity="0.5"/>'
        f'<path d="M 0 0 L -13 3 L -5 -13 Z" fill="none" stroke="{c}" '
        f'stroke-width="1.5" stroke-linejoin="round"/>'
        f'<circle cx="0" cy="0" r="7" fill="{GOLD_HOT}" opacity="0.9"/>'
        f'<circle cx="0" cy="0" r="3" fill="{GOLD}"/>'
    )


def _instr_pen(self, p, pts, t0, dur, close=True):
    """Pen follows the dash frontier: stepped x/y sets every 1/30s
    (seek-safe, precomputed in Python). Fixed 45-deg tilt."""
    m = int(dur * 30) + 1
    samples = _resample(pts, m, close)
    self._cur["parts"].append(
        f'<g id="{p}_pen" opacity="0">{_pen_art()}</g>')
    x0, y0 = samples[0]
    self.js(f'tl.set("#{p}_pen", {{x: {x0:.1f}, y: {y0:.1f}}}, 0);')
    self.js(f'tl.to("#{p}_pen", {{opacity: 1, duration: 0.3}}, '
            f'{max(0, t0 - 0.3):.3f});')
    for k, (x, y) in enumerate(samples):
        self.js(f'tl.set("#{p}_pen", {{x: {x:.1f}, y: {y:.1f}}}, '
                f'{t0 + k / 30:.3f});')
    self.js(f'tl.to("#{p}_pen", {{opacity: 0, duration: 0.4}}, '
            f'{t0 + dur:.3f});')


def _instr_compass(self, p, cx, cy, r, t0, dur, start_deg=90):
    """Teal drafting compass: static handle/hinge/needle + rotating draw
    leg (real rotation tween about the hinge, svgOrigin). start_deg=90
    syncs the leg with circle dash paths, which start at 3 o'clock
    (leg 0 deg = 12 o'clock; both sweep clockwise)."""
    leg = (
        f'<line x1="{cx}" y1="{cy}" x2="{cx}" y2="{cy - r}" '
        f'stroke="{TEAL}" stroke-width="1.5"/>'
        f'<circle cx="{cx}" cy="{cy - r}" r="6" fill="{GOLD_HOT}" '
        f'opacity="0.85"/>'
        f'<circle cx="{cx}" cy="{cy - r}" r="2.6" fill="{TEAL}"/>'
    )
    static = (
        f'<line x1="{cx}" y1="{cy}" x2="{cx}" y2="{cy - 30}" '
        f'stroke="{TEAL}" stroke-width="1.5"/>'
        f'<line x1="{cx}" y1="{cy}" x2="{cx}" y2="{cy + 24}" '
        f'stroke="{TEAL}" stroke-width="1.5"/>'
        f'<circle cx="{cx}" cy="{cy + 24}" r="2.5" fill="{TEAL}"/>'
        f'<circle cx="{cx}" cy="{cy}" r="6" fill="none" stroke="{TEAL}" '
        f'stroke-width="1.5"/>'
    )
    self._cur["parts"].append(
        f'<g id="{p}_cmp" opacity="0">'
        f'<g id="{p}_leg">{leg}</g>{static}</g>')
    self.js(f'tl.to("#{p}_cmp", {{opacity: 1, duration: 0.3}}, '
            f'{max(0, t0 - 0.3):.3f});')
    self.js(f'tl.set("#{p}_leg", {{rotation: {start_deg}, '
            f'svgOrigin: "{cx} {cy}"}}, 0);')
    self.js(f'tl.to("#{p}_leg", {{rotation: {start_deg + 360}, '
            f'duration: {dur:.3f}, ease: "none", '
            f'svgOrigin: "{cx} {cy}"}}, {t0:.3f});')
    self.js(f'tl.to("#{p}_cmp", {{opacity: 0, duration: 0.4}}, '
            f'{t0 + dur:.3f});')


# ---------------- labels ----------------
def _label(self, p, text, x, y, size=30, color=GOLD, ls=8, font="poppins",
           weight=400, anchor="middle", t0=None, fade=0.2):
    fam = {"poppins": "Poppins", "zilla": "Zilla Slab"}[font]
    op = 0 if t0 is not None else 1
    self._cur["parts"].append(
        f'<g id="{p}" opacity="{op}">'
        f'<text x="{x}" y="{y}" text-anchor="{anchor}" '
        f'font-family="{fam}" font-size="{size}" font-weight="{weight}" '
        f'fill="{color}" letter-spacing="{ls}">'
        f'{self.esc(text.upper())}</text></g>')
    if t0 is not None:
        self.js(f'tl.to("#{p}", {{opacity: 1, duration: {fade}}}, '
                f'{t0:.3f});')


# ---------------- dot-matrix text (sampled from DejaVu Bold, baked) --------
_glyph_cache = {}


def _glyph(ch):
    if ch in _glyph_cache:
        return _glyph_cache[ch]
    f = ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 28)
    img = Image.new("L", (22, 30), 0)
    d = ImageDraw.Draw(img)
    d.text((1, 1), ch, font=f, fill=255)
    px = img.load()
    bits = []
    for r in range(7):
        row = ""
        for c in range(5):
            s = 0
            for yy in range(r * 4, r * 4 + 4):
                for xx in range(c * 4, c * 4 + 4):
                    s += px[xx, yy]
            row += "#" if s / 16 > 90 else "."
        bits.append(row)
    _glyph_cache[ch] = bits
    return bits


def _dot_text_svg(s, x, y, color, pitch=11, dot_r=2.3, anchor="start"):
    """Dot-matrix readout in the element's color (COPIES counter,
    1 OF 1). y = top of the 7-row matrix."""
    s = s.upper()
    widths = [5 * pitch if ch != " " else 3 * pitch for ch in s]
    total = sum(widths) - pitch
    if anchor == "middle":
        x -= total / 2
    parts = []
    cx = x
    for ch, wch in zip(s, widths):
        if ch != " ":
            for r, row in enumerate(_glyph(ch)):
                for c, bit in enumerate(row):
                    if bit == "#":
                        parts.append(
                            f'<circle cx="{cx + c * pitch:.1f}" '
                            f'cy="{y + r * pitch:.1f}" r="{dot_r}" '
                            f'fill="{color}"/>')
        cx += wch + pitch
    return "".join(parts), total

# ================================================================ builders
# D1/D5: hand-drawn gold circle (pen) / teal perfect circle (compass)

def _circle(self, p, cx, cy, r, t0, dur=None, instrument="pen",
            color=GOLD, wobble=25, hot=True, halo=True, seed=1,
            label=None, label_dy=None, label_color=None, label_font="poppins"):
    pts = _wobble_circle_pts(cx, cy, r, amp=wobble, seed=seed)
    dur = _stroke(self, p, pts, t0=t0, dur=dur, color=color,
                  hot=hot, halo=halo, seed=seed)
    if instrument == "pen":
        _instr_pen(self, p, pts, t0, dur)
    elif instrument == "compass":
        _instr_compass(self, p, cx, cy, r, t0, dur)
    if label:
        _label(self, p + "_lb", label, cx, cy + r + (label_dy or 62),
               size=30, color=label_color or color, ls=8,
               font=label_font, t0=t0 + dur)
    return dur


def _teal_circle(self, p, cx, cy, r, t0, dur=None, seed=1,
                 label=None, label_dy=None):
    """D1 machine half: geometrically perfect teal circle (wobble 0),
    drawn by the rotating compass."""
    return _circle(self, p, cx, cy, r, t0, dur=dur, instrument="compass",
                   color=TEAL, wobble=0, hot=False, halo=False, seed=seed,
                   label=label, label_dy=label_dy, label_color=TEAL)


# D6: concentric rings (CTA bed)
def _rings(self, p, cx, cy, radii, t0, per=None, seed=1):
    t = t0
    for i, r in enumerate(radii):
        pts = _wobble_circle_pts(cx, cy, r, amp=22, seed=seed + i)
        d = _stroke(self, f"{p}_{i}", pts, t0=t, dur=per, seed=seed + i)
        if i == 0:
            _instr_pen(self, f"{p}_pen", pts, t, d)
        t += d
    return t - t0


# D2: copies cylinder (teal wireframe) + gold base ellipse + odometer
def _cylinder(self, p, cx, y_top, w, h, t0, count_to=1000000,
              count_dur=1.5, seed=1):
    y_bot = y_top + h
    parts = []
    # scan-line body: 1px lines every 4px, alpha stronger at edges
    y = y_top
    while y <= y_bot:
        edge = min(1.0, (y - y_top) / 60.0, (y_bot - y) / 60.0)
        op = round(0.25 + 0.55 * max(0.0, edge), 2)
        parts.append(
            f'<line x1="{cx - w/2}" y1="{y:.0f}" x2="{cx + w/2}" '
            f'y2="{y:.0f}" stroke="{TEAL}" stroke-width="1" '
            f'opacity="{op}"/>')
        y += 4
    # dotted halftone shading on left flank
    rng = random.Random(seed)
    for yy in range(int(y_top + 20), int(y_bot - 10), 9):
        for xx in range(int(cx - w/2 + 6), int(cx - w/2 + 46), 9):
            if rng.random() < 0.6:
                parts.append(
                    f'<circle cx="{xx}" cy="{yy}" r="1.6" fill="{TEAL}" '
                    f'opacity="0.5"/>')
    # top + bottom rim ellipses (thin)
    parts.append(
        f'<ellipse cx="{cx}" cy="{y_top}" rx="{w/2}" ry="26" fill="none" '
        f'stroke="{TEAL}" stroke-width="2"/>')
    self._cur["parts"].append(
        f'<g id="{p}_body" opacity="0">{"".join(parts)}</g>')
    self.js(f'tl.to("#{p}_body", {{opacity: 1, duration: 0.6}}, {t0:.3f});')
    # gold base ellipse (the copied circle edge-on) with halo
    th = 2 * math.pi
    epts = [(cx + (w/2 + 14) * math.cos(a),
             y_bot + 30 * math.sin(a))
            for a in [th * i / 180 for i in range(180)]]
    _stroke(self, p + "_base", epts, t0=t0 + 0.2, seed=seed)
    # odometer: dot-matrix teal, counts up over count_dur
    vals = []
    v = 0
    steps = 8
    for i in range(steps + 1):
        v = int(count_to * (i / steps) ** 2)
        vals.append(f"{v:,}")
    vals[-1] = f"{count_to:,}"
    gparts = []
    for i, val in enumerate(vals):
        svg, _w = _dot_text_svg(f"COPIES {val}", cx, y_bot + 130, TEAL,
                                anchor="middle")
        gparts.append(
            f'<g id="{p}_ct{i}" opacity="0">{svg}</g>')
    self._cur["parts"].append("".join(gparts))
    for i in range(len(vals)):
        ta = t0 + 0.4 + count_dur * i / len(vals)
        tb = t0 + 0.4 + count_dur * (i + 1) / len(vals)
        self.js(f'tl.set("#{p}_ct{i}", {{opacity: 1}}, {ta:.3f});')
        self.js(f'tl.set("#{p}_ct{i}", {{opacity: 0}}, {tb:.3f});')
    self.js(f'tl.set("#{p}_ct{len(vals)-1}", {{opacity: 1}}, '
            f'{t0 + 0.4 + count_dur:.3f});')


# D3: waveform (gold, bump -> flat -> scribble -> decay) + dotted baseline
def _waveform_mv1_pts(x0, x1, y):
    pts = []
    W = x1 - x0
    n = 220
    for i in range(n + 1):
        f = i / n
        x = x0 + W * f
        if f < 0.20:                       # bump
            yy = y - 95 * math.sin(math.pi * f / 0.20)
        elif f < 0.47:                     # flat
            yy = y
        elif f < 0.74:                     # scribble burst
            k = (f - 0.47) / 0.27
            yy = y - 48 * math.sin(k * 50) * (1 - k * 0.4)
        else:                              # decaying tail
            k = (f - 0.74) / 0.26
            yy = y - 30 * math.sin(k * 18) * (1 - k)
        pts.append((x, yy))
    return pts


def _waveform(self, p, x0, x1, y, t0, dur=None, color=GOLD, seed=1,
              baseline=True):
    if baseline:
        self._cur["parts"].append(
            f'<line x1="{x0}" y1="{y}" x2="{x1}" y2="{y}" '
            f'stroke="#3E5A55" stroke-width="1.5" '
            f'stroke-dasharray="2 8" opacity="0.8"/>')
    pts = _waveform_mv1_pts(x0, x1, y)
    return _stroke(self, p, pts, close=False, t0=t0, dur=dur,
                   color=color, hot=(color == GOLD), halo=(color == GOLD),
                   seed=seed)


# D3 enter: 3D ellipse -> circle morph (2D-projected line art)
def _ellipse_morph(self, p, cx, cy, r, t0, dur=1.2, seed=1):
    pts = _wobble_circle_pts(cx, cy, r, amp=8, seed=seed, n=180)
    d = _pts_to_d(pts)
    self._cur["parts"].append(
        f'<ellipse id="{p}_e" cx="{cx}" cy="{cy}" rx="{r * 0.22:.0f}" '
        f'ry="{r}" fill="none" stroke="{GOLD}" stroke-width="5" '
        f'stroke-linecap="round"/>'
        f'<g id="{p}_halo"></g>')
    self.js(f'tl.to("#{p}_e", {{attr: {{rx: {r}}}, duration: {dur}, '
            f'ease: "power1.inOut"}}, {t0:.3f});')
    # halo dots ignite after the morph lands
    dots = _halo_dots(p, pts, seed=seed)
    self._cur["parts"].append(dots)
    for k in range(12):
        self.js(f'tl.to("#{p}_halo .hb{k}", {{opacity: 1, '
                f'duration: 0.25}}, {t0 + dur + 0.02 * k:.3f});')


# D4: spoked circle -> machine copy slides left, teal copy at right
def _spoked_copy(self, p, cx, cy, r, t0, seed=1):
    dur = _circle(self, p + "_g", cx, cy, r, t0, seed=seed)
    # 3 spokes + center node
    for k, ang in enumerate([90, 210, 330]):
        a = math.radians(ang)
        x2, y2 = cx + r * math.cos(a), cy + r * math.sin(a)
        self._cur["parts"].append(
            f'<line id="{p}_sp{k}" x1="{cx}" y1="{cy}" x2="{x2:.0f}" '
            f'y2="{y2:.0f}" stroke="{GOLD}" stroke-width="2" opacity="0"/>')
        self.js(f'tl.to("#{p}_sp{k}", {{opacity: 1, duration: 0.3}}, '
                f'{t0 + dur + 0.1 * k:.3f});')
    self._cur["parts"].append(
        f'<circle id="{p}_nd" cx="{cx}" cy="{cy}" r="6" fill="{GOLD}" '
        f'opacity="0"/>')
    self.js(f'tl.to("#{p}_nd", {{opacity: 1, duration: 0.3}}, '
            f'{t0 + dur:.3f});')
    t1 = t0 + dur + 0.6
    # gold slides left + fades; compass draws teal plain circle at right
    self.js(f'tl.to("#{p}_g_s", {{x: -260, duration: 1.2, ease: "power1.in"}}, '
            f'{t1:.3f});')
    for suf in ("_halo", "_c", "_sp0", "_sp1", "_sp2", "_nd"):
        self.js(f'tl.to("#{p}_g{suf}", {{opacity: 0, duration: 1.2}}, '
                f'{t1:.3f});')
    _teal_circle(self, p + "_t", cx + 300, cy, r, t1 + 0.3, seed=seed + 5)
    return dur


# D5: crosshair circle + 1 OF 1 + inner concentric re-draw
def _crosshair(self, p, cx, cy, r, t0, seed=1):
    dur = _circle(self, p, cx, cy, r, t0, seed=seed)
    self._cur["parts"].append(
        f'<line x1="{cx - r - 30}" y1="{cy}" x2="{cx + r + 30}" y2="{cy}" '
        f'stroke="{GOLD_DIM2}" stroke-width="1.5" stroke-dasharray="2 8" '
        f'opacity="0" id="{p}_ch"/>')
    self.js(f'tl.to("#{p}_ch", {{opacity: 0.9, duration: 0.4}}, '
            f'{t0 + dur:.3f});')
    svg, _w = _dot_text_svg("1 OF 1", cx, cy + r + 96, GOLD, anchor="middle")
    self._cur["parts"].append(
        f'<g id="{p}_t" opacity="0">{svg}</g>')
    self.js(f'tl.to("#{p}_t", {{opacity: 1, duration: 0.4}}, '
            f'{t0 + dur:.3f});')
    _circle(self, p + "_in", cx, cy, r * 0.68, t0 + dur + 0.5,
            instrument="pen", seed=seed + 9)
    return dur


# D9: stacked sine waves with AMP labels
def _sine_pts(x0, x1, y, amp, cycles, n=200):
    return [(x0 + (x1 - x0) * i / n,
             y - amp * math.sin(2 * math.pi * cycles * i / n))
            for i in range(n + 1)]


def _stacked_waves(self, p, x0, x1, rows, t0, seed=1):
    """rows: [(y, amp, cycles, label, tall)]. Draws sequentially."""
    t = t0
    for i, (y, amp, cycles, label, tall) in enumerate(rows):
        col = WAVE_WHITE
        self._cur["parts"].append(
            f'<line x1="{x0}" y1="{y}" x2="{x1}" y2="{y}" '
            f'stroke="{GOLD_DIM}" stroke-width="1" opacity="0.6"/>')
        pts = _sine_pts(x0, x1, y, amp, cycles)
        d = _stroke(self, f"{p}_{i}", pts, close=False, t0=t,
                    color=col, hot=False, halo=False, w=3, seed=seed + i)
        if label:
            _label(self, f"{p}_{i}lb", label, x1 + 12, y + 7, size=20,
                   color=GOLD, ls=4, anchor="start", t0=t + d)
        t += d + 0.25
    return t - t0


# D10: infinity loop + orbiting dot
def _lemniscate_pts(cx, cy, w, h, n=300):
    a = w / 2
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        s, c = math.sin(t), math.cos(t)
        x = a * c / (1 + s * s)
        y = a * s * c / (1 + s * s) * (h / w * 2)
        pts.append((cx + x, cy + y))
    return pts


def _infinity(self, p, cx, cy, w, h, t0, dur=None, orbit_hold=2.0,
              seed=1, labels=True):
    pts = _lemniscate_pts(cx, cy, w, h)
    dur = _stroke(self, p, pts, t0=t0, dur=dur, seed=seed)
    if labels:
        _label(self, p + "_t", "CLOSED CIRCUIT \u2014 NO GATE", cx,
               cy - h / 2 - 70, size=20, color=GOLD, ls=6, t0=t0 + dur)
        _label(self, p + "_in", "IN", cx - w / 4, cy + 8, size=24,
               color=GOLD, ls=4, t0=t0 + dur)
        _label(self, p + "_ou", "OUT", cx + w / 4, cy + 8, size=24,
               color=GOLD, ls=4, t0=t0 + dur)
    # orbiting bright dot: stepped positions, seek-safe
    m = int(orbit_hold * 30) + 1
    samples = _resample(pts, m, close=True)
    self._cur["parts"].append(
        f'<g id="{p}_dot" opacity="0">'
        f'<circle r="9" fill="{GOLD_HOT}" opacity="0.9"/>'
        f'<circle r="4" fill="{GOLD}"/></g>')
    t1 = t0 + dur
    dx0, dy0 = samples[0]
    self.js(f'tl.set("#{p}_dot", {{x: {dx0:.1f}, y: {dy0:.1f}}}, 0);')
    self.js(f'tl.to("#{p}_dot", {{opacity: 1, duration: 0.2}}, {t1:.3f});')
    for k, (x, y) in enumerate(samples):
        self.js(f'tl.set("#{p}_dot", {{x: {x:.1f}, y: {y:.1f}}}, '
                f'{t1 + k / 30:.3f});')
    return dur


# D11: tally list
def _tally(self, p, x_num, x0, x1, x_x, y0, n, spacing, t0,
           header="EIGHT LINES \u2014 ONE EACH", seed=1):
    _label(self, p + "_h", header, (x0 + x1) / 2, y0 - 115, size=20,
           color=GOLD, ls=6, t0=t0)
    t = t0 + 0.15
    for i in range(n):
        y = y0 + i * spacing
        num = f"{i+1:02d}"
        self._cur["parts"].append(
            f'<text x="{x_num}" y="{y + 8}" text-anchor="middle" '
            f'font-family="Zilla Slab" font-size="34" font-weight="700" '
            f'fill="{GOLD}" opacity="0" id="{p}_n{i}">{num}</text>')
        self.js(f'tl.to("#{p}_n{i}", {{opacity: 1, duration: 0.2}}, '
                f'{t:.3f});')
        pts = [(x0, y), (x1, y)]
        _stroke(self, f"{p}_l{i}", pts, close=False, t0=t, dur=0.4,
                color=WAVE_WHITE, hot=False, halo=False, w=2, seed=seed)
        self._cur["parts"].append(
            f'<text x="{x_x}" y="{y + 12}" text-anchor="middle" '
            f'font-family="Poppins" font-size="34" font-weight="700" '
            f'fill="{GOLD}" opacity="0" id="{p}_x{i}">X</text>')
        self.js(f'tl.to("#{p}_x{i}", {{opacity: 1, duration: 0.15}}, '
                f'{t + 0.42:.3f});')
        t += 0.7
    # diagonal sweep across all rows
    y_last = y0 + (n - 1) * spacing
    _stroke(self, p + "_sw", [(x0 - 40, y_last + 60),
                              (x1 + 60, y0 - 60)], close=False, t0=t,
            dur=0.6, color=GOLD, hot=True, halo=False, w=3, seed=seed)
    return t + 0.6 - t0


# D12: occupancy bar (fills bottom-up, drains top-down)
def _occupancy(self, p, cx, y0, y1, t0, counts, step=0.5, seed=1):
    x0, x1 = cx - 190, cx + 190
    parts = [
        f'<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{y1}" stroke="{GOLD}" '
        f'stroke-width="2"/>',
        f'<line x1="{x1}" y1="{y0}" x2="{x1}" y2="{y1}" stroke="{GOLD}" '
        f'stroke-width="2"/>',
    ]
    for i in range(9):
        y = y0 + i * (y1 - y0) / 8
        parts.append(
            f'<line x1="{x0 - 14}" y1="{y:.0f}" x2="{x0}" y2="{y:.0f}" '
            f'stroke="{GOLD_DIM}" stroke-width="2"/>'
            f'<line x1="{x1}" y1="{y:.0f}" x2="{x1 + 14}" y2="{y:.0f}" '
            f'stroke="{GOLD_DIM}" stroke-width="2"/>')
    self._cur["parts"].append(
        f'<g id="{p}_fr" opacity="0">{"".join(parts)}</g>')
    self.js(f'tl.to("#{p}_fr", {{opacity: 1, duration: 0.3}}, {t0:.3f});')
    _label(self, p + "_h", "OCCUPANCY", cx, y0 - 70, size=20, color=GOLD,
           ls=6, t0=t0)
    nseg, gap = 8, 8
    sh = (y1 - y0 - gap * (nseg - 1)) / nseg
    for i in range(nseg):
        y = y1 - (i + 1) * sh - i * gap
        self._cur["parts"].append(
            f'<rect id="{p}_s{i}" x="{x0 + 10}" y="{y:.0f}" '
            f'width="{x1 - x0 - 20}" height="{sh:.0f}" fill="{SEG_GRAY}" '
            f'opacity="0"/>')
    self._cur["parts"].append(
        f'<g id="{p}_lb" opacity="0"><text x="{cx}" y="{y1 + 100}" '
        f'text-anchor="middle" font-family="Poppins" font-size="26" '
        f'fill="{GOLD}" letter-spacing="6" id="{p}_lbt"></text></g>')
    self.js(f'tl.to("#{p}_lb", {{opacity: 1, duration: 0.3}}, {t0:.3f});')
    # pre-rendered OCCUPIED n/8 labels, swapped seek-safely
    for c in range(9):
        self._cur["parts"].append(
            f'<text id="{p}_lb{c}" x="{cx}" y="{y1 + 100}" '
            f'text-anchor="middle" font-family="Poppins" font-size="26" '
            f'fill="{GOLD}" letter-spacing="6" opacity="0">'
            f'OCCUPIED {c} / 8</text>')
    cur = -1
    shown = 0
    t = t0 + 0.3

    def _set_count(c, tt):
        nonlocal cur
        if cur >= 0:
            self.js(f'tl.set("#{p}_lb{cur}", {{opacity: 0}}, {tt:.3f});')
        self.js(f'tl.set("#{p}_lb{c}", {{opacity: 1}}, {tt:.3f});')
        cur = c

    for c in counts:
        while shown < c:
            self.js(f'tl.set("#{p}_s{shown}", {{opacity: 1}}, {t:.3f});')
            shown += 1
            t += step
        while shown > c:
            shown -= 1
            self.js(f'tl.set("#{p}_s{shown}", {{opacity: 0}}, {t:.3f});')
            t += step
        _set_count(c, t - step)
    return t - t0

# D7: reduction ladder (vertical stack, rows pop top -> bottom)
def _ladder(self, p, cx, t0, rows, step=0.6, font="zilla"):
    """rows: list of dicts. kinds:
      micro(text) | numerals(text,size) | rule(x0,x1) | sum(label,num) |
      hero(text,size) | label(text)"""
    fam = "Zilla Slab" if font == "zilla" else "Poppins"
    t = t0
    for i, r in enumerate(rows):
        k = r["kind"]
        y = r["y"]
        gid = f"{p}_r{i}"
        if k == "micro":
            svg = (f'<text x="{cx}" y="{y}" text-anchor="middle" '
                   f'font-family="{fam}" font-size="22" fill="{GOLD}" '
                   f'letter-spacing="6">{self.esc(r["text"].upper())}</text>')
        elif k == "numerals":
            svg = (f'<text x="{cx}" y="{y}" text-anchor="middle" '
                   f'font-family="{fam}" font-size="{r.get("size", 100)}" '
                   f'font-weight="700" fill="{WHITE_T}" '
                   f'letter-spacing="10">{self.esc(r["text"])}</text>')
        elif k == "rule":
            svg = (f'<line x1="{r["x0"]}" y1="{y}" x2="{r["x1"]}" y2="{y}" '
                   f'stroke="{GOLD}" stroke-width="2"/>')
        elif k == "sum":
            svg = (f'<text x="{cx - 90}" y="{y}" text-anchor="middle" '
                   f'font-family="{fam}" font-size="22" fill="{GOLD}" '
                   f'letter-spacing="6">{self.esc(r["label"].upper())}</text>'
                   f'<text x="{cx + 60}" y="{y}" text-anchor="middle" '
                   f'font-family="{fam}" font-size="72" font-weight="700" '
                   f'fill="{WHITE_T}">{self.esc(r["num"])}</text>')
        elif k == "hero":
            svg = (f'<text x="{cx}" y="{y}" text-anchor="middle" '
                   f'font-family="{fam}" font-size="{r.get("size", 220)}" '
                   f'font-weight="700" fill="{GOLD}">'
                   f'{self.esc(r["text"])}</text>'
                   f'<text x="{cx}" y="{y}" text-anchor="middle" '
                   f'font-family="{fam}" font-size="{r.get("size", 220)}" '
                   f'font-weight="700" fill="{GOLD_HOT}" opacity="0.35">'
                   f'{self.esc(r["text"])}</text>')
        elif k == "label":
            svg = (f'<text x="{cx}" y="{y}" text-anchor="middle" '
                   f'font-family="{fam}" font-size="26" fill="{GOLD_DIM2}" '
                   f'letter-spacing="4">{self.esc(r["text"])}</text>')
        else:
            raise ValueError(f"unknown ladder row kind {k!r}")
        self._cur["parts"].append(f'<g id="{gid}" opacity="0">{svg}</g>')
        if k == "hero":
            self.js(f'tl.set("#{gid}", {{opacity: 0, scale: 0.6, '
                    f'svgOrigin: "{cx} {y - 60}"}}, 0);')
            self.js(f'tl.to("#{gid}", {{opacity: 1, scale: 1, '
                    f'duration: 0.5, ease: "back.out(1.6)", '
                    f'svgOrigin: "{cx} {y - 60}"}}, {t:.3f});')
        else:
            self.js(f'tl.to("#{gid}", {{opacity: 1, duration: 0.2}}, '
                    f'{t:.3f});')
        t += step
    return t - t0


# D8: orbital / alignment map
def _orbital(self, p, t0, seed=1, starfield=True):
    if starfield:
        self._cur["parts"].append(_stars_svg(p + "_st", 55, seed))
    # SIRIUS disc + soft glow
    self._cur["parts"].append(
        f'<g id="{p}_sir" opacity="0">'
        f'<circle cx="605" cy="955" r="115" fill="{STAR_BLUE}" '
        f'opacity="0.06"/>'
        f'<circle cx="605" cy="955" r="26" fill="{STAR_BLUE}"/>'
        f'</g>')
    self.js(f'tl.to("#{p}_sir", {{opacity: 1, duration: 0.5}}, {t0:.3f});')
    _label(self, p + "_sirl", "SIRIUS", 660, 963, size=28, color=GOLD,
           ls=6, font="zilla", anchor="start", t0=t0 + 0.4)
    # SOL double ring
    self._cur["parts"].append(
        f'<g id="{p}_sol" opacity="0">'
        f'<circle cx="335" cy="1355" r="42" fill="none" stroke="{GOLD}" '
        f'stroke-width="2"/><circle cx="335" cy="1355" r="34" fill="none" '
        f'stroke="{GOLD}" stroke-width="1.5"/></g>')
    self.js(f'tl.to("#{p}_sol", {{opacity: 1, duration: 0.5}}, '
            f'{t0 + 0.5:.3f});')
    _label(self, p + "_soll", "SOL", 390, 1363, size=28, color=GOLD,
           ls=6, font="zilla", anchor="start", t0=t0 + 0.8)
    # EARTH dot
    self._cur["parts"].append(
        f'<circle id="{p}_ea" cx="165" cy="1518" r="10" fill="{WHITE_T}" '
        f'opacity="0"/>')
    self.js(f'tl.to("#{p}_ea", {{opacity: 1, duration: 0.4}}, '
            f'{t0 + 0.9:.3f});')
    _label(self, p + "_eal", "EARTH", 195, 1526, size=28, color=GOLD,
           ls=6, font="zilla", anchor="start", t0=t0 + 1.1)
    # alignment line EARTH -> SOL -> SIRIUS -> top-right, draws on
    _stroke(self, p + "_al",
            [(120, 1560), (335, 1355), (605, 955), (900, 560)],
            close=False, t0=t0 + 1.0, dur=3.0, color=GOLD_HOT, hot=False,
            halo=False, w=2, seed=seed)
    # ORION'S BELT: 3 dots + label, upper right
    for i, (bx, by) in enumerate([(830, 700), (858, 672), (886, 644)]):
        self._cur["parts"].append(
            f'<circle id="{p}_ob{i}" cx="{bx}" cy="{by}" r="4" '
            f'fill="{WHITE_T}" opacity="0"/>')
        self.js(f'tl.to("#{p}_ob{i}", {{opacity: 1, duration: 0.3}}, '
                f'{t0 + 2.0 + 0.2 * i:.3f});')
    _label(self, p + "_obl", "ORION'S BELT", 858, 730, size=18,
           color=GOLD_DIM2, ls=4, t0=t0 + 2.4)
    _label(self, p + "_hel", "HELIACAL RISING", 540, 1700, size=20,
           color=GOLD, ls=6, t0=t0 + 2.6)


def _stars_svg(p, n, seed, x0=60, x1=1020, y0=300, y1=1700):
    rng = random.Random(seed)
    parts = []
    for _ in range(n):
        x = rng.uniform(x0, x1)
        y = rng.uniform(y0, y1)
        r = rng.choice([1, 1, 1.5, 2, 3])
        a = round(rng.uniform(0.2, 0.8), 2)
        parts.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r}" '
                     f'fill="{WHITE_T}" opacity="{a}"/>')
    return f'<g id="{p}">{"".join(parts)}</g>'


def _starfield(self, p, n=50, seed=1):
    self._cur["parts"].append(_stars_svg(p, n, seed))


# D13: corner-bracket frame
def _brackets(self, p, x0, y0, x1, y1, t0, hold=3.0, arm=60, color=GOLD,
              w=2):
    corners = [(x0, y0, 1, 1), (x1, y0, -1, 1),
               (x0, y1, 1, -1), (x1, y1, -1, -1)]
    parts = []
    for cx, cy, sx, sy in corners:
        parts.append(
            f'<path d="M {cx + sx * arm} {cy} L {cx} {cy} L {cx} '
            f'{cy + sy * arm}" fill="none" stroke="{color}" '
            f'stroke-width="{w}"/>')
    self._cur["parts"].append(f'<g id="{p}" opacity="0">'
                              f'{"".join(parts)}</g>')
    self.js(f'tl.to("#{p}", {{opacity: 1, duration: 0.3}}, {t0:.3f});')
    self.js(f'tl.to("#{p}", {{opacity: 0, duration: 0.3}}, '
            f'{t0 + hold:.3f});')


# D10 eclipse variant: dial circle with tick marks + date timeline
def _eclipse_dial(self, p, cx, cy, r, t0, ticks=24, seed=1,
                  totality="TOTALITY \u2014 12 AUG"):
    pts = _wobble_circle_pts(cx, cy, r, amp=6, seed=seed, n=180)
    _stroke(self, p, pts, t0=t0, w=3, seed=seed)
    rng = random.Random(seed)
    tick_parts = []
    for i in range(ticks):
        a = 2 * math.pi * i / ticks
        tall = (i % 6 == 0)
        rr0, rr1 = r + 8, r + (26 if tall else 16)
        tick_parts.append(
            f'<line x1="{cx + rr0 * math.cos(a):.0f}" '
            f'y1="{cy + rr0 * math.sin(a):.0f}" '
            f'x2="{cx + rr1 * math.cos(a):.0f}" '
            f'y2="{cy + rr1 * math.sin(a):.0f}" stroke="{GOLD}" '
            f'stroke-width="2"/>')
    self._cur["parts"].append(
        f'<g id="{p}_tk" opacity="0">{"".join(tick_parts)}</g>')
    self.js(f'tl.to("#{p}_tk", {{opacity: 1, duration: 0.4}}, '
            f'{t0 + 1.0:.3f});')
    _label(self, p + "_lb", totality, cx, cy + r + 90, size=20,
           color=GOLD, ls=6, t0=t0 + 1.2)


def _date_timeline(self, p, x0, x1, y, t0, ticks):
    """ticks: [(label, tall)] thin gold timeline with labeled ticks."""
    n = len(ticks)
    self._cur["parts"].append(
        f'<line id="{p}_ln" x1="{x0}" y1="{y}" x2="{x1}" y2="{y}" '
        f'stroke="{GOLD}" stroke-width="2" opacity="0"/>')
    self.js(f'tl.to("#{p}_ln", {{opacity: 1, duration: 0.3}}, {t0:.3f});')
    for i, (lab, tall) in enumerate(ticks):
        x = x0 + (x1 - x0) * i / (n - 1)
        h = 26 if tall else 14
        self._cur["parts"].append(
            f'<g id="{p}_t{i}" opacity="0">'
            f'<line x1="{x:.0f}" y1="{y}" x2="{x:.0f}" y2="{y - h}" '
            f'stroke="{GOLD}" stroke-width="2"/>'
            f'<text x="{x:.0f}" y="{y + 30}" text-anchor="middle" '
            f'font-family="Poppins" font-size="18" fill="{GOLD_DIM2}">'
            f'{self.esc(lab)}</text></g>')
        self.js(f'tl.to("#{p}_t{i}", {{opacity: 1, duration: 0.2}}, '
                f'{t0 + 0.2 + 0.15 * i:.3f});')


# network / constellation node graph (luck reel)
def _nodes(self, p, nodes, edges, t0, seed=1):
    """nodes: [(x,y)], edges: [(i,j)]. Dots pop, edges draw on."""
    for i, (x, y) in enumerate(nodes):
        self._cur["parts"].append(
            f'<g id="{p}_n{i}" opacity="0">'
            f'<circle cx="{x}" cy="{y}" r="7" fill="{GOLD_HOT}" '
            f'opacity="0.9"/><circle cx="{x}" cy="{y}" r="3.5" '
            f'fill="{GOLD}"/></g>')
        self.js(f'tl.to("#{p}_n{i}", {{opacity: 1, duration: 0.25}}, '
                f'{t0 + 0.15 * i:.3f});')
    for k, (i, j) in enumerate(edges):
        a, b = nodes[i], nodes[j]
        self._cur["parts"].append(
            f'<line id="{p}_e{k}" x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" '
            f'y2="{b[1]}" stroke="{GOLD}" stroke-width="1.5" '
            f'opacity="0" stroke-dasharray="1" stroke-dashoffset="1" '
            f'pathLength="1"/>')
        self.js(f'tl.to("#{p}_e{k}", {{opacity: 0.75, duration: 0.01}}, '
                f'{t0 + 0.3 + 0.2 * k:.3f});')
        self.js(f'tl.to("#{p}_e{k}", {{attr: {{"stroke-dashoffset": 0}}, '
                f'duration: 0.5, ease: "none"}}, {t0 + 0.3 + 0.2 * k:.3f});')


# dial gauge: circle + tick marks around circumference
def _dial(self, p, cx, cy, r, t0, ticks=36, seed=1, label=None):
    pts = _wobble_circle_pts(cx, cy, r, amp=4, seed=seed, n=180)
    _stroke(self, p, pts, t0=t0, w=3, halo=False, seed=seed)
    parts = []
    for i in range(ticks):
        a = 2 * math.pi * i / ticks
        tall = (i % 9 == 0)
        rr0, rr1 = r + 6, r + (24 if tall else 14)
        parts.append(
            f'<line x1="{cx + rr0 * math.cos(a):.0f}" '
            f'y1="{cy + rr0 * math.sin(a):.0f}" '
            f'x2="{cx + rr1 * math.cos(a):.0f}" '
            f'y2="{cy + rr1 * math.sin(a):.0f}" stroke="{GOLD}" '
            f'stroke-width="2"/>')
    self._cur["parts"].append(
        f'<g id="{p}_tk" opacity="0">{"".join(parts)}</g>')
    self.js(f'tl.to("#{p}_tk", {{opacity: 1, duration: 0.4}}, '
            f'{t0 + 0.8:.3f});')
    if label:
        _label(self, p + "_lb", label, cx, cy + r + 70, size=20,
               color=GOLD, ls=6, t0=t0 + 1.0)


# numerology equation: "2+0+2+6 = 10" drawn formula
def _numerology(self, p, x, y, lhs, rhs, t0, seed=1,
                lhs_size=64, rhs_size=110):
    self._cur["parts"].append(
        f'<text id="{p}_l" x="{x}" y="{y}" text-anchor="middle" '
        f'font-family="Zilla Slab" font-size="{lhs_size}" '
        f'font-weight="700" fill="{WHITE_T}" opacity="0" '
        f'letter-spacing="6">{self.esc(lhs)}</text>')
    self.js(f'tl.to("#{p}_l", {{opacity: 1, duration: 0.3}}, {t0:.3f});')
    _stroke(self, p + "_eq",
            [(x - 130, y + 44), (x + 130, y + 44)], close=False,
            t0=t0 + 0.3, dur=0.5, color=GOLD, hot=False, halo=False, w=2,
            seed=seed)
    self._cur["parts"].append(
        f'<text id="{p}_r" x="{x}" y="{y + 170}" text-anchor="middle" '
        f'font-family="Zilla Slab" font-size="{rhs_size}" '
        f'font-weight="700" fill="{GOLD}" opacity="0">'
        f'{self.esc(rhs)}</text>')
    self.js(f'tl.set("#{p}_r", {{opacity: 0, scale: 0.7, '
            f'svgOrigin: "{x} {y + 120}"}}, 0);')
    self.js(f'tl.to("#{p}_r", {{opacity: 1, scale: 1, duration: 0.4, '
            f'ease: "back.out(1.6)", svgOrigin: "{x} {y + 120}"}}, '
            f'{t0 + 0.8:.3f});')


# sine-wave frequency bands (wi-fi reel style)
def _sine_bands(self, p, x0, x1, ys, t0, seed=1):
    t = t0
    for i, (y, amp, cyc) in enumerate(ys):
        pts = _sine_pts(x0, x1, y, amp, cyc)
        d = _stroke(self, f"{p}_{i}", pts, close=False, t0=t,
                    color=GOLD if i % 2 == 0 else WAVE_WHITE,
                    hot=False, halo=False, w=2, seed=seed + i)
        t += d * 0.5 + 0.2
    return t - t0


# moon-phase row
def _moons(self, p, x0, y, n, r, gap, t0, seed=1):
    for i in range(n):
        x = x0 + i * (2 * r + gap)
        f = i / max(1, n - 1)  # 0 new -> 1 full
        self._cur["parts"].append(
            f'<g id="{p}_m{i}" opacity="0">'
            f'<circle cx="{x}" cy="{y}" r="{r}" fill="none" '
            f'stroke="{GOLD}" stroke-width="2"/>'
            f'<path d="M {x} {y - r} A {r * (1 - f):.0f} {r} 0 0 '
            f'{"1" if f < 0.5 else "0"} {x} {y + r}" fill="none" '
            f'stroke="{GOLD_HOT}" stroke-width="2"/>'
            f'</g>')
        self.js(f'tl.to("#{p}_m{i}", {{opacity: 1, duration: 0.3}}, '
                f'{t0 + 0.25 * i:.3f});')


# balance scale
def _scale(self, p, cx, y_top, h, beam_w, t0, seed=1, tilt=0):
    yb = y_top + 40
    parts = [
        f'<line x1="{cx}" y1="{y_top}" x2="{cx}" y2="{y_top + h}" '
        f'stroke="{GOLD}" stroke-width="3"/>',
        f'<line x1="{cx - 60}" y1="{y_top + h}" x2="{cx + 60}" '
        f'y2="{y_top + h}" stroke="{GOLD}" stroke-width="3"/>',
    ]
    self._cur["parts"].append(
        f'<g id="{p}_post" opacity="0">{"".join(parts)}</g>')
    self.js(f'tl.to("#{p}_post", {{opacity: 1, duration: 0.4}}, {t0:.3f});')
    beam = (
        f'<line x1="{cx - beam_w/2}" y1="{yb}" x2="{cx + beam_w/2}" '
        f'y2="{yb}" stroke="{GOLD}" stroke-width="3"/>'
        f'<circle cx="{cx}" cy="{yb}" r="5" fill="{GOLD}"/>'
    )
    pans = ""
    for sx in (-1, 1):
        px = cx + sx * beam_w / 2
        pans += (
            f'<line x1="{px}" y1="{yb}" x2="{px - 40}" y2="{yb + 70}" '
            f'stroke="{GOLD}" stroke-width="1.5"/>'
            f'<line x1="{px}" y1="{yb}" x2="{px + 40}" y2="{yb + 70}" '
            f'stroke="{GOLD}" stroke-width="1.5"/>'
            f'<path d="M {px - 55} {yb + 70} A 55 22 0 0 0 {px + 55} '
            f'{yb + 70}" fill="none" stroke="{GOLD}" stroke-width="2"/>'
        )
    self._cur["parts"].append(
        f'<g id="{p}_beam" opacity="0"><g id="{p}_tilt">{beam}{pans}</g></g>')
    self.js(f'tl.to("#{p}_beam", {{opacity: 1, duration: 0.4}}, '
            f'{t0 + 0.3:.3f});')
    if tilt:
        self.js(f'tl.to("#{p}_tilt", {{rotation: {tilt}, duration: 1.2, '
                f'ease: "power1.inOut", svgOrigin: "{cx} {yb}"}}, '
                f'{t0 + 0.7:.3f});')


# wireframe everyday objects (wi-fi reel style)
def _wire(self, p, kind, cx, cy, s, t0, seed=1):
    parts = []
    if kind == "building":
        w, h = 1.6 * s, 2.4 * s
        parts.append(
            f'<rect x="{cx - w/2}" y="{cy - h/2}" width="{w}" '
            f'height="{h}" fill="none" stroke="{GOLD}" stroke-width="2"/>')
        for i in range(1, 6):
            yy = cy - h/2 + h * i / 6
            parts.append(
                f'<line x1="{cx - w/2}" y1="{yy:.0f}" x2="{cx + w/2}" '
                f'y2="{yy:.0f}" stroke="{GOLD}" stroke-width="1" '
                f'opacity="0.6"/>')
        for i in range(1, 4):
            xx = cx - w/2 + w * i / 4
            parts.append(
                f'<line x1="{xx:.0f}" y1="{cy - h/2}" x2="{xx:.0f}" '
                f'y2="{cy + h/2}" stroke="{GOLD}" stroke-width="1" '
                f'opacity="0.6"/>')
    elif kind == "phone":
        w, h = 0.9 * s, 1.7 * s
        parts.append(
            f'<rect x="{cx - w/2}" y="{cy - h/2}" width="{w}" '
            f'height="{h}" rx="{0.12 * s}" fill="none" stroke="{GOLD}" '
            f'stroke-width="2"/>'
            f'<rect x="{cx - w/2 + 8}" y="{cy - h/2 + 22}" '
            f'width="{w - 16}" height="{h - 60}" fill="none" '
            f'stroke="{GOLD}" stroke-width="1" opacity="0.6"/>'
            f'<circle cx="{cx}" cy="{cy + h/2 - 16}" r="5" fill="none" '
            f'stroke="{GOLD}" stroke-width="1.5"/>')
    elif kind == "radio":
        w, h = 1.5 * s, 1.0 * s
        parts.append(
            f'<rect x="{cx - w/2}" y="{cy - h/2}" width="{w}" '
            f'height="{h}" fill="none" stroke="{GOLD}" stroke-width="2"/>'
            f'<line x1="{cx + w/2 - 10}" y1="{cy - h/2}" x2="{cx + w/2 + 60}" '
            f'y2="{cy - h/2 - 90}" stroke="{GOLD}" stroke-width="2"/>'
            f'<circle cx="{cx - w/4}" cy="{cy}" r="{0.22 * s}" fill="none" '
            f'stroke="{GOLD}" stroke-width="1.5"/>'
            f'<circle cx="{cx + w/4}" cy="{cy}" r="{0.12 * s}" fill="none" '
            f'stroke="{GOLD}" stroke-width="1.5"/>')
    elif kind == "prism":
        parts.append(
            f'<path d="M {cx} {cy - s} L {cx + 0.9 * s} {cy + 0.6 * s} '
            f'L {cx - 0.9 * s} {cy + 0.6 * s} Z" fill="none" '
            f'stroke="{GOLD}" stroke-width="2"/>'
            f'<line x1="{cx - 1.4 * s}" y1="{cy - 0.2 * s}" '
            f'x2="{cx - 0.3 * s}" y2="{cy + 0.1 * s}" stroke="{WAVE_WHITE}" '
            f'stroke-width="2"/>'
            f'<line x1="{cx + 0.35 * s}" y1="{cy + 0.28 * s}" '
            f'x2="{cx + 1.5 * s}" y2="{cy - 0.15 * s}" stroke="{TEAL}" '
            f'stroke-width="2"/>'
            f'<line x1="{cx + 0.35 * s}" y1="{cy + 0.32 * s}" '
            f'x2="{cx + 1.5 * s}" y2="{cy + 0.45 * s}" stroke="{GOLD}" '
            f'stroke-width="2"/>')
    else:
        raise ValueError(f"unknown wire kind {kind!r}")
    self._cur["parts"].append(f'<g id="{p}" opacity="0">'
                              f'{"".join(parts)}</g>')
    self.js(f'tl.to("#{p}", {{opacity: 1, duration: 0.5}}, {t0:.3f});')


# orbit arcs: planet disc + elliptical orbit arcs + moon on orbit
def _orbits(self, p, cx, cy, pr, arcs, t0, moon_hold=2.0, seed=1):
    """arcs: [(rx, ry, a0, a1)] partial ellipse arcs, degrees."""
    self._cur["parts"].append(
        f'<g id="{p}_pl" opacity="0">'
        f'<circle cx="{cx}" cy="{cy}" r="{pr}" fill="none" '
        f'stroke="{GOLD}" stroke-width="3"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{pr}" fill="{GOLD_HOT}" '
        f'opacity="0.12"/></g>')
    self.js(f'tl.to("#{p}_pl", {{opacity: 1, duration: 0.4}}, {t0:.3f});')
    for i, (rx, ry, a0, a1) in enumerate(arcs):
        pts = []
        n = 90
        for k in range(n + 1):
            a = math.radians(a0 + (a1 - a0) * k / n)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        _stroke(self, f"{p}_a{i}", pts, close=False, t0=t0 + 0.3 + 0.3 * i,
                dur=1.2, color=GOLD, hot=False, halo=False, w=2, seed=seed)
    # moon dot rides the first full arc
    if arcs:
        rx, ry, a0, a1 = arcs[0]
        full = [(cx + rx * math.cos(math.radians(a)),
                 cy + ry * math.sin(math.radians(a)))
                for a in range(0, 360, 6)]
        m = int(moon_hold * 30) + 1
        samples = _resample(full, m, close=True)
        self._cur["parts"].append(
            f'<circle id="{p}_moon" r="8" fill="{WHITE_T}" opacity="0"/>')
        t1 = t0 + 1.8
        self.js(f'tl.to("#{p}_moon", {{opacity: 1, duration: 0.2}}, '
                f'{t1:.3f});')
        for k, (x, y) in enumerate(samples):
            self.js(f'tl.set("#{p}_moon", {{x: {x:.1f}, y: {y:.1f}}}, '
                    f'{t1 + k / 30:.3f});')


# body wireframe with glowing nodes (chakra reel style)
def _body(self, p, cx, y_top, s, t0, seed=1):
    u = s / 100.0
    segs = [
        ((0, 0), (0, 18)),                       # head center->chin ref
        ((0, 22), (0, 62)),                      # neck->waist
        ((0, 62), (0, 100)),                     # waist->hips
        ((-24, 30), (24, 30)),                   # shoulders
        ((-24, 30), (-34, 66)),                  # L upper arm
        ((-34, 66), (-30, 98)),                  # L forearm
        ((24, 30), (34, 66)),                    # R upper arm
        ((34, 66), (30, 98)),                    # R forearm
        ((0, 100), (-16, 140)),                  # L thigh
        ((-16, 140), (-16, 176)),                # L shin
        ((0, 100), (16, 140)),                   # R thigh
        ((16, 140), (16, 176)),                  # R shin
    ]
    parts = [f'<circle cx="{cx}" cy="{y_top + 9 * u}" r="{13 * u}" '
             f'fill="none" stroke="{GOLD}" stroke-width="2"/>']
    for (x1, y1), (x2, y2) in segs[1:]:
        parts.append(
            f'<line x1="{cx + x1 * u:.0f}" y1="{y_top + y1 * u:.0f}" '
            f'x2="{cx + x2 * u:.0f}" y2="{y_top + y2 * u:.0f}" '
            f'stroke="{GOLD}" stroke-width="2"/>')
    self._cur["parts"].append(f'<g id="{p}_b" opacity="0">'
                              f'{"".join(parts)}</g>')
    self.js(f'tl.to("#{p}_b", {{opacity: 1, duration: 0.6}}, {t0:.3f});')
    nodes = [38, 62, 86, 110]  # chakra heights along torso
    for i, ny in enumerate(nodes):
        self._cur["parts"].append(
            f'<g id="{p}_c{i}" opacity="0">'
            f'<circle cx="{cx}" cy="{y_top + ny * u:.0f}" r="{10 * u:.0f}" '
            f'fill="{GOLD_HOT}" opacity="0.9"/>'
            f'<circle cx="{cx}" cy="{y_top + ny * u:.0f}" r="{5 * u:.0f}" '
            f'fill="{GOLD}"/></g>')
        self.js(f'tl.to("#{p}_c{i}", {{opacity: 1, duration: 0.4}}, '
                f'{t0 + 0.6 + 0.3 * i:.3f});')


# ---------------- CTA enders ----------------
# mv1: concentric wobble rings (diagram) + pill button w/ hard swap
def _pill_cta(self, p, cx, cy, word_a, line_b, t0, t_swap, t_out,
              seed=1):
    w, h = 541, 94
    x0, y0 = cx - w / 2, cy - h / 2
    glow = "".join(
        f'<rect x="{x0}" y="{y0}" width="{w}" height="{h}" rx="47" '
        f'fill="none" stroke="{GOLD}" stroke-width="{sw}" '
        f'opacity="{op}"/>'
        for sw, op in ((14, 0.18), (7, 0.35), (3, 1.0)))
    star = (f'<path d="M 0 -16 L 4 -4 L 16 0 L 4 4 L 0 16 L -4 4 '
            f'L -16 0 L -4 -4 Z" fill="{GOLD}"/>')
    a_txt = (f'<g transform="translate({x0 + 92}, {cy - 15})">{star}</g>'
             f'<text x="{x0 + 130}" y="{cy + 15}" font-family="Poppins" '
             f'font-size="40" font-weight="700" fill="{WHITE_T}">'
             f'COMMENT</text>'
             f'<text x="{x0 + 385}" y="{cy + 15}" font-family="Poppins" '
             f'font-size="40" font-weight="700" fill="{GOLD}">'
             f'{self.esc(word_a.upper())}</text>')
    b_txt = (f'<g transform="translate({x0 + 92}, {cy - 15})">'
             f'<path d="M -12 0 L -4 10 L 14 -10" fill="none" '
             f'stroke="{GOLD}" stroke-width="6" stroke-linecap="round" '
             f'stroke-linejoin="round"/></g>'
             f'<text x="{x0 + 130}" y="{cy + 15}" font-family="Poppins" '
             f'font-size="36" font-weight="700" fill="{WHITE_T}">'
             f'{self.esc(line_b.upper())}</text>')
    self._cur["parts"].append(
        f'<g id="{p}" opacity="0">{glow}'
        f'<g id="{p}_a">{a_txt}</g>'
        f'<g id="{p}_b" opacity="0">{b_txt}</g></g>')
    self.js(f'tl.to("#{p}", {{opacity: 1, duration: 0.3}}, {t0:.3f});')
    self.js(f'tl.set("#{p}_a", {{opacity: 0}}, {t_swap:.3f});')
    self.js(f'tl.set("#{p}_b", {{opacity: 1}}, {t_swap:.3f});')


# mv2: corner-bracket frame + serif hero word
def _bracket_cta(self, p, cx, cy, hero, t0, sub="PL. VIII \u2014 08 AUG 2026",
                 comment="COMMENT"):
    _brackets(self, p + "_br", cx - 325, cy - 150, cx + 325, cy + 150,
              t0, hold=999, color=GOLD)
    _label(self, p + "_c", comment, cx, cy - 80, size=24, color=GOLD,
           ls=8, font="zilla", t0=t0 + 0.3)
    self._cur["parts"].append(
        f'<text id="{p}_h" x="{cx}" y="{cy + 90}" text-anchor="middle" '
        f'font-family="Zilla Slab" font-size="150" font-weight="700" '
        f'fill="{GOLD}" opacity="0">{self.esc(hero.upper())}</text>')
    self.js(f'tl.set("#{p}_h", {{opacity: 0, scale: 0.8, '
            f'svgOrigin: "{cx} {cy + 30}"}}, 0);')
    self.js(f'tl.to("#{p}_h", {{opacity: 1, scale: 1, duration: 0.5, '
            f'ease: "back.out(1.4)", svgOrigin: "{cx} {cy + 30}"}}, '
            f'{t0 + 0.5:.3f});')
    self._cur["parts"].append(
        f'<line id="{p}_rl" x1="{cx - 210}" y1="{cy + 110}" '
        f'x2="{cx + 210}" y2="{cy + 110}" stroke="{GOLD}" stroke-width="2" '
        f'opacity="0"/>')
    self.js(f'tl.to("#{p}_rl", {{opacity: 1, duration: 0.3}}, '
            f'{t0 + 0.9:.3f});')
    _label(self, p + "_s", sub, cx, cy + 430, size=20, color=GOLD,
           ls=6, font="zilla", t0=t0 + 1.0)


# ---------------- footage pipeline: KILLED as a design path ----------------
def fetch_broll(*a, **k):
    raise RuntimeError(
        "fetch_broll was removed in the v3 vector rebuild: this template's "
        "engine DRAWS original line-art diagrams (motifs.py builders) on "
        "the dark void - it never fetches stock footage. See README.md.")


def prep_clip(*a, **k):
    raise RuntimeError(
        "prep_clip was removed in the v3 vector rebuild: there is no "
        "footage in the vector engine. See README.md.")


# ---------------- legacy overlay builders (footage-lane knowledge) --------
def _listicle(self, p, numeral, label, cx=540, cy=960):
    svg = (f'<text x="{cx}" y="{cy}" text-anchor="middle" '
           f'dominant-baseline="central" font-family="Caprasimo" '
           f'font-size="408" fill="#FFFFFF">{self.esc(str(numeral))}</text>'
           f'<text x="{cx}" y="{cy + 300}" text-anchor="middle" '
           f'font-family="Caprasimo" font-size="64" fill="#FFFFFF" '
           f'letter-spacing="6">{self.esc(label.upper())}</text>')
    self._legacy_html.append(svg)


def _bookmark(self, p, x=930, y=330, s=1.0):
    w = 120 * s
    self._legacy_html.append(
        f'<g opacity="0.95">'
        f'<rect x="{x-w/2}" y="{y-w/2}" width="{w}" height="{w}" '
        f'rx="{18*s}" fill="none" stroke="#EDE021" stroke-width="{5*s}"/>'
        f'<path d="M {x-24*s} {y-34*s} L {x-24*s} {y+34*s} L {x} {y+16*s} '
        f'L {x+24*s} {y+34*s} L {x+24*s} {y-34*s} Z" fill="#EDE021"/>'
        f'</g>')


# attach vector builders to Film
Film.m_circle = _circle
Film.m_teal_circle = _teal_circle
Film.m_rings = _rings
Film.m_cylinder = _cylinder
Film.m_waveform = _waveform
Film.m_ellipse_morph = _ellipse_morph
Film.m_spoked_copy = _spoked_copy
Film.m_crosshair = _crosshair
Film.m_stacked_waves = _stacked_waves
Film.m_infinity = _infinity
Film.m_tally = _tally
Film.m_occupancy = _occupancy
Film.m_ladder = _ladder
Film.m_orbital = _orbital
Film.m_starfield = _starfield
Film.m_brackets = _brackets
Film.m_eclipse_dial = _eclipse_dial
Film.m_date_timeline = _date_timeline
Film.m_nodes = _nodes
Film.m_dial = _dial
Film.m_numerology = _numerology
Film.m_sine_bands = _sine_bands
Film.m_moons = _moons
Film.m_scale = _scale
Film.m_wire = _wire
Film.m_orbits = _orbits
Film.m_body = _body
Film.m_pill_cta = _pill_cta
Film.m_bracket_cta = _bracket_cta
Film.m_label = _label
Film.m_dot_text = lambda self, p, s, x, y, color, **k: \
    self._cur["parts"].append(
        f'<g id="{p}">{_dot_text_svg(s, x, y, color, **k)[0]}</g>')
# legacy
Film.m_listicle = _listicle
Film.m_bookmark = _bookmark
