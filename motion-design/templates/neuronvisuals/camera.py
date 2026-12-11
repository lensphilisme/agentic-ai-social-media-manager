#!/usr/bin/env python3
"""camera.py -- seek-safe camera rig + scene manager.

svg#world contains exactly one g#camera (no baked transform; tl.set at 0).
All scene content lives inside it; all UI lives outside it (svg#ui).

Rule: static default; moves only slow/LINEAR to follow or reveal the
subject. NEVER handheld/shake/fast. Camera tweens use absolute targets and
ease "none"; the film tracks camera state in film._cam so moves compose.
"""
from figures import _n


def camera_pan(film, t0, dur, dx, dy=0):
    """Tracking pan (rank 10): the world scrolls, subject stays ~center-x.
    Linear, never shaky. Author draws the scrolling world wide enough."""
    c = film._cam
    nx, ny = c["x"] + dx, c["y"] + dy
    film.js(f'tl.to("#camera", {{x: {_n(nx)}, y: {_n(ny)}, '
            f'duration: {_n(dur)}, ease: "none"}}, {_n(t0)});', t0 + dur)
    c["x"], c["y"] = nx, ny


def camera_pullback(film, t0, dur, s_from, s_to, cx=540, cy=960):
    """Slow reveal (rank 3, ~7s): linear scale tween about (cx, cy).
    svgOrigin is safe here -- #camera has no moving ancestor."""
    film.js(f'tl.set("#camera", {{scale: {_n(s_from)}, '
            f'svgOrigin: "{_n(cx)} {_n(cy)}"}}, {_n(t0)});', t0)
    film.js(f'tl.to("#camera", {{scale: {_n(s_to)}, '
            f'svgOrigin: "{_n(cx)} {_n(cy)}", duration: {_n(dur)}, '
            f'ease: "none"}}, {_n(t0)});', t0 + dur)
    film._cam["scale"] = s_to


def camera_zoom(film, t0, dur, s_from, s_to, fx, fy, tx, ty):
    """Macro->wide (rank 11, ~2s): scale tween + x/y recenter, both linear,
    svgOrigin "540 960"."""
    c = film._cam
    film.js(f'tl.set("#camera", {{scale: {_n(s_from)}, x: {_n(fx)}, '
            f'y: {_n(fy)}, svgOrigin: "540 960"}}, {_n(t0)});', t0)
    film.js(f'tl.to("#camera", {{scale: {_n(s_to)}, x: {_n(tx)}, '
            f'y: {_n(ty)}, svgOrigin: "540 960", duration: {_n(dur)}, '
            f'ease: "none"}}, {_n(t0)});', t0 + dur)
    c.update(x=tx, y=ty, scale=s_to)


def camera_reset(film, t):
    """Snap the camera home."""
    film.js(f'tl.to("#camera", {{x: 0, y: 0, scale: 1, duration: 0.01}}, '
            f'{_n(t)});', t + 0.01)
    film._cam.update(x=0, y=0, scale=1)


# ---------------------------------------------------------------------------
# scene manager
# ---------------------------------------------------------------------------
def scene(film, sid, svg_inner, t0=0.0):
    """Append <g id="scene-{sid}"> inside #camera. Baked opacity 1 when
    t0 == 0, else 0 (revealed with show_scene)."""
    assert sid not in film._scenes, f"scene {sid!r} already defined"
    op = 1 if t0 == 0 else 0
    film._scenes[sid] = True
    film._scene_parts.append(
        f'<g id="scene-{sid}" opacity="{op}">{svg_inner}</g>')


def show_scene(film, sid, t, fade=0.0):
    """Hard cut default (tl.set); fade>0 = real opacity tween. Rank 5's
    party->home is dip_to_black + show_scene (hard cut UNDER the dip),
    NOT a crossfade."""
    if fade > 0:
        film.js(f'tl.to("#scene-{sid}", {{opacity: 1, duration: {_n(fade)}, '
                f'ease: "power1.out"}}, {_n(t)});', t + fade)
    else:
        film.js(f'tl.set("#scene-{sid}", {{opacity: 1}}, {_n(t)});', t)


def hide_scene(film, sid, t, fade=0.0):
    if fade > 0:
        film.js(f'tl.to("#scene-{sid}", {{opacity: 0, duration: {_n(fade)}, '
                f'ease: "power1.in"}}, {_n(t)});', t + fade)
    else:
        film.js(f'tl.set("#scene-{sid}", {{opacity: 0}}, {_n(t)});', t)


def lighting_ramp(film, p, t0, dur, color_to, op_to):
    """Lighting change with a STATIC camera (rank 8 night->dawn): overlay
    rect inside the scene; returns the rect svg for the script to place."""
    svg = (f'<rect id="{p}lr" width="1080" height="1920" fill="#000000" '
           f'opacity="0"/>')
    film.js(f'tl.to("#{p}lr", {{fill: "{color_to}", opacity: {_n(op_to)}, '
            f'duration: {_n(dur)}, ease: "none"}}, {_n(t0)});', t0 + dur)
    return svg


def framed_callback(film, p, x, y, w, h, scene_svg, label, t, fs=22):
    """Rank 11's payoff: the earlier scene hung on the wall as a framed
    painting. Frame rects + scaled miniature of the scene svg + caption
    label; pop-in via fx.pop. Returns the svg (no baked transform --
    positioned by pop)."""
    pad = 18
    s = min((w - 2 * pad) / 1080, (h - 2 * pad) / 1920)
    ox = x + (w - 1080 * s) / 2
    oy = y + (h - 1920 * s) / 2
    svg = (
        f'<g id="{p}fc" opacity="0">'
        f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(w)}" height="{_n(h)}" '
        f'fill="#0A0A0A" stroke="#3A3A3A" stroke-width="6"/>'
        f'<g transform="translate({_n(ox)} {_n(oy)}) scale({_n(s)})">'
        f'{scene_svg}</g>'
        f'<text x="{_n(x+w/2)}" y="{_n(y+h+44)}" text-anchor="middle" '
        f'class="lbl" font-size="{fs}" letter-spacing="4">'
        f'{film._up(label)}</text>'
        f'</g>')
    film.fx.pop(f"{p}fcp", f"{p}fc", x + w / 2, y + h / 2,
                (x + w / 2, y + h / 2), t, dur=0.4)
    return svg
