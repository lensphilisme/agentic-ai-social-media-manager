#!/usr/bin/env python3
"""Example script for the mono-line template.

"The Quiet Between Stars" (20s). A new video = copy this file, rewrite the
captions + scenes for your own poetic lines, run it, render.

Run:  python3 script_example.py
Then: render example_build/index.html with HyperFrames, mux the bed.

Captions are declarative (no whisper/VO): each fades in AFTER its scene's
drawing completes.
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

film = Film("the quiet between stars", 20.0,
            assets_dir=os.path.join(HERE, "..", "..", "_shared"),
            seed=11)

# ---------------- S1: a point, then its orbit ----------------
svg = film.m_orbit("a", 540, 780, rx=300, ry=210, t0=1.2, dur=2.0,
                   dot_at=0.3)
film.close_scene("s1", svg)
film.fade("s1", 0.0, 0.4, 1)
film.caption("c1", "everything begins with a point", at=3.2, dur=1.6)
film.fade("s1", 4.6, 5.0, 0)

# ---------------- S2: scattered stars -> constellation ----------------
stars = [(220, 700), (420, 560), (640, 640), (860, 560),
         (780, 880), (560, 980), (330, 920), (540, 800)]
svg = film.m_constellation("b", stars, order=[0, 1, 2, 3, 4, 7, 5, 6],
                           t_stars=5.2, t0=6.6, seg_dur=0.5, overlap=0.18)
film.close_scene("s2", svg)
film.fade("s2", 4.8, 5.2, 1)
film.caption("c2", "distance is only unlit space", at=9.0, dur=1.2)
film.fade("s2", 9.6, 10.0, 0)

# ---------------- S3: a wave crosses the frame ----------------
svg = film.m_wave("c", 140, 940, y=820, amp=90, waves=2.5,
                  t0=10.4, dur=2.4)
film.close_scene("s3", svg)
film.fade("s3", 9.8, 10.2, 1)
film.caption("c3", "even silence has a frequency", at=12.8, dur=1.5)
film.fade("s3", 14.1, 14.5, 0)

# ---------------- S4: sparks converge -> one circle ----------------
svg = film.m_circle("d", 540, 800, r=260, t0=15.8, dur=2.2,
                    converge=(14, (180, 900), (450, 1200), 14.7))
film.close_scene("s4", svg)
film.fade("s4", 14.3, 14.7, 1)
film.caption("c4", "and every circle comes home", at=18.0, dur=1.8)
film.fade("s4", 19.2, 20.0, 0)

# ---------------- build ----------------
film.build(os.path.join(OUT, "index.html"))
for asset in ["gsap.min.js", "Poppins-Regular.ttf", "Poppins-Bold.ttf"]:
    shutil.copy(os.path.join(HERE, "..", "..", "_shared", asset), OUT)
print("assets copied to", OUT)
