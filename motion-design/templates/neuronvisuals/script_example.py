#!/usr/bin/env python3
"""REPS -- a fresh example composition for the neuronvisuals engine.

LIFTER does a squat-press rep every 1.0s while a REPS odometer counts.
WAITER idles dimmer, accumulates excuses, and is defeated in stages
(head drops -> shoulders round -> spine folds). Dip; payoff tableau
(press + plate tower vs folded waiter); twist "SHOW UP."; waiter walks
off blurred; closer. Thesis-less (FRAMES.md gate passed). 12.0s.

Layout follows LOOKS-STUDY.md: text lives ONLY in the top band
(y 290-750: labels ~325, ticker 420-750); figures act in the figure
zone (heads below y=380, feet on the floor at y=1440); textured floor
+ reflections + dust carry the fullness. Camera is STATIC per shot --
the dip + re-staged scene B is the cut (the study: cuts, never zooms).

IMPORTANT -- this file is ONE example composition to compose FROM, not
the fixed order. The motif builders demonstrate the GRAMMAR. Every new
video gets fresh visuals designed for its own content (same laws, new
drawings); replaying this exact sequence for a different video is a
failure even if the grammar is correct. See README.md: the iron rule.

Run:  python3 script_example.py        (builds example_build/index.html)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from template import Film
import motifs  # noqa: F401 -- attaches the 8 scene devices as film.m_*
import props   # noqa: F401 -- attaches hammer/rocket/floor builders

SHARED = os.path.abspath(os.path.join(os.path.dirname(__file__),
                                      "..", "..", "_shared"))

# Anatomical angles, positive = tip toward +x; engine negates down-drawn
# limb SVG rotations (sign trap, baked once in figures.py).
SQUAT = {"legL": 55, "legR": 55, "shinL": -50, "shinR": -50,
         "armL": 40, "armR": 40, "foreL": 60, "foreR": 60,
         "root_dy": 0.25, "root_rot": 10}
PRESS = {"legL": 5, "legR": 5, "shinL": 0, "shinR": 0,
         "armL": -165, "armR": 165, "foreL": -170, "foreR": 170,
         "root_dy": -0.03, "root_rot": 0}

BEATS = [1.0, 2.0, 3.0, 4.0, 5.0]          # press completions (ticker rolls here)
EXCUSES = [(0.8, "LATER."), (2.8, "TOMORROW."), (4.8, "MONDAY.")]
FLOOR_Y = 1440


def tower_svg(mc):
    """10 weight plates at x=250 (the LIFTER's side), stacked from the
    floor; top one is the meaning-color accent. Baked visible (payoff
    tableau). Sits clear of the waiter's inward fold (folded head stays
    right of ~440) and left of the divider (540) -- the waiter's side
    has no tower (negation)."""
    out = []
    for i in range(10):
        y = FLOOR_Y - (i + 1) * 32
        if i == 9:
            out.append(f'<rect x="190" y="{y}" width="120" height="28" rx="10" '
                       f'fill="{mc}" stroke="#141414" stroke-width="4"/>')
        else:
            out.append(f'<rect x="190" y="{y}" width="120" height="28" rx="10" '
                       f'fill="#1A1A1A" stroke="#2A2A2A" stroke-width="3"/>')
    return "".join(out)


def barbell_svg(mc):
    """Loaded bar at the lifter's hands (400, ~845). Fades in under the
    dip (no pop: it appears under a scene cut, not mid-shot)."""
    return (
        '<g id="bb" transform="translate(400 845)" opacity="0">'
        '<rect x="-150" y="-6" width="300" height="12" rx="6" fill="#3A3A3A"/>'
        f'<rect x="-140" y="-45" width="24" height="90" rx="8" fill="{mc}" '
        'stroke="#141414" stroke-width="4"/>'
        f'<rect x="116" y="-45" width="24" height="90" rx="8" fill="{mc}" '
        'stroke="#141414" stroke-width="4"/>'
        '<rect x="-112" y="-12" width="10" height="24" rx="4" fill="#555555"/>'
        '<rect x="102" y="-12" width="10" height="24" rx="4" fill="#555555"/>'
        "</g>"
    )


def main():
    f = Film("Reps", 12.0, assets_dir=SHARED, seed=7)
    f.stage()

    # ---------------- scene A: the split duet ----------------
    # Text band: labels ~325 (m_split_duet), ticker unit 470 / digits
    # 484-522 (inside 420-750), excuses 577-741 (inside 290-750).
    # Figure zone: heroes H=518, feet on the floor at y=1440, heads at
    # ~953 -- 300px+ below the lowest text (the study's typical gap).
    svg_a = f.m_split_duet("nv", "LIFTER", "WAITER", layout="vertical", t0=0.0)
    svg_a += f.floor("fla", variant="bokeh", y=FLOOR_Y, seed=7)
    svg_a += f.figure("lf", 270, FLOOR_Y, H=518, pose=SQUAT)
    svg_a += f.figure("wt", 810, FLOOR_Y, H=518, dim=True, pose="stand")
    svg_a += f.fx.dust("dua", 100, 980, 800, 1400, n=30, t0=0.0,
                       dur=6.15, seed=7)
    f.scene("A", svg_a, t0=0.0)

    f.m_ticker("nv", "REPS",
               [(0.5, 0), (1.0, 1), (2.0, 2), (3.0, 3), (4.0, 4), (5.0, 5)],
               270, 470)
    f.m_thought_cascade("wth", 600, 620, EXCUSES, bubble_w=220, max_lines=3,
                        t0=0.7)

    # rep cycle: press completes on each beat, squat anticipates the next.
    # The press FREEZES at apex (0.7s) before the next dip -- action
    # poses read at the frozen frame (LOOKS-STUDY.md).
    for tk in BEATS:
        f.pose("lf", PRESS, tk - 0.4, dur=0.4, ease="power3.out")
        if tk < 5.0:
            f.pose("lf", SQUAT, tk + 0.3, dur=0.3, ease="power2.in")

    # the waiter's defeat, staged on the excuse beats: head drops, then
    # the shoulders round (folds inward, direction=-1). The spine fold
    # lands in scene B.
    f.defeat_staged("wt", [(2.5, "head_drop"), (4.5, "shoulder_fall")],
                    direction=-1)
    f.idle("lf", 0.0, 6.15, phase=0.2)
    f.idle("wt", 0.0, 6.15, phase=0.7)

    # ---------------- dip -> scene B: the payoff (a CUT, not a zoom) ----
    f.dip_to_black(5.9)
    f.hide_scene("A", 6.15)

    svg_b = f.floor("flb", variant="bokeh", y=FLOOR_Y, seed=11)
    svg_b += tower_svg(f.meaning_color)
    svg_b += f.figure("lf2", 400, FLOOR_Y, H=540, pose=PRESS)
    svg_b += barbell_svg(f.meaning_color)
    svg_b += f.fx.smear("wtsm", "wt2w", 10.2, 10.7, 250, 0)
    svg_b += f.figure("wt2", 810, FLOOR_Y, H=518, dim=True, pose="stand")
    svg_b += f.fx.dust("dub", 100, 980, 800, 1400, n=30, t0=6.15,
                       dur=5.85, seed=21)
    f.scene("B", svg_b, t0=6.15)
    f.show_scene("B", 6.15)

    f.js('tl.to("#bb", {opacity: 1, duration: 0.3}, 6.3);', 6.6)
    # defeat completes under the dip: shoulders already rounded in A,
    # the spine fold + knee bend land here, staged 0.55s apart. Folds
    # INWARD (-x, toward the scene's center): the verified read (an
    # outward fold tips the head past the right frame edge). The tower
    # now stands fully on the lifter's side (x=250), so the inward
    # fold never touches the red top plate -- the accent stays clean.
    f.defeat_staged("wt2", [(6.15, "head_drop"), (6.7, "shoulder_fall"),
                            (7.3, "knee_bend")], direction=-1)

    f.idle("lf2", 6.15, 12.0, phase=0.5)
    f.idle("wt2", 6.15, 10.0, phase=0.9)
    f.walk_off("wt2", 10.0, dist=250, direction=1)

    # ---------------- twist + closer ----------------
    # twist defaults to y=560 (top band, below the ticker): it renders
    # ABOVE the tickers (rank-1 gag) and never touches the figure zone.
    f.twist("SHOW UP.", 8.5)

    out = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "example_build", "index.html")
    f.build(out)
    print("built", out)


if __name__ == "__main__":
    main()
