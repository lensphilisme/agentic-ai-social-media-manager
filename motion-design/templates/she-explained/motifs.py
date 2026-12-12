#!/usr/bin/env python3
"""Motif builders for the she.explained template (see README.md and
../../she-explained-study/GRAMMAR.md).

Each builder returns an SVG string and emits its GSAP timeline statements
into the Film. All ids are prefixed (p) so scenes never collide. Import via
template (Film gains these methods on import).

VOCABULARY, NOT A SEQUENCE (iron rule): these builders are the grammar's
visual vocabulary. Every new video designs FRESH drawings from it for its
own content -- do not replay any example's motif order for a different video.

Recipes owned here (moved from the design bank, adapted to this grammar):
#55 semantic dual-code HER/HIM, #58 bold-white keyword per chunk, #64
compound-vis physicalized quantities, #68 metaphor-chart fusion diegetic
dataviz, #75 keyword-metaphor bloom, #87 VO-icon substitution, #97
stat-badge reveals, #119 gold closer lockup.
"""
import math
import random
import zlib
from template import (Film, BG, PINK_CORE, PINK_HALO, BLUE_CORE, BLUE_HALO,
                      GOLD, WHITE, XRED, _poly)


def _phash(p):
    """Deterministic per-prefix seed offset (Python hash() is salted per
    process -- must never feed a build RNG)."""
    return zlib.crc32(p.encode())


def _figure_paths(cx, top, h, sw, hair):
    """Parametric neon line-art figure. Returns (head_svg, body_d_list)."""
    hy = top + 55
    feet = top + h
    hips = top + int(h * 0.78)
    sho = top + 150
    paths = [
        "M %d %d L %d %d" % (cx, hy + 52, cx, sho - 15),                       # neck
        "M %d %d L %d %d" % (cx - sw, sho, cx + sw, sho),                      # shoulders
        "M %d %d C %d %d, %d %d, %d %d" % (cx, sho - 15, cx - 18, sho + 90,
                                          cx - 15, hips - 80, cx, hips),      # torso
        "M %d %d C %d %d, %d %d, %d %d" % (cx - sw, sho + 5, cx - sw - 38,
                                          sho + 80, cx - sw - 42, hips - 60,
                                          cx - sw - 27, hips - 20),           # arm L
        "M %d %d C %d %d, %d %d, %d %d" % (cx + sw, sho + 5, cx + sw + 38,
                                          sho + 80, cx + sw + 42, hips - 60,
                                          cx + sw + 27, hips - 20),           # arm R
        "M %d %d L %d %d" % (cx, hips, cx - 42, feet),                         # leg L
        "M %d %d L %d %d" % (cx, hips, cx + 42, feet),                         # leg R
    ]
    if hair:
        paths.append(
            "M %d %d C %d %d, %d %d, %d %d M %d %d C %d %d, %d %d, %d %d"
            % (cx - 62, hy - 30, cx - 98, hy + 5, cx - 95, hy + 105, cx - 70,
               hy + 165, cx + 62, hy - 30, cx + 98, hy + 5, cx + 95, hy + 105,
               cx + 70, hy + 165))
    return hy, paths


def _figure(self, p, cx, top, h, sw, core, halo, hair, gid):
    hy, paths = _figure_paths(cx, top, h, sw, hair)
    svg = self.neon_circle(f"{p}{gid}-hd", cx, hy, 52, core, halo, w=3.5)
    for i, d in enumerate(paths):
        svg += self.neon_layers(f"{p}{gid}-b{i}", d, core, halo, w=3.5)
    return svg


def _her_him_duet(self, p, t_in=0.1, dim=None, t_dim=None,
                  her_x=380, him_x=700, top=640, h=500):
    """#55 semantic dual-code. Pink HER + blue HIM, gold micro-labels.
    Fade/scale in together; the 'losing' side dims when a point lands."""
    svg = f'<g id="{p}duet" opacity="0">'
    svg += f'<g id="{p}her">' + _figure(
        self, p, her_x, top, h, 68, PINK_CORE, PINK_HALO, True, "he") + '</g>'
    svg += f'<g id="{p}him">' + _figure(
        self, p, him_x, top, h, 85, BLUE_CORE, BLUE_HALO, False, "hi") + '</g>'
    svg += '</g>'
    self.js('tl.to("#%sduet", {opacity: 1, duration: 0.6}, %.2f);' % (p, t_in))
    self.js('tl.set("#%sduet", {scale: 0.94, svgOrigin: "540 900"}, %.2f);'
            % (p, t_in))
    self.js('tl.to("#%sduet", {scale: 1, duration: 0.8, ease: "sine.out", '
            'svgOrigin: "540 900"}, %.2f);' % (p, t_in))
    svg += self.gold_label(f"{p}lher", her_x, 1440, "HER", t_in + 0.4)
    svg += self.gold_label(f"{p}lhim", him_x, 1440, "HIM", t_in + 0.4)
    if dim in ("her", "him"):
        other = "him" if dim == "her" else "her"
        self.js('tl.to("#%s%s", {opacity: 0.32, duration: 0.5}, %.2f);'
                % (p, other, t_dim))
    return svg


def _thesis_object(self, p, svg, cx, cy, t_in, t_end, spin=0.0,
                   particles=None, scale0=0.85):
    """#75 keyword-metaphor bloom. Stages ANY svg (drawn around 0,0) as the
    video's thesis object: pop-in, slow rotate/pulse, optional scent/spark
    particles when 'activated'. The drawing itself is the video's own --
    this builder only stages it."""
    gid = f"{p}obj"
    out = (f'<g id="{gid}" opacity="0" transform="translate({cx} {cy})">'
           + svg + '</g>')
    self.js('tl.set("#%s", {opacity: 1}, %.2f);' % (gid, t_in))
    self.js('tl.set("#%s", {scale: %.2f}, %.2f);' % (gid, scale0, t_in))
    self.js('tl.to("#%s", {scale: 1, duration: 0.5, ease: "back.out(1.4)"}, '
            '%.2f);' % (gid, t_in))
    span = max(0.5, t_end - t_in - 0.6)
    if spin:
        self.js('tl.to("#%s", {rotation: %.1f, duration: %.2f, '
                'ease: "none"}, %.2f);' % (gid, spin, span, t_in + 0.5))
    self.js('tl.to("#%s", {scale: 1.045, duration: %.2f, ease: "sine.inOut", '
            'yoyo: true, repeat: 1}, %.2f);' % (gid, span / 2, t_in + 0.5))
    if particles:
        n, t_at, spread, rise = particles
        rng = random.Random(self.seed + _phash(p) % 997)
        for k in range(n):
            dx0 = rng.uniform(-spread, spread)
            dy0 = rng.uniform(-40, 40)
            dx1 = dx0 + rng.uniform(-30, 30)
            dy1 = dy0 - rng.uniform(rise * 0.6, rise)
            t = t_at + k * 0.12
            out += self.glow_dot(cx + dx0, cy + dy0, r=4,
                                 core=WHITE, halo=PINK_HALO,
                                 gid=f"{p}sp{k}", op=0)
            self.js('tl.set("#%ssp%d", {opacity: 0.9}, %.2f);' % (p, k, t))
            # absolute targets: the <g> already carries
            # transform=translate(cx+dx0 cy+dy0), which GSAP parses as x/y
            self.js('tl.to("#%ssp%d", {x: %.1f, y: %.1f, duration: 1.6, '
                    'ease: "sine.out"}, %.2f);' % (p, k, cx + dx1,
                                                  cy + dy1, t))
            self.js('tl.to("#%ssp%d", {opacity: 0, duration: 0.5}, %.2f);'
                    % (p, k, t + 1.1))
    return out


def _stat_badge(self, p, cx, cy, text, at, fs=34):
    """#97 stat-badge reveals. Gold pill, pop scale 0.8->1.0 on the beat."""
    return self.stat_badge(f"{p}badge", cx, cy, text, at, fs=fs)


def _gold_label(self, p, x, y, text, at, size=19, leader_to=None):
    """#58-adjacent micro-labels. ALL-CAPS letterspaced gold, fade in only."""
    return self.gold_label(f"{p}ml", x, y, text, at, size=size,
                           leader_to=leader_to)


# attach (part 1)
Film.m_her_him_duet = _her_him_duet
Film.m_thesis_object = _thesis_object
Film.m_stat_badge = _stat_badge
Film.m_gold_label = _gold_label
Film._figure = _figure

def _cross_section(self, p, cx, cy, r, t_in, dur, label=None, label_at=None,
                   detail="bulb"):
    """Macro zoom into the body: gold rim, pink volume, inner detail.
    Slow push-in (scale 1.0->1.15) over the beat. #64 compound-vis kin."""
    gid = f"{p}xs"
    svg = f'<g id="{gid}" opacity="0">'
    svg += (f'<circle cx="{cx}" cy="{cy}" r="{r+14}" fill="none" '
            f'stroke="{GOLD}" stroke-width="10" opacity="0.22"/>')
    svg += (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" '
            f'stroke="{GOLD}" stroke-width="4"/>')
    svg += (f'<circle cx="{cx}" cy="{cy}" r="{r-6}" fill="{PINK_CORE}" '
            f'opacity="0.14"/>')
    rng = random.Random(self.seed + _phash(p) % 977)
    if detail == "bulb":
        for i in range(3):
            rr = r * (0.32 + 0.2 * i)
            a0 = rng.uniform(0, 6.28)
            x1, y1 = cx + rr * math.cos(a0), cy + rr * math.sin(a0)
            x2, y2 = cx + rr * math.cos(a0 + 2.4), cy + rr * math.sin(a0 + 2.4)
            svg += self.neon_layers(
                f"{p}arc{i}",
                f"M {x1:.0f} {y1:.0f} A {rr:.0f} {rr:.0f} 0 0 1 {x2:.0f} {y2:.0f}",
                PINK_CORE, PINK_HALO, w=3)
        for i in range(10):
            a = rng.uniform(0, 6.28)
            rr = rng.uniform(r * 0.15, r * 0.8)
            svg += self.glow_dot(cx + rr * math.cos(a), cy + rr * math.sin(a),
                                 r=4, core=WHITE, halo=PINK_HALO,
                                 gid=f"{p}n{i}", op=0.9)
    elif detail == "vessel":
        for i in range(4):
            yy = cy - r * 0.5 + i * r * 0.33
            svg += self.neon_layers(
                f"{p}ln{i}", f"M {cx-r*0.85:.0f} {yy:.0f} "
                f"C {cx-r*0.3:.0f} {yy-26:.0f}, {cx+r*0.3:.0f} {yy+26:.0f}, "
                f"{cx+r*0.85:.0f} {yy:.0f}", PINK_CORE, PINK_HALO, w=3)
    svg += '</g>'
    self.js('tl.to("#%s", {opacity: 1, duration: 0.5}, %.2f);' % (gid, t_in))
    self.js('tl.to("#%s", {scale: 1.15, duration: %.2f, ease: "none", '
            'svgOrigin: "%d %d"}, %.2f);' % (gid, dur, cx, cy, t_in))
    if label:
        svg += self.gold_label(f"{p}ml", cx, cy + r + 60, label, label_at)
    return svg


def _icon_grid(self, p, rows, t_in, stagger=0.05, dot_r=15, gap=64):
    """#68 metaphor-chart fusion: rows of neon dots as diegetic dataviz.
    rows = [(core, halo, n, label), ...]. Staggered pop-in left->right;
    `highlight`=(row, idx) turns one gold."""
    svg = ""
    t = t_in
    for ri, (core, halo, n, label) in enumerate(rows):
        y = 760 + ri * 170
        x0 = 540 - (n - 1) * gap / 2
        for i in range(n):
            x = x0 + i * gap
            svg += self.glow_dot(x, y, r=dot_r, core=core, halo=halo,
                                 gid=f"{p}r{ri}d{i}", op=0)
            self.js('tl.set("#%sr%dd%d", {scale: 0, transformOrigin: '
                    '"center"}, %.2f);' % (p, ri, i, t))
            self.js('tl.to("#%sr%dd%d", {opacity: 0.95, scale: 1, '
                    'duration: 0.3, ease: "back.out(2)"}, %.2f);'
                    % (p, ri, i, t))
            t += stagger
        svg += self.gold_label(f"{p}ml{ri}", 540, y + 74, label, t_in + 0.3)
        t += 0.15
    return svg


def _negation(self, p, icon_svg, cx, cy, t_in, t_dim, label, label_y=1300):
    """#87 VO-icon substitution + the cross-out. Wrong answer visualized,
    red-pink X draws over it, then the whole thing dims to 30%."""
    gid = f"{p}neg"
    svg = f'<g id="{gid}" opacity="0">' + icon_svg + '</g>'
    self.js('tl.to("#%s", {opacity: 1, duration: 0.4}, %.2f);' % (gid, t_in))
    x1, y1 = cx - 130, cy - 130
    x2, y2 = cx + 130, cy + 130
    d1 = f"M {x1} {y1} L {x2} {y2}"
    d2 = f"M {x2} {y1} L {x1} {y2}"
    svg += self.neon_draw(f"{p}x1", d1, [(x1, y1), (x2, y2)],
                          XRED, XRED, 6, t_in + 0.5, 0.4, tip_r=6)
    svg += self.neon_draw(f"{p}x2", d2, [(x2, y1), (x1, y2)],
                          XRED, XRED, 6, t_in + 0.85, 0.4, tip_r=6)
    self.js('tl.to("#%s", {opacity: 0.3, duration: 0.6}, %.2f);'
            % (gid, t_dim))
    for xp in (f"{p}x1", f"{p}x2"):
        self.js('tl.to("#%s", {opacity: 0.3, duration: 0.6}, %.2f);'
                % (xp, t_dim))
    svg += self.gold_label(f"{p}ml", cx, label_y, label, t_in + 0.3)
    return svg


_BRAND_MASK = [
    "....XXXX....",
    "...XXXXXX...",
    "...XXXXXX...",
    "....XXXX....",
    ".....XX.....",
    "....XXXX....",
    "...XXXXXX...",
    "...XXXXXX...",
    "..XXXXXXXX..",
    "..XXXXXXXX..",
    "...XXXXXX...",
    "...XXXXXX...",
    "...XXXXXX...",
    "....XXXX....",
    "....X..X....",
    "....X..X....",
    "...X....X...",
    "...X....X...",
]


def _brand_figure(self, p, t_in, cx=400, cy=1000):
    """Closer brand mark: pixel-grid HER + magnifier with gold knob.
    Gentle float; knob needle flicks. Reserved for the closer."""
    gid = f"{p}brand"
    cell = 26
    rows, cols = len(_BRAND_MASK), len(_BRAND_MASK[0])
    wpx, hpx = cols * cell, rows * cell
    x0, y0 = cx - wpx / 2, cy - hpx / 2
    svg = f'<g id="{gid}" opacity="0"><g id="{p}pix">'
    for r, row in enumerate(_BRAND_MASK):
        for c, ch in enumerate(row):
            if ch == "X":
                x, y = x0 + c * cell + 3, y0 + r * cell + 3
                svg += (f'<rect x="{x:.0f}" y="{y:.0f}" width="{cell-6}" '
                        f'height="{cell-6}" rx="4" fill="{PINK_CORE}" '
                        f'opacity="0.85"/>')
    svg += '</g>'
    mx, my, mr = cx + 330, cy - 260, 95
    svg += self.neon_circle(f"{p}mag", mx, my, mr, PINK_CORE, PINK_HALO, w=4)
    hx2, hy2 = mx + mr * 0.7 + 70, my + mr * 0.7 + 70
    svg += self.neon_layers(
        f"{p}hdl",
        f"M {mx+mr*0.7:.0f} {my+mr*0.7:.0f} L {hx2:.0f} {hy2:.0f}",
        PINK_CORE, PINK_HALO, w=5)
    kx, ky = mx, my - mr - 26
    svg += (f'<circle cx="{kx}" cy="{ky}" r="17" fill="{BG}" '
            f'stroke="{GOLD}" stroke-width="3"/>')
    svg += (f'<line id="{p}ndl" x1="{kx}" y1="{ky}" x2="{kx}" y2="{ky-26}" '
            f'stroke="{GOLD}" stroke-width="4" stroke-linecap="round"/>')
    svg += '</g>'
    self.js('tl.to("#%s", {opacity: 1, duration: 0.6}, %.2f);' % (gid, t_in))
    span = 3.0
    self.js('tl.to("#%s", {y: -16, duration: %.2f, ease: "sine.inOut", '
            'yoyo: true, repeat: 1}, %.2f);' % (gid, span / 2, t_in))
    self.js('tl.set("#%sndl", {rotation: -18, svgOrigin: "%d %d"}, %.2f);'
            % (p, kx, ky, t_in + 0.4))
    self.js('tl.to("#%sndl", {rotation: 14, duration: 0.5, ease: "sine.inOut", '
            'svgOrigin: "%d %d"}, %.2f);' % (p, kx, ky, t_in + 0.6))
    self.js('tl.to("#%sndl", {rotation: -6, duration: 0.6, ease: "sine.inOut", '
            'svgOrigin: "%d %d"}, %.2f);' % (p, kx, ky, t_in + 1.1))
    return svg


# attach (part 2)
Film.m_cross_section = _cross_section
Film.m_icon_grid = _icon_grid
Film.m_negation = _negation
Film.m_brand_figure = _brand_figure
