#!/usr/bin/env python3
"""Example script for the paint-mv template.

"Paper Boats" (24s, 2 chapters, 4 lyric lines) — an ORIGINAL song
(words written for this example; no copyrighted song is used). A new
video = copy this file, rewrite the lyrics + chapter palettes, run it,
render.

The example is SILENT by design: the skill's input is a real song, and
no song is bundled here — the beat grid (BPM 100, first beat 0.0) is the
timeline's skeleton and every cut lands on it, so a real track drops in
without re-timing. See README.md, "What is missing".

Bookend: shot s1 and shot s4 draw the SAME boat on the SAME wash
position — the twist is the color arc: dawn blue in chapter 1,
terracotta in chapter 2. The same frame opens and closes the video.

Run:
    python3 script_example.py
Render (from example_build/):
    export TMPDIR=$HOME/workspace/motion-reels/.tmp
    npx hyperframes render -f 30 --format mp4 -c index.html -o out.mp4
"""
import math
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from template import Film

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "example_build")
os.makedirs(OUT, exist_ok=True)

# ---------------- plain-words spec ----------------
# /paint-mv "Paper Boats" bpm=100 chapters=2 lines=4
TITLE = "Paper Boats"
DUR = 24.0
BPM = 100            # beat = 0.6s; every cut lands on the grid
FIRST_BEAT = 0.0

BOAT = [(540, 600), (540, 1000), (880, 1000), (760, 1150),
        (320, 1150), (200, 1000), (540, 1000)]
RAIN = [(300, 650), (300, 950), (420, 700), (420, 1000),
        (540, 650), (540, 950), (660, 700), (660, 1000),
        (780, 650), (780, 950)]
WAVE = [(140 + i * 40, 880 + 90 * math.sin(i * 0.55))
        for i in range(21)]

film = Film(TITLE, DUR, bpm=BPM, first_beat=FIRST_BEAT, seed=7)

# ---------------- chapter 1: dawn, blue arc (0-12s) ----------------
film.chapter("ch1", paper="#F3E6C8", t_in=0.0, t_out=12.0,
             washes=[(540, 700, 380, 260, "#7A9BB5"),
                     (300, 1300, 300, 200, "#9DB98A")])
film.shot("s1", "We folded paper boats at dawn",
          t0=0.6, t1=6.0, draw=BOAT,
          wash=(540, 800, 300, 200, "#7A9BB5"), keyword="dawn")
film.shot("s2", "and set them on the morning rain",
          t0=6.0, t1=12.0, draw=RAIN,
          wash=(540, 800, 320, 210, "#8AA8A0"), keyword="rain")

# ---------------- brush-wipe into chapter 2 ----------------
film.wipe(12.0)

# ---------------- chapter 2: return, terracotta arc (12-24s) ----------------
# ch2 fades in 11.4-12.0 while ch1 fades out: the chapters crossfade,
# so the wipe at 12.0 never lands on bare paper.
film.chapter("ch2", paper="#EBD8BE", t_in=11.4, t_out=24.0,
             washes=[(540, 700, 380, 260, "#C96F4A"),
                     (780, 1300, 300, 200, "#D9B45B")])
film.shot("s3", "The river took them one by one",
          t0=12.6, t1=18.0, draw=WAVE,
          wash=(540, 850, 340, 200, "#6E7B8A"), keyword="river")
# bookend: the SAME boat, the SAME wash position — warmer water now.
film.shot("s4", "but every boat came back again",
          t0=18.0, t1=24.0, draw=BOAT,
          wash=(540, 800, 300, 200, "#C96F4A"), keyword="again")

# ---------------- build ----------------
film.build(os.path.join(OUT, "index.html"))
for asset in ("gsap.min.js", "Poppins-Regular.ttf", "Poppins-Bold.ttf"):
    shutil.copy(os.path.join(HERE, "..", "..", "_shared", asset), OUT)
print("beats in s1 window:", film.beat_times(0.6, 6.0)[:3], "...")
print("assets copied to", OUT)
