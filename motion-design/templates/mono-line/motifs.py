#!/usr/bin/env python3
"""mono-line visual vocabulary -- clean importable module.

STACKING CONTRACT (iron law): every builder is a STANDALONE pure function.
No hidden globals, no side effects on import (importing this module touches
nothing), no dependency on template.py. Each builder takes explicit params
-- geometry, timing hooks, style -- and returns (svg, js):

    svg : str   -- the SVG elements (ids prefixed by `p`; host must pass a
                  unique prefix per use so scenes never collide)
    js  : str   -- GSAP timeline statements, one per line, referencing a
                  timeline variable (default `tl`; override with tl_var=)

Host build script (any video, any template):

    import sys
    sys.path.insert(0, "motion-reels/templates")   # or "motion-reels/templates/mono-line"
    from mono_line.motifs import orbit, constellation, wave
    svg, js = orbit("hx", cx=540, cy=800, rx=300, ry=210, t0=12.0, dur=2.0)
    # splice svg into your <svg>, splice js lines into your timeline

Style isolation: builders take style params (stroke= line color,
sw= line width, fg= dot/star color). Defaults match mono-line (thin white
on near-black). The draw-on helpers assume a DARK background unless you
pass light-theme style params -- the default white strokes / white leading
dot are invisible on light backgrounds, so pass stroke=/fg= explicitly.

Determinism: pass rng=random.Random(seed) for reproducible layouts
(particles, converge sparks). Without rng the layout is nondeterministic.

Seek-safety (preserved for hosts using HyperFrames): all initial hidden
states are baked as attributes at creation (stroke-dashoffset="1",
opacity="0"); draw-on is driven through the stroke-dashoffset ATTRIBUTE via
per-frame tl.set steps -- never the CSS property (CSS dashoffset does not
interpolate under HyperFrames seek capture, verified); no onUpdate, no
tl.call, no Math.random in the emitted JS.
"""
import math
import random

# ---------- palette (defaults = mono-line house style) ----------
BG = "#060809"
WHITE = "#FFFFFF"
LINE = "#F2F5F6"     # drawing strokes (hair under pure white: quieter)
LIGHT = "#C9CFD3"    # caption text (template-level)
DIM = "#8A8F93"


# ---------- pure geometry helpers ----------
def sine_io(t):
    return -(math.cos(math.pi * t) - 1) / 2


def poly(points):
    return "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in points)


def arclen_sample(points, n):
    """Resample a polyline to n arc-length-uniform points (constant tip
    velocity for the leading dot and the dash reveal)."""
    segs, total = [], 0.0
    for i in range(len(points) - 1):
        d = math.dist(points[i], points[i + 1])
        segs.append(d)
        total += d
    if total == 0:
        return [points[0]] * n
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


# ---------- seek-safe draw primitives (return (svg, js)) ----------
def drawable_path(path_id, d, stroke=LINE, sw=2.5, opacity=1.0):
    """A single-subpath drawable line, hidden at creation (baked).

    Multi-subpath paths are NEVER emitted -- split them first: Chrome
    renders dash draw-ons on multi-subpath paths as broken flashes
    (verified)."""
    return (f'<path id="{path_id}" d="{d}" fill="none" stroke="{stroke}" '
            f'stroke-width="{sw}" stroke-linecap="round" pathLength="1" '
            f'stroke-dasharray="1" stroke-dashoffset="1" '
            f'opacity="{opacity}"/>')


def lead_dot_svg(gid, r=3.0, halo_r=9.0, op=0, fg=WHITE):
    """The small leading dot: plain fg core, one whisper of halo. Starts
    hidden (op=0 baked) -- never rely on a tween to hide it."""
    return (
        f'<g id="{gid}" opacity="{op}" transform="translate(0 0)">'
        f'<circle r="{halo_r:.1f}" fill="{fg}" opacity="0.14"/>'
        f'<circle r="{r:.1f}" fill="{fg}"/></g>'
    )


def draw_poly_js(path_id, pts, t0, dur, tl_var="tl"):
    """Baked stroke reveal for ONE single-subpath path: per-frame tl.set
    steps driving stroke-dashoffset through the ATTRIBUTE (pathLength=1,
    dasharray=1, offset 1->0). The CSS property never renders partial values
    under HyperFrames seek capture -- this baking is the fix (verified)."""
    n = max(8, int(dur * 30))
    lines = []
    for i in range(n):
        v = 1 - i / (n - 1)
        t = t0 + i / 30.0
        lines.append(f'{tl_var}.set("#{path_id}", {{attr: '
                     f'{{"stroke-dashoffset": {v:.4f}}}}}, {t:.3f});')
    return "\n".join(lines)


def dot_ride_js(dot_id, frames, fade_at_end=0.35, tl_var="tl"):
    """frames: list of (t, x, y). Dot appears at the first frame, rides
    baked per-frame x/y (seek-safe, no MotionPathPlugin), fades at the end."""
    lines = [f'{tl_var}.set("#{dot_id}", {{opacity: 1}}, '
             f'{frames[0][0]:.3f});']
    for t, x, y in frames:
        lines.append(f'{tl_var}.set("#{dot_id}", {{x: {x:.1f}, y: {y:.1f}}}, '
                     f'{t:.3f});')
    lines.append(f'{tl_var}.to("#{dot_id}", {{opacity: 0, duration: '
                 f'{fade_at_end}}}, {frames[-1][0]:.3f});')
    return "\n".join(lines)


def draw_on_js(path_id, dot_id, pts, t0, dur, ease=sine_io, keep_tip=False,
               tl_var="tl"):
    """Stroke draw-on + leading dot riding the tip. Dot positions baked
    per-frame (no MotionPathPlugin -- seek-safe). The stroke bakes linearly
    in frame index; the dot rides ease()."""
    n = max(8, int(dur * 30))
    samp = arclen_sample(pts, 400)
    frames = []
    for i in range(n):
        p = ease(i / (n - 1))
        idx = p * (len(samp) - 1)
        i0, i1 = int(idx), min(int(idx) + 1, len(samp) - 1)
        f = idx - i0
        a, b = samp[i0], samp[i1]
        frames.append((t0 + i / 30.0, a[0] + (b[0] - a[0]) * f,
                       a[1] + (b[1] - a[1]) * f))
    lines = draw_poly_js(path_id, pts, t0, dur, tl_var).split("\n")
    lines.append(f'{tl_var}.set("#{dot_id}", {{opacity: 1}}, {t0:.3f});')
    for t, x, y in frames:
        lines.append(f'{tl_var}.set("#{dot_id}", {{x: {x:.1f}, y: {y:.1f}}}, '
                     f'{t:.3f});')
    if keep_tip:
        x, y = frames[-1][1], frames[-1][2]
        lines.append(f'{tl_var}.set("#{dot_id}", {{x: {x:.1f}, y: {y:.1f}}}, '
                     f'{t0+dur:.3f});')
    else:
        lines.append(f'{tl_var}.to("#{dot_id}", {{opacity: 0, duration: 0.3}}, '
                     f'{t0+dur-0.05:.3f});')
    return "\n".join(lines), frames[-1][1], frames[-1][2]


# ---------- motif builders (each returns (svg, js)) ----------
def dot(p, x, y, t_appear, r=4.0, dur=0.8, fade_op=1.0, fg=WHITE,
        tl_var="tl"):
    """A quiet dot fading in. Beginnings, seeds, points."""
    svg = (f'<circle id="{p}dot" cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" '
           f'fill="{fg}" opacity="0"/>')
    js = (f'{tl_var}.to("#{p}dot", {{opacity: {fade_op}, duration: {dur}, '
          f'ease: "sine.inOut"}}, {t_appear});')
    return svg, js


def orbit(p, cx, cy, rx, ry, t0, dur, dot_at=None, sw=2.5, stroke=LINE,
          fg=WHITE, dot_r=5.0, keep_tip=True, tl_var="tl"):
    """Center dot appears, then an ellipse orbit draws around it with the
    leading dot. The metaphor: a system forming around a beginning."""
    n = 160
    pts = [(cx + rx * math.cos(2 * math.pi * i / n),
            cy + ry * math.sin(2 * math.pi * i / n))
           for i in range(n + 1)]
    svg, parts = "", []
    if dot_at is not None:
        s, j = dot(p, cx, cy, dot_at, r=dot_r, fg=fg, tl_var=tl_var)
        svg += s
        parts.append(j)
    svg += drawable_path(f"{p}orb", poly(pts), stroke=stroke, sw=sw)
    svg += lead_dot_svg(f"{p}tip", fg=fg)
    djs, _, _ = draw_on_js(f"{p}orb", f"{p}tip", pts, t0, dur,
                           ease=sine_io, keep_tip=keep_tip, tl_var=tl_var)
    parts.append(djs)
    return svg, "\n".join(parts)


def constellation(p, stars, order, t_stars, star_gap=0.16, t0=6.6,
                  seg_dur=0.5, overlap=0.18, sw=2.0, stroke=LINE,
                  fg=WHITE, star_r=3.5, tl_var="tl"):
    """Scattered stars fade in, then thin lines connect them in `order`
    (list of star indices; consecutive pairs become segments). One leading
    dot rides the whole journey -- positions baked per-frame across all
    segments, so the ride is continuous and seek-safe.

    `stars`: list of (x, y). `t_stars`: when the first star fades in."""
    svg, parts = "", []
    for i, (x, y) in enumerate(stars):
        svg += (f'<circle id="{p}s{i}" cx="{x:.1f}" cy="{y:.1f}" '
                f'r="{star_r:.1f}" fill="{fg}" opacity="0"/>')
        parts.append(f'{tl_var}.to("#{p}s{i}", {{opacity: 0.95, duration: 0.5, '
                     f'ease: "sine.inOut"}}, {t_stars + i * star_gap:.2f});')
    segs = []
    for k in range(len(order) - 1):
        segs.append([stars[order[k]], stars[order[k + 1]]])
    step = seg_dur - overlap
    for k, seg in enumerate(segs):
        svg += drawable_path(f"{p}c{k}", poly(seg), stroke=stroke, sw=sw)
    svg += lead_dot_svg(f"{p}tip", fg=fg)
    all_frames = []
    for k, seg in enumerate(segs):
        st0 = t0 + k * step
        parts.append(draw_poly_js(f"{p}c{k}", seg, st0, seg_dur,
                                  tl_var=tl_var))
        n = max(6, int(seg_dur * 30))
        for i in range(n):
            pe = sine_io(i / (n - 1))
            all_frames.append((st0 + i / 30.0,
                               seg[0][0] + (seg[1][0] - seg[0][0]) * pe,
                               seg[0][1] + (seg[1][1] - seg[0][1]) * pe))
    parts.append(dot_ride_js(f"{p}tip", all_frames, tl_var=tl_var))
    return svg, "\n".join(parts)


def wave(p, x0, x1, y, amp, waves, t0, dur, sw=2.5, stroke=LINE, fg=WHITE,
         points=240, tl_var="tl"):
    """A sine wave drawing left to right. The metaphor: rhythm, breath, a
    frequency in the silence."""
    pts = [(x0 + (x1 - x0) * i / points,
            y + amp * math.sin(2 * math.pi * waves * i / points))
           for i in range(points + 1)]
    svg = drawable_path(f"{p}wv", poly(pts), stroke=stroke, sw=sw)
    svg += lead_dot_svg(f"{p}tip", fg=fg)
    js, _, _ = draw_on_js(f"{p}wv", f"{p}tip", pts, t0, dur, ease=sine_io,
                          tl_var=tl_var)
    return svg, js


def grid(p, x0, x1, y0, y1, cols, rows, t0, dur, sw=1.5, stroke=LINE,
         opacity=0.4, tl_var="tl"):
    """A faint geometric grid drawing in: verticals, then horizontals,
    staggered. The metaphor: structure, order, the unseen scaffolding."""
    svg, parts = "", []
    n_lines = cols + rows
    per = dur / n_lines
    k = 0
    for c in range(cols):
        x = x0 + (x1 - x0) * c / max(1, cols - 1)
        svg += drawable_path(f"{p}g{k}",
                             f"M {x:.1f} {y0:.1f} L {x:.1f} {y1:.1f}",
                             stroke=stroke, sw=sw, opacity=opacity)
        parts.append(draw_poly_js(f"{p}g{k}", [(x, y0), (x, y1)],
                                  t0 + k * per, per, tl_var=tl_var))
        k += 1
    for r in range(rows):
        y = y0 + (y1 - y0) * r / max(1, rows - 1)
        svg += drawable_path(f"{p}g{k}",
                             f"M {x0:.1f} {y:.1f} L {x1:.1f} {y:.1f}",
                             stroke=stroke, sw=sw, opacity=opacity)
        parts.append(draw_poly_js(f"{p}g{k}", [(x0, y), (x1, y)],
                                  t0 + k * per, per, tl_var=tl_var))
        k += 1
    return svg, "\n".join(parts)


def particles(p, n, x_range, y_range, t_appear, drift=40.0, drift_dur=8.0,
              r=2.5, opacity=0.5, fg=WHITE, rng=None, tl_var="tl"):
    """A field of faint particles fading in and drifting slowly -- ambient
    texture, never the focus. Drift is one bounded sine.inOut tween per
    particle (no repeats). Pass rng=random.Random(seed) for determinism."""
    rng = rng or random.Random()
    svg, parts = "", []
    for i in range(n):
        x, y = rng.uniform(*x_range), rng.uniform(*y_range)
        dx = rng.uniform(-drift, drift)
        dy = rng.uniform(-drift, drift)
        svg += (f'<circle id="{p}p{i}" cx="{x:.1f}" cy="{y:.1f}" '
                f'r="{r:.1f}" fill="{fg}" opacity="0"/>')
        parts.append(f'{tl_var}.to("#{p}p{i}", {{opacity: {opacity}, '
                     f'duration: 1.2, ease: "sine.inOut"}}, '
                     f'{t_appear + i * 0.05:.2f});')
        parts.append(f'{tl_var}.to("#{p}p{i}", {{attr: {{cx: {x+dx:.1f}, '
                     f'cy: {y+dy:.1f}}}, duration: {drift_dur}, '
                     f'ease: "sine.inOut"}}, {t_appear:.2f});')
    return svg, "\n".join(parts)


def circle(p, cx, cy, r, t0, dur, sw=3.0, stroke=LINE, fg=WHITE,
           converge=None, rng=None, tl_var="tl"):
    """One circle draws with the leading dot. The metaphor: return,
    wholeness, coming home.

    converge=(n, x_range, y_range, t_converge): n tiny sparks fade in
    scattered, drift inward to points on the circle, THEN the circle draws
    -- 'all lines converge into one circle'. Pass rng for determinism."""
    svg, parts = "", []
    if converge:
        rng = rng or random.Random()
        n_spk, xr, yr, t_cvg = converge
        for i in range(n_spk):
            x, y = rng.uniform(*xr), rng.uniform(*yr)
            ang = rng.uniform(0, 2 * math.pi)
            tx, ty = cx + r * math.cos(ang), cy + r * math.sin(ang)
            svg += (f'<circle id="{p}sp{i}" cx="{x:.1f}" cy="{y:.1f}" '
                    f'r="2.2" fill="{fg}" opacity="0"/>')
            parts.append(f'{tl_var}.to("#{p}sp{i}", {{opacity: 0.8, '
                         f'duration: 0.6}}, {t_cvg + i * 0.04:.2f});')
            parts.append(f'{tl_var}.to("#{p}sp{i}", {{attr: {{cx: {tx:.1f}, '
                         f'cy: {ty:.1f}}}, duration: 1.4, '
                         f'ease: "sine.inOut"}}, {t_cvg + 0.3:.2f});')
            parts.append(f'{tl_var}.to("#{p}sp{i}", {{opacity: 0, '
                         f'duration: 0.5}}, {t0 + dur * 0.4:.2f});')
    n = 160
    pts = [(cx + r * math.cos(2 * math.pi * i / n - math.pi / 2),
            cy + r * math.sin(2 * math.pi * i / n - math.pi / 2))
           for i in range(n + 1)]
    svg += drawable_path(f"{p}cir", poly(pts), stroke=stroke, sw=sw)
    svg += lead_dot_svg(f"{p}tip", fg=fg)
    djs, _, _ = draw_on_js(f"{p}cir", f"{p}tip", pts, t0, dur,
                           ease=sine_io, keep_tip=True, tl_var=tl_var)
    parts.append(djs)
    return svg, "\n".join(parts)


__all__ = ["BG", "WHITE", "LINE", "LIGHT", "DIM",
           "sine_io", "poly", "arclen_sample",
           "drawable_path", "lead_dot_svg", "draw_poly_js", "dot_ride_js",
           "draw_on_js",
           "dot", "orbit", "constellation", "wave", "grid", "particles",
           "circle"]
