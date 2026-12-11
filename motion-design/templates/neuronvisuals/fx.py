#!/usr/bin/env python3
"""fx.py -- blur/smear, trails, vibration, bursts.

The seek-safe motion-blur approximation lives here and nowhere else: real
shutter blur is impossible under seek capture, so fast moves get 2-3 ghost
<use> copies at 15-25% opacity offset along the velocity vector. Because
<use> clones the LIVE animated target, ghosts track it correctly through
the move. Opacities 0.15-0.25. Use on: walk-offs (M3), spear flights (M9),
dive glides (M11), fast ascents (M10).
"""
import math
import random
import re
from figures import _n


class FxKit:
    def __init__(self, film):
        self.f = film

    # ------------------------------------------------------------------
    def smear(self, p, target_id, t0, t1, dx, dy, ghosts=3, peak=0.25):
        """Ghost-<use> smear. Returns the ghost <g> svg -- the script must
        place it in the scene BEFORE the target (ghosts paint behind).
        Ghosts have BAKED translate offsets at fractions of (dx, dy)
        behind the velocity vector; baked opacity 0; tl.set to `peak` at
        t0, fade to 0 at t1."""
        f = self.f
        s = f'<g id="{p}smear">'
        for k in range(1, ghosts + 1):
            frac = k / (ghosts + 1)
            ox, oy = -frac * dx, -frac * dy
            s += (f'<use id="{p}g{k}" href="#{target_id}" '
                  f'transform="translate({_n(ox)} {_n(oy)})" opacity="0"/>')
            f.js(f'tl.set("#{p}g{k}", {{opacity: {_n(peak)}}}, {_n(t0)});',
                 t0)
            f.js(f'tl.to("#{p}g{k}", {{opacity: 0, duration: 0.15}}, '
                 f'{_n(t1)});', t1 + 0.15)
        s += '</g>'
        return s

    def smear_rot(self, p, target_id, pivot_xy, t0, t1, spread=8,
                  peak=0.2):
        """Rotational smear for head shakes / bark-lunges: two <use>
        ghosts with baked rotate(+-spread) about the pivot. Returns svg."""
        f = self.f
        px, py = pivot_xy
        s = f'<g id="{p}smearr">'
        for k, sgn in ((1, 1), (2, -1)):
            s += (f'<use id="{p}gr{k}" href="#{target_id}" '
                  f'transform="rotate({_n(sgn*spread)} {_n(px)} {_n(py)})" '
                  f'opacity="0"/>')
            f.js(f'tl.set("#{p}gr{k}", {{opacity: {_n(peak)}}}, {_n(t0)});',
                 t0)
            f.js(f'tl.to("#{p}gr{k}", {{opacity: 0, duration: 0.15}}, '
                 f'{_n(t1)});', t1 + 0.15)
        s += '</g>'
        return s

    # ------------------------------------------------------------------
    def scratch_trail(self, p, path_d, t0, dur, color="#FFFFFF", width=3,
                      opacity=0.8):
        """M21 motion drawn into the set (rank 4 skate scratches
        accumulate, never fade). Path with baked stroke-dasharray/dashoffset
        = L (hidden at creation); tl.to dashoffset -> 0. Persistent."""
        f = self.f
        L = _path_length(path_d)
        s = (f'<path id="{p}trail" d="{path_d}" fill="none" '
             f'stroke="{color}" stroke-width="{width}" opacity="{opacity}" '
             f'stroke-dasharray="{_n(L)}" stroke-dashoffset="{_n(L)}" '
             f'stroke-linecap="round"/>')
        f.js(f'tl.to("#{p}trail", {{strokeDashoffset: 0, '
             f'duration: {_n(dur)}, ease: "none"}}, {_n(t0)});', t0 + dur)
        return s

    # ------------------------------------------------------------------
    def vibrate(self, p, target_id, glow_id, t0, t1, amp=3, hz=15,
                glow_hi=0.5):
        """M22 phone vibrate: precomputed tl.set x/y steps every 1/hz s
        with SEEDED +-amp px offsets (deterministic -- never Math.random),
        plus a red glow pulse (bounded yoyo). Settles x/y to 0 at t1."""
        f = self.f
        rng = f._rng
        step = 1.0 / hz
        t = t0
        while t < t1 - 1e-9:
            ox = rng.uniform(-amp, amp)
            oy = rng.uniform(-amp, amp)
            f.js(f'tl.set("#{target_id}", {{x: {_n(ox)}, y: {_n(oy)}}}, '
                 f'{_n(t)});', t)
            t += step
        f.js(f'tl.set("#{target_id}", {{x: 0, y: 0}}, {_n(t1)});', t1)
        K = max(0, int(2 * (t1 - t0) / 0.2) - 1)
        if K >= 0:
            f.js(f'tl.to("#{glow_id}", {{opacity: {_n(glow_hi)}, '
                 f'duration: 0.2, ease: "sine.inOut", yoyo: true, '
                 f'repeat: {K}}}, {_n(t0)});',
                 t0 + (K + 1) * 0.2)

    # ------------------------------------------------------------------
    def burst(self, p, x, y, n, color, t0, spread=160):
        """Seeded particle burst (opt-in ONLY -- never decoration).
        tl.set visible + outward drift (power2.out, 0.9s) + fade."""
        f = self.f
        rng = f._rng
        s = f'<g id="{p}burst">'
        for i in range(n):
            ang = rng.uniform(0, 2 * math.pi)
            dist = rng.uniform(spread * 0.45, spread)
            dx, dy = math.cos(ang) * dist, math.sin(ang) * dist - 40
            r = rng.uniform(5, 10)
            s += (f'<circle id="{p}b{i}" cx="0" cy="0" r="{_n(r)}" '
                  f'fill="{color}" opacity="0" '
                  f'transform="translate({_n(x)} {_n(y)})"/>')
            f.js(f'tl.set("#{p}b{i}", {{opacity: 1}}, {_n(t0)});', t0)
            f.js(f'tl.to("#{p}b{i}", {{x: "+={_n(dx)}", y: "+={_n(dy)}", '
                 f'opacity: 0, duration: 0.9, ease: "power2.out"}}, '
                 f'{_n(t0)});', t0 + 0.9)
        s += '</g>'
        return s

    # ------------------------------------------------------------------
    def flash(self, p, target_id, t, dur=0.1):
        """Opacity blink for bark "<" marks at lunge apex, "!" bubbles."""
        f = self.f
        f.js(f'tl.to("#{target_id}", {{opacity: 0.25, '
             f'duration: {_n(dur/2)}}}, {_n(t)});', t + dur / 2)
        f.js(f'tl.to("#{target_id}", {{opacity: 1, '
             f'duration: {_n(dur/2)}}}, {_n(t+dur/2)});', t + dur)

    # ------------------------------------------------------------------
    def glow(self, p, x, y, rx, ry, color="#FFFFFF", opacity=0.18,
             t0=0.0, tout=None):
        """Baked radial glow ellipse (LOOKS-STUDY.md fullness layer 5:
        atmosphere around the key prop -- moon glow, lamp glow, phone
        vignette). No live SVG filters: a radialGradient ellipse, baked
        opacity 0, tl.set visible at t0. Returns the svg for the scene."""
        f = self.f
        s = (f'<defs><radialGradient id="{p}gl">'
             f'<stop offset="0" stop-color="{color}" '
             f'stop-opacity="{opacity}"/>'
             f'<stop offset="1" stop-color="{color}" stop-opacity="0"/>'
             f'</radialGradient></defs>'
             f'<ellipse id="{p}g" cx="{_n(x)}" cy="{_n(y)}" rx="{_n(rx)}" '
             f'ry="{_n(ry)}" fill="url(#{p}gl)" opacity="0"/>')
        f.js(f'tl.set("#{p}g", {{opacity: 1}}, {_n(t0)});', t0)
        if tout is not None:
            f.js(f'tl.to("#{p}g", {{opacity: 0, duration: 0.4}}, '
                 f'{_n(tout-0.4)});', tout)
        return s

    def dust(self, p, x0, x1, y0, y1, n=40, t0=0.0, dur=12.0, seed=7,
             color="#8A8A8A", op=0.35, drift=60):
        """Seeded atmosphere particles (LOOKS-STUDY.md fullness layer 5:
        rain / debris / dust bokeh -- never a flat void). Each particle:
        baked circle, tl.set opacity at a seeded delay, ONE linear drift
        tween (absolute targets), fade out at t0+dur. Deterministic via
        random.Random(seed) -- never Math.random. Returns the svg for
        the scene."""
        f = self.f
        rng = random.Random(seed)
        s = f'<g id="{p}dust">'
        for i in range(n):
            sx = rng.uniform(x0, x1)
            sy = rng.uniform(y0, y1)
            r = rng.uniform(1.5, 5.5)
            delay = rng.uniform(0, dur * 0.5)
            dx = rng.uniform(-drift, drift)
            dy = rng.uniform(-drift, drift * 0.6) - drift * 0.2
            o = op * rng.uniform(0.5, 1.0)
            s += (f'<circle id="{p}d{i}" cx="{_n(sx)}" cy="{_n(sy)}" '
                  f'r="{_n(r)}" fill="{color}" opacity="0"/>')
            ta = t0 + delay
            tb = t0 + dur
            f.js(f'tl.set("#{p}d{i}", {{opacity: {_n(o)}}}, {_n(ta)});',
                 ta)
            f.js(f'tl.to("#{p}d{i}", {{x: {_n(dx)}, y: {_n(dy)}, '
                 f'duration: {_n(tb-ta)}, ease: "none"}}, {_n(ta)});', tb)
            f.js(f'tl.to("#{p}d{i}", {{opacity: 0, duration: 0.8}}, '
                 f'{_n(tb-0.8)});', tb)
        s += '</g>'
        return s

    # ------------------------------------------------------------------
    def pop(self, p, target_id, x, y, anchor_xy, t0, dur=0.3):
        """svgOrigin-safe pop-in (replaces the old prop()): absolute x/y
        + scale from 0.01 about the px anchor + opacity in. The element
        must have NO baked transform and no moving ancestor (static
        scenes / svg#ui) so the anchor is exact."""
        f = self.f
        ax, ay = anchor_xy
        f.js(f'tl.set("#{target_id}", {{x: {_n(x)}, y: {_n(y)}, '
             f'scale: 0.01, svgOrigin: "{_n(ax)} {_n(ay)}", opacity: 0}}, '
             f'{_n(t0)});', t0)
        f.js(f'tl.to("#{target_id}", {{opacity: 1, duration: 0.12}}, '
             f'{_n(t0)});', t0 + 0.12)
        f.js(f'tl.to("#{target_id}", {{scale: 1, duration: {_n(dur)}, '
             f'ease: "back.out(2)"}}, {_n(t0)});', t0 + dur)


# ---------------------------------------------------------------------------
# minimal SVG path-length estimator (M/L/H/V/C/Q/S/T/A/Z; curves flattened)
# ---------------------------------------------------------------------------
_CMD = re.compile(r"([MLHVCSQTZAmlhvcsqtza])|(-?\d*\.?\d+(?:e-?\d+)?)")


def _path_length(d):
    toks = [t for t in _CMD.findall(d) if t[0] or t[1]]
    # flatten to (cmd, nums) stream
    items, cur, nums = [], None, []
    for cmd, num in toks:
        if cmd:
            if cur:
                items.append((cur, nums))
            cur, nums = cmd, []
        else:
            nums.append(float(num))
    if cur:
        items.append((cur, nums))
    pts = []
    cx = cy = 0.0
    sx = sy = 0.0
    for cmd, nums in items:
        rel = cmd.islower()
        C = cmd.upper()
        i = 0
        if C == "M":
            while i < len(nums):
                nx, ny = nums[i], nums[i + 1]
                if rel:
                    nx, ny = cx + nx, cy + ny
                cx, cy = sx, sy = nx, ny
                pts.append((cx, cy))
                i += 2
        elif C == "L":
            while i < len(nums):
                nx, ny = nums[i], nums[i + 1]
                if rel:
                    nx, ny = cx + nx, cy + ny
                pts.append((cx, cy))
                cx, cy = nx, ny
                pts.append((cx, cy))
                i += 2
        elif C == "H":
            for v in nums:
                nx = cx + v if rel else v
                pts.append((cx, cy))
                cx = nx
                pts.append((cx, cy))
        elif C == "V":
            for v in nums:
                ny = cy + v if rel else v
                pts.append((cx, cy))
                cy = ny
                pts.append((cx, cy))
        elif C in ("C", "Q", "S", "T"):
            # flatten cubics/quadratics into 16 segments (S/T: first
            # control approximated at the current point -- dash-length
            # estimation only, not rendering)
            while i < len(nums):
                if C == "C":
                    p = nums[i:i + 6]
                    i += 6
                    cps = (p[0], p[1], p[2], p[3], p[4], p[5])
                    order = 3
                elif C == "S":
                    p = nums[i:i + 4]
                    i += 4
                    cps = (cx, cy, p[0], p[1], p[2], p[3])
                    order = 3
                elif C == "Q":
                    p = nums[i:i + 4]
                    i += 4
                    cps = (p[0], p[1], p[2], p[3])
                    order = 2
                else:  # T
                    p = nums[i:i + 2]
                    i += 2
                    cps = (cx, cy, p[0], p[1])
                    order = 2
                if rel:
                    cps = tuple(cps[k] + (cx if k % 2 == 0 else cy)
                                for k in range(len(cps)))
                n = 16
                prev = (cx, cy)
                for k2 in range(1, n + 1):
                    tt = k2 / n
                    mt = 1 - tt
                    if order == 3:
                        x1, y1, x2, y2, x3, y3 = cps
                        px_ = (mt**3 * cx + 3 * mt**2 * tt * x1
                               + 3 * mt * tt**2 * x2 + tt**3 * x3)
                        py_ = (mt**3 * cy + 3 * mt**2 * tt * y1
                               + 3 * mt * tt**2 * y2 + tt**3 * y3)
                    else:
                        x1, y1, x2, y2 = cps
                        px_ = mt**2 * cx + 2 * mt * tt * x1 + tt**2 * x2
                        py_ = mt**2 * cy + 2 * mt * tt * y1 + tt**2 * y2
                    pts.append(prev)
                    prev = (px_, py_)
                    pts.append(prev)
                cx, cy = prev
        elif C == "A":
            while i < len(nums):
                nx, ny = nums[i + 5], nums[i + 6]
                if rel:
                    nx, ny = cx + nx, cy + ny
                pts.append((cx, cy))
                cx, cy = nx, ny
                pts.append((cx, cy))
                i += 7
        elif C == "Z":
            pts.append((cx, cy))
            cx, cy = sx, sy
            pts.append((cx, cy))
    L = 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        L += math.hypot(x2 - x1, y2 - y1)
    return L
