#!/usr/bin/env python3
"""Example script for the mindsetvibrations template (v3 vector rebuild).

*** ONE EXAMPLE COMPOSITION - not the fixed order. ***

"THE HAND THAT DRAWS" (24s) - an original vector-diagram piece showing
how the engine's devices combine: pen-drawn wobbly gold circle vs
compass-drawn perfect teal circle (the two-hue argument), a gold
waveform, a tally list, an infinity loop with an orbiting dot, and a
bracket-frame CTA. Karaoke captions (mv1 Poppins 48px, 3-state) hard-cut
on phrase boundaries. Beats hard-cut ~4s; draw velocity is
timeline-fixed (~275 px/s), NOT VO-synced.

See VISUAL_SCRIPT.md (shot-by-shot content justification) and FRAMES.md
(px-precise keyframe contract) - frames are verified against those.

A new video = copy this file, write a FRESH script, design FRESH
diagrams for its own content (motifs are vocabulary, not a sequence),
re-time to its own whisper words.json. Reusing this exact diagram
sequence for a different video is a failure even if the grammar is
correct (see README.md: the iron rule).

Audio: this demo is SILENT. A real build pairs film.karaoke with VO +
whisper words.json (karaoke accepts the same [{"w","s","e"}] format;
word times below are authored stand-ins) and a flat bed at -24 dB
under VO, zero SFX, target -16 LUFS / <=-1.5 dBTP.

Run:  python3 script_example.py
Then: export TMPDIR=~/workspace/motion-reels/.tmp
      npx hyperframes check -c index.html   (0 errors)
      npx hyperframes render -f 30 --format mp4 -c index.html -o silent.mp4
      (clear renders/work-* before re-rendering an edited HTML)
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from template import Film
import motifs  # noqa: F401  (attaches diagram builders to Film)

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "example_build")
os.makedirs(OUT, exist_ok=True)

DUR = 24.0
film = Film("The Hand That Draws", DUR,
            assets_dir=os.path.join(HERE, "assets"),
            engine="vector", seed=7)

# ---------------- b1 0-4: pen draws the wobbly gold circle ----------------
film.scene("b1", 0, 4.0)
film.m_circle("d1", 540, 770, 150, t0=0.1, label="ONE HAND")
film.end_scene()
film.karaoke("k1", [
    ("Nobody", 0.10), ("is", 0.45), ("coming", 0.72), ("to", 1.25),
    ("draw", 1.55), ("it", 1.95), ("for", 2.20), ("you.", 2.55)],
    keywords=["you."], style="mv1", breaks=[[0, 2], [3, 7]], hold=1.0)

# ---------------- b2 4-8: compass draws the perfect teal circle ------------
film.scene("b2", 4.0, 8.0)
film.m_teal_circle("d2", 540, 770, 150, t0=4.2, dur=3.5, label="MACHINE")
film.end_scene()
film.karaoke("k2", [
    ("A", 4.10), ("machine", 4.30), ("draws", 4.75), ("it", 5.15),
    ("perfect.", 5.45), ("Every", 6.15), ("single", 6.55), ("time.", 6.95)],
    keywords=["perfect."], style="mv1", breaks=[[0, 4], [5, 7]], hold=0.6)

# ---------------- b3 8-12: circle holds, waveform draws -------------------
film.scene("b3", 8.0, 12.0)
film.m_circle("d3", 540, 520, 110, t0=8.1)
film.m_waveform("d3w", 185, 895, 800, t0=8.3, dur=2.2)
film.m_label("d3l", "SIGNAL \u2014 UNEVEN", 540, 905, size=20,
             color="#6E6A3C", ls=6, t0=10.5)
film.end_scene()
film.karaoke("k3", [
    ("Perfect", 8.10), ("was", 8.55), ("never", 8.85), ("the", 9.15),
    ("point.", 9.40), ("The", 10.15), ("wobble", 10.45), ("is", 10.85),
    ("the", 11.05), ("proof.", 11.25)],
    keywords=["wobble"], style="mv1", breaks=[[0, 4], [5, 9]], hold=0.4)

# ---------------- b4 12-16: tally list ------------------------------------
film.scene("b4", 12.0, 16.0)
film.m_tally("d4", x_num=170, x0=240, x1=820, x_x=870, y0=735, n=4,
             spacing=88, t0=12.2, header="FOUR LINES \u2014 ONE EACH")
film.end_scene()
film.karaoke("k4", [
    ("Count", 12.10), ("what", 12.45), ("you", 12.75), ("carried.", 13.05),
    ("Every", 13.95), ("line", 14.25), ("earned.", 14.55)],
    keywords=["carried."], style="mv1", breaks=[[0, 3], [4, 6]], hold=0.6)

# ---------------- b5 16-20: infinity loop + orbiting dot -------------------
film.scene("b5", 16.0, 20.0)
film.m_infinity("d5", 540, 800, 400, 170, t0=16.1, dur=2.0,
                orbit_hold=1.8)
film.end_scene()
film.karaoke("k5", [
    ("The", 16.10), ("work", 16.40), ("loops", 16.85), ("back", 17.25),
    ("to", 17.65), ("the", 17.85), ("hand.", 18.10)],
    keywords=["loops"], style="mv1", hold=1.2)

# ---------------- b6 20-24: bracket CTA -----------------------------------
film.scene("b6", 20.0, 24.0)
film.m_bracket_cta("d6", 540, 980, "DRAW", t0=20.1,
                   sub="PT. I \u2014 31 OCT 2026")
film.end_scene()
film.karaoke("k6", [
    ("Comment", 20.30), ("DRAW", 20.80), ("and", 21.30), ("start", 21.60),
    ("today.", 21.95)],
    keywords=["DRAW"], style="mv1", hold=1.5)

# ---------------- build ----------------
film.build(os.path.join(OUT, "index.html"))
for asset in ["gsap.min.js", "Poppins-Regular.ttf", "Poppins-Bold.ttf",
              "ZillaSlab-Bold.ttf", "Caprasimo-Regular.ttf",
              "OpenSans-BoldItalic.ttf"]:
    shutil.copy(os.path.join(HERE, "assets", asset), OUT)
print("assets copied to", OUT)
