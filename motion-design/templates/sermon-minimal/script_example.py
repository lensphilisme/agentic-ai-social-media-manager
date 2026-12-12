#!/usr/bin/env python3
"""Example script for the sermon-minimal template.

Reproduces "The Law of Compounding" (39s). A new video = copy this file,
rewrite the captions + scenes, point it at your words.json, run it.

Run:  python3 script_example.py
Then: render the generated example_build/index.html with HyperFrames.
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from template import Film
import motifs  # noqa: F401  (attaches motif builders to Film)

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "example_build")
os.makedirs(OUT, exist_ok=True)

film = Film("The Law of Compounding", 39.0,
            words_json=os.path.join(HERE, "example_words.json"),
            assets_dir=os.path.join(HERE, "..", "..", "_shared"),
            seed=7)

# ---------------- captions (whisper word indices, keywords) ----------------
film.caption("c1a", 0, 4, "Look closely at anything great,")
film.caption("c1b", 5, 13, "and you will find a hidden law underneath it.",
             keywords=["hidden", "law"])
film.caption("c2", 14, 18, "Small things, repeated, become unstoppable.",
             keywords=["unstoppable."])
film.caption("c3", 19, 24, "This is the law of compounding.",
             keywords=["compounding."])
film.caption("c4", 25, 32, "One percent better every day sounds like nothing.")
film.caption("c4b", 33, 43,
             "Run it for a year, and one percent becomes thirty-seven times.",
             keywords=["thirty-seven", "times."])
film.caption("c5", 44, 48, "Here's why most people quit.")
film.caption("c6", 49, 59,
             "For months, the effort is real, and the results are invisible.",
             keywords=["invisible."])
film.caption("c7", 60, 65, "But the curve was always exponential.",
             keywords=["exponential."])
film.caption("c8", 66, 69, "They did not fail.")
film.caption("c9", 70, 74, "They stopped before it bent.",
             keywords=["bent."])
film.caption("c10", 75, 86,
             "So do not chase the harvest, tend the field, every single day,",
             keywords=["harvest,", "field,"])
film.caption("c11", 87, 93, "and let the compounding do the rest.",
             keywords=["compounding"])

# ---------------- S1: dots -> grid ----------------
svg = film.m_dots_grid("a", n=24, t_fade=0.3, t_grid=3.0,
                       label="COMPOUNDING", label_at=4.15)
film.close_scene("s1", svg)
film.fade("s1", 0.0, 0.4, 1)
film.fade("s1", 4.9, 5.3, 0)

# ---------------- S2: gold dot + circle ----------------
svg = film.m_circle("b", t_dot=5.3, t_draw=5.8, dur=1.8,
                    label="THE LAW OF COMPOUNDING", label_at=7.8)
film.close_scene("s2", svg)
film.fade("s2", 5.1, 5.5, 1)
film.fade("s2", 10.2, 10.6, 0)

# ---------------- S3: bars ----------------
svg = film.m_bars("c", heights=[60, 80, 100, 120, 145, 170, 200, 235],
                  t_base=10.8, t0=11.2, label="1% DAILY", label_at=11.5)
film.close_scene("s3", svg)
film.fade("s3", 10.6, 11.0, 1)
film.fade("s3", 13.8, 14.4, 0)   # crossfade into s4

# ---------------- S4: node tree ----------------
levels = [[(300, 960)],
          [(520, 860), (520, 1060)],
          [(740, 760), (740, 910), (740, 1010), (740, 1160)],
          [(960, 700), (960, 800), (960, 900), (960, 980),
           (960, 1040), (960, 1120), (960, 1200), (960, 1280)]]
svg = film.m_tree("d", levels, t0=14.2, label="MULTIPLICATION",
                  label_at=16.3, label_pos=(540, 600))
film.close_scene("s4", svg)
film.fade("s4", 13.8, 14.4, 1)
film.fade("s4", 17.5, 17.9, 0)

# ---------------- S5: staircase -> flat line ----------------
svg, segs, lands = film.m_staircase("e", t0=18.3)
for s in segs:
    film.js(f'tl.to("#{s}", {{opacity: 0, duration: 0.35}}, 20.6);')
for ld in lands:
    film.js(f'tl.to("#{ld}", {{opacity: 0, duration: 0.35}}, 20.6);')
svg += '<g id="eflat" opacity="0">' + film.m_flatline("e2", t0=21.0) + '</g>'
film.js('tl.to("#eflat", {opacity: 1, duration: 0.01}, 20.6);')
film.close_scene("s5", svg)
film.fade("s5", 17.9, 18.3, 1)
film.fade("s5", 23.5, 23.9, 0)

# ---------------- S6: exponential curve ----------------
svg = film.m_exp_curve("f", t0=24.5, dur=2.4, label="EXPONENTIAL",
                       label_at=27.2)
film.close_scene("s6", svg)
film.fade("s6", 23.9, 24.3, 1)
film.fade("s6", 29.3, 29.7, 0)

# ---------------- S7: scatter -> order ----------------
svg = film.m_scatter_order("g", t_fade=29.9, t_dock=31.6,
                           label="THE HARVEST", label_at=34.2)
film.close_scene("s7", svg)
film.fade("s7", 29.7, 30.1, 1)
film.fade("s7", 38.0, 39.0, 0)

# ---------------- build ----------------
film.build(os.path.join(OUT, "index.html"))
for asset in ["gsap.min.js", "Poppins-Regular.ttf", "Poppins-Bold.ttf"]:
    shutil.copy(os.path.join(HERE, "..", "..", "_shared", asset), OUT)
print("assets copied to", OUT)
