#!/usr/bin/env python3
"""route-3d motif vocabulary — STACKABLE, importable standalone module.

Every builder is a plain function with explicit params (position, size,
colors, timing). No hidden globals, no side effects on import: importing
this module emits nothing and touches no timeline.

Stacking contract — the ``film`` argument is duck-typed. It only needs:
    film.js(js_string)    append a GSAP timeline statement
    film.esc(text)        escape text for SVG
    film.cam(svg_string)  append SVG to the map/camera layer
    film.ui(svg_string)   append SVG to the screen-space overlay layer
Any object providing those four methods can host these motifs —
route-3d's RouteFilm is one such host, another template's build script
can adapt its own film with a 4-method shim.

Style isolation: every visual choice (colors, sizes, fonts) arrives as a
parameter. Defaults match the route-3d house style, but a host video
passes its own palette and nothing leaks.

Import (the template dir uses a hyphen, so use the shim package):
    from templates.route_3d.motifs import emit_pin, emit_route, emit_eta_card
"""
import math

# route-3d house palette (defaults only — hosts pass their own)
GOLD = "#E9D189"
CYAN = "#22D3EE"
MINT = "#5EEAD4"
WHITE = "#FFFFFF"
DIM = "#8A93A0"
INK = "#0E1319"
FPS = 30

# Named route line styles
STYLE_CYAN = {"color": CYAN, "name": "cyan"}
STYLE_GOLD = {"color": GOLD, "name": "gold"}
STYLE_MINT = {"color": MINT, "name": "mint"}


def _sine_io(t):
    return -(math.cos(math.pi * t) - 1) / 2


def _chaikin(points, iters=2):
    pts = list(points)
    for _ in range(iters):
        out = [pts[0]]
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            out.append((a[0] * 0.75 + b[0] * 0.25, a[1] * 0.75 + b[1] * 0.25))
            out.append((a[0] * 0.25 + b[0] * 0.75, a[1] * 0.25 + b[1] * 0.75))
        out.append(pts[-1])
        pts = out
    return pts


def _arclen_sample(points, n):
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


def dot_svg(x, y, r=6.0, core="#FFFFFF", halo=CYAN, gid=None, op=0.0):
    """Glowing dot, hidden at creation (seek-safe)."""
    g = (f'<g opacity="{op}"' + (f' id="{gid}"' if gid else '') +
         f' transform="translate({x:.1f} {y:.1f})">')
    g += f'<circle r="{r * 3.6:.1f}" fill="{halo}" opacity="0.16"/>'
    g += f'<circle r="{r * 2.0:.1f}" fill="{halo}" opacity="0.32"/>'
    g += f'<circle r="{r:.1f}" fill="{core}"/></g>'
    return g


def emit_pin(film, pid, x, y, color, t0, chip_text, size=1.0, drop_px=340,
             pulses=2, chip_dy=58, font_family="Poppins"):
    """Map pin: gravity drop, impact pulse rings, label chip.

    film: host with js/esc/cam. pid: unique id prefix. x, y: ground point
    (map px). color: pin/chip accent. t0: drop start (s). chip_text: label.
    size: pin scale. drop_px: fall distance. pulses: impact ring count.
    """
    s = size
    film.cam(f'<ellipse id="{pid}s" cx="{x:.1f}" cy="{y + 10 * s:.1f}" '
             f'rx="{30 * s:.1f}" ry="{8 * s:.1f}" fill="#000000" opacity="0"/>')
    film.cam(
        f'<g id="{pid}" opacity="0" transform="translate({x:.1f} '
        f'{y - drop_px:.1f}) scale({s:.3f})">'
        f'<path d="M 0,0 C -30,-18 -34,-30 -34,-46 A 34 34 0 1 1 34,-46 '
        f'C 34,-30 30,-18 0,0 Z" fill="{color}" stroke="#000000" '
        f'stroke-opacity="0.35" stroke-width="2"/>'
        f'<circle cx="0" cy="-46" r="12.5" fill="#FFFFFF" opacity="0.95"/>'
        f'</g>')
    film.js(f'tl.to("#{pid}", {{opacity: 1, duration: 0.08}}, {t0});')
    film.js(f'tl.to("#{pid}", {{y: {y:.1f}, duration: 0.30, '
            f'ease: "power3.in"}}, {t0});')
    film.js(f'tl.to("#{pid}", {{y: {y - 16 * s:.1f}, duration: 0.10, '
            f'ease: "sine.out"}}, {t0 + 0.30:.3f});')
    film.js(f'tl.to("#{pid}", {{y: {y:.1f}, duration: 0.16, '
            f'ease: "sine.inOut"}}, {t0 + 0.40:.3f});')
    film.js(f'tl.to("#{pid}s", {{opacity: 0.38, duration: 0.18}}, '
            f'{t0 + 0.28:.3f});')
    for k in range(pulses):
        emit_pulse(film, f"{pid}r", x, y, color, t0 + 0.30, n=1,
                   ring_index=k)
    emit_chip(film, f"{pid}chip", x, y + chip_dy * s, chip_text, color,
              t0 + 0.35, font_family=font_family)


def emit_pulse(film, gid, x, y, color, t0, n=2, r0=20, grow=4.4, dur=0.9,
               stagger=0.38, ring_index=0, width=4):
    """Expanding pulse ring(s) at a map point. Bounded count — no infinite
    repeats. ring_index offsets the id when called inside a staggered set."""
    for k in range(n):
        rid = f"{gid}{ring_index + k}"
        at = t0 + k * stagger
        film.cam(f'<circle id="{rid}" cx="{x:.1f}" cy="{y + 4:.1f}" r="{r0}" '
                 f'fill="none" stroke="{color}" stroke-width="{width}" '
                 f'opacity="0"/>')
        film.js(f'tl.set("#{rid}", {{opacity: 0.65, scale: 0.3, '
                f'svgOrigin: "{x:.1f} {y + 4:.1f}"}}, {at:.3f});')
        film.js(f'tl.to("#{rid}", {{opacity: 0, scale: {grow}, '
                f'duration: {dur}, ease: "sine.out", '
                f'svgOrigin: "{x:.1f} {y + 4:.1f}"}}, {at:.3f});')


def emit_route(film, rid, pts, t0, dur, color=CYAN, smooth=True,
               width=11, glow_width=30, core_width=3, ease=_sine_io):
    """Route draws itself: glow underlay + main line + bright core, all
    driven by baked per-frame stroke-dashoffset ATTRIBUTE sets (the CSS
    property does not interpolate under HyperFrames seek capture).
    A glowing dot rides the head; two trail dots lag behind.

    Returns the baked per-frame [(t, x, y)] head positions (for cameras).
    """
    pts = _chaikin(pts) if smooth else list(pts)
    n = max(8, int(dur * FPS))
    samp = _arclen_sample(pts, 600)
    frames = []
    for i in range(n):
        p = ease(i / (n - 1))
        idx = p * (len(samp) - 1)
        i0, i1 = int(idx), min(int(idx) + 1, len(samp) - 1)
        f = idx - i0
        a, b = samp[i0], samp[i1]
        frames.append((t0 + i / FPS, a[0] + (b[0] - a[0]) * f,
                       a[1] + (b[1] - a[1]) * f))
    d = _poly(pts)
    film.cam(f'<path id="{rid}g" d="{d}" fill="none" stroke="{color}" '
             f'stroke-width="{glow_width}" stroke-linecap="round" '
             f'stroke-linejoin="round" opacity="0.18" pathLength="1" '
             f'stroke-dasharray="1 2" stroke-dashoffset="1"/>')
    film.cam(f'<path id="{rid}" d="{d}" fill="none" stroke="{color}" '
             f'stroke-width="{width}" stroke-linecap="round" '
             f'stroke-linejoin="round" pathLength="1" stroke-dasharray="1 2" '
             f'stroke-dashoffset="1"/>')
    film.cam(f'<path id="{rid}c" d="{d}" fill="none" stroke="#FFFFFF" '
             f'stroke-width="{core_width}" stroke-linecap="round" '
             f'stroke-linejoin="round" opacity="0.55" pathLength="1" '
             f'stroke-dasharray="1 2" stroke-dashoffset="1"/>')
    for i in range(n):
        t = t0 + i / FPS
        off = f"{1 - i / (n - 1):.4f}"
        for pid in (f"{rid}g", f"{rid}", f"{rid}c"):
            film.js(f'tl.set("#{pid}", {{attr: {{"stroke-dashoffset": '
                    f'{off}}}}}, {t:.3f});')
    film.cam(dot_svg(pts[0][0], pts[0][1], gid=f"{rid}d", halo=color))
    film.cam(dot_svg(pts[0][0], pts[0][1], r=4.0, gid=f"{rid}t1", halo=color))
    film.cam(dot_svg(pts[0][0], pts[0][1], r=3.0, gid=f"{rid}t2", halo=color))
    film.js(f'tl.set("#{rid}d", {{opacity: 1}}, {t0});')
    for t, x, y in frames:
        film.js(f'tl.set("#{rid}d", {{x: {x:.1f}, y: {y:.1f}}}, {t:.3f});')
    for lag, tid, op in ((4, f"{rid}t1", 0.45), (9, f"{rid}t2", 0.28)):
        film.js(f'tl.set("#{tid}", {{opacity: {op}}}, {t0});')
        for i in range(lag, n):
            t, x, y = frames[i - lag]
            film.js(f'tl.set("#{tid}", {{x: {x:.1f}, y: {y:.1f}}}, '
                    f'{(t + lag / FPS):.3f});')
        film.js(f'tl.to("#{tid}", {{opacity: 0, duration: 0.25}}, '
                f'{t0 + dur - 0.05:.3f});')
    film.js(f'tl.to("#{rid}d", {{opacity: 0, duration: 0.35}}, '
            f'{t0 + dur - 0.1:.3f});')
    return frames


def emit_chip(film, cid, x, y, text, color, t0, fs=28,
              font_family="Poppins"):
    """Small-caps label chip at a map point. Baked hidden, pops in."""
    tw = len(text) * (fs * 0.78) + 64
    film.cam(
        f'<g id="{cid}" opacity="0" transform="translate({x:.1f} {y + 18:.1f})">'
        f'<rect x="{-tw / 2:.1f}" y="-26" width="{tw:.1f}" height="52" '
        f'rx="26" fill="#0D1117" fill-opacity="0.92" stroke="{color}" '
        f'stroke-width="2" stroke-opacity="0.75"/>'
        f'<text x="0" y="9" text-anchor="middle" '
        f'style="font-family:{font_family},sans-serif;font-size:{fs}px;'
        f'font-weight:700;letter-spacing:6px" fill="{color}">'
        f'{film.esc(text)}</text></g>')
    film.js(f'tl.to("#{cid}", {{opacity: 1, y: {y:.1f}, duration: 0.45, '
            f'ease: "power2.out"}}, {t0});')


def emit_eta_card(film, cid, title, dist, dist_unit, eta, eta_unit, t0,
                  dur=0.75, x=80, y=1400, w=920, h=400, accent=GOLD,
                  bg=INK, font_family="Poppins"):
    """Premium dark card: route title + distance + ETA columns. Slides up
    from below the frame into screen space (film.ui). All geometry and
    colors are params — fully stackable."""
    fs = f"font-family:{font_family},sans-serif"
    film.ui(
        f'<g id="{cid}" opacity="0" transform="translate(0 {y + h + 160})">'
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="36" '
        f'fill="{bg}" fill-opacity="0.95" stroke="{accent}" '
        f'stroke-opacity="0.22" stroke-width="2"/>'
        f'<text x="{x + w / 2:.0f}" y="{y + 72}" text-anchor="middle" '
        f'style="{fs};font-size:30px;font-weight:700;letter-spacing:8px" '
        f'fill="{accent}">{film.esc(title)}</text>'
        f'<line x1="{x + 70}" y1="{y + 112}" x2="{x + w - 70}" y2="{y + 112}" '
        f'stroke="{accent}" stroke-opacity="0.35" stroke-width="2"/>'
        f'<text x="{x + w * 0.27:.0f}" y="{y + 250}" text-anchor="middle" '
        f'style="{fs};font-size:104px;font-weight:700" fill="{WHITE}">'
        f'{film.esc(dist)}</text>'
        f'<text x="{x + w * 0.27:.0f}" y="{y + 300}" text-anchor="middle" '
        f'style="{fs};font-size:26px;letter-spacing:6px" fill="{DIM}">'
        f'{film.esc(dist_unit)}</text>'
        f'<text x="{x + w * 0.73:.0f}" y="{y + 250}" text-anchor="middle" '
        f'style="{fs};font-size:104px;font-weight:700" fill="{WHITE}">'
        f'{film.esc(eta)}</text>'
        f'<text x="{x + w * 0.73:.0f}" y="{y + 300}" text-anchor="middle" '
        f'style="{fs};font-size:26px;letter-spacing:6px" fill="{DIM}">'
        f'{film.esc(eta_unit)}</text>'
        f'<line x1="{x + w / 2:.0f}" y1="{y + 168}" x2="{x + w / 2:.0f}" '
        f'y2="{y + 316}" stroke="{DIM}" stroke-opacity="0.35" '
        f'stroke-width="2"/>'
        f'</g>')
    film.js(f'tl.to("#{cid}", {{opacity: 1, y: 0, duration: {dur}, '
            f'ease: "power3.out"}}, {t0});')
