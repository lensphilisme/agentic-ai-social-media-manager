#!/usr/bin/env python3
"""Example script for the vox-explainer template.

"Why 28 tiles" (33s, 3 beats) — a documentary explainer on a true,
checkable fact: a double-six domino set has exactly 28 tiles
(1+2+3+4+5+6+7). A new video = copy this file, rewrite the beats,
record/synthesize the VO FIRST, re-transcribe, run it.

VO-first: the narration below was synthesized with the Kokoro service
(voice af_heart), slowed to atempo=0.8 so each beat lands in the
skill's 8-14s spoken window, and transcribed with faster-whisper tiny
— `example_words.json` is Whisper's own timings (word labels
normalized to ground truth where Whisper misheard: "double -6" ->
"double-six", "28" -> "twenty-eight", "1/2/3/7" -> "One/two/three/
seven"). Nothing else was invented: beat boundaries and subtitle
timings come from those word times.

The collage art in this example is CODED paper pieces (torn-paper
shapes, halftone, washi tape) — no generated art is staged. A real
video stages generated collage keyframes as cutouts (see README.md,
"Collage art") via render_motion_template(visuals={...}).

Narrative arc: cold-open hook (b1: the claim) -> context turn (b2:
"go back to the beginning") -> resolution (b3: the hook, reframed).

Run:
    python3 script_example.py
Render (from example_build/):
    export TMPDIR=$HOME/workspace/motion-reels/.tmp
    npx hyperframes render -f 30 --format mp4 -c index.html -o out.mp4
Mux the VO (see motion-template-map-proof/vox-explainer/PROOF.md):
    loudnorm.sh vo_slow.wav vo_norm.wav, then ffmpeg mux to -16 LUFS.
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from template import Film

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "example_build")
os.makedirs(OUT, exist_ok=True)

# ---------------- plain-words spec ----------------
# /vox-explainer "Why 28 tiles" beats=3 vo-first
TITLE = "Why 28 tiles"
DUR = 33.0   # VO ends 30.62s; last ~2.4s are the resolution hold

film = Film(TITLE, DUR,
            words_json=os.path.join(HERE, "example_words.json"),
            assets_dir=os.path.join(HERE, "..", "..", "_shared"),
            accent="#C94F2E")

# ---------------- beat 1: cold-open hook (0-9s) ----------------
# VO words 0-12: "A double-six domino set has exactly twenty-eight
# tiles. Not twenty-seven. Not thirty. Twenty-eight."
film.beat("b1", "EXACTLY 28.", t_in=0.0, t_out=9.0, tape=0)
film.subtitle("s1", 0, 5, "A double-six domino set has exactly")
film.subtitle("s2a", 6, 9, "twenty-eight tiles. Not twenty-seven.",
              keywords=["twenty-eight"])
film.subtitle("s2b", 10, 12, "Not thirty. Twenty-eight.",
              keywords=["Twenty-eight"])

# ---------------- beat 2: context turn (9-18s) ----------------
# VO words 13-36: "To understand why, go back to the beginning. A
# domino is just a pair of numbers, and each number runs from blank
# to six."
film.beat("b2", "A PAIR OF NUMBERS", t_in=9.0, t_out=18.0, tape=1)
film.subtitle("s3", 13, 20, "To understand why, go back to the beginning.")
film.subtitle("s4", 21, 36,
              "A domino is just a pair of numbers, and each number "
              "runs from blank to six.", keywords=["pair"])

# ---------------- beat 3: resolution (18-33s) ----------------
# VO words 37-69: "Count the pairs where the second number never falls
# below the first. One plus two plus three, all the way to seven.
# That is twenty-eight. The set was never designed. It was counted."
film.beat("b3", "IT WAS COUNTED.", t_in=18.0, t_out=33.0, tape=2)
film.subtitle("s5", 37, 48,
              "Count the pairs where the second number never falls "
              "below the first.")
film.subtitle("s6", 49, 58,
              "One plus two plus three, all the way to seven.",
              keywords=["three"])
film.subtitle("s7", 59, 66,
              "That is twenty-eight. The set was never designed.",
              keywords=["twenty-eight"])
film.subtitle("s8", 67, 69, "It was counted.", keywords=["counted"])

# ---------------- build ----------------
film.build(os.path.join(OUT, "index.html"))
for asset in ("gsap.min.js", "Poppins-Regular.ttf", "Poppins-Bold.ttf"):
    shutil.copy(os.path.join(HERE, "..", "..", "_shared", asset), OUT)
print("beats: b1 0-9, b2 9-18, b3 18-33; VO ends 30.62s")
print("assets copied to", OUT)
