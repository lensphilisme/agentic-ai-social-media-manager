#!/usr/bin/env python3
"""figures.py -- parametric white-clay figure builder + poses + motion primitives.

The neuronvisuals mannequin, measured from STUDY-01.md:
  head: sphere d = 0.14H, center (0, -0.87H)
  torso: capsule 0.40H long x 0.13H wide, spanning y in [-0.80H, -0.40H]
  arms: 0.35H long, width 0.06H; shoulder pivots (+-0.065H, -0.76H);
        forearm hinged at elbow (0.19H below shoulder)
  legs: 0.40H long, width 0.06H; hip pivots (+-0.035H, -0.38H);
        shin hinged at knee (0.20H below hip)
  outline: stroke #141414, width max(2, 0.01H)
  shading: ONE vertical linearGradient (#FEFDFC -> #C9C7C5 @55% -> #7F7D7B),
           baked at build time -- no live SVG filters.

ANGLE CONVENTION (the SVG rotate() sign trap, AGENTS.md, baked ONCE here):
  The author writes anatomical angle `a` in degrees; positive `a` swings the
  limb tip (or body top) toward +x (screen right), i.e. tip lands at
  (L*sin a, L*cos a).
    down-drawn limbs (arm/fore/leg/shin): emitted SVG rotation = -a
    head (content extends UP from the neck): emitted rotation = +a
    #p_tilt (body extends UP from the feet): emitted rotation = +root_rot
  Frame-verify one LARGE-angle pose (wave, glide) -- small angles hide flips.

PIVOT ARCHITECTURE (why px transformOrigin, not svgOrigin, not the default):
  Every joint group carries an invisible stabilizer circle (_pin) centered
  at the joint, sized to cover the segment's full sweep. The circle is
  rotation-invariant, so the group's bbox is CONSTANT (-r,-r,2r,2r) under
  any rotation of the group or its children. pose() therefore emits an
  explicit px transformOrigin ("r px r px") that always lands on
  group-local (0,0) = the joint. px origins are bbox-relative, so they
  stay glued when an ancestor (#p_w) translates mid-pose -- svgOrigin at
  computed px anchors was TESTED and goes stale (the arm detached and
  orbited a dead point). No percentage origins anywhere (AGENTS.md
  smoothOrigin trap). Verified pixel-exact at 90-degree rotations.
  => NEVER put a baked transform on a rotating joint group (GSAP parses
     it and the origin math changes); the stabilizer circle IS the bbox.

WRITER CONTRACT (idle-writer discipline):
  idle() owns #p_body y. ALL other vertical figure motion goes on #p_w.
  Two writers on one property in overlapping time is a compile error --
  segment idle() calls around walk/run/dive/climb windows (no_idle).
"""
import math

W, H = 1080, 1920
OUTLINE = "#141414"

# ---------------------------------------------------------------------------
# Figure scale classes (LOOKS-STUDY.md, 2026-10-31 -- measured, not guessed).
# H = body head-top -> feet, props excluded. TALKER3 shipped ~0.14H heroes
# (roughly HALF the real scale); heroes now default to 0.27H.
# ---------------------------------------------------------------------------
HERO_H = 518      # 0.27H -- the acting figure (study median; range 0.24-0.32H)
MEDIUM_H = 346    # 0.18H -- detailed set shares the frame (0.17-0.19H)
SMALL_H = 269     # 0.14H -- lanes / crowds / towers carry the frame (0.12-0.16H)

# ---------------------------------------------------------------------------
# pose library -- implementer-designed absolute screen-space angles.
# a > 0 = tip/top toward +x (screen right). Neutral = 0. root_dy is a
# FRACTION of H (pose() multiplies). root_rot is the absolute lean angle.
#
# POSE READABILITY (LOOKS-STUDY.md): the spine angle is the whole story.
# Confident/winning = vertical spine + head up. Defeated/losing = spine
# folded >45deg forward + head down. Brightness = status (dim variant).
# Every confident pose below keeps the spine near-vertical and the head
# level-or-up; every defeat stage folds further. Action poses (pump,
# proclaim, windup) FREEZE at apex >= 0.3s before release.
# ---------------------------------------------------------------------------
POSE_LIB = {
    "stand":   {},
    "sit":     {"legL": 80, "legR": 80, "shinL": 10, "shinR": 10,
                "armL": 20, "armR": 20, "root_dy": 0.16},
    "kneel":   {"legL": 15, "legR": 15, "shinL": 140, "shinR": 140,
                "root_dy": 0.22},
    "bend":    {"root_rot": 55, "head": -20, "armL": 30, "armR": 30,
                "legL": 8, "legR": 8},
    "crouch":  {"legL": 55, "legR": 55, "shinL": -50, "shinR": -50,
                "armL": 30, "armR": 30, "root_dy": 0.28, "root_rot": 10},
    "cling":   {"armL": 150, "armR": 150, "foreL": 160, "foreR": 160,
                "legL": 20, "legR": 20, "root_rot": -8},
    "dig":     {"root_rot": 45, "head": 20, "armL": 70, "armR": 70,
                "foreL": 80, "foreR": 80, "legL": 15, "legR": 15,
                "root_dy": 0.10},
    "skate":   {"legL": 25, "legR": -25, "shinL": 10, "shinR": -10,
                "armL": 60, "armR": -60, "root_rot": 15, "root_dy": 0.08},
    "aim":     {"armR": 90, "foreR": 95, "armL": 20, "head": 10,
                "legL": 10, "legR": 10, "root_dy": 0.05},
    "shoot":   {"armR": 150, "foreR": 170, "armL": 60, "foreL": 80,
                "legL": 30, "legR": 30, "root_dy": -0.04},
    "run_a":   {"legL": -45, "legR": 40, "shinL": -20, "shinR": 90,
                "armL": 50, "armR": -50, "foreL": 80, "foreR": -80,
                "root_rot": 12, "root_dy": -0.02},
    "run_b":   {"legL": 40, "legR": -45, "shinL": 90, "shinR": -20,
                "armL": -50, "armR": 50, "foreL": -80, "foreR": 80,
                "root_rot": 12, "root_dy": -0.045},
    "walk_a":  {"legL": -25, "legR": 25, "shinL": -10, "shinR": 15,
                "armL": 20, "armR": -20, "root_rot": 4},
    "walk_b":  {"legL": 25, "legR": -25, "shinL": 15, "shinR": -10,
                "armL": -20, "armR": 20, "root_rot": 4},
    "plant":   {"legL": 70, "legR": 40, "shinL": -60, "shinR": -40,
                "armL": -40, "armR": -40, "root_rot": 20, "root_dy": 0.30},
    "glide":   {"root_rot": 75, "head": 20, "armL": 100, "armR": 100,
                "foreL": 110, "foreR": 110, "legL": -160, "legR": -160},
    # -- staged defeat: joint-articulated, cumulative. Head drops first,
    # then the shoulders round, then the spine FOLDS (>45deg forward per
    # the study) and the knees give. Never a diagonal slide (the v3
    # "melting glitch" was root_rot+root_dy moving as one shear).
    "slump1":  {"head": 42, "root_rot": 2},
    "slump2":  {"head": 55, "armL": 28, "armR": 28, "foreL": 14,
                "foreR": 14, "root_rot": 12},
    "slump3":  {"head": 65, "armL": 34, "armR": 34, "foreL": 18,
                "foreR": 18, "legL": -22, "legR": 22, "shinL": 26,
                "shinR": -26, "root_dy": 0.035, "root_rot": 42},
    "asleep":  {"root_rot": 30, "head": 65, "armL": 20, "armR": 20,
                "root_dy": 0.15},
    "sit_up":  {"root_rot": 5, "head": 10, "armL": -30, "armR": -30,
                "root_dy": 0.02},
    "clink":   {"armR": 70, "foreR": 90, "armL": 30, "head": -10},
    "embrace": {"armL": 55, "armR": 55, "foreL": 75, "foreR": 75,
                "root_rot": 8, "head": -8},
    "wave":    {"armR": 170, "foreR": 150, "head": -5},
    "point":   {"armR": 90, "foreR": 90, "head": 15, "root_rot": 10},
    "carry":   {"armL": 45, "armR": 45, "foreL": 95, "foreR": 95,
                "head": 10},
    "look_down": {"head": 35},
    # -- confident gesture kit (TALKER3 audit: the old ad-hoc talker
    # poses read BROKEN -- stiff limbs, odd leans). Every gesture keeps
    # the spine near-vertical, the head level-or-up, the legs planted,
    # and the arms in a clear readable silhouette. Alternate talk_a /
    # talk_b on the yap beats; freeze pump/proclaim >= 0.3s at apex.
    "talk_a":  {"armR": -55, "foreR": -70, "armL": 25, "foreL": 40,
                "head": -8, "root_rot": -3},
    "talk_b":  {"armL": -55, "foreL": -70, "armR": 25, "foreR": 40,
                "head": 8, "root_rot": 3},
    "proclaim": {"armR": 120, "foreR": 35, "armL": -25, "foreL": -35,
                 "head": -10, "root_rot": -4},
    "pump":    {"armR": 150, "foreR": 70, "armL": 15, "foreL": 25,
                "head": 0, "root_rot": 2},
    "shrug":   {"armL": -70, "foreL": -95, "armR": 70, "foreR": 95,
                "head": 6, "root_rot": 0},
    "dismiss": {"armR": 85, "foreR": 15, "armL": 10, "foreL": 20,
                "head": 12, "root_rot": 6},
    "point_up": {"armR": 165, "foreR": 175, "armL": 10, "foreL": 15,
                 "head": -10, "root_rot": -3},
}

# joints drawn pointing DOWN from their pivot -> SVG rotation = -a
_DOWN_JOINTS = {"armL", "armR", "foreL", "foreR",
                "legL", "legR", "shinL", "shinR"}

# ---------------------------------------------------------------------------
# staged defeat (LOOKS-STUDY.md): defeat is a SEQUENCE, not a slide.
# head_drop -> shoulder_fall -> knee_bend (spine folds, head down).
# Dicts are cumulative absolute targets; direction=+1 folds toward +x,
# -1 toward -x (fold INWARD, toward the scene's center, by default).
# ---------------------------------------------------------------------------
DEFEAT_STAGES = {
    "head_drop":     {"head": 42, "root_rot": 2},
    "shoulder_fall": {"head": 55, "armL": 28, "armR": 28, "foreL": 14,
                      "foreR": 14, "root_rot": 12},
    "knee_bend":     {"head": 65, "armL": 34, "armR": 34, "foreL": 18,
                      "foreR": 18, "legL": -22, "legR": 22, "shinL": 26,
                      "shinR": -26, "root_dy": 0.035, "root_rot": 42},
}
_DEFEAT_DURS = {"head_drop": 0.5, "shoulder_fall": 0.55, "knee_bend": 0.6}
_DEFEAT_ORDER = ["head_drop", "shoulder_fall", "knee_bend"]


def _n(v):
    """Compact number formatting (deterministic)."""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, float):
        return f"{v:.2f}".rstrip("0").rstrip(".")
    return str(v)


def _pin(r):
    """Invisible rotation-invariant bbox pin: a circle at the joint
    (group local (0,0)). Rendered transparent (opacity 0 still counts in
    getBBox), it pins the group's bbox to (-r,-r,2r,2r) under ANY rotation
    of the group or its children -- so a px transformOrigin stays glued
    to the joint forever."""
    return f'<circle cx="0" cy="0" r="{_n(r)}" fill="#FFFFFF" opacity="0"/>'


def _org(r):
    """px transformOrigin placing the pivot at group-local (0,0), given a
    _pin(r) stabilizer: bbox top-left = (-r,-r), so origin = (r, r) px."""
    return f"{_n(r)}px {_n(r)}px"


# ---------------------------------------------------------------------------
# figure builder
# ---------------------------------------------------------------------------
def figure(film, p, x, y, H=None, pose="stand", dim=False, glow=None,
           reflection=True, variant="mannequin", prop=None):
    """Parametric figure builder. Feet at local (0,0); position = feet
    point (x, y) in world px. Returns the <g id="{p}w"> SVG string.
    variant="mannequin": the original white-clay figure (unchanged).
    variant="signal": our own design (CHARACTER_SPEC.md) -- cream tapered
    figure, indigo outline, egg head; prop="chunky" (default) / "natural".

    H defaults to film.layout.figure_H (518 = 0.27H hero, LOOKS-STUDY.md).
    Scale classes: figures.HERO_H / MEDIUM_H / SMALL_H.

    The figure registers a "figure" collision zone (rest-pose body bbox;
    top inflated by the 90px min text-head gap) -- top-band HUD may never
    intersect it (LOOKS-STUDY.md collision rule, enforced, not suggested).
    Poses that throw the body far from rest (bend, glide, deep knee_bend)
    need author frame-verification against the HUD.

    DOM: g#p_w (GSAP x/y; NO baked transform; tl.set at t=0)
           > contact shadow + reflection <use> + halo (optional)
           > g#p_tilt (GSAP rotation about feet = local origin)
           > g#p_body (idle bob -- idle() owns this y)
           > part groups, each an inner group with local (0,0) AT the joint:
             #p_head (neck), #p_armL/R (shoulder), #p_foreL/R (elbow),
             #p_legL/R (hip), #p_shinL/R (knee).
    dim=True: losing-side palette (~60% brightness), no halo, no reflection
              boost -- a casting decision from frame 1.
    """
    if variant == "signal":
        return _figure_signal(film, p, x, y, H=H, pose=pose, dim=dim,
                              glow=glow, reflection=reflection, prop=prop)
    if variant != "mannequin":
        raise ValueError(
            f"figure variant {variant!r} unknown "
            "('mannequin' or 'signal')")
    assert p not in film._figs, f"figure pid {p!r} already used"
    if H is None:
        H = film.layout.figure_H
    if glow is None:
        glow = not dim
    if dim:
        c0, c1, c2 = "#D8D8DA", "#B2B2B4", "#7E7E80"
    else:
        c0, c1, c2 = "#FEFDFC", "#C9C7C5", "#7F7D7B"
    ow = max(2, round(0.01 * H))          # outline width
    F = f"url(#{p}clay)"

    defs = (
        f'<defs>'
        f'<linearGradient id="{p}clay" x1="0" y1="0" x2="0.35" y2="1">'
        f'<stop offset="0" stop-color="{c0}"/>'
        f'<stop offset="0.55" stop-color="{c1}"/>'
        f'<stop offset="1" stop-color="{c2}"/>'
        f'</linearGradient>')
    if glow:
        defs += (
            f'<radialGradient id="{p}halo">'
            f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="0.22"/>'
            f'<stop offset="1" stop-color="#FFFFFF" stop-opacity="0"/>'
            f'</radialGradient>')
    if reflection:
        defs += (
            f'<linearGradient id="{p}refg" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="0.9"/>'
            f'<stop offset="0.83" stop-color="#000000" stop-opacity="1"/>'
            f'<stop offset="1" stop-color="#000000" stop-opacity="1"/>'
            f'</linearGradient>'
            f'<mask id="{p}refmask" maskUnits="userSpaceOnUse" '
            f'x="{_n(-0.5*H)}" y="0" width="{_n(H)}" height="{_n(0.6*H)}">'
            f'<rect x="{_n(-0.5*H)}" y="0" width="{_n(H)}" '
            f'height="{_n(0.6*H)}" fill="url(#{p}refg)"/>'
            f'</mask>')
    defs += '</defs>'

    def part(fill=F):
        return f'fill="{fill}" stroke="{OUTLINE}" stroke-width="{ow}"'

    # ---- torso ----
    body = (f'<rect x="{_n(-0.065*H)}" y="{_n(-0.80*H)}" '
            f'width="{_n(0.13*H)}" height="{_n(0.40*H)}" '
            f'rx="{_n(0.065*H)}" {part()}/>')
    # ---- head (neck pivot at (0, -0.80H); sphere center (0, -0.87H)) ----
    body += (
        f'<g transform="translate(0 {_n(-0.80*H)})">'
        f'<g id="{p}head">'
        f'{_pin(0.15*H)}'
        f'<circle cx="0" cy="{_n(-0.07*H)}" r="{_n(0.07*H)}" {part()}/>'
        f'</g></g>')
    # ---- arms ----
    for side, sx in (("L", -0.065 * H), ("R", 0.065 * H)):
        body += (
            f'<g transform="translate({_n(sx)} {_n(-0.76*H)})">'
            f'<circle cx="0" cy="0" r="{_n(0.032*H)}" {part()}/>'
            f'<g id="{p}arm{side}">'
            f'{_pin(0.40*H)}'
            f'<rect x="{_n(-0.03*H)}" y="0" width="{_n(0.06*H)}" '
            f'height="{_n(0.19*H)}" rx="{_n(0.03*H)}" {part()}/>'
            f'<g transform="translate(0 {_n(0.19*H)})">'
            f'<circle cx="0" cy="0" r="{_n(0.028*H)}" {part()}/>'
            f'<g id="{p}fore{side}">'
            f'{_pin(0.20*H)}'
            f'<rect x="{_n(-0.03*H)}" y="0" width="{_n(0.06*H)}" '
            f'height="{_n(0.16*H)}" rx="{_n(0.03*H)}" {part()}/>'
            f'<circle cx="0" cy="{_n(0.16*H)}" r="{_n(0.034*H)}" {part()}/>'
            f'</g></g></g></g>')
    # ---- legs ----
    for side, sx in (("L", -0.035 * H), ("R", 0.035 * H)):
        body += (
            f'<g transform="translate({_n(sx)} {_n(-0.38*H)})">'
            f'<circle cx="0" cy="0" r="{_n(0.032*H)}" {part()}/>'
            f'<g id="{p}leg{side}">'
            f'{_pin(0.42*H)}'
            f'<rect x="{_n(-0.03*H)}" y="0" width="{_n(0.06*H)}" '
            f'height="{_n(0.20*H)}" rx="{_n(0.03*H)}" {part()}/>'
            f'<g transform="translate(0 {_n(0.20*H)})">'
            f'<circle cx="0" cy="0" r="{_n(0.028*H)}" {part()}/>'
            f'<g id="{p}shin{side}">'
            f'{_pin(0.21*H)}'
            f'<rect x="{_n(-0.03*H)}" y="0" width="{_n(0.06*H)}" '
            f'height="{_n(0.20*H)}" rx="{_n(0.03*H)}" {part()}/>'
            f'<rect x="{_n(-0.045*H)}" y="{_n(0.13*H)}" '
            f'width="{_n(0.09*H)}" height="{_n(0.05*H)}" '
            f'rx="{_n(0.025*H)}" {part()}/>'
            f'</g></g></g></g>')

    inner = (
        f'<ellipse cx="0" cy="{_n(0.03*H)}" rx="{_n(0.33*H)}" '
        f'ry="{_n(0.05*H)}" fill="#000000" opacity="0.5"/>')
    if reflection:
        inner += (
            f'<use href="#{p}body" transform="translate(0 2) scale(1 -0.85)" '
            f'opacity="0.4" mask="url(#{p}refmask)"/>')
    if glow:
        inner += (
            f'<ellipse cx="0" cy="{_n(-0.5*H)}" rx="{_n(0.30*H)}" '
            f'ry="{_n(0.55*H)}" fill="url(#{p}halo)"/>')
    inner += (f'<g id="{p}tilt">{_pin(1.25*H)}'
                f'<g id="{p}body">{body}</g></g>')
    svg = f'{defs}<g id="{p}w">{inner}</g>'

    film._figs[p] = {"x": x, "y": y, "H": H, "tilt": 0.0, "dim": dim,
                   "org": {"tilt": _org(1.25 * H), "head": _org(0.15 * H),
                           "armL": _org(0.40 * H), "armR": _org(0.40 * H),
                           "foreL": _org(0.20 * H), "foreR": _org(0.20 * H),
                           "legL": _org(0.42 * H), "legR": _org(0.42 * H),
                           "shinL": _org(0.21 * H),
                           "shinR": _org(0.21 * H)}}
    film.js(f'tl.set("#{p}w", {{x: {_n(x)}, y: {_n(y)}}}, 0);', 0)
    # collision zone: rest-pose body bbox (the register call inflates the
    # top by the 90px min text-head gap -- LOOKS-STUDY.md). Head top =
    # y - 0.94H (sphere center -0.87H, r 0.07H); see Film.head_top().
    film.register_zone(f"{p}-fig", "figure",
                       x - 0.20 * H, y - 0.94 * H,
                       x + 0.20 * H, y + 0.02 * H)
    _apply_pose(film, p, pose, t=0.0, dur=0.0)   # initial pose via tl.set
    return svg


def _apply_pose(film, p, name_or_angles, t, dur=0.3, ease="sine.inOut"):
    """Emit one tl.to (or tl.set when dur<=0) per joint, ABSOLUTE rotation
    targets, with an explicit px transformOrigin per joint.

    WHY px transformOrigin (not the spec's svgOrigin, not the default):
    the joint groups are pinned by invisible stabilizer circles (_pin),
    so each group's bbox is CONSTANT (-r,-r,2r,2r) under any rotation of
    the group or its children; the px origin (r,r) therefore always lands
    on group-local (0,0) = the joint. px origins are bbox-relative, so
    they stay glued when an ancestor (#p_w) translates mid-pose --
    svgOrigin at computed px anchors was TESTED and goes stale (the arm
    detached and orbited a dead point). No percentage origins anywhere
    (AGENTS.md smoothOrigin trap)."""
    if isinstance(name_or_angles, str):
        angles = POSE_LIB[name_or_angles]
    else:
        angles = name_or_angles
    b = film._figs[p]
    H = b["H"]
    org = b["org"]
    for joint, a in angles.items():
        if joint == "root_dy":
            y = b["y"] + a * H
            if dur <= 0:
                film.js(f'tl.set("#{p}w", {{y: {_n(y)}}}, {_n(t)});', t)
            else:
                film.js(f'tl.to("#{p}w", {{y: {_n(y)}, duration: {_n(dur)}, '
                        f'ease: "{ease}"}}, {_n(t)});', t + dur)
        elif joint == "root_rot":
            b["tilt"] = a
            o = org["tilt"]
            if dur <= 0:
                film.js(f'tl.set("#{p}tilt", {{rotation: {_n(a)}, '
                        f'transformOrigin: "{o}"}}, {_n(t)});', t)
            else:
                film.js(f'tl.to("#{p}tilt", {{rotation: {_n(a)}, '
                        f'transformOrigin: "{o}", duration: {_n(dur)}, '
                        f'ease: "{ease}"}}, {_n(t)});', t + dur)
        else:
            r = -a if joint in _DOWN_JOINTS else a
            o = org[joint]
            if dur <= 0:
                film.js(f'tl.set("#{p}{joint}", {{rotation: {_n(r)}, '
                        f'transformOrigin: "{o}"}}, {_n(t)});', t)
            else:
                film.js(f'tl.to("#{p}{joint}", {{rotation: {_n(r)}, '
                        f'transformOrigin: "{o}", duration: {_n(dur)}, '
                        f'ease: "{ease}"}}, {_n(t)});', t + dur)


def pose(film, p, name_or_angles, t, dur=0.3, ease="sine.inOut"):
    """Tween figure `p` to a POSE_LIB pose (or {joint: deg} dict) at time t.
    Absolute rotation targets; dur=0 snaps via tl.set."""
    _apply_pose(film, p, name_or_angles, t, dur=dur, ease=ease)


def pose_arm(film, p, side, deg, t, dur=0.4):
    """Thin wrapper: rotate one shoulder joint."""
    _apply_pose(film, p, {f"arm{side}": deg}, t, dur=dur)


def pose_head(film, p, deg, t, dur=0.4):
    """Thin wrapper: pitch the head."""
    _apply_pose(film, p, {"head": deg}, t, dur=dur)


# ---------------------------------------------------------------------------
# motion primitives (all seek-safe; all targets absolute)
# ---------------------------------------------------------------------------
def idle(film, p, t0=0.0, t1=None, amp=2.5, period=2.0, phase=0.0):
    """The universal idle: +-amp px vertical sine bob on #p_body, ~2s period.
    CONTRACT: idle owns #p_body y; ALL other vertical figure motion goes on
    #p_w. Segment idle() calls around no_idle windows (walk/run/dive/climb);
    never overlap two idle() windows on the same figure. Phase offsets keep
    a crowd from bobbing in sync."""
    t1 = film.duration if t1 is None else t1
    if t1 <= t0:
        return
    t = t0
    # yA: the bob's top (set by the lead-in, or 0 when phase=0).
    yA = -amp * phase
    if phase > 0:
        lead = phase * period / 2.0
        film.js(f'tl.to("#{p}body", {{y: {_n(yA)}, '
                f'duration: {_n(lead)}, ease: "sine.inOut"}}, {_n(t)});',
                t + lead)
        t += lead
    span = t1 - t
    if span > 0.01:
        # floor (not round): the yoyo must END at or before t1 so it never
        # overlaps the next window's writer on #p_body y.
        K = int(2 * span / period) - 1
        if K >= 0:
            # fromTo with EXPLICIT endpoints (never relative): seek-safe by
            # construction -- a cold seek into the yoyo gets the same start
            # value as sequential play, and the lint's relative-second-
            # writer rule is satisfied (no relative values at all).
            yB = yA - amp
            film.js(f'tl.fromTo("#{p}body", {{y: {_n(yA)} }}, '
                    f'{{y: {_n(yB)}, duration: {_n(period/2)}, '
                    f'ease: "sine.inOut", yoyo: true, repeat: {K}}}, '
                    f'{_n(t)});',
                    t + (K + 1) * period / 2.0)
    film.js(f'tl.set("#{p}body", {{y: 0}}, {_n(t1)});', t1)


def walk(film, p, t0, dur, dx, step_hz=2.0):
    """38-60px/s screen-speed walk (author picks dur = |dx|/speed).
    Root: ONE linear tl.to on #p_w x (absolute). Limbs: keyframed
    walk_a/walk_b alternation (sine.inOut, feet plant -- no slide). The walk
    bob goes on #p_w y (absolute targets, inside this window ONLY).
    REQUIRES this window in no_idle (segment idle() around it)."""
    b = film._figs[p]
    x0, y0 = b["x"], b["y"]
    film.js(f'tl.to("#{p}w", {{x: {_n(x0+dx)}, duration: {_n(dur)}, '
            f'ease: "none"}}, {_n(t0)});', t0 + dur)
    n = max(1, int(round(dur * step_hz)))
    half = dur / (2 * n)
    for k in range(2 * n):
        tk = t0 + k * half
        _apply_pose(film, p, "walk_a" if k % 2 == 0 else "walk_b",
                    tk, dur=half, ease="sine.inOut")
        yb = y0 - 3 if k % 2 == 0 else y0
        film.js(f'tl.to("#{p}w", {{y: {_n(yb)}, duration: {_n(half)}, '
                f'ease: "sine.inOut"}}, {_n(tk)});', tk + half)
    b["x"] = x0 + dx


def walk_off(film, p, t0, dist=250, direction=1):
    """M3 walk-off exit: stand 0.2s (tiny anticipation dip), then 0.5s
    accelerating walk into the dark. Pair with fx.smear over [t0+0.2,
    t0+0.7] (the script adds the ghost svg)."""
    b = film._figs[p]
    x0, y0 = b["x"], b["y"]
    film.js(f'tl.to("#{p}w", {{y: {_n(y0-4)}, duration: 0.2, '
            f'ease: "power2.out"}}, {_n(t0)});', t0 + 0.2)
    film.js(f'tl.to("#{p}w", {{x: {_n(x0+direction*dist)}, duration: 0.5, '
            f'ease: "power2.in"}}, {_n(t0+0.2)});', t0 + 0.7)
    film.js(f'tl.to("#{p}w", {{y: {_n(y0)}, duration: 0.2, '
            f'ease: "sine.inOut"}}, {_n(t0+0.2)});', t0 + 0.4)
    b["x"] = x0 + direction * dist


def run_cycle(film, p, t0, dur, dx):
    """Like walk with run_a/run_b at ~3Hz and a slight forward lean.
    REQUIRES this window in no_idle."""
    b = film._figs[p]
    x0 = b["x"]
    film.js(f'tl.to("#{p}w", {{x: {_n(x0+dx)}, duration: {_n(dur)}, '
            f'ease: "none"}}, {_n(t0)});', t0 + dur)
    n = max(1, int(round(dur * 3.0)))
    half = dur / (2 * n)
    for k in range(2 * n):
        _apply_pose(film, p, "run_a" if k % 2 == 0 else "run_b",
                    t0 + k * half, dur=half, ease="sine.inOut")
    b["x"] = x0 + dx


def dive(film, p, t0, dx=320, dy=-40):
    """M11 dive: plant/crouch anticipation 0.3s -> launch 0.2s ->
    extended glide 0.6s -> land/slide 0.4s + arm raise. Pair with fx.smear
    over [t0+0.3, t0+1.1]. REQUIRES [t0, t0+1.5] in no_idle."""
    b = film._figs[p]
    x0, y0 = b["x"], b["y"]
    _apply_pose(film, p, "plant", t0, dur=0.3, ease="power2.in")
    film.js(f'tl.to("#{p}w", {{x: {_n(x0+dx*0.2)}, y: {_n(y0+dy*0.3)}, '
            f'duration: 0.2, ease: "power3.out"}}, {_n(t0+0.3)});', t0 + 0.5)
    _apply_pose(film, p, "glide", t0 + 0.3, dur=0.2)
    film.js(f'tl.to("#{p}w", {{x: {_n(x0+dx)}, y: {_n(y0+dy)}, '
            f'duration: 0.6, ease: "none"}}, {_n(t0+0.5)});', t0 + 1.1)
    film.js(f'tl.to("#{p}w", {{x: {_n(x0+dx*1.15)}, y: {_n(y0)}, '
            f'duration: 0.4, ease: "power2.out"}}, {_n(t0+1.1)});', t0 + 1.5)
    _apply_pose(film, p, {"armR": 150, "armL": 20, "root_rot": 10},
                t0 + 1.1, dur=0.4)
    b["x"], b["y"] = x0 + dx * 1.15, y0


def climb(film, p, points, t0, speed=900):
    """M10 climb: near-linear per-segment root moves (dist/900 s each),
    0.2s settle after each, then stand + look_down. Beat-pauses are author
    gaps between segments. REQUIRES the climb window in no_idle."""
    t = t0
    for (x, y) in points:
        b = film._figs[p]
        d = math.hypot(x - b["x"], y - b["y"])
        dur = d / speed
        film.js(f'tl.to("#{p}w", {{x: {_n(x)}, y: {_n(y)}, '
                f'duration: {_n(dur)}, ease: "none"}}, {_n(t)});', t + dur)
        t += dur
        film.js(f'tl.to("#{p}w", {{y: {_n(y-6)}, duration: 0.2, '
                f'ease: "power2.out"}}, {_n(t)});', t + 0.2)
        t += 0.2
        b["x"], b["y"] = x, y - 6
    _apply_pose(film, p, "stand", t, dur=0.3)
    _apply_pose(film, p, "look_down", t, dur=0.3)


def defeat_staged(film, p, stages, direction=1):
    """M17 staged defeat (LOOKS-STUDY.md): defeat is a SEQUENCE, not a
    slide. stages = [(t, name), ...] with name in head_drop /
    shoulder_fall / knee_bend (or a raw {joint: deg} dict). The head
    drops first, then the shoulders round, then the spine FOLDS and the
    knees give -- joint-articulated, absolute targets, 0.5/0.55/0.6s
    power2.inOut. direction=+1 folds toward +x, -1 toward -x (fold
    inward, toward the scene center). Each stage lands on a HUD tick."""
    for t, name in stages:
        if isinstance(name, str):
            angles = dict(DEFEAT_STAGES[name])
            dur = _DEFEAT_DURS[name]
        else:
            angles = dict(name)
            dur = 0.55
        for j in ("root_rot", "head", "armL", "armR"):
            if j in angles:
                angles[j] = angles[j] * direction
        _apply_pose(film, p, angles, t, dur=dur, ease="power2.inOut")


def slump_staged(film, p, stages):
    """DEPRECATED -- kept for back-compat. The old (t, dy, rot) diagonal
    slide read as a melting glitch (TALKER3 audit). Now maps each stage
    onto the joint-articulated defeat sequence (head -> shoulders ->
    knees). New code: use defeat_staged()."""
    defeat_staged(film, p,
                  [(t, _DEFEAT_ORDER[min(i, 2)])
                   for i, (t, _dy, _rot) in enumerate(stages)])


def lunge(film, p, t0, dist=35):
    """M12 bark-lunge: 0.2s snap (power3.out), hold 0.1s, rock back 0.3s.
    Bark "<" marks at the apex via fx.flash (author's prop code)."""
    b = film._figs[p]
    x0 = b["x"]
    film.js(f'tl.to("#{p}w", {{x: {_n(x0+dist)}, duration: 0.2, '
            f'ease: "power3.out"}}, {_n(t0)});', t0 + 0.2)
    film.js(f'tl.to("#{p}w", {{x: {_n(x0)}, duration: 0.3, '
            f'ease: "sine.inOut"}}, {_n(t0+0.3)});', t0 + 0.6)


def aim_sway(film, p, target_id, t0, t1, amp=10, period=1.0):
    """M13 aim sway: bounded yoyo sine on the laser-dot prop, +-amp px,
    ~1s period. NEVER releases (the gag) -- no payoff tween on the dot."""
    film.js(f'tl.to("#{target_id}", {{y: {_n(-amp)}, '
            f'duration: {_n(period/4)}, ease: "sine.inOut"}}, {_n(t0)});',
            t0 + period / 4)
    span = t1 - t0 - period / 4
    K = max(0, int(2 * span / period) - 1)
    yoyo_end = t0 + period / 4 + (K + 1) * period / 2.0
    if K >= 0 and span > 0.01:
        film.js(f'tl.to("#{target_id}", {{y: "+={_n(2*amp)}", '
                f'duration: {_n(period/2)}, ease: "sine.inOut", yoyo: true, '
                f'repeat: {K}}}, {_n(t0+period/4)});', yoyo_end)
    film.js(f'tl.to("#{target_id}", {{y: 0, duration: {_n(period/4)}, '
            f'ease: "sine.inOut"}}, {_n(yoyo_end)});',
            yoyo_end + period / 4)


def shoot_cycle(film, p, ball_id, t0, hoop_x, hoop_y):
    """M14 shoot cycle: grab 0.3s -> shoot 0.4s (pose shoot) -> ball arc
    0.6s (x linear; y TWO tweens: up power2.out 0.3s, down power2.in 0.3s
    -- gravity without onUpdate) -> swish+drop 0.3s. The ball prop (no
    baked transform) starts in the figure's hands; the script ticks its
    hud.counter separately."""
    b = film._figs[p]
    H = b["H"]
    bx, by = b["x"] + 0.10 * H, b["y"] - 0.55 * H
    film.js(f'tl.set("#{ball_id}", {{x: {_n(bx)}, y: {_n(by)}, '
            f'opacity: 1}}, {_n(t0)});', t0)
    _apply_pose(film, p, {"armR": 70, "foreR": 110, "armL": 40}, t0, dur=0.3)
    _apply_pose(film, p, "shoot", t0 + 0.3, dur=0.4)
    film.js(f'tl.to("#{ball_id}", {{x: {_n(hoop_x)}, duration: 0.6, '
            f'ease: "none"}}, {_n(t0+0.7)});', t0 + 1.3)
    film.js(f'tl.to("#{ball_id}", {{y: {_n(by-130)}, duration: 0.3, '
            f'ease: "power2.out"}}, {_n(t0+0.7)});', t0 + 1.0)
    film.js(f'tl.to("#{ball_id}", {{y: {_n(hoop_y+10)}, duration: 0.3, '
            f'ease: "power2.in"}}, {_n(t0+1.0)});', t0 + 1.3)
    film.js(f'tl.to("#{ball_id}", {{y: {_n(hoop_y+60)}, duration: 0.3, '
            f'ease: "power2.in"}}, {_n(t0+1.3)});', t0 + 1.6)


def hop(film, p, t0, h=44):
    """Slapstick hop: up 0.28s (power2.out), down 0.5s (bounce.out)."""
    b = film._figs[p]
    y0 = b["y"]
    film.js(f'tl.to("#{p}w", {{y: {_n(y0-h)}, duration: 0.28, '
            f'ease: "power2.out"}}, {_n(t0)});', t0 + 0.28)
    film.js(f'tl.to("#{p}w", {{y: {_n(y0)}, duration: 0.5, '
            f'ease: "bounce.out"}}, {_n(t0+0.28)});', t0 + 0.78)


def fall(film, p, t0, direction=1):
    """Slapstick fall: tip to +-78deg, bounce-settle to +-70deg."""
    b = film._figs[p]
    o = b["org"]["tilt"]
    y0 = b["y"]
    film.js(f'tl.to("#{p}w", {{y: {_n(y0+70)}, duration: 0.45, '
            f'ease: "power2.in"}}, {_n(t0)});', t0 + 0.45)
    film.js(f'tl.to("#{p}tilt", {{rotation: {_n(direction*78)}, '
            f'transformOrigin: "{o}", duration: 0.45, ease: "power2.in"}}, '
            f'{_n(t0)});', t0 + 0.45)
    film.js(f'tl.to("#{p}w", {{y: {_n(y0+52)}, duration: 0.35, '
            f'ease: "bounce.out"}}, {_n(t0+0.45)});', t0 + 0.8)
    film.js(f'tl.to("#{p}tilt", {{rotation: {_n(direction*70)}, '
            f'transformOrigin: "{o}", duration: 0.35, ease: "bounce.out"}}, '
            f'{_n(t0+0.45)});',
            t0 + 0.8)
    b["y"], b["tilt"] = y0 + 52, direction * 70


def move_to(film, p, x, y, t0, dur=0.3, ease="power2.inOut"):
    """Absolute reposition of #p_w."""
    film._figs[p]["x"], film._figs[p]["y"] = x, y
    film.js(f'tl.to("#{p}w", {{x: {_n(x)}, y: {_n(y)}, '
            f'duration: {_n(dur)}, ease: "{ease}"}}, {_n(t0)});', t0 + dur)


# ---------------------------------------------------------------------------
# "signal" variant -- our own figure (see CHARACTER_SPEC.md).
#
# Design: tapered cream/bone figure, deep-indigo outline, egg head (wider
# at the brow, tapered chin -- their head is always a perfect circle).
# Flat fills + baked cel shading bands (no gradients, no live filters).
# Far-side (L) limbs darkened for depth. Grounded with contact shadow +
# reflection, optional halo.
#
# Joint integrity WITHOUT hardware dots (character-rig rig.py engineering,
# v2 correction: dots read as hardware): every segment overlaps past/above
# its pivot with ROUNDED ends; the overlap rotates with the segments and
# the rounded ends merge into continuous flesh at every angle. Elbow/knee
# creases are implied by the child's rounded top edge, never drawn as
# circles.
#
# Same joint contract as "mannequin": identical DOM ids ({p}head,
# {p}armL/R, {p}foreL/R, {p}legL/R, {p}shinL/R, {p}w, {p}tilt, {p}body),
# _pin stabilizers + px transformOrigins, limbs drawn pointing DOWN from
# their pivot (0,0), head content extending UP from the neck. POSE_LIB and
# every motion primitive are reused UNCHANGED.
# ---------------------------------------------------------------------------
_SIGNAL_OUTLINE = "#262A66"   # deep indigo -- never their black

# Proportion tables, all fractions of H (feet (0,0), y-down-negative,
# head top pinned at -0.94H so Film.head_top() stays correct).
_SIGNAL_PROPS = {
    "chunky": {
        # -- head: egg, wider at brow. local y down from the neck pivot.
        "neck_y": -0.68,
        "head_prof": ((-0.260, 0.000), (-0.248, 0.068), (-0.215, 0.112),
                      (-0.170, 0.133), (-0.120, 0.130), (-0.070, 0.115),
                      (-0.025, 0.092), (0.008, 0.058), (0.022, 0.026),
                      (0.030, 0.000)),
        "head_cel": (-0.180, 0.010),          # jaw shade crescent y-span
        "chin_ao": (0.008, 0.058),            # (y, hw) of chin AO band
        "hl_c": (-0.052, -0.188), "hl_r": (0.032, 0.046),
        # -- torso profile (y, half-width), top -> bottom
        "torso_prof": ((-0.660, 0.000), (-0.658, 0.050), (-0.670, 0.075),
                       (-0.672, 0.100), (-0.650, 0.118), (-0.610, 0.112),
                       (-0.565, 0.100), (-0.515, 0.090), (-0.460, 0.076),
                       (-0.410, 0.070), (-0.360, 0.082), (-0.320, 0.096),
                       (-0.285, 0.086), (-0.260, 0.050), (-0.250, 0.000)),
        "flank": (-0.540, -0.360),            # flank shade y-span
        "chin_shadow_y": -0.648,              # contact shadow on torso top
        # -- arms
        "sh_x": 0.075, "sh_y": -0.600,
        "up_len": 0.170, "up_w0": 0.064, "up_w1": 0.056,
        "up_top": -0.040, "up_past": 0.025,
        "fore_len": 0.150, "fore_w0": 0.058, "fore_w1": 0.042,
        "fore_top": -0.028, "fore_bot": 0.150,
        "hand_rx": 0.032, "hand_ry": 0.038, "hand_cy": 0.158,
        # -- legs
        "hip_x": 0.045, "hip_y": -0.295,
        "th_len": 0.160, "th_w0": 0.080, "th_w1": 0.062,
        "th_top": -0.040, "th_past": 0.025,
        "shin_len": 0.140, "shin_w0": 0.064, "shin_w1": 0.050,
        "shin_top": -0.028, "shin_bot": 0.105,
        "foot_heel": -0.035, "foot_toe": 0.075,
        "foot_top": 0.075, "foot_sole": 0.135,
        # -- pins (dominate content at EVERY angle: pivot->child-center
        #    + child-box half-diagonal, so the px origin never drifts)
        "pin_head": 0.30, "pin_arm": 0.52, "pin_fore": 0.24,
        "pin_leg": 0.46, "pin_shin": 0.20,
    },
    "natural": {
        "neck_y": -0.80,
        "head_prof": ((-0.140, 0.000), (-0.132, 0.045), (-0.108, 0.065),
                      (-0.070, 0.072), (-0.030, 0.062), (0.000, 0.040),
                      (0.018, 0.018), (0.030, 0.000)),
        "head_cel": (-0.075, 0.010),
        "chin_ao": (0.000, 0.040),
        "hl_c": (-0.026, -0.092), "hl_r": (0.019, 0.027),
        "torso_prof": ((-0.780, 0.000), (-0.778, 0.045), (-0.790, 0.065),
                       (-0.792, 0.085), (-0.775, 0.100), (-0.740, 0.096),
                       (-0.695, 0.086), (-0.640, 0.076), (-0.580, 0.066),
                       (-0.520, 0.060), (-0.460, 0.068), (-0.410, 0.078),
                       (-0.370, 0.070), (-0.340, 0.042), (-0.328, 0.000)),
        "flank": (-0.660, -0.500),
        "chin_shadow_y": -0.768,
        "sh_x": 0.065, "sh_y": -0.745,
        "up_len": 0.190, "up_w0": 0.058, "up_w1": 0.050,
        "up_top": -0.035, "up_past": 0.025,
        "fore_len": 0.170, "fore_w0": 0.052, "fore_w1": 0.038,
        "fore_top": -0.028, "fore_bot": 0.170,
        "hand_rx": 0.028, "hand_ry": 0.033, "hand_cy": 0.175,
        "hip_x": 0.035, "hip_y": -0.380,
        "th_len": 0.190, "th_w0": 0.068, "th_w1": 0.054,
        "th_top": -0.040, "th_past": 0.025,
        "shin_len": 0.190, "shin_w0": 0.056, "shin_w1": 0.044,
        "shin_top": -0.028, "shin_bot": 0.160,
        "foot_heel": -0.030, "foot_toe": 0.065,
        "foot_top": 0.120, "foot_sole": 0.190,
        "pin_head": 0.17, "pin_arm": 0.57, "pin_fore": 0.26,
        "pin_leg": 0.54, "pin_shin": 0.24,
    },
}


def _sig_spline(pts, subdiv=8):
    """Closed Catmull-Rom spline through pts -> SVG path d. Deterministic."""
    n = len(pts)
    d = ""
    for i in range(n):
        p0, p1 = pts[(i - 1) % n], pts[i]
        p2, p3 = pts[(i + 1) % n], pts[(i + 2) % n]
        for j in range(subdiv):
            t = j / subdiv
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t
                       + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                       + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t
                       + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                       + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            d += ("M" if (i == 0 and j == 0) else "L") + f"{_n(x)} {_n(y)}"
    return d + "Z"


def _sig_mirror(prof):
    """(y, hw) top->bottom profile -> closed (x, y) loop: right side down,
    left side up."""
    right = [(hw, y) for (y, hw) in prof]
    left = [(-hw, y) for (y, hw) in reversed(prof[1:-1])]
    return right + left


def _sig_taper(y0, y1, w0, w1, n=12):
    """Tapered segment path d in bone space (+y down): width w0 at y0 ->
    w1 at y1, semicircle caps both ends."""
    d = "M" + "L".join(
        f"{_n(-(w0 + (w1 - w0) * i / n) / 2)} "
        f"{_n(y0 + (y1 - y0) * i / n)}" for i in range(n + 1))
    r = w1 / 2                                   # bottom cap, bulge +y
    for deg in range(180, -1, -15):
        a = math.radians(deg)
        d += f"L{_n(r * math.cos(a))} {_n(y1 + r * math.sin(a))}"
    d += "L" + "L".join(
        f"{_n((w0 + (w1 - w0) * i / n) / 2)} "
        f"{_n(y0 + (y1 - y0) * i / n)}" for i in range(n, -1, -1))
    r = w0 / 2                                   # top cap, bulge -y
    for deg in range(0, -181, -15):
        a = math.radians(deg)
        d += f"L{_n(r * math.cos(a))} {_n(y0 + r * math.sin(a))}"
    return d + "Z"


def _sig_band(y0, y1, w0, w1, frac=0.32, n=6):
    """Baked cel-shading band hugging the segment's right edge: quad
    between the outer edge and an inset edge (frac of local width)."""
    outer = [((w0 + (w1 - w0) * i / n) / 2, y0 + (y1 - y0) * i / n)
             for i in range(n + 1)]
    inner = [((w0 + (w1 - w0) * i / n) * (0.5 - frac),
              y0 + (y1 - y0) * i / n) for i in range(n + 1)]
    d = "M" + "L".join(f"{_n(x)} {_n(y)}" for x, y in outer)
    d += "L" + "L".join(f"{_n(x)} {_n(y)}" for x, y in reversed(inner))
    return d + "Z"


def _sig_crescent(prof, y0, y1, inset=0.40):
    """Shade crescent from a (y, hw) profile: outer edge -> inset edge,
    over the y-span [y0, y1]."""
    sel = [(y, hw) for (y, hw) in prof if y0 <= y <= y1 and hw > 0]
    outer = [(hw, y) for (y, hw) in sel]
    inner = [(hw * inset, y) for (y, hw) in sel]
    d = "M" + "L".join(f"{_n(x)} {_n(y)}" for x, y in outer)
    d += "L" + "L".join(f"{_n(x)} {_n(y)}" for x, y in reversed(inner))
    return d + "Z"


def _figure_signal(film, p, x, y, H=None, pose="stand", dim=False,
                   glow=None, reflection=True, prop=None):
    """Our figure (CHARACTER_SPEC.md). Same DOM/joint contract as the
    mannequin path in figure(); see the section header above."""
    assert p not in film._figs, f"figure pid {p!r} already used"
    if H is None:
        H = film.layout.figure_H
    if prop is None:
        prop = "chunky"
    if prop not in _SIGNAL_PROPS:
        raise ValueError(
            f"signal prop {prop!r} unknown ('chunky' or 'natural')")
    pr = _SIGNAL_PROPS[prop]
    if glow is None:
        glow = not dim
    if dim:
        BODY, FAR, CEL, FARCEL, HL = ("#9C9178", "#847857", "#6B5E44",
                                      "#5F543C", "#D6D0BE")
    else:
        BODY, FAR, CEL, FARCEL, HL = ("#F4EAD2", "#D5C6A2", "#C6A86F",
                                      "#AE8F5C", "#FFFDF3")
    ow = max(2, round(0.011 * H))          # one outline weight per figure
    OL = _SIGNAL_OUTLINE

    def seg(y0, y1, w0, w1, fill, cel):
        """Tapered limb segment: fill + baked cel band + crisp outline
        (outline drawn last so it stays clean over the band)."""
        d = _sig_taper(y0 * H, y1 * H, w0 * H, w1 * H)
        b = _sig_band(y0 * H, y1 * H, w0 * H, w1 * H)
        return (f'<path d="{d}" fill="{fill}"/>'
                f'<path d="{b}" fill="{cel}"/>'
                f'<path d="{d}" fill="none" stroke="{OL}" '
                f'stroke-width="{ow}" stroke-linejoin="round"/>')

    def edge(d):
        return (f'<path d="{d}" fill="none" stroke="{OL}" '
                f'stroke-width="{ow}" stroke-linejoin="round"/>')

    defs = '<defs>'
    if glow:
        defs += (
            f'<radialGradient id="{p}halo">'
            f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="0.22"/>'
            f'<stop offset="1" stop-color="#FFFFFF" stop-opacity="0"/>'
            f'</radialGradient>')
    if reflection:
        defs += (
            f'<linearGradient id="{p}refg" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="#FFFFFF" stop-opacity="0.9"/>'
            f'<stop offset="0.83" stop-color="#000000" stop-opacity="1"/>'
            f'<stop offset="1" stop-color="#000000" stop-opacity="1"/>'
            f'</linearGradient>'
            f'<mask id="{p}refmask" maskUnits="userSpaceOnUse" '
            f'x="{_n(-0.5*H)}" y="0" width="{_n(H)}" height="{_n(0.6*H)}">'
            f'<rect x="{_n(-0.5*H)}" y="0" width="{_n(H)}" '
            f'height="{_n(0.6*H)}" fill="url(#{p}refg)"/>'
            f'</mask>')
    defs += '</defs>'

    # ---- torso (static; part of #p_body, like the mannequin's) ----
    tprof = pr["torso_prof"]
    td = _sig_spline([(hx * H, hy * H) for (hx, hy) in _sig_mirror(tprof)])
    flank_d = _sig_crescent([(y * H, hw * H) for (y, hw) in tprof],
                            pr["flank"][0] * H, pr["flank"][1] * H,
                            inset=0.36)
    torso = (f'<path d="{td}" fill="{BODY}"/>'
             f'<path d="{flank_d}" fill="{CEL}"/>'
             f'<ellipse cx="0" cy="{_n(pr["chin_shadow_y"] * H)}" '
             f'rx="{_n(0.045 * H)}" ry="{_n(0.011 * H)}" fill="{CEL}"/>'
             + edge(td))

    # ---- head (neck pivot; content extends UP) ----
    hprof = pr["head_prof"]
    hd = _sig_spline([(hx * H, hy * H) for (hx, hy) in _sig_mirror(hprof)])
    hcel = _sig_crescent([(y * H, hw * H) for (y, hw) in hprof],
                         pr["head_cel"][0] * H, pr["head_cel"][1] * H,
                         inset=0.40)
    ao_y, ao_hw = pr["chin_ao"]   # baked chin contact-shadow band
    hcx, hcy = pr["hl_c"][0] * H, pr["hl_c"][1] * H
    hrx, hry = pr["hl_r"][0] * H, pr["hl_r"][1] * H
    head = (f'<path d="{hd}" fill="{BODY}"/>'
            f'<path d="{hcel}" fill="{CEL}"/>'
            f'<ellipse cx="0" cy="{_n(ao_y * H)}" '
            f'rx="{_n(ao_hw * 0.85 * H)}" ry="{_n(0.011 * H)}" '
            f'fill="{CEL}"/>'
            f'<ellipse cx="{_n(hcx)}" cy="{_n(hcy)}" rx="{_n(hrx)}" '
            f'ry="{_n(hry)}" fill="{HL}" opacity="0.9"/>'
            + edge(hd))
    head_g = (f'<g transform="translate(0 {_n(pr["neck_y"] * H)})">'
              f'<g id="{p}head">{_pin(pr["pin_head"] * H)}{head}</g></g>')

    # ---- arms ----
    arms = ""
    for side, sx in (("L", -pr["sh_x"]), ("R", pr["sh_x"])):
        fill = FAR if side == "L" else BODY       # L = far side
        cel = FARCEL if side == "L" else CEL
        sgn = -1 if side == "L" else 1
        up = seg(pr["up_top"], pr["up_len"] + pr["up_past"],
                 pr["up_w0"], pr["up_w1"], fill, cel)
        fore = seg(pr["fore_top"], pr["fore_bot"],
                   pr["fore_w0"], pr["fore_w1"], fill, cel)
        hcy = pr["hand_cy"] * H
        hrx, hry = pr["hand_rx"] * H, pr["hand_ry"] * H
        hand = (f'<ellipse cx="0" cy="{_n(hcy)}" rx="{_n(hrx)}" '
                f'ry="{_n(hry)}" fill="{fill}" stroke="{OL}" '
                f'stroke-width="{ow}"/>')
        # thumb nub on the inner side, drawn over the mitten edge
        tx = -sgn * (hrx + 0.004 * H)
        wedge = (f'<path d="M{_n(tx)} {_n(hcy - 0.018 * H)}'
                 f'L{_n(tx + sgn * 0.026 * H)} {_n(hcy + 0.004 * H)}'
                 f'L{_n(tx)} {_n(hcy + 0.026 * H)}Z" fill="{fill}" '
                 f'stroke="{OL}" stroke-width="{ow}" '
                 f'stroke-linejoin="round"/>')
        arms += (
            f'<g transform="translate({_n(sx * H)} {_n(pr["sh_y"] * H)})">'
            f'<g id="{p}arm{side}">{_pin(pr["pin_arm"] * H)}{up}'
            f'<g transform="translate(0 {_n(pr["up_len"] * H)})">'
            f'<g id="{p}fore{side}">{_pin(pr["pin_fore"] * H)}{fore}'
            f'{hand}{wedge}'
            f'</g></g></g></g>')

    # ---- legs ----
    legs = ""
    for side, sx in (("L", -pr["hip_x"]), ("R", pr["hip_x"])):
        fill = FAR if side == "L" else BODY
        cel = FARCEL if side == "L" else CEL
        th = seg(pr["th_top"], pr["th_len"] + pr["th_past"],
                 pr["th_w0"], pr["th_w1"], fill, cel)
        sh = seg(pr["shin_top"], pr["shin_bot"],
                 pr["shin_w0"], pr["shin_w1"], fill, cel)
        Hl, To = pr["foot_heel"] * H, pr["foot_toe"] * H
        T, S = pr["foot_top"] * H, pr["foot_sole"] * H
        fpts = [(Hl, T), (Hl - 0.008 * H, T + 0.028 * H),
                (Hl - 0.004 * H, S), (Hl + 0.030 * H, S),
                (To - 0.012 * H, S), (To, S - 0.014 * H),
                (To - 0.005 * H, S - 0.030 * H),
                (To - 0.038 * H, T + 0.006 * H),
                ((Hl + To) / 2, T - 0.006 * H), (Hl + 0.010 * H, T)]
        fd = _sig_spline(fpts)
        foot = f'<path d="{fd}" fill="{fill}"/>' + edge(fd)
        legs += (
            f'<g transform="translate({_n(sx * H)} {_n(pr["hip_y"] * H)})">'
            f'<g id="{p}leg{side}">{_pin(pr["pin_leg"] * H)}{th}'
            f'<g transform="translate(0 {_n(pr["th_len"] * H)})">'
            f'<g id="{p}shin{side}">{_pin(pr["pin_shin"] * H)}{sh}{foot}'
            f'</g></g></g></g>')

    inner = (
        f'<ellipse cx="0" cy="{_n(0.03 * H)}" rx="{_n(0.33 * H)}" '
        f'ry="{_n(0.05 * H)}" fill="#000000" opacity="0.5"/>')
    if reflection:
        inner += (
            f'<use href="#{p}body" transform="translate(0 2) scale(1 -0.85)" '
            f'opacity="0.4" mask="url(#{p}refmask)"/>')
    if glow:
        inner += (
            f'<ellipse cx="0" cy="{_n(-0.5 * H)}" rx="{_n(0.30 * H)}" '
            f'ry="{_n(0.55 * H)}" fill="url(#{p}halo)"/>')
    inner += (f'<g id="{p}tilt">{_pin(1.25 * H)}'
              f'<g id="{p}body">{torso}{head_g}{arms}{legs}</g></g>')
    svg = f'{defs}<g id="{p}w">{inner}</g>'

    film._figs[p] = {"x": x, "y": y, "H": H, "tilt": 0.0, "dim": dim,
                     "org": {"tilt": _org(1.25 * H),
                             "head": _org(pr["pin_head"] * H),
                             "armL": _org(pr["pin_arm"] * H),
                             "armR": _org(pr["pin_arm"] * H),
                             "foreL": _org(pr["pin_fore"] * H),
                             "foreR": _org(pr["pin_fore"] * H),
                             "legL": _org(pr["pin_leg"] * H),
                             "legR": _org(pr["pin_leg"] * H),
                             "shinL": _org(pr["pin_shin"] * H),
                             "shinR": _org(pr["pin_shin"] * H)}}
    film.js(f'tl.set("#{p}w", {{x: {_n(x)}, y: {_n(y)}}}, 0);', 0)
    # collision zone: rest-pose body bbox (the register call inflates the
    # top by the 90px min text-head gap). Head top = y - 0.94H by design
    # (both props pin the head top there -- see Film.head_top()).
    film.register_zone(f"{p}-fig", "figure",
                       x - 0.20 * H, y - 0.94 * H,
                       x + 0.20 * H, y + 0.02 * H)
    _apply_pose(film, p, pose, t=0.0, dur=0.0)   # initial pose via tl.set
    return svg
