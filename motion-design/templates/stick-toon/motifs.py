"""stick-toon visual vocabulary (motifs.py).

Clean, importable, side-effect-free builders for the stick-toon template.
Every builder is a standalone function with explicit params (position,
size, colors, timing hooks); there are no hidden globals and importing
this module does nothing (no I/O, no randomness, no CSS emitted).

STACKING CONTRACT (for use inside other videos):
    from templates.stick_toon.motifs import m_bed, m_alarm, fx_shake

* Visual builders (m_*) return HTML strings: an absolutely-positioned
  <div> (inline styles only) wrapping an <svg>. Drop the string into any
  1080x1920 stage. The outer element's id is the `pid` you pass, so the
  host timeline can target it. No template CSS classes are used; fonts
  and colors are params (defaults match stick-toon).
* Motion verbs (fx_*) take a `film` object exposing:
      film.js(js_string)            -- append a GSAP timeline statement
      film.get_pose(tid) -> (tx,ty,rot)  -- absolute transform state
      film.set_pose(tid, tx, ty, rot)    -- update tracked state
  and timing hooks (t, dur, ...). All tweens use absolute targets and
  bounded repeats -- safe under HyperFrames seek capture.
* Constraint: m_character_stack needs the generated sprite-sheet PNGs
  (assets/dave_<expr>.png, peg-registered CELLxCELL cells). Everything
  else is pure coded SVG -- zero assets.
* Constraint: caption/Z text defaults to Poppins; the host must load it
  or pass font_family=.
"""

import math
import random

# ---------------------------------------------------------------- palette
INK = "#23233B"      # outlines / text stroke
PAPER = "#FFFFFF"
PUNCH = "#FFD93D"    # punchline word color
NIGHT = "#2B3A67"
MORNING = "#F7B267"
DAY = "#7BDFF2"

EXPRESSIONS = ("sleepy", "happy", "shocked", "sad", "determined")

CELL = 900           # sprite cells are CELL x CELL px
FEET_FRAC = 880 / 900  # feet anchor inside the cell (uniform after peg-reg)


def _norm(w):
    return w.lower().strip(".,!?;:'\"")


# ------------------------------------------------------------ backgrounds
def m_wash(top, bottom=None, floor_h=0, pid="wash",
           width=1080, height=1920):
    """Flat color wash; optional two-tone floor band anchored at the bottom.

    top: CSS color for the wall. bottom/floor_h: floor color + band height.
    Returns one HTML string (inline styles only).
    """
    s = (f'<div id="{pid}" style="position:absolute;left:0;top:0;'
         f'width:{width}px;height:{height}px;background:{top};">')
    if bottom is not None and floor_h > 0:
        s += (f'<div style="position:absolute;left:0;bottom:0;'
              f'width:{width}px;height:{floor_h}px;background:{bottom};'
              f'"></div>')
    return s + "</div>"


# ------------------------------------------------------------------ props
def _wrap(pid, x, y, w, svg, h=None):
    style = (f"position:absolute;left:{x}px;top:{y}px;width:{w}px;"
             + (f"height:{h}px;" if h else ""))
    return f'<div id="{pid}" style="{style}">{svg}</div>'


def m_bed(x, y, w, pid="bed", frame="#8B5E3C", mattress="#FFF6E9",
          blanket="#FF8FA3", pillow="#FFFFFF", ink=INK):
    """Cartoon bed, drawn in a 400x260 box, top-left at (x, y), width w."""
    svg = (
        f'<svg viewBox="0 0 400 260" width="100%" '
        f'style="display:block;overflow:visible">'
        f'<ellipse cx="200" cy="240" rx="172" ry="13" fill="{ink}" '
        f'opacity="0.12"/>'
        f'<rect x="10" y="28" width="26" height="172" rx="12" fill="{frame}" '
        f'stroke="{ink}" stroke-width="6"/>'
        f'<rect x="364" y="66" width="26" height="134" rx="12" fill="{frame}" '
        f'stroke="{ink}" stroke-width="6"/>'
        f'<rect x="30" y="196" width="18" height="34" fill="{frame}" '
        f'stroke="{ink}" stroke-width="5"/>'
        f'<rect x="352" y="196" width="18" height="34" fill="{frame}" '
        f'stroke="{ink}" stroke-width="5"/>'
        f'<rect x="20" y="118" width="360" height="46" rx="16" '
        f'fill="{mattress}" stroke="{ink}" stroke-width="6"/>'
        f'<rect x="150" y="102" width="230" height="62" rx="18" '
        f'fill="{blanket}" stroke="{ink}" stroke-width="6"/>'
        f'<rect x="40" y="94" width="92" height="36" rx="15" fill="{pillow}" '
        f'stroke="{ink}" stroke-width="6"/>'
        f'</svg>')
    return _wrap(pid, x, y, w, svg)


def m_alarm(x, y, s, pid="alarm", body="#FFD93D", bells="#FF6B6B",
            ink=INK):
    """Ringing alarm clock, s x s px box, top-left at (x, y)."""
    svg = (
        f'<svg viewBox="0 0 200 200" width="100%" '
        f'style="display:block;overflow:visible">'
        f'<circle cx="52" cy="40" r="22" fill="{bells}" stroke="{ink}" '
        f'stroke-width="6"/>'
        f'<circle cx="148" cy="40" r="22" fill="{bells}" stroke="{ink}" '
        f'stroke-width="6"/>'
        f'<rect x="94" y="12" width="12" height="26" rx="6" fill="{ink}"/>'
        f'<line x1="72" y1="166" x2="60" y2="192" stroke="{ink}" '
        f'stroke-width="9" stroke-linecap="round"/>'
        f'<line x1="128" y1="166" x2="140" y2="192" stroke="{ink}" '
        f'stroke-width="9" stroke-linecap="round"/>'
        f'<circle cx="100" cy="108" r="64" fill="{body}" stroke="{ink}" '
        f'stroke-width="8"/>'
        f'<circle cx="100" cy="108" r="48" fill="{PAPER}"/>'
        f'<line x1="100" y1="108" x2="100" y2="76" stroke="{ink}" '
        f'stroke-width="8" stroke-linecap="round"/>'
        f'<line x1="100" y1="108" x2="124" y2="120" stroke="{ink}" '
        f'stroke-width="8" stroke-linecap="round"/>'
        f'<circle cx="100" cy="108" r="7" fill="{ink}"/>'
        f'</svg>')
    return _wrap(pid, x, y, s, svg, h=s)


def m_ring_lines(cx, cy, r, pid="ring", color="#FFFFFF", width=7):
    """Ringing motion arcs on both sides of a clock centered at (cx, cy).

    Static markup (opacity 0); animate with fx_ring(). The arcs live in a
    zero-size absolutely-positioned div so (cx, cy) is exact.
    """
    arcs = []
    for side in (-1, 1):
        for i, rr in enumerate((r + 26, r + 48, r + 70)):
            x0 = cx + side * rr
            arcs.append(
                f'<path d="M {x0} {cy-52} Q {x0 + side*20} {cy} {x0} {cy+52}"'
                f' fill="none" stroke="{color}" stroke-width="{width}" '
                f'stroke-linecap="round"/>')
    svg = (f'<svg width="1080" height="1920" viewBox="0 0 1080 1920" '
           f'style="display:block;overflow:visible">{"".join(arcs)}</svg>')
    return (f'<div id="{pid}" style="position:absolute;left:0;top:0;'
            f'width:0;height:0;opacity:0">{svg}</div>')


def m_mug(x, y, s, pid="mug", mug="#4ECDC4", coffee="#6F4E37", ink=INK):
    """Coffee mug with steam, s wide (170 tall box), top-left at (x, y)."""
    svg = (
        f'<svg viewBox="0 0 170 170" width="100%" '
        f'style="display:block;overflow:visible">'
        f'<path d="M118 66 C160 66 160 124 114 124" fill="none" '
        f'stroke="{ink}" stroke-width="24" stroke-linecap="round"/>'
        f'<path d="M118 66 C160 66 160 124 114 124" fill="none" '
        f'stroke="{mug}" stroke-width="12" stroke-linecap="round"/>'
        f'<rect x="18" y="38" width="104" height="116" rx="20" fill="{mug}" '
        f'stroke="{ink}" stroke-width="7"/>'
        f'<ellipse cx="70" cy="50" rx="44" ry="13" fill="{coffee}" '
        f'stroke="{ink}" stroke-width="5"/>'
        f'<path d="M56 30 q11 -11 0 -22 M84 30 q11 -11 0 -22" fill="none" '
        f'stroke="{PAPER}" stroke-width="6" stroke-linecap="round" '
        f'opacity="0.85"/>'
        f'</svg>')
    return _wrap(pid, x, y, s, svg)


def m_spill(x, y, w, pid="spill", coffee="#6F4E37"):
    """Coffee spill splash, drawn in a 220x140 box at (x, y), width w."""
    svg = (
        f'<svg viewBox="0 0 220 140" width="100%" '
        f'style="display:block;overflow:visible">'
        f'<circle cx="34" cy="34" r="11" fill="{coffee}"/>'
        f'<circle cx="188" cy="30" r="13" fill="{coffee}"/>'
        f'<circle cx="112" cy="14" r="9" fill="{coffee}"/>'
        f'<circle cx="66" cy="52" r="7" fill="{coffee}"/>'
        f'<circle cx="160" cy="56" r="8" fill="{coffee}"/>'
        f'<path d="M20 110 L52 78 L66 112 Z" fill="{coffee}"/>'
        f'<path d="M200 108 L172 74 L158 110 Z" fill="{coffee}"/>'
        f'<ellipse cx="110" cy="104" rx="92" ry="28" fill="{coffee}"/>'
        f'</svg>')
    return _wrap(pid, x, y, w, svg)


def m_moon(x, y, r, pid="moon", color="#F4F1DE", bg=NIGHT):
    """Crescent moon centered at (x, y), radius r. bg = wash color behind
    it (used for the crescent cutout)."""
    d = r * 2.4
    svg = (
        f'<svg viewBox="0 0 100 100" width="100%" '
        f'style="display:block;overflow:visible">'
        f'<circle cx="46" cy="50" r="34" fill="{color}"/>'
        f'<circle cx="62" cy="40" r="30" fill="{bg}"/>'
        f'</svg>')
    return _wrap(pid, x - d / 2, y - d / 2, d, svg, h=d)


def m_stars(x, y, w, h, n=26, seed=7, pid="stars", color="#FFFFFF"):
    """Deterministic star field in the rect (x, y, w, h). seed is explicit."""
    rng = random.Random(seed)
    dots = []
    for _ in range(n):
        sx = rng.uniform(0, w)
        sy = rng.uniform(0, h)
        sr = rng.choice((2.5, 3.5, 5))
        op = rng.choice(("0.5", "0.75", "1"))
        dots.append(f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{sr}" '
                    f'fill="{color}" opacity="{op}"/>')
    svg = (f'<svg viewBox="0 0 {w} {h}" width="100%" '
           f'style="display:block">{"".join(dots)}</svg>')
    return _wrap(pid, x, y, w, svg, h=h)


def m_sun(x, y, r, pid="sun", core="#FFD93D", rays="#FF9F1C"):
    """Cartoon sun centered at (x, y), radius r, 8 rays."""
    d = r * 3.2
    parts = []
    for i in range(8):
        a = i * math.pi / 4
        x1, y1 = 50 + 40 * 0.92 * math.cos(a), 50 + 40 * 0.92 * math.sin(a)
        x2, y2 = 50 + 40 * 1.35 * math.cos(a), 50 + 40 * 1.35 * math.sin(a)
        parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" '
                     f'y2="{y2:.1f}" stroke="{rays}" stroke-width="7" '
                     f'stroke-linecap="round"/>')
    parts.append(f'<circle cx="50" cy="50" r="30" fill="{core}"/>')
    svg = (f'<svg viewBox="0 0 100 100" width="100%" '
           f'style="display:block;overflow:visible">{"".join(parts)}</svg>')
    return _wrap(pid, x - d / 2, y - d / 2, d, svg, h=d)


# ------------------------------------------------- character sprite stack
def m_character_stack(cid, expr_src, x, y, h, default="sleepy",
                      cell=CELL, feet_frac=FEET_FRAC,
                      origin=None):
    """Stacked <img> expression cells for one stick-toon character.

    cid: character id. expr_src: {expression: img src (URL or data URI)}.
    (x, y): feet anchor in px. h: character height in px. default: the
    expression visible at build (others inline opacity:0 -- baked hidden
    state, seek-safe). Cells must be peg-registered squares with the feet
    at feet_frac of the cell height. origin: CSS transform-origin for
    flop/rise rotation (defaults to the feet anchor).
    """
    assert default in expr_src, f"default '{default}' not in expr_src"
    scale = h / (cell * feet_frac)
    sw, sh = cell * scale, cell * scale
    left, top = x - sw / 2, y - cell * scale
    if origin is None:
        origin = f"50% {feet_frac * 100:.2f}%"
    imgs = []
    for e, src in expr_src.items():
        op = 1 if e == default else 0
        imgs.append(
            f'<img id="char_{cid}_{e}" src="{src}" draggable="false" '
            f'style="position:absolute;left:0;top:0;width:100%;height:100%;'
            f'opacity:{op};">')
    return (
        f'<div id="char_{cid}" style="position:absolute;z-index:10;'
        f'left:{left:.1f}px;top:{top:.1f}px;width:{sw:.1f}px;'
        f'height:{sh:.1f}px;opacity:0;transform-origin:{origin};">'
        f'{"".join(imgs)}</div>')


# ------------------------------------------------------------- text bits
def m_caption_html(cid, lines, punch=(), font_family="Poppins, sans-serif",
                   font_size=76, ink=INK, paper=PAPER, punch_color=PUNCH,
                   width=1080, top=1560):
    """Beat caption block. lines: pre-broken list of strings. punch: words
    (matched case/punctuation-insensitively) rendered in punch_color."""
    nkw = set(_norm(k) for k in punch)
    html_lines = []
    for ln in lines:
        parts = []
        for wtxt in ln.split():
            if _norm(wtxt) in nkw:
                parts.append(
                    f'<span style="color:{punch_color};'
                    f'-webkit-text-stroke:2px {ink};'
                    f'paint-order:stroke fill;">{wtxt}</span>')
            else:
                parts.append(
                    f'<span style="-webkit-text-stroke:2px {ink};'
                    f'paint-order:stroke fill;">{wtxt}</span>')
        html_lines.append(" ".join(parts))
    return (
        f'<div id="{cid}_wrap" style="position:absolute;z-index:20;left:0;'
        f'width:{width}px;top:{top}px;transform:translateY(-50%);">'
        f'<div id="{cid}" style="text-align:center;'
        f'font-family:{font_family};font-weight:700;'
        f'font-size:{font_size}px;line-height:1.25;color:{paper};'
        # Wave 118 backstop: an extreme word wraps instead of
        # clipping at the frame edges (shrink happens in caption()).
        f'overflow-wrap:anywhere;padding:0 40px;box-sizing:border-box;'
        f'opacity:0;">{"<br>".join(html_lines)}</div></div>')


def m_zzz_html(zid, x, y, n=3, sizes=(64, 84, 110), color="#FFFFFF",
               ink=INK, font_family="Poppins, sans-serif"):
    """Static sleep-Z spans (opacity 0); animate with fx_zzz()."""
    spans = []
    for i in range(n):
        s = sizes[min(i, len(sizes) - 1)]
        spans.append(
            f'<span id="{zid}_{i}" style="position:absolute;'
            f'left:{x + i*46}px;top:{y - i*10}px;font-family:{font_family};'
            f'font-weight:700;font-size:{s}px;color:{color};'
            f'-webkit-text-stroke:2px {ink};opacity:0;">Z</span>')
    return (f'<div id="{zid}" style="position:absolute;z-index:15;'
            f'left:0;top:0;">'
            f'{"".join(spans)}</div>')


# ------------------------------------------------------- reaction effects
# Each fx_* emits seek-safe GSAP (absolute targets, bounded repeats) via
# the film object. `tid` is the character/prop key the film tracks
# (stick-toon Film tracks characters by cid and global props by pid).


def fx_shake(film, tid, t, dur=0.45, amp=22):
    """Horizontal shudder about the current pose (shock, alarm, cold)."""
    film.shake(tid, t, dur=dur, amp=amp)


def fx_hop(film, tid, t, height=140, dur=0.55):
    """Jump arc with a squash on landing (joy, surprise, determination)."""
    film.hop(tid, t, height=height, dur=dur)


def fx_flop(film, tid, t, dur=0.5, direction=-1):
    """Fall over flat with a thud (defeat, sleep, giving up)."""
    film.flop(tid, t, dur=dur, direction=direction)


def fx_rise(film, tid, t, dur=0.45):
    """Snap back upright from a flop (alarm, resolve)."""
    film.rise(tid, t, dur=dur)


def fx_pop_in(film, selector, t, dur=0.35):
    """Generic cartoon pop-in for any element selector ('#prop_mug')."""
    film.js(f'tl.fromTo("{selector}", {{opacity: 0, scale: 0.4}}, '
            f'{{opacity: 1, scale: 1, duration: {dur}, '
            f'ease: "back.out(1.8)", transformOrigin: "50% 80%"}}, {t});')


def fx_zzz(film, zid, t0, n=3, gap=0.55, rise_px=150, dur=1.7):
    """Sleep Z's drifting up-right and fading. Real tweens, seek-safe."""
    for i in range(n):
        t = t0 + i * gap
        film.js(f'tl.fromTo("#{zid}_{i}", {{opacity: 0, y: 0, x: 0}}, '
                f'{{opacity: 1, duration: 0.3}}, {t:.3f});')
        film.js(f'tl.to("#{zid}_{i}", {{y: {-rise_px}, x: 60, '
                f'opacity: 0, duration: {dur}, ease: "sine.in"}}, '
                f'{t+0.3:.3f});')


def fx_ring(film, ring_pid, alarm_tid, t, dur=1.4):
    """Alarm ringing: motion arcs pulse + the clock shudders."""
    film.js(f'tl.set("#{ring_pid}", {{opacity: 1}}, {t:.3f});')
    film.js(f'tl.to("#{ring_pid}", {{opacity: 0.12, duration: 0.16, '
            f'yoyo: true, repeat: 7, ease: "none"}}, {t:.3f});')
    film.js(f'tl.set("#{ring_pid}", {{opacity: 0}}, {t+dur:.3f});')
    film.shake(alarm_tid, t, dur=min(0.6, dur), amp=9)
