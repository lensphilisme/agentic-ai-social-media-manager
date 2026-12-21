#!/usr/bin/env python3
"""big-number visual vocabulary — clean importable builders.

Every builder is a STANDALONE pure function: explicit params (position,
size, colors, timing), no hidden globals, NO side effects on import
(importing this module patches nothing and touches no timeline).

A builder returns (svg, js):
    svg - a string of inline SVG (inline presentation attributes only;
          no CSS classes, so nothing leaks into a host video's styles)
    js  - a list of GSAP timeline statement strings, using the timeline
          variable named by the `tl` param (default "tl", the studio
          convention). The host appends them to its own timeline.

Stacking example (any other video's build script):
    from templates.big_number.motifs import line_graph, count_up
    svg, js, (ex, ey) = line_graph("bn", [3, 5, 8, 13], t0=2.0, dur=3.0,
                                   accent="#FF4D00")
    host_scene_svg += svg
    host_timeline_js += js

Seek-safety is baked in: count-ups are precomputed tl.set textContent steps
(no onUpdate — it never fires on HyperFrames seek capture); line draws are
per-frame tl.set on the stroke-dashoffset ATTRIBUTE; bar growth uses fromTo
scaleY with svgOrigin in BOTH var sets and a baked initial scale.
"""
import math
import os
import random

# ---------- palette (single source of truth; template.py imports this) ---
BG = "#FFFFFF"
INK = "#111111"
ACCENT = "#0F62FE"      # electric blue — the ONE accent (committed)
GRAY = "#8A8A8A"        # month ticks / secondary marks
FONT = "Poppins, sans-serif"

_HERE = os.path.dirname(os.path.abspath(__file__))
_DEFAULT_BOLD = os.path.normpath(
    os.path.join(_HERE, "..", "..", "_shared", "Poppins-Bold.ttf"))


# ---------- pure helpers -------------------------------------------------
def fmt(n):
    """1,000,000-style grouping."""
    return f"{int(round(n)):,}"


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;")


def _ease_out_expo(p):
    return 1.0 if p >= 1 else 1 - 2 ** (-10 * p)


def _catmull_rom(points, samples_per_seg=24):
    """Smooth a polyline through `points` (single path -> seek-safe)."""
    if len(points) < 3:
        return list(points)
    ext = [points[0]] + list(points) + [points[-1]]
    out = []
    for i in range(len(points) - 1):
        p0, p1, p2, p3 = ext[i], ext[i + 1], ext[i + 2], ext[i + 3]
        for j in range(samples_per_seg):
            t = j / samples_per_seg
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t +
                       (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 +
                       (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t +
                       (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 +
                       (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    out.append(points[-1])
    return out


def _arclen_sample(points, n):
    """Resample a polyline to n arc-length-uniform points."""
    segs, total = [], 0.0
    for i in range(len(points) - 1):
        d = math.dist(points[i], points[i + 1])
        segs.append(d)
        total += d
    out, acc, j = [points[0]], 0.0, 0
    for i in range(1, n):
        want = i * total / (n - 1)
        while j < len(segs) - 1 and acc + segs[j] < want:
            acc += segs[j]
            j += 1
        t = (want - acc) / segs[j] if segs[j] else 0
        a, b = points[j], points[j + 1]
        out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def _poly(points):
    return "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in points)


def _fit_numeral(target, max_w, font_path):
    """Largest bold size so the formatted target fits max_w px."""
    if not os.path.exists(font_path):
        raise ValueError(
            f"auto-fit needs a bold TTF (missing: {font_path}); pass "
            f"size= explicitly or font_path= to a real bold font.")
    from PIL import ImageFont
    f100 = ImageFont.truetype(font_path, 100)
    return min(340, int(max_w / (f100.getlength(fmt(target)) / 100)))


def synth_growth(target, n, seed=7):
    """Deterministic smooth growth curve of n values ending EXACTLY on
    target. Fallback when a plain-words line carries no explicit data."""
    random.seed(seed)
    vals = []
    for i in range(n):
        p = i / (n - 1)
        base = target * (0.06 + 0.94 * p ** 1.7)
        vals.append(round(base * (1 + 0.03 * math.sin(i * 2.1 + seed))))
    vals[-1] = target
    for i in range(n - 2, -1, -1):
        vals[i] = min(vals[i], vals[i + 1] - max(1, target // 500))
    # Small targets: the strictly-increasing pass above can push
    # early values below zero (wave13 frame QA: target 4 showed
    # -22). Clamp the whole curve, then restore monotonicity.
    vals = [max(0, v) for v in vals]
    for i in range(1, n):
        vals[i] = max(vals[i], vals[i - 1])
    vals[-1] = target
    return vals


# ---------- builders -----------------------------------------------------
def label(p, text, x, y, t_in=0.3, *, size=44, letter_spacing=16,
          color=INK, font_family=FONT, tl="tl"):
    """Small-caps one-line label. Fades in at t_in."""
    svg = (f'<text id="{p}lbl" x="{x}" y="{y}" text-anchor="middle" '
           f'font-family="{font_family}" font-size="{size}" '
           f'letter-spacing="{letter_spacing}" fill="{color}" opacity="0">'
           f'{_esc(text)}</text>')
    js = [f'{tl}.to("#{p}lbl", {{opacity: 1, duration: 0.6, '
          f'ease: "sine.inOut"}}, {t_in});']
    return svg, js


def giant_numeral(p, target, cx=540, base_y=1050, t_in=0.3, *, size=None,
                  max_w=940, font_path=None, ink=INK, font_family=FONT,
                  tl="tl"):
    """The GIANT number. Baked showing "0"; drive it with count_up().
    size=None auto-fits via font_path (defaults to big-number's bundled
    Poppins-Bold); pass size= explicitly when stacking without that font."""
    if size is None:
        size = _fit_numeral(target, max_w, font_path or _DEFAULT_BOLD)
    svg = (f'<text id="{p}num" x="{cx}" y="{base_y}" text-anchor="middle" '
           f'font-family="{font_family}" font-weight="700" '
           f'font-size="{size}" fill="{ink}" opacity="0">0</text>')
    js = [f'{tl}.to("#{p}num", {{opacity: 1, duration: 0.5, '
          f'ease: "sine.inOut"}}, {t_in});']
    return svg, js


def count_up(nid, target, t0, dur, steps=36, start=0, *, tl="tl"):
    """The signature move, seek-safe.

    Step TIMES are uniform; step VALUES follow easeOutExpo: fast start,
    decelerating into the final digit. Values are rounded, de-duplicated,
    strictly increasing integers ending EXACTLY on target. The final step
    lands at t_land = t0 + dur — sync the graph endpoint, dot pop and
    landing SFX to that same instant.

    Returns (js, times, values). times/values let the host place tick SFX.
    """
    # A range smaller than the step count cannot be strictly
    # increasing in integers — forcing it drove values below start
    # (wave13 frame QA: 0 -> 4 in 36 steps showed -22). Cap the
    # steps to the range so every value stays within [start, target].
    span = abs(int(target) - int(start))
    steps = max(2, min(steps, span + 1)) if span else 2
    times = [t0 + dur * i / (steps - 1) for i in range(steps)]
    vals = [round(start + (target - start) * _ease_out_expo(i / (steps - 1)))
            for i in range(steps)]
    vals[-1] = target
    if target >= start:
        for i in range(steps - 2, -1, -1):
            vals[i] = min(vals[i], vals[i + 1] - 1)
        vals = [max(start, v) for v in vals]
        for i in range(1, steps):
            vals[i] = max(vals[i], vals[i - 1])
    vals[-1] = target
    js = [f'{tl}.set("#{nid}", {{textContent: "{fmt(v)}"}}, {t:.3f});'
          for t, v in zip(times, vals)]
    return js, times, vals


def endpoint_pop(p, x, y, t_land, *, dot_r=15, ring_to=54, accent=ACCENT,
                 tl="tl"):
    """The expensive landing: accent dot pops at (x, y) exactly at t_land,
    a thin ring breathes out. svgOrigin in BOTH fromTo var sets; initial
    scale baked into the transform attribute."""
    svg = (f'<g id="{p}pop" transform="translate({x:.1f} {y:.1f}) '
           f'scale(0.01)"><circle r="{dot_r}" fill="{accent}"/></g>')
    svg += (f'<circle id="{p}ring" cx="{x:.1f}" cy="{y:.1f}" r="{dot_r}" '
            f'fill="none" stroke="{accent}" stroke-width="5" opacity="0"/>')
    so = f"{x:.1f} {y:.1f}"
    js = [
        f'{tl}.fromTo("#{p}pop", {{scale: 0.01, svgOrigin: "{so}"}}, '
        f'{{scale: 1, svgOrigin: "{so}", duration: 0.35, '
        f'ease: "expo.out"}}, {t_land:.3f});',
        f'{tl}.set("#{p}ring", {{opacity: 0.55}}, {t_land:.3f});',
        f'{tl}.to("#{p}ring", {{attr: {{r: {ring_to}}}, opacity: 0, '
        f'duration: 0.7, ease: "power2.out"}}, {t_land:.3f});',
    ]
    return svg, js


def line_graph(p, values, t0, dur, *, months=None, x0=140, x1=940,
               y_top=1250, y_base=1620, lw=6, accent=ACCENT, gray=GRAY,
               font_family=FONT, tl="tl"):
    """Minimal line graph. Draws left->right with LINEAR pacing (months tick
    evenly); the endpoint arrives exactly at t_land = t0 + dur.
    months: [first, last] tick labels (e.g. ["JAN", "SEP"]).
    Returns (svg, js, endpoint) — sync count_up's t_land to t0 + dur."""
    n = len(values)
    vmax = max(values)
    pts = [(x0 + i * (x1 - x0) / (n - 1),
            y_base - (v / vmax) * (y_base - y_top))
           for i, v in enumerate(values)]
    svg = (f'<path id="{p}line" d="{_poly(pts)}" fill="none" '
           f'stroke="{accent}" stroke-width="{lw}" stroke-linecap="round" '
           f'pathLength="1" stroke-dasharray="1" stroke-dashoffset="1"/>')
    tx0, ty0 = pts[0]
    svg += (f'<g id="{p}tip" opacity="0" '
            f'transform="translate({tx0:.1f} {ty0:.1f})">'
            f'<circle r="9" fill="{accent}"/></g>')
    js = []
    if months:
        for mx, mt in ((x0, months[0]), (x1, months[-1])):
            svg += (f'<text x="{mx:.0f}" y="{y_base + 78}" '
                    f'text-anchor="middle" font-family="{font_family}" '
                    f'font-size="26" letter-spacing="8" fill="{gray}" '
                    f'opacity="0" id="{p}mt{mt}">{_esc(mt)}</text>')
            js.append(f'{tl}.to("#{p}mt{mt}", {{opacity: 1, duration: 0.5}}, '
                      f'{t0:.2f});')
    # seek-safe draw: per-frame ATTRIBUTE sets, tip dot rides the head
    frames = max(8, int(dur * 30))
    samp = _arclen_sample(_catmull_rom(pts), 400)
    js.append(f'{tl}.set("#{p}tip", {{opacity: 1}}, {t0:.3f});')
    for i in range(frames):
        t = t0 + i / 30.0
        js.append(f'{tl}.set("#{p}line", {{attr: {{"stroke-dashoffset": '
                  f'{1 - i / (frames - 1):.4f}}}}}, {t:.3f});')
        idx = i / (frames - 1) * (len(samp) - 1)
        i0, i1 = int(idx), min(int(idx) + 1, len(samp) - 1)
        f = idx - i0
        a, b = samp[i0], samp[i1]
        x = a[0] + (b[0] - a[0]) * f
        y = a[1] + (b[1] - a[1]) * f
        js.append(f'{tl}.set("#{p}tip", {{x: {x:.1f}, y: {y:.1f}}}, '
                  f'{t:.3f});')
    ex, ey = samp[-1]
    js.append(f'{tl}.set("#{p}tip", {{opacity: 0}}, {t0 + dur:.3f});')
    psvg, pjs = endpoint_pop(p, ex, ey, t0 + dur, accent=accent, tl=tl)
    return svg + psvg, js + pjs, (ex, ey)


def bar_set(p, values, t_base, t0, *, months=None, stagger=0.12, x0=140,
            x1=940, y_base=1620, max_h=370, bar_w=64, accent=ACCENT,
            ink=INK, gray=GRAY, font_family=FONT, tl="tl"):
    """Bar-set alternative to the line graph. Bars grow with scaleY from the
    baseline: fromTo with svgOrigin in BOTH var sets, initial scale baked.
    Returns (svg, js)."""
    n = len(values)
    vmax = max(values)
    gap = (x1 - x0 - n * bar_w) / max(1, n - 1)
    svg = (f'<path id="{p}base" d="M {x0} {y_base} L {x1} {y_base}" '
           f'stroke="{ink}" stroke-width="2" opacity="0"/>')
    js = [f'{tl}.to("#{p}base", {{opacity: 0.3, duration: 0.4}}, {t_base});']
    for i, v in enumerate(values):
        cx = x0 + bar_w / 2 + i * (bar_w + gap)
        h = max(8, (v / vmax) * max_h)
        svg += (f'<g id="{p}b{i}" transform="translate({cx:.1f} {y_base}) '
                f'scale(1 0.001)"><rect x="{-bar_w/2}" y="{-h:.1f}" '
                f'width="{bar_w}" height="{h:.1f}" rx="10" '
                f'fill="{accent}"/></g>')
        so = f"{cx:.1f} {y_base}"
        js.append(f'{tl}.fromTo("#{p}b{i}", '
                  f'{{scaleY: 0.001, svgOrigin: "{so}"}}, '
                  f'{{scaleY: 1, svgOrigin: "{so}", duration: 0.55, '
                  f'ease: "power3.out"}}, {t0 + i * stagger:.3f});')
    if months:
        for mx, mt in ((x0 + bar_w / 2, months[0]),
                       (x1 - bar_w / 2, months[-1])):
            svg += (f'<text x="{mx:.0f}" y="{y_base + 78}" '
                    f'text-anchor="middle" font-family="{font_family}" '
                    f'font-size="26" letter-spacing="8" fill="{gray}" '
                    f'opacity="0" id="{p}mb{mt}">{_esc(mt)}</text>')
            js.append(f'{tl}.to("#{p}mb{mt}", {{opacity: 1, duration: 0.5}}, '
                      f'{t_base:.2f});')
    return svg, js
