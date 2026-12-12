#!/usr/bin/env python3
"""props.py -- readable diegetic props for the neuronvisuals template.

Art-direction fixes (TALKER3 audit, 2026-10-31), carried by the engine so
no future video re-solves them:

  HAMMER  -- v3's hammer was a grey lollipop (thin shaft + flat rect
             head). hammer_svg() draws a real claw hammer: tapered wooden
             handle, grip wrap, steel collar, striking face with
             highlight, and a forked claw. Readable the frame it appears.
  STRIKES -- hammer_strike() glues the hammer grip to the builder's hand
             with forward kinematics (no guessed coordinates), SOLVES the
             strike rotation so the face lands exactly on the contact
             point, and fires contact_frame() per strike (impact star +
             expanding ring) so every strike visually LANDS, with a recoil
             kick after.
  ROCKET  -- each piece is drawn as a real rocket part (paneled body tube
             with rivets, swept fins with leading-edge highlights, porthole
             window section, bolted collar, highlighted nose cone) -- never
             white rectangles. rocket_full() assembles the reveal rocket
             from the same pieces, so the stack and the reveal match.
  SET     -- film.set_piece() (template.py) registers set dressing;
             build() runs the set-dressing lock: a registered piece may
             never fade or hide once introduced.

Seek-safe discipline throughout: no baked transforms on animated groups
(stabilizer pins + px transformOrigins, the figures.py pattern), absolute
tween targets, initial states set at t=0. Deterministic (no Math.random;
seeded RNG only where noted -- none needed here).
"""
import math
import random
from template import Film
from figures import _n, _pin, _org

WOOD = "#7A6248"
WOOD_DARK = "#3A2E22"
STEEL = "#C9C7C5"
STEEL_DARK = "#8A8A8A"
FACE_FILL = "#EDEDED"
OUTLINE = "#141414"


# ---------------------------------------------------------------------------
# hammer
# ---------------------------------------------------------------------------
def _hammer_geom(H_fig):
    """Unit-space geometry (designed at H_fig=320) scaled to the figure.

    Local frame: grip at (0,0), head toward +y. Returns dict with
    handle_len, face (fx, fy) = striking-face center in local px,
    pin_r (stabilizer radius covering the full sweep)."""
    s = H_fig / 320.0
    handle_len = 198.0 * s
    face = (31.0 * s, 215.0 * s)
    pin_r = 235.0 * s
    return {"s": s, "handle_len": handle_len, "face": face, "pin_r": pin_r}


def hammer_svg(p, H_fig):
    """A readable claw hammer. <g id="{p}">, grip at local (0,0), NO baked
    transform -- position via tl.set/tl.to x/y (hammer_strike does this),
    rotate via the px transformOrigin over the stabilizer pin (ancestor-
    proof, the figures.py pattern).

    Parts (unit space, H_fig=320): tapered wooden handle (198px), pommel
    cap, diagonal grip wrap, steel collar, cheek block, striking face
    with highlight (right), forked claw with V slot (left). Outline
    #141414 throughout, baked shading -- no live filters."""
    g = _hammer_geom(H_fig)
    s = g["s"]

    def X(v):
        # unit-space (H_fig=320) -> px. NEVER pass pre-scaled values.
        return _n(v * s)

    art = _pin(g["pin_r"])
    # handle: tapered polygon, wide at the grip, narrow at the neck
    # (198 unit-px; the pre-scaled handle_len is for the FK solver only)
    art += (f'<polygon points="{X(-7.5)},0 {X(7.5)},0 {X(5)},{X(198)} '
            f'{X(-5)},{X(198)}" fill="{WOOD}" stroke="{OUTLINE}" '
            f'stroke-width="{X(3)}" stroke-linejoin="round"/>')
    # pommel cap
    art += (f'<rect x="{X(-9)}" y="{X(-8)}" width="{X(18)}" '
            f'height="{X(12)}" rx="{X(4)}" fill="#2E2E2E" '
            f'stroke="{OUTLINE}" stroke-width="{X(2.5)}"/>')
    # grip wrap: diagonal hatch over y=8..52
    y = 14.0
    while y < 52.0:
        art += (f'<line x1="{X(-6.5)}" y1="{X(y)}" x2="{X(6.5)}" '
                f'y2="{X(y-7)}" stroke="{WOOD_DARK}" '
                f'stroke-width="{X(2.5)}"/>')
        y += 12.0
    # steel collar (eye) where handle meets head
    art += (f'<rect x="{X(-8)}" y="{X(188)}" width="{X(16)}" '
            f'height="{X(14)}" fill="{STEEL_DARK}" stroke="{OUTLINE}" '
            f'stroke-width="{X(3)}"/>')
    # cheek block
    art += (f'<rect x="{X(-16)}" y="{X(202)}" width="{X(32)}" '
            f'height="{X(26)}" fill="{STEEL}" stroke="{OUTLINE}" '
            f'stroke-width="{X(4)}"/>')
    # striking face (right): rounded, lighter, with a highlight line
    art += (f'<rect x="{X(16)}" y="{X(204)}" width="{X(30)}" '
            f'height="{X(22)}" rx="{X(7)}" fill="{FACE_FILL}" '
            f'stroke="{OUTLINE}" stroke-width="{X(4)}"/>')
    art += (f'<line x1="{X(41)}" y1="{X(208)}" x2="{X(41)}" y2="{X(222)}" '
            f'stroke="#FFFFFF" stroke-width="{X(2.5)}" opacity="0.8"/>')
    # claw (left): two tapered prongs with a V slot between them
    art += (f'<polygon points="{X(-14)},{X(207)} {X(-58)},{X(194)} '
            f'{X(-50)},{X(201)} {X(-14)},{X(213)}" fill="{STEEL_DARK}" '
            f'stroke="{OUTLINE}" stroke-width="{X(3.5)}" '
            f'stroke-linejoin="round"/>')
    art += (f'<polygon points="{X(-14)},{X(223)} {X(-58)},{X(236)} '
            f'{X(-50)},{X(229)} {X(-14)},{X(217)}" fill="{STEEL_DARK}" '
            f'stroke="{OUTLINE}" stroke-width="{X(3.5)}" '
            f'stroke-linejoin="round"/>')
    return f'<g id="{p}">{art}</g>'


def _hand_at(b, side, pose):
    """Forward kinematics: world (x, y) of the hand for `pose`
    ({joint: deg}, anatomical). Shoulder at (+-0.065H, -0.76H), upper arm
    0.19H, forearm 0.16H; figure tilt applied about the feet."""
    H = b["H"]
    sx = 1 if side == "R" else -1
    tilt = math.radians(pose.get("root_rot", b["tilt"]))
    y0 = b["y"] + pose.get("root_dy", 0.0) * H
    shx = b["x"] + (sx * 0.065 * H) * math.cos(tilt) \
        - (-0.76 * H) * math.sin(tilt)
    shy = y0 + (sx * 0.065 * H) * math.sin(tilt) \
        + (-0.76 * H) * math.cos(tilt)
    arm = math.radians(pose.get(f"arm{side}", 0.0))
    fore = math.radians(pose.get(f"fore{side}", 0.0))
    ex = shx + 0.19 * H * math.sin(arm)
    ey = shy + 0.19 * H * math.cos(arm)
    hx = ex + 0.16 * H * math.sin(arm + fore)
    hy = ey + 0.16 * H * math.cos(arm + fore)
    return hx, hy


def _solve_strike_rot(face, hand, contact):
    """Rotation r (GSAP degrees, clockwise positive) about the grip that
    puts the hammer face exactly on `contact`.

    face_world = grip + R_cw(r) . face_local, R_cw(r) = [[c,-s],[s,c]].
    [fx -fy; fy fx] [c; s] = [u; v], u = cx-gx, v = cy-gy ->
    c = (fx*u + fy*v)/(fx^2+fy^2), s = (-fy*u + fx*v)/(fx^2+fy^2)."""
    fx, fy = face
    gx, gy = hand
    cx, cy = contact
    u, v = cx - gx, cy - gy
    d = fx * fx + fy * fy
    c = (fx * u + fy * v) / d
    s = (-fy * u + fx * v) / d
    return math.degrees(math.atan2(s, c))


def hammer_strike(film, p, fig_pid, side, contact_xy, t_windup, t_strike,
                  t_rest=None, windup_pose=None, strike_pose=None,
                  rest_pose="stand", rest_rot=4.0, cock_deg=123.0,
                  dur_w=0.3, dur_s=0.22,
                  ease_w="power2.in", ease_s="power3.out"):
    """One full hammer beat, fully glued: the grip rides the builder's
    hand through windup -> strike -> (recoil) -> rest, and the strike
    rotation is SOLVED so the face lands exactly on `contact_xy`.

    film: the Film. p: hammer group id (from hammer_svg, already in the
      scene). fig_pid: builder figure. side: "L"/"R" = striking arm.
      contact_xy: (x, y) the face must hit (the anvil/work top).
      t_windup/t_strike: beat times; t_rest: optional settle time.
    Poses default per side (mirror images):
      L: windup {armL:50, foreL:35, head:-8}, strike {armL:-60, foreL:-30,
           head:15}   (figure on the right, chopping leftward)
      R: windup {armR:-50, foreR:-35, head:8}, strike {armR:60, foreR:30,
           head:-15}  (figure on the left, chopping rightward)
    Emits: figure pose() tweens (anticipation -> accent), hammer x/y +
      rotation glued to the hand (same t/dur/ease -- one motion, not
      two), contact_frame() at the landing instant, a recoil kick
      (rotation back 14deg, 0.15s), and the rest settle.
    CONTRACT: the author must not pose the striking arm joints in
      [t_windup, t_rest] -- hammer_strike owns them there."""
    b = film._figs[fig_pid]
    H = b["H"]
    g = _hammer_geom(H)
    org = _org(g["pin_r"])
    sgn = 1 if side == "L" else -1
    A = f"arm{side}"
    F = f"fore{side}"
    if windup_pose is None:
        windup_pose = {A: 50 * sgn, F: 35 * sgn,
                       "head": -8 * sgn}
    if strike_pose is None:
        strike_pose = {A: -60 * sgn, F: -30 * sgn,
                       "head": 15 * sgn}
    rest_hand = _hand_at(b, side, rest_pose if isinstance(rest_pose, dict)
                         else {})
    wind_hand = _hand_at(b, side, windup_pose)
    strike_hand = _hand_at(b, side, strike_pose)
    strike_r = _solve_strike_rot(g["face"], strike_hand, contact_xy)
    windup_r = strike_r + sgn * cock_deg
    t_land = t_strike + dur_s

    def _ham(x, y, r, t, dur, ease):
        film.js(f'tl.to("#{p}", {{x: {_n(x)}, y: {_n(y)}, '
                f'rotation: {_n(r)}, transformOrigin: "{org}", '
                f'duration: {_n(dur)}, ease: "{ease}"}}, {_n(t)});',
                t + dur)

    # initial: hammer rests in the hand (baked visible from frame 1)
    film.js(f'tl.set("#{p}", {{x: {_n(rest_hand[0])}, y: {_n(rest_hand[1])}, '
            f'rotation: {_n(rest_rot)}, transformOrigin: "{org}"}}, 0);', 0)
    # windup: arm + hammer cock back together (anticipation)
    film.pose(fig_pid, windup_pose, t_windup, dur=dur_w, ease=ease_w)
    _ham(wind_hand[0], wind_hand[1], windup_r, t_windup, dur_w, ease_w)
    # strike: the accent -- face lands exactly on contact_xy
    film.pose(fig_pid, strike_pose, t_strike, dur=dur_s, ease=ease_s)
    _ham(strike_hand[0], strike_hand[1], strike_r, t_strike, dur_s, ease_s)
    # the landing, made visible
    contact_frame(film, f"{p}cf", contact_xy[0], contact_xy[1], t_land)
    # recoil kick: the tool bounces off the work
    film.js(f'tl.to("#{p}", {{rotation: {_n(strike_r - sgn * 14)}, '
            f'transformOrigin: "{org}", duration: 0.15, '
            f'ease: "power2.out"}}, {_n(t_land)});', t_land + 0.15)
    if t_rest is not None:
        rp = rest_pose if isinstance(rest_pose, dict) else rest_pose
        film.pose(fig_pid, rp, t_rest, dur=0.3, ease="power2.inOut")
        _ham(rest_hand[0], rest_hand[1], rest_rot, t_rest, 0.3,
             "power2.inOut")


# ---------------------------------------------------------------------------
# contact frame: the visible landing
# ---------------------------------------------------------------------------
def contact_frame(film, p, x, y, t, size=72, color=None):
    """Impact star + expanding ring at (x, y), fired at time t.

    Baked opacity 0. At t: tl.set (position, scale 0.5, opacity 1) ->
    star pops to 1.15 and fades (0.14/0.22s) while the ring expands
    0.3->1.6 and fades (0.3s). Stabilizer pin + px transformOrigin
    (ancestor-proof). The star is white with a meaning-colored core --
    the accent lands WITH the blow."""
    mc = color or film.meaning_color
    R = size * 0.75
    org = _org(R)
    r_out, r_in = size / 2.0, size / 5.0
    pts = []
    for k in range(16):
        rr = r_out if k % 2 == 0 else r_in
        a = math.pi * k / 8.0 - math.pi / 2.0
        pts.append(f"{_n(rr * math.cos(a))},{_n(rr * math.sin(a))}")
    r0 = size * 0.32
    r0org = f"{_n(r0)}px {_n(r0)}px"
    svg = (
        f'<g id="{p}" opacity="0">'
        f'{_pin(R)}'
        f'<polygon points="{" ".join(pts)}" fill="#FFFFFF" '
        f'stroke="{OUTLINE}" stroke-width="2"/>'
        f'<polygon points="{" ".join(pts)}" fill="{mc}" '
        f'transform="scale(0.55)"/>'
        f'<g id="{p}r">'
        f'<circle cx="0" cy="0" r="{_n(r0)}" fill="none" '
        f'stroke="#FFFFFF" stroke-width="3"/>'
        f'</g></g>')
    film._scene_parts.append(svg)
    film.js(f'tl.set("#{p}", {{x: {_n(x)}, y: {_n(y)}, scale: 0.5, '
            f'transformOrigin: "{org}", opacity: 1}}, {_n(t)});', t)
    film.js(f'tl.to("#{p}", {{scale: 1.15, transformOrigin: "{org}", '
            f'duration: 0.14, ease: "power3.out"}}, {_n(t)});', t + 0.14)
    film.js(f'tl.to("#{p}", {{opacity: 0, duration: 0.22}}, {_n(t)});',
            t + 0.22)
    film.js(f'tl.set("#{p}r", {{scale: 0.3, transformOrigin: "{r0org}"}}, '
            f'{_n(t)});', t)
    film.js(f'tl.to("#{p}r", {{scale: 1.6, transformOrigin: "{r0org}", '
            f'opacity: 0, duration: 0.3, ease: "power2.out"}}, {_n(t)});',
            t + 0.3)
    return p


# ---------------------------------------------------------------------------
# rocket pieces -- each reads as a rocket part the moment it appears.
# Local frame: base at (0,0), growing upward (-y). NO baked transform;
# the author wraps in <g id> (builders return the full group) and pops
# from the base anchor via prop_pop().
# ---------------------------------------------------------------------------
def _rocket_grad(p):
    gid = f"{p}rg"
    return (
        f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="0.35" y2="1">'
        f'<stop offset="0" stop-color="#FEFDFC"/>'
        f'<stop offset="0.55" stop-color="#C9C7C5"/>'
        f'<stop offset="1" stop-color="#9A9A9A"/>'
        f'</linearGradient></defs>', f"url(#{gid})")


def rocket_body(p, w=70, h=120):
    """Body tube: rounded shoulders, panel seams, rivet rows, base band.
    Reads as a fuselage section, not a rectangle."""
    defs, fill = _rocket_grad(p)
    s = (f'<g id="{p}">{defs}'
         f'<path d="M {_n(-w/2)},0 L {_n(-w/2)},{_n(-(h-18))} '
         f'Q {_n(-w/2)},{_n(-h)} 0,{_n(-h)} '
         f'Q {_n(w/2)},{_n(-h)} {_n(w/2)},{_n(-(h-18))} '
         f'L {_n(w/2)},0 Z" fill="{fill}" stroke="{OUTLINE}" '
         f'stroke-width="4" stroke-linejoin="round"/>')
    for sx in (-w / 6.0, w / 6.0):
        s += (f'<line x1="{_n(sx)}" y1="-14" x2="{_n(sx)}" '
              f'y2="{_n(-(h-26))}" stroke="#6E6E6E" stroke-width="2"/>')
        yy = -22.0
        while yy > -(h - 30):
            s += (f'<circle cx="{_n(sx)}" cy="{_n(yy)}" r="2.5" '
                  f'fill="#8A8A8A"/>')
            yy -= 16.0
    s += (f'<rect x="{_n(-w/2)}" y="-12" width="{_n(w)}" height="12" '
          f'fill="#2A2A2A"/></g>')
    return s


def rocket_fins(p, w=70):
    """Swept delta fins, left + right, with leading-edge highlights."""
    s = f'<g id="{p}">'
    for m in (1, -1):
        x0, x1, x2 = m * w / 2.0, m * (w / 2.0 + 36), m * w / 2.0
        s += (f'<polygon points="{_n(x0)},-4 {_n(x1)},-4 {_n(x2)},-56" '
              f'fill="#A9A9A9" stroke="{OUTLINE}" stroke-width="4" '
              f'stroke-linejoin="round"/>')
        s += (f'<line x1="{_n(m*(w/2.0+30))}" y1="-9" '
              f'x2="{_n(m*(w/2.0+5))}" y2="-49" stroke="#FFFFFF" '
              f'stroke-width="2" opacity="0.6" stroke-linecap="round"/>')
    return s + '</g>'


def rocket_window(p, w=70, h=80):
    """Window section: paneled tube + porthole (ring, glass, highlight,
    bolts). The glass dot gives the rocket a face."""
    defs, fill = _rocket_grad(p)
    cx, cy = 0.0, -h / 2.0
    s = (f'<g id="{p}">{defs}'
         f'<rect x="{_n(-w/2)}" y="{_n(-h)}" width="{_n(w)}" '
         f'height="{_n(h)}" fill="{fill}" stroke="{OUTLINE}" '
         f'stroke-width="4"/>'
         f'<line x1="{_n(-w/2)}" y1="{_n(-8)}" x2="{_n(w/2)}" y2="{_n(-8)}" '
         f'stroke="#6E6E6E" stroke-width="2"/>'
         f'<line x1="{_n(-w/2)}" y1="{_n(-(h-8))}" x2="{_n(w/2)}" '
         f'y2="{_n(-(h-8))}" stroke="#6E6E6E" stroke-width="2"/>'
         f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="17" fill="#2A2A2A" '
         f'stroke="{OUTLINE}" stroke-width="3"/>'
         f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="12" fill="#0B0B0B"/>'
         f'<circle cx="{_n(cx-4.5)}" cy="{_n(cy-4.5)}" r="3.5" '
         f'fill="#FFFFFF" opacity="0.85"/>')
    for bx, by in ((0, -17), (0, 17), (-17, 0), (17, 0)):
        s += (f'<circle cx="{_n(cx+bx)}" cy="{_n(cy+by)}" r="2" '
              f'fill="#5A5A5A"/>')
    return s + '</g>'


def rocket_collar(p, w=78, h=22):
    """Collar band: dark ring with a bolt row -- structure before the
    crown."""
    s = (f'<g id="{p}">'
         f'<rect x="{_n(-w/2)}" y="{_n(-h)}" width="{_n(w)}" '
         f'height="{_n(h)}" fill="#161616" stroke="#2A2A2A" '
         f'stroke-width="3"/>'
         f'<line x1="{_n(-w/2)}" y1="{_n(-h+3)}" x2="{_n(w/2)}" '
         f'y2="{_n(-h+3)}" stroke="#3A3A3A" stroke-width="2"/>'
         f'<line x1="{_n(-w/2)}" y1="{_n(-3)}" x2="{_n(w/2)}" y2="{_n(-3)}" '
         f'stroke="#3A3A3A" stroke-width="2"/>')
    bx = -w / 2.0 + 10
    while bx < w / 2.0 - 8:
        s += (f'<circle cx="{_n(bx)}" cy="{_n(-h/2.0)}" r="2.5" '
              f'fill="#5A5A5A"/>')
        bx += 14.0
    return s + '</g>'


def rocket_nose(p, w=70, h=62, mc="#E83A30"):
    """Nose cone: meaning-colored cone with a highlight streak. The ONE
    accent -- the eye finally gets its payoff."""
    s = (f'<g id="{p}">'
         f'<polygon points="{_n(-w/2)},0 {_n(w/2)},0 0,{_n(-h)}" '
         f'fill="{mc}" stroke="{OUTLINE}" stroke-width="4" '
         f'stroke-linejoin="round"/>'
         f'<line x1="{_n(-w/5.0)}" y1="-10" x2="{_n(-w/10.0)}" '
         f'y2="{_n(-(h-12))}" stroke="#FFFFFF" stroke-width="3" '
         f'opacity="0.5" stroke-linecap="round"/></g>')
    return s


def rocket_full(p, w=70, mc="#E83A30"):
    """The finished rocket, assembled from the same pieces (body 120 +
    collar 22 + window 80 + nose 62 = 284 tall). Base at (0,0); inner
    pieces use baked translates (static assembly -- the whole group pops
    from its base via prop_pop)."""
    return (
        f'<g id="{p}">'
        f'{rocket_fins(f"{p}f", w)}'
        f'<g transform="translate(0 0)">{rocket_body(f"{p}b", w, 120)}</g>'
        f'<g transform="translate(0 -120)">{rocket_collar(f"{p}c", w+8, 22)}</g>'
        f'<g transform="translate(0 -142)">{rocket_window(f"{p}w", w, 80)}</g>'
        f'<g transform="translate(0 -222)">{rocket_nose(f"{p}n", w, 62, mc)}</g>'
        f'</g>')


def prop_pop(film, pid, x, y, t0, dur=0.35):
    """Pop a base-anchored prop into the scene: grows from its base
    (anchor (x, y)) with back.out(2) -- the causality read is
    strike -> piece. The prop svg (id=pid) must already be in the
    scene with NO baked transform on the outer group."""
    film.fx.pop(f"{pid}pp", pid, x, y, (x, y), t0, dur=dur)


# ---------------------------------------------------------------------------
# stage floor -- LOOKS-STUDY.md fullness layer 1: NEVER flat black.
# ---------------------------------------------------------------------------
def floor(p, variant="bokeh", y=1440, seed=7):
    """Textured floor for the stage. Floor line at y (default 1440 =
    0.75H); texture fills y..y+260 (reflections fade by ~y1700).

    variant: "bokeh"   -- dust dots (neutral, default)
             "cracked" -- cracked-earth polylines (dry/desert beats)
             "rings"   -- rain-puddle ellipse rings (wet beats)
    Seeded (random.Random) -- deterministic. Returns the svg for the
    scene; the tonal bands + floor line live in template._stage_bg."""
    rng = random.Random(seed)
    s = f'<g id="{p}floor">'
    if variant == "cracked":
        for _ in range(46):
            x = rng.uniform(0, 1080)
            yy = rng.uniform(y + 8, y + 250)
            pts = [(x, yy)]
            a = rng.uniform(0, math.pi * 2)
            for _ in range(4):
                a += rng.uniform(-0.9, 0.9)
                L = rng.uniform(18, 55)
                x += math.cos(a) * L
                yy += abs(math.sin(a)) * L * 0.6
                pts.append((x, yy))
            d = "M " + " L ".join(f"{_n(px)},{_n(py)}" for px, py in pts)
            s += (f'<path d="{d}" fill="none" stroke="#1E1E1E" '
                  f'stroke-width="2"/>')
    elif variant == "rings":
        for _ in range(14):
            x = rng.uniform(60, 1020)
            yy = rng.uniform(y + 20, y + 240)
            rx = rng.uniform(24, 70)
            s += (f'<ellipse cx="{_n(x)}" cy="{_n(yy)}" rx="{_n(rx)}" '
                  f'ry="{_n(rx*0.32)}" fill="none" stroke="#232323" '
                  f'stroke-width="2"/>')
            s += (f'<ellipse cx="{_n(x)}" cy="{_n(yy)}" '
                  f'rx="{_n(rx*0.55)}" ry="{_n(rx*0.18)}" fill="none" '
                  f'stroke="#1B1B1B" stroke-width="2"/>')
    else:  # bokeh dust
        for _ in range(70):
            x = rng.uniform(0, 1080)
            yy = rng.uniform(y + 6, y + 254)
            r = rng.uniform(1.5, 6)
            c = rng.choice(("#161616", "#1E1E1E", "#242424"))
            s += (f'<circle cx="{_n(x)}" cy="{_n(yy)}" r="{_n(r)}" '
                  f'fill="{c}"/>')
    return s + '</g>'


# attach to Film (single import surface stays `from template import Film`;
# scripts add `import props`)
Film.hammer_strike = hammer_strike
Film.contact_frame = contact_frame
Film.prop_pop = prop_pop
Film.hammer_svg = staticmethod(hammer_svg)
Film.rocket_body = staticmethod(rocket_body)
Film.rocket_fins = staticmethod(rocket_fins)
Film.rocket_window = staticmethod(rocket_window)
Film.rocket_collar = staticmethod(rocket_collar)
Film.rocket_nose = staticmethod(rocket_nose)
Film.rocket_full = staticmethod(rocket_full)
Film.floor = staticmethod(floor)
