#!/usr/bin/env python3
"""Example script for the big-number template.

Plain-words spec:
    /big-number followers jan-sep 100000

A new video = copy this file, edit the PLAIN line (label, month range,
target) and the monthly DATA list, run it. The engine does the rest:
expo count-up, synced line draw, endpoint pop at the landing.

Motif builders are pure functions returning (svg, js) — compose the svg
strings into your scene, feed the js strings to the film timeline.

Run:
    python3 script_example.py
Render (from example_build/):
    export TMPDIR=$HOME/workspace/motion-reels/.tmp
    npx hyperframes render -f 30 --format mp4 -c index.html -o silent.mp4
Mix the tick track:
    python3 -c "
    import sys; sys.path.insert(0, '.')
    from template import Film
    Film.mix_audio('example_build/sfx_plan.json',
                   'example_build/silent.mp4',
                   'renders/big-number-followers.mp4', 10.0)"
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from template import Film
from motifs import label, giant_numeral, count_up, line_graph

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "example_build")
os.makedirs(OUT, exist_ok=True)

# ---------------- plain-words spec ----------------
# /big-number followers jan-sep 100000
LABEL = "FOLLOWERS"
MONTHS = ["JAN", "SEP"]
TARGET = 100_000
# monthly values (thousands) — must end at TARGET/1000
DATA = [12, 18, 26, 34, 45, 57, 70, 84, 100]
assert DATA[-1] == TARGET // 1000

DUR = 10.0
T_IN = 0.3          # label + "0" appear
T0 = 1.2            # count-up + graph start
COUNT_DUR = 6.0     # -> lands at 7.2, hold to 10.0
T_LAND = T0 + COUNT_DUR

SFX = os.path.expanduser("~/workspace/studio-assets/sfx-kit/sounds")
TICK_WAV = os.path.join(SFX, "interface", "click-hover-soft.wav")
IMPACT_WAV = os.path.join(SFX, "impacts", "impact-light-hard.wav")

film = Film("big-number: followers", DUR)

# ---------------- compose the scene ----------------
# beat 1: label + giant "0" ; beats 2+3: count-up + line graph, synced
s1, j1 = label("a", LABEL, 540, 600, t_in=T_IN)
s2, j2 = giant_numeral("a", TARGET, 540, 1050, t_in=T_IN)
s3, j3, (ex, ey) = line_graph("a", DATA, T0, COUNT_DUR, months=MONTHS)
film.close_scene("s1", s1 + s2 + s3)
film.fade("s1", 0.0, 0.4, 1)
for stmt in j1 + j2 + j3:
    film.js(stmt)

# count-up steps; graph endpoint + dot pop already land at T_LAND
cjs, times, vals = count_up("anum", TARGET, T0, COUNT_DUR, steps=36)
for stmt in cjs:
    film.js(stmt)

# ---------------- optional: subtle tick track (real recordings) -----------
# soft ticks on the final 8 count steps (the decelerating zone), one light
# impact exactly at the landing. Absolute peak calibration: ticks -24 dBFS
# (faint), impact -12 dBFS (felt, not loud).
for t in times[-8:]:
    film.sfx_at(t, TICK_WAV, -24)
film.sfx_at(T_LAND, IMPACT_WAV, -12)
film.write_sfx_plan(os.path.join(OUT, "sfx_plan.json"))

# ---------------- build ----------------
film.build(os.path.join(OUT, "index.html"))
for asset in ("gsap.min.js", "Poppins-Regular.ttf", "Poppins-Bold.ttf"):
    shutil.copy(os.path.join(HERE, "..", "..", "_shared", asset), OUT)
print(f"t_land = {T_LAND:.3f}s  (number, graph endpoint, dot pop, impact)")
print(f"endpoint = ({ex:.0f}, {ey:.0f})")
