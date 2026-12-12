#!/usr/bin/env python3
"""Motif builders for the sermon-minimal template. Each method returns an SVG
string and emits its GSAP timeline statements into the Film. All ids are
prefixed (p) so scenes never collide. Import via template (Film gains these
methods on import)."""
import math
import random
from template import Film, GOLD, WHITE, DGOLD, _poly, _sine_io


def _dots_grid(self, p, n=24, x_range=(150, 930), y_range=(450, 1250),
               cols=6, rows=4, center=(540, 850), spacing=(90, 110),
               t_fade=0.3, t_grid=3.0, dot_r=4, label=None, label_at=None,
               label_y=1240):
    svg, starts = "", []
    for i in range(n):
        x, y = random.uniform(*x_range), random.uniform(*y_range)
        starts.append((x, y))
        svg += (f'<circle id="{p}d{i}" cx="{x:.0f}" cy="{y:.0f}" r="{dot_r}" '
                f'fill="{WHITE}" opacity="0"/>')
    if label:
        svg += self.label(f"{p}lbl", center[0], label_y, label)
    for i, (x, y) in enumerate(starts):
        t = t_fade + i * 0.02
        self.js(f'tl.to("#{p}d{i}", {{opacity: 0.85, duration: 0.4}}, '
                f'{t:.2f});')
        dx, dy = random.uniform(-25, 25), random.uniform(-25, 25)
        self.js(f'tl.to("#{p}d{i}", {{attr:{{cx: {x+dx:.0f}, cy: {y+dy:.0f}}}, '
                f'duration: 1.4, ease: "sine.inOut"}}, {t+0.3:.2f});')
    x0 = center[0] - (cols - 1) * spacing[0] / 2
    y0 = center[1] - (rows - 1) * spacing[1] / 2
    for i in range(n):
        gx = x0 + (i % cols) * spacing[0]
        gy = y0 + (i // cols) * spacing[1]
        self.js(f'tl.to("#{p}d{i}", {{attr:{{cx: {gx:.0f}, cy: {gy:.0f}}}, '
                f'duration: 1.0, ease: "power2.inOut"}}, {t_grid+i*0.02:.2f});')
    if label:
        self.show(f"{p}lbl", label_at)
    return svg


def _circle(self, p, cx=540, cy=900, r=260, t_dot=5.3, t_draw=5.8, dur=1.8,
            label=None, label_at=None, label_y=1300):
    n = 120
    pts = [(cx + r * math.cos(2 * math.pi * i / n - math.pi / 2),
            cy + r * math.sin(2 * math.pi * i / n - math.pi / 2))
           for i in range(n + 1)]
    svg = self.glow_dot(0, 0, gid=f"{p}dot", op=0)
    svg += (f'<path id="{p}circ" d="{_poly(pts)}" fill="none" '
            f'stroke="{GOLD}" stroke-width="3" pathLength="1" '
            f'stroke-dasharray="1" stroke-dashoffset="1"/>')
    svg += self.glow_dot(0, 0, gid=f"{p}tip", op=0)
    if label:
        svg += self.label(f"{p}lbl", cx, label_y, label)
    self.js(f'tl.set("#{p}dot", {{x: {cx}, y: {cy}}}, {t_dot});')
    self.js(f'tl.to("#{p}dot", {{opacity: 1, duration: 0.4}}, {t_dot});')
    self.js(f'tl.to("#{p}dot", {{scale: 1.35, duration: 0.35, '
            f'ease: "sine.inOut", transformOrigin: "center"}}, {t_dot+0.3});')
    self.js(f'tl.to("#{p}dot", {{scale: 1, duration: 0.35, '
            f'ease: "sine.inOut", transformOrigin: "center"}}, {t_dot+0.65});')
    self.js(f'tl.to("#{p}dot", {{opacity: 0, duration: 0.3}}, {t_dot+0.8});')
    self.draw_on(f"{p}circ", f"{p}tip", pts, t_draw, dur,
                 ease=_sine_io, keep_tip=True)
    if label:
        self.show(f"{p}lbl", label_at)
    return svg


def _bars(self, p, x0=176, bar_w=56, gap=40, base=1150, heights=(),
          t_base=10.8, t0=11.2, stagger=0.24, label=None, label_at=None,
          label_y=1000):
    svg = (f'<defs><linearGradient id="{p}grad" x1="0" y1="0" x2="0" y2="1">'
           f'<stop offset="0" stop-color="#F4E3AC"/>'
           f'<stop offset="1" stop-color="{GOLD}"/></linearGradient></defs>')
    x1 = x0 + len(heights) * bar_w + (len(heights) - 1) * gap
    svg += (f'<path id="{p}base" d="M {x0} {base} L {x1} {base}" '
            f'stroke="{WHITE}" stroke-width="2" opacity="0.5" pathLength="1" '
            f'stroke-dasharray="1" stroke-dashoffset="1"/>')
    for i, h in enumerate(heights):
        x = x0 + i * (bar_w + gap)
        svg += (f'<rect id="{p}b{i}" x="{x}" y="{base}" width="{bar_w}" '
                f'height="0" fill="url(#{p}grad)" stroke="{GOLD}" '
                f'stroke-width="1.5"/>')
    if label:
        svg += self.label(f"{p}lbl", 540, label_y, label)
    self.js(f'tl.to("#{p}base", {{strokeDashoffset: 0, duration: 0.5, '
            f'ease: "none"}}, {t_base});')
    for i, h in enumerate(heights):
        t = t0 + i * stagger
        self.js(f'tl.to("#{p}b{i}", {{attr:{{y: {base-h}, height: {h}}}, '
                f'duration: 0.4, ease: "power2.out"}}, {t:.2f});')
    if label:
        self.show(f"{p}lbl", label_at)
    return svg


def _tree(self, p, levels, t0=14.2, gen_gap=0.45, label=None, label_at=None,
          label_pos=(540, 600), counter_pos=(1000, 620)):
    svg, edges = "", []
    eid = 0
    for g in range(1, len(levels)):
        for ci, c in enumerate(levels[g]):
            par = levels[g - 1][ci // 2]
            svg += (f'<path id="{p}e{eid}" d="M {par[0]} {par[1]} L {c[0]} '
                    f'{c[1]}" stroke="{GOLD}" stroke-width="2" pathLength="1" '
                    f'stroke-dasharray="1" stroke-dashoffset="1" '
                    f'opacity="0.85"/>')
            edges.append((eid, g))
            eid += 1
    for g, pts in enumerate(levels):
        for di, (x, y) in enumerate(pts):
            svg += self.glow_dot(x, y, r=5, gid=f"{p}d{g}_{di}", op=0)
    svg += (f'<text id="{p}cnt" x="{counter_pos[0]}" y="{counter_pos[1]}" '
            f'text-anchor="end" class="lbl" opacity="0">×2</text>')
    if label:
        svg += self.label(f"{p}lbl", *label_pos, label)
    self.js(f'tl.set("#{p}d0_0", {{scale: 0, transformOrigin: "center"}}, '
            f'{t0-0.01:.2f});')
    self.js(f'tl.to("#{p}d0_0", {{opacity: 1, scale: 1, duration: 0.2, '
            f'transformOrigin: "center"}}, {t0:.2f});')
    mults = ["×2", "×4", "×8", "×16", "×32"]
    for g in range(1, len(levels)):
        t = t0 + 0.45 + (g - 1) * gen_gap
        for eid, eg in edges:
            if eg == g:
                self.js(f'tl.to("#{p}e{eid}", {{strokeDashoffset: 0, '
                        f'duration: 0.3, ease: "none"}}, {t:.2f});')
        for di in range(len(levels[g])):
            self.js(f'tl.set("#{p}d{g}_{di}", {{scale: 0, '
                    f'transformOrigin: "center"}}, {t+0.28:.2f});')
            self.js(f'tl.to("#{p}d{g}_{di}", {{opacity: 1, scale: 1, '
                    f'duration: 0.2}}, {t+0.3:.2f});')
        self.js('tl.set("#' + p + 'cnt", {opacity: 1, textContent: "' +
                mults[g-1] + '"}, ' + f'{t+0.3:.2f}' + ');')
    if label:
        self.show(f"{p}lbl", label_at)
    return svg


def _staircase(self, p, origin=(180, 1200), steps=5, dx=140, dy=90,
               t0=18.3, seg=0.25):
    svg = ""
    x, y = origin
    seg_id, landings = 0, []
    for _ in range(steps):
        x2 = x + dx
        svg += (f'<path id="{p}s{seg_id}" d="M {x} {y} L {x2} {y}" '
                f'stroke="{GOLD}" stroke-width="3" pathLength="1" '
                f'stroke-dasharray="1" stroke-dashoffset="1"/>')
        seg_id += 1
        y2 = y - dy
        svg += (f'<path id="{p}s{seg_id}" d="M {x2} {y} L {x2} {y2}" '
                f'stroke="{GOLD}" stroke-width="3" pathLength="1" '
                f'stroke-dasharray="1" stroke-dashoffset="1"/>')
        seg_id += 1
        landings.append((x2, y2))
        x, y = x2, y2
    for i, (lx, ly) in enumerate(landings):
        svg += self.glow_dot(lx, ly, r=5, gid=f"{p}l{i}", op=0)
    t = t0
    for s in range(steps * 2):
        self.js(f'tl.to("#{p}s{s}", {{strokeDashoffset: 0, duration: '
                f'{seg-0.03:.2f}, ease: "none"}}, {t:.2f});')
        t += seg
        if s % 2 == 1:
            self.js(f'tl.to("#{p}l{s//2}", {{opacity: 1, duration: 0.2}}, '
                    f'{t-0.05:.2f});')
    return svg, [f"{p}s{s}" for s in range(steps * 2)], \
        [f"{p}l{i}" for i in range(steps)]


def _flatline(self, p, x0=180, x1=900, y=1100, n_ticks=12, t0=21.0,
              months=6, month_at=21.2, month_y=1030):
    svg = (f'<path id="{p}line" d="M {x0} {y} L {x1} {y}" stroke="{WHITE}" '
           f'stroke-width="2" pathLength="1" stroke-dasharray="1" '
           f'stroke-dashoffset="1" opacity="0.7"/>')
    for i in range(n_ticks):
        tx = x0 + 20 + i * ((x1 - x0 - 40) / max(1, n_ticks - 1))
        svg += (f'<path id="{p}t{i}" d="M {tx:.0f} {y-10} L {tx:.0f} {y+10}" '
                f'stroke="{WHITE}" stroke-width="2" opacity="0"/>')
    svg += (f'<text id="{p}m" x="540" y="{month_y}" text-anchor="middle" '
            f'class="lbl" opacity="0">MONTH 01</text>')
    self.js(f'tl.to("#{p}line", {{strokeDashoffset: 0, duration: 0.6, '
            f'ease: "none"}}, {t0});')
    for i in range(n_ticks):
        self.js(f'tl.to("#{p}t{i}", {{opacity: 0.5, duration: 0.2}}, '
                f'{t0+0.3+i*0.05:.2f});')
    for m in range(months):
        self.js('tl.set("#' + p + 'm", {opacity: 1, textContent: "MONTH 0' +
                str(m + 1) + '"}, ' + f'{month_at+m*0.25:.2f}' + ');')
    return svg


def _exp_curve(self, p, x0=140, x1=940, y0=1330, y1=500, t0=24.5, dur=2.4,
               trail=8, label=None, label_at=None, label_pos=(540, 1150),
               ring=True):
    import math as _m
    k = 0.007
    C = (y0 - y1) / (_m.exp(k * (x1 - x0)) - 1)
    pts = [(x0 + i * (x1 - x0) / 159,
            y0 - C * (_m.exp(k * (x0 + i * (x1 - x0) / 159 - x0)) - 1))
           for i in range(160)]
    svg = (f'<path id="{p}c" d="{_poly(pts)}" fill="none" stroke="{GOLD}" '
           f'stroke-width="3.5" pathLength="1" stroke-dasharray="1" '
           f'stroke-dashoffset="1"/>')
    svg += self.glow_dot(0, 0, gid=f"{p}tip", op=0)
    for kk in range(1, trail + 1):
        svg += self.glow_dot(0, 0, gid=f"{p}tip{kk}", op=0)
    svg += (f'<circle id="{p}ring" cx="0" cy="0" r="10" fill="none" '
            f'stroke="{GOLD}" stroke-width="2" opacity="0"/>')
    if label:
        svg += self.label(f"{p}lbl", *label_pos, label)
    ex, ey = self.draw_on(f"{p}c", f"{p}tip", pts, t0, dur,
                          ease=_sine_io, keep_tip=True, trail=trail)
    if ring:
        self.js(f'tl.set("#{p}ring", {{attr:{{cx: {ex:.1f}, cy: {ey:.1f}}}, '
                f'opacity: 0.7}}, {t0+dur:.3f});')
        self.js(f'tl.to("#{p}ring", {{attr:{{r: 100}}, opacity: 0, '
                f'duration: 0.5, ease: "power2.out"}}, {t0+dur:.3f});')
    if label:
        self.show(f"{p}lbl", label_at)
    return svg


def _scatter_order(self, p, n=30, center=(540, 880), r=280,
                   x_range=(180, 900), y_range=(480, 1280), t_fade=29.9,
                   t_dock=31.6, dot_r=5, label=None, label_at=None,
                   label_y=1300):
    starts = [(random.uniform(*x_range), random.uniform(*y_range))
              for _ in range(n)]
    tgts = [(center[0] + r * math.cos(2 * math.pi * i / n - math.pi / 2),
             center[1] + r * math.sin(2 * math.pi * i / n - math.pi / 2))
            for i in range(n)]
    svg = ""
    for i, (x, y) in enumerate(starts):
        svg += (f'<circle id="{p}d{i}" cx="{x:.0f}" cy="{y:.0f}" r="{dot_r}" '
                f'fill="{WHITE}" opacity="0"/>')
    if label:
        svg += self.label(f"{p}lbl", center[0], label_y, label)
    for i, (x, y) in enumerate(starts):
        t = t_fade + i * 0.015
        self.js(f'tl.to("#{p}d{i}", {{opacity: 0.9, duration: 0.4}}, '
                f'{t:.2f});')
        dx, dy = random.uniform(-30, 30), random.uniform(-30, 30)
        self.js(f'tl.to("#{p}d{i}", {{attr:{{cx: {x+dx:.0f}, '
                f'cy: {y+dy:.0f}}}, duration: 1.0, ease: "sine.inOut"}}, '
                f'{t+0.2:.2f});')
    for i, (tx, ty) in enumerate(tgts):
        t = t_dock + i * 0.035
        self.js(f'tl.to("#{p}d{i}", {{attr:{{cx: {tx:.1f}, cy: {ty:.1f}}}, '
                f'duration: 1.3, ease: "power3.inOut"}}, {t:.2f});')
        self.js(f'tl.to("#{p}d{i}", {{fill: "{GOLD}", duration: 0.5}}, '
                f'{t+0.4:.2f});')
    if label:
        self.show(f"{p}lbl", label_at)
    return svg


# attach to Film
Film.m_dots_grid = _dots_grid
Film.m_circle = _circle
Film.m_bars = _bars
Film.m_tree = _tree
Film.m_staircase = _staircase
Film.m_flatline = _flatline
Film.m_exp_curve = _exp_curve
Film.m_scatter_order = _scatter_order
