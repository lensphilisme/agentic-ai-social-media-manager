#!/usr/bin/env python3
"""Example script for the colored-pencil template.

Builds "The Morning Paradox" (16s, 3 beats) -- a GENERIC invented example
topic, not a real video. A new video = copy this file, rewrite the title,
captions + scenes, point it at your words.json, drop your generated
illustrations into assets/, run it.

The illustrations in assets/ are PLACEHOLDERS (paper panels with a label).
Replace them with real generated colored-pencil illustrations before
rendering anything for real -- see README.md for the prompt shape.

Run:  python3 script_example.py
Then: render the generated example_build/index.html with HyperFrames:
  export TMPDIR=$HOME/workspace/motion-reels/.tmp
  cd example_build
  npx hyperframes render -f 30 --format mp4 -c index.html -o out.mp4
Mux the VO with ffmpeg; target -16 LUFS / <=-1.5 dBTP.
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from template import Film

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "example_build")
os.makedirs(OUT, exist_ok=True)

film = Film("The Morning Paradox", 16.0,
            words_json=os.path.join(HERE, "example_words.json"),
            paper_color="#F6EEDC")

# ---------------- captions (whisper word indices) ----------------
# One line per card, verbatim VO words, never wrapped.
film.caption("c1", 0, 5, "We set the alarm for five.")
film.caption("c2", 6, 12, "Then we beg it for five more.")
film.caption("c3", 13, 18, "The morning was ours all along.")

# ---------------- Beat 1: the alarm is set (0.0-5.5) ----------------
# Cutout mode: transparent PNG of the drawing, on the paper.
# Illustration: an alarm clock on a bedside table, sunrise through the
# window behind it -- the promise of the morning, still untouched.
film.scene("s1", "beat1-alarm.png", mode="cutout",
           t_in=0.0, t_out=5.5, kb="in")

# ---------------- Beat 2: the snooze (4.9-10.5) ----------------
# t_in overlaps s1's fade-out by 0.6s = the soft crossfade.
# Illustration: a sleepy face under a blanket, one hand reaching for the
# alarm -- the bargain being made.
film.scene("s2", "beat2-snooze.png", mode="cutout",
           t_in=4.9, t_out=10.5, kb="out")

# ---------------- Beat 3: the morning itself (9.9-15.6) ----------------
# Full-scene mode: a whole scene (room + window + sun), cover-fit.
# Illustration: a person stretching by an open window, morning sun,
# a coffee cup on the sill -- the morning that was waiting.
film.scene("s3", "beat3-morning.png", mode="full",
           t_in=9.9, t_out=15.6, kb="in")
# 15.6-16.0: bare paper hold. The title fades out with s3 (engine).

# ---------------- build ----------------
film.build(os.path.join(OUT, "index.html"))
shutil.copy(os.path.join(HERE, "..", "..", "_shared", "gsap.min.js"), OUT)
shutil.copy(os.path.join(HERE, "Virgil.ttf"), OUT)
for img in ["beat1-alarm.png", "beat2-snooze.png", "beat3-morning.png"]:
    shutil.copy(os.path.join(HERE, "assets", img), OUT)
print("assets copied to", OUT)
