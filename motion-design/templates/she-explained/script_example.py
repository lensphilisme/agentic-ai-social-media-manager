#!/usr/bin/env python3
"""Example script for the she.explained template.

Builds "Why can she smell what you can't?" (46s) -- ONE example composition
written FROM the grammar, not the fixed order. A new video = copy this file,
rewrite the captions + scenes with FRESH drawings designed for YOUR topic's
own content (iron rule: motifs are vocabulary, not a sequence). Reusing this
example's exact motif sequence for a different video is a failure, even if
the grammar is correct.

Topic notes: this example's thesis object is a FLOWER (scent source),
escalated 6 times: hook scent -> olfactory bulb -> estrogen wave ->
amygdala trail -> proof -> full-bloom closer. Your video needs its OWN
thesis object (knob, bathtub, spare tyre, tea bag...) with 3+ stagings.

Run:  python3 script_example.py
Then: render example_build/index.html with HyperFrames, mux VO + bed.
"""
import math
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from template import (Film, PINK_CORE, PINK_HALO, BLUE_CORE, BLUE_HALO,
                      GOLD, WHITE, _poly)
import motifs  # noqa: F401  (attaches motif builders to Film)

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "example_build")
os.makedirs(OUT, exist_ok=True)

D = 46.0
film = Film("Why can she smell what you can't?", D,
            words_json=os.path.join(HERE, "example_words.json"),
            assets_dir=HERE, seed=7)

# ---------------- captions (whisper word indices, exactly 1 keyword) ----------------
film.caption("c1", 0, 3, "Why can she smell", keyword="smell")
film.caption("c2", 4, 6, "what you can't?", keyword="can't?")
film.caption("c3", 7, 11, "It's not a better nose,", keyword="nose,")
film.caption("c4", 12, 16, "and it's not a superpower.", keyword="superpower.")
film.caption("c5", 17, 18, "It's wiring.", keyword="wiring.")
film.caption("c6", 19, 21, "Her olfactory bulb,", keyword="bulb,")
film.caption("c7", 22, 27, "the smell center of the brain,", keyword="brain,")
film.caption("c8", 28, 32, "packs 43 % more cells", keyword="cells")
film.caption("c9", 33, 34, "than his.", keyword="his.")
film.caption("c10", 35, 37, "16 million detectors", keyword="detectors")
film.caption("c11", 38, 40, "against his nine.", keyword="nine.")
film.caption("c12", 41, 46, "Then Estrogen tunes the whole instrument,",
             keyword="instrument,")
film.caption("c13", 47, 51, "her sensitivity rising and falling",
             keyword="falling")
film.caption("c14", 52, 54, "with her cycle.", keyword="cycle.")
film.caption("c15", 55, 57, "Smell doesn't travel", keyword="travel")
film.caption("c16", 58, 61, "like the other senses.", keyword="senses.")
film.caption("c17", 62, 67, "It wires straight into her amygdala,",
             keyword="amygdala,")
film.caption("c18", 68, 71, "the brain's memory vault.", keyword="vault.")
film.caption("c19", 72, 75, "That's why one scent", keyword="scent")
film.caption("c20", 76, 80, "can replay a whole year", keyword="year")
film.caption("c21", 81, 84, "in a single breath.", keyword="breath.")
film.caption("c22", 85, 90, "In 2014, researchers counted the cells",
             keyword="cells")
film.caption("c23", 91, 94, "and confirmed the wiring.", keyword="wiring.")
film.caption("c24", 95, 98, "So when she says", keyword="says")
film.caption("c25", 99, 102, "the milk has turned,", keyword="turned,")
film.caption("c26", 103, 104, "believe her.", keyword="her.")
film.caption("c27", 105, 107, "It's not drama.", keyword="drama.")
film.caption("c28", 108, 113, "Her nose just reads the world", keyword="world")
film.caption("c29", 114, 117, "in a higher resolution.",
             keyword="resolution.", hold_until=44.6)  # thesis hold


# ---------------- example-only drawings (FRESH per video -- iron rule) ----------------
def ex_petal_d(cx, cy, rx, ry, rot_deg):
    rot = math.radians(rot_deg)
    pts = []
    for i in range(41):
        t = 2 * math.pi * i / 40
        ex, ey = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + ex * math.cos(rot) - ey * math.sin(rot),
                    cy + ex * math.sin(rot) + ey * math.cos(rot)))
    return _poly(pts) + " Z"


def ex_flower(f, p, bloom=1.0, gold_center=True, stem=True):
    """Neon flower around (0,0): head at origin, stem down to y=200."""
    svg = ""
    if stem:
        svg += f.neon_layers(
            f"{p}stem", "M 0 210 C -16 160, 12 110, 0 40",
            PINK_CORE, PINK_HALO, w=4)
        svg += f.neon_layers(
            f"{p}lf1", "M -4 150 C -50 140, -70 120, -78 96",
            PINK_CORE, PINK_HALO, w=3)
        svg += f.neon_layers(
            f"{p}lf2", "M 2 170 C 48 162, 66 144, 72 120",
            PINK_CORE, PINK_HALO, w=3)
    for i in range(6):
        ang = i * 60 + 30
        a = math.radians(ang)
        pcx, pcy = 58 * bloom * math.cos(a), 58 * bloom * math.sin(a)
        svg += f.neon_layers(
            f"{p}pt{i}", ex_petal_d(pcx, pcy, 30 * bloom, 62 * bloom, ang + 90),
            PINK_CORE, PINK_HALO, w=3)
    core_c = GOLD if gold_center else WHITE
    svg += (f'<circle cx="0" cy="0" r="13" fill="{core_c}"/>'
            f'<circle cx="0" cy="0" r="26" fill="none" stroke="{core_c}" '
            f'stroke-width="3" opacity="0.5"/>')
    return svg


def ex_scent_waves(f, p, t0):
    svg = ""
    for k in range(3):
        y = -150 - k * 44
        d = (f"M -95 {y} C -45 {y-38}, 45 {y-38}, 95 {y}")
        pts = [(-95 + i * 190 / 24, y - 38 * math.sin(math.pi * i / 24))
               for i in range(25)]
        svg += f.neon_draw(f"{p}wv{k}", d, pts, PINK_CORE, PINK_HALO, 3,
                           t0 + k * 0.35, 0.8, tip_r=4)
    return svg


def ex_nose_icon(f, p):
    d = ("M 0 -115 C 40 -88, 55 -48, 36 -16 C 24 4, -4 8, -20 -6 "
         "M 8 -2 C 20 -8, 30 -14, 34 -24")
    return f.neon_layers(f"{p}nicon", d, PINK_CORE, PINK_HALO, w=4)


def ex_scent_trail(f, p, x0, y0, x1, y1, t0, n=8):
    svg = ""
    for k in range(n):
        t = k / (n - 1)
        x = x0 + (x1 - x0) * t
        y = y0 + (y1 - y0) * t - 60 * math.sin(math.pi * t)
        svg += f.glow_dot(x, y, r=4.5, core=WHITE, halo=PINK_HALO,
                          gid=f"{p}tr{k}", op=0)
        f.js('tl.to("#%str%d", {opacity: 0.9, duration: 0.25}, %.2f);'
             % (p, k, t0 + k * 0.14))
        # absolute y: the <g> already carries transform=translate(x y)
        f.js('tl.to("#%str%d", {y: %.1f, duration: 1.1, ease: "sine.inOut", '
             'yoyo: true, repeat: 1}, %.2f);' % (p, k, y - 26,
                                                 t0 + k * 0.14 + 0.25))
    return svg


# ---------------- S1: hook -- duet + flower (paradox in frame 1) ----------------
svg = film.m_her_him_duet("a", t_in=0.1, dim="him", t_dim=1.6)
svg += film.m_thesis_object("a2", ex_flower(film, "a2f", bloom=0.8),
                            540, 1080, t_in=0.3, t_end=4.2,
                            particles=(6, 1.2, 60, 130))
svg += ex_scent_waves(film, "a3", 0.9)
film.close_scene("s1", svg)
film.cut("s1", 0.0, 1)
film.cut("s1", 4.4, 0)

# ---------------- S2: negation -- crossed-out nose ----------------
svg = film.m_negation("b", ex_nose_icon(film, "bn"), 540, 950,
                      t_in=4.6, t_dim=7.6, label="BETTER NOSE", label_y=1300)
film.close_scene("s2", svg)
film.cut("s2", 4.4, 1)
film.cut("s2", 8.6, 0)

# ---------------- S3: olfactory bulb cross-section + 43% badge ----------------
svg = film.m_cross_section("c", 540, 990, 240, t_in=8.8, dur=3.8,
                           detail="bulb", label="OLFACTORY BULB",
                           label_at=9.4)
svg += film.m_stat_badge("c2", 540, 1400, "43% MORE", 9.18)
film.close_scene("s3", svg)
film.cut("s3", 8.6, 1)
film.cut("s3", 13.2, 0)

# ---------------- S4: neuron counts -- pink vs blue dot fields ----------------
svg = film.m_icon_grid("d",
                       [(PINK_CORE, PINK_HALO, 12, "16.2M"),
                        (BLUE_CORE, BLUE_HALO, 7, "9.2M")],
                       t_in=13.4, stagger=0.05)
svg += film.m_gold_label("d3", 380, 700, "HER", 13.8)
svg += film.m_gold_label("d4", 700, 870, "HIM", 14.6)
svg += film.m_stat_badge("d5", 540, 1330, "16M VS 9M", 12.02)
film.close_scene("s4", svg)
film.cut("s4", 13.2, 1)
film.cut("s4", 17.6, 0)

# ---------------- S5: estrogen wave through the flower ----------------
svg = film.m_thesis_object("e", ex_flower(film, "ef", bloom=1.0),
                           540, 1090, t_in=17.8, t_end=22.4, spin=8.0,
                           particles=(5, 19.0, 70, 120))
wpts = [(140 + i * 800 / 60, 1000 + 60 * math.sin(2 * math.pi * i / 15))
        for i in range(61)]
wd = _poly(wpts)
svg += film.neon_draw("ewv", wd, wpts, GOLD, GOLD, 4, 18.6, 1.4, tip_r=5)
svg += film.m_gold_label("e2", 540, 1420, "ESTROGEN", 18.2,
                         leader_to=(540, 1080))
film.close_scene("s5", svg)
film.cut("s5", 17.6, 1)
film.cut("s5", 22.6, 0)

# ---------------- S6: scent trail into the amygdala vault ----------------
svg = film.m_thesis_object("f", ex_flower(film, "ff", bloom=0.7),
                           340, 1180, t_in=22.8, t_end=27.2,
                           particles=(4, 23.5, 50, 100))
amyg = ("M 610 950 C 660 880, 740 880, 790 950 "
        "C 740 1020, 660 1020, 610 950 Z")
svg += film.neon_layers("famg", amyg, PINK_CORE, PINK_HALO, w=4)
svg += ('<circle cx="700" cy="950" r="118" fill="none" stroke="' + GOLD +
        '" stroke-width="3" opacity="0.55"/>')
svg += ex_scent_trail(film, "ftr", 400, 1080, 640, 950, 23.2)
svg += film.m_gold_label("f2", 700, 1130, "AMYGDALA", 23.6)
svg += film.m_gold_label("f3", 700, 1168, "MEMORY VAULT", 24.2, size=17)
film.close_scene("s6", svg)
film.cut("s6", 22.6, 1)
film.cut("s6", 27.4, 0)

# ---------------- S7: one breath -- flower + memory ring ----------------
svg = film.m_thesis_object("g", ex_flower(film, "gf", bloom=1.1),
                           540, 1060, t_in=27.6, t_end=32.0,
                           particles=(8, 28.0, 90, 150))
ring = ""
for k in range(12):
    a = 2 * math.pi * k / 12
    x, y = 540 + 265 * math.cos(a), 1060 + 265 * math.sin(a)
    ring += film.glow_dot(x, y, r=5, core=WHITE, halo=PINK_HALO,
                          gid=f"grg{k}", op=0)
    film.js('tl.to("#grg%d", {opacity: 0.85, duration: 0.3}, %.2f);'
            % (k, 28.2 + k * 0.09))
svg += '<g id="gring">' + ring + '</g>'
film.js('tl.to("#gring", {rotation: 24, duration: 3.6, ease: "none", '
        'svgOrigin: "540 1060"}, 28.4);')
svg += film.m_gold_label("g2", 540, 1420, "ONE BREATH", 28.4)
film.close_scene("s7", svg)
film.cut("s7", 27.4, 1)
film.cut("s7", 32.2, 0)

# ---------------- S8: proof -- 2014 badge ----------------
svg = film.m_thesis_object("h", ex_flower(film, "hf", bloom=0.9),
                           540, 1090, t_in=32.4, t_end=37.4,
                           particles=(4, 33.0, 60, 110))
svg += film.m_stat_badge("h2", 540, 1380, "2014", 30.98)
svg += film.m_gold_label("h3", 540, 1452, "COUNTED CELLS", 31.6, size=17)
film.close_scene("s8", svg)
film.cut("s8", 32.2, 1)
film.cut("s8", 37.6, 0)

# ---------------- S9: closer -- full bloom, thesis hold (variant A) ----------------
svg = film.m_thesis_object("i", ex_flower(film, "if", bloom=1.35),
                           540, 1040, t_in=37.8, t_end=45.6,
                           particles=(10, 38.5, 110, 190))
svg += ('<circle id="irim" cx="540" cy="1040" r="196" fill="none" stroke="'
        + GOLD + '" stroke-width="4" opacity="0"/>')
film.js('tl.to("#irim", {opacity: 0.8, duration: 0.8}, 38.2);')
film.js('tl.to("#irim", {scale: 1.06, duration: 3.4, ease: "sine.inOut", '
        'svgOrigin: "540 1040"}, 38.6);')
film.close_scene("s9", svg)
film.cut("s9", 37.6, 1)
film.cut("s9", 45.9, 0)

# ---------------- build ----------------
film.build(os.path.join(OUT, "index.html"))
for asset in ["gsap.min.js", "Inter-Regular.ttf", "Inter-Bold.ttf"]:
    shutil.copy(os.path.join(HERE, "..", "..", "_shared", asset)
                if asset == "gsap.min.js" else os.path.join(HERE, asset), OUT)
print("assets copied to", OUT)
