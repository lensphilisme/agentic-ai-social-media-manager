#!/usr/bin/env python3
"""Example script for the product-video template.

Domino Table Club — lobby promo (16s, 4 shots). The product is real:
the screenshots in assets/ are REAL captures of the live lobby at
https://domino-team.vercel.app/ (captured 2026-12-03, viewport
1080x1920 @2x, Playwright) — full-page texture + element cutouts +
layout.json coordinates, per skill rule 1. A new video = re-capture
the product's pages, re-extract the design spec, re-map the shots.

Shot map (one hero per shot, one effect per shot, one technique once):
  s1 hero      0-4s   full-page texture, spotlight -> push in -> float
                      -> return (opening hero action, full 3s+)
  s2 close-up  4-8s   hero-title cutout, side-angle orbit pan
  s3 feature   8-12s  join-title cutout settles, headline lands, HOLD
  s4 lockup   12-16s  DOMINO + "TAB LA AP TANN OU.", hold >= 1s

Run:
    python3 script_example.py
Render (from example_build/):
    export TMPDIR=$HOME/workspace/motion-reels/.tmp
    npx hyperframes render -f 30 --format mp4 -c index.html -o out.mp4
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
# /product-video domino-team.vercel.app lobby 16s shots=4
TITLE = "Domino Table Club — lobby promo"
DUR = 16.0

film = Film(TITLE, DUR)

# s1: opening hero — the whole lobby, one complete action arc.
film.hero("s1", "full-page.png", t0=0.0, t1=4.0,
          title="DOMINO VRE. MOUN VRE.", sub="Tab la ap tann ou.")

# s2: orbit close-up on the money detail — the hero headline cutout.
film.closeup("s2", "cut-hero-title.png", t0=4.0, t1=8.0,
             title="Real dominoes. Real people.")

# s3: feature callout — the join card settles, headline lands, HOLD.
film.feature("s3", "cut-join-title.png", "RANTRE NAN YON TAB",
             t0=8.0, t1=12.0, sub="Yon sèl kòd pou tout tan.")

# s4: outro brand lockup — held, nothing else moves.
film.lockup("s4", "DOMINO", "TAB LA AP TANN OU.", t0=12.0, t1=16.0)

# ---------------- build ----------------
film.build(os.path.join(OUT, "index.html"))
film.write_spec(os.path.join(OUT, "design_spec.json"))
for asset in ("gsap.min.js", "Poppins-Regular.ttf", "Poppins-Bold.ttf"):
    shutil.copy(os.path.join(HERE, "..", "..", "_shared", asset), OUT)
for img in ("full-page.png", "cut-hero-title.png", "cut-join-title.png",
            "cut-create-title.png", "cut-cta-solo.png"):
    shutil.copy(os.path.join(HERE, "assets", img), OUT)
print("assets copied to", OUT)
