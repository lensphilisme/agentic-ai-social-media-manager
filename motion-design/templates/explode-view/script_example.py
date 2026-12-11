#!/usr/bin/env python3
"""Example script for the explode-view template.

"/explode-view brake caliper" — 16s, 5 layers, no VO.
Beat 1: assembled caliper + title / Beat 2: layers separate on the beat /
Beat 2.5: numbered callouts with leader lines / Beat 3: hold /
Beat 4: re-stack bottom-up, one metallic latch click per dock + a deep
metal transient on the final dock.

Run:  python3 script_example.py
Then render example_build/index.html (see README.md) and mux audio:
  ffmpeg -i <render>.mp4 -i example_build/audio.wav -c:v copy -c:a aac \
      -shortest renders/brake-caliper.mp4

A new video = copy this file, swap the part builders (motifs.py) and the
layer table below, keep the choreography calls. See README "defining a new
product's layer stack".
"""
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from template import Film
import motifs

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "example_build")
AUD = os.path.join(HERE, "audio")
os.makedirs(OUT, exist_ok=True)
os.makedirs(AUD, exist_ok=True)
os.makedirs(os.path.join(HERE, "renders"), exist_ok=True)

SHARED = os.path.normpath(os.path.join(HERE, "..", "..", "_shared"))

DUR = 16.0
film = Film("Brake Caliper", DUR, assets_dir=SHARED, seed=7)

# ---------------- layer stack (exploded positions: 70px parked gaps) ------
# num, name, exploded_y, assembled_y, callout side, leader anchor (local)
LAYERS = [
    (1, "CALIPER BODY",      602,  844, "right", ( 170,  10), "body"),
    (2, "PISTON",            791,  902, "left",  (-105,  60), "piston"),
    (3, "DUST SEAL",        1048,  960, "right", ( 108,   0), "seal"),
    (4, "BRAKE PADS",       1175, 1018, "left",  (-213,  10), "pads"),
    (5, "MOUNTING BRACKET", 1355, 1076, "right", ( 215,  10), "bracket"),
]
BUILDERS = {"body": motifs.part_body, "piston": motifs.part_piston,
            "seal": motifs.part_seal, "pads": motifs.part_pads,
            "bracket": motifs.part_bracket}

svg = ""
for num, name, ey, ay, side, anchor, p in LAYERS:
    film.add_layer(num, name, ey, ay, side, anchor, prefix=p)
    svg += film.layer_svg(p, BUILDERS[p](gid=p))
svg += film.axis_line()
for L in film.layers:
    svg += film.callout_svg(L)
svg += film.title_block("BRAKE CALIPER", "EXPLODED VIEW · 5 COMPONENTS")
svg += motifs.flash_rings(cx=540, cy=960, gid="fl")
film.close_scene("s1", svg)

# ---------------- choreography ----------------
film.assemble(cx=540, t=0.0)
film.fade("s1", 0.0, 0.5, 1)
film.show_title(t=0.6)

film.explode(t0=2.5, dur=1.4, stagger=0.09, ease="expo.out")   # Beat 2
film.callouts(t0=4.4, leader_dur=0.5, chip_stagger=0.15)       # Beat 2.5

docks = film.implode(t0=11.2, dur=1.0, stagger=0.06,          # Beat 4
                     ease="expo.inOut")
film.restack_flash(540, 960, t=12.55, fid="fl")
film.fade("s1", 15.6, 16.0, 0)

film.build(os.path.join(OUT, "index.html"))
for asset in ["gsap.min.js", "Poppins-Regular.ttf", "Poppins-Bold.ttf"]:
    shutil.copy(os.path.join(SHARED, asset), OUT)
print("assets copied to", OUT)
print("dock times:", [f"{d:.2f}" for d in docks])

# ---------------- audio: real recordings only ----------------
# sfx-kit is CC0; copies live in audio/ so the template is self-contained.
KIT = os.path.expanduser("~/workspace/studio-assets/sfx-kit/sounds")
SFX = {"latch": "mechanical/mechanical-latch-heavy.wav",
       "whoosh": "whooshes/whoosh-medium-soft.wav",
       "metal": "cinematic-hits/cinematic-metal-big.wav"}
for k, rel in SFX.items():
    shutil.copy(os.path.join(KIT, rel), os.path.join(AUD, f"{k}.wav"))

gains = [0.9, 1.0, 0.9, 1.0, 1.15]   # one latch per dock, bottom-up
fc, maps = [], []
for i, (d, g) in enumerate(zip(docks, gains)):
    ms = int(d * 1000)
    fc.append(f"[{i}:a]adelay={ms}|{ms},volume={g}[l{i}]")
    maps.append(f"[l{i}]")
fc.append(f"[5:a]adelay=2450|2450,volume=0.5[w]")          # explode whoosh
maps.append("[w]")
# final clunk: first 0.18 s of the real metal hit, low in the mix
fc.append("[6:a]atrim=0:0.18,asetpts=PTS-STARTPTS,"
          "adelay=12440|12440,volume=0.4[m]")
maps.append("[m]")
fc.append(f"{''.join(maps)}amix=inputs={len(maps)}:normalize=0,"
          f"apad=whole_dur={DUR},"
          f"loudnorm=I=-16:TP=-1.5:LRA=11[mix]")
cmd = (["ffmpeg", "-y"]
       + [a for i in range(5) for a in ("-i", os.path.join(AUD, "latch.wav"))]
       + ["-i", os.path.join(AUD, "whoosh.wav"),
          "-i", os.path.join(AUD, "metal.wav"),
          "-filter_complex", ";".join(fc),
          "-map", "[mix]", "-ar", "48000",
          os.path.join(OUT, "audio.wav")])
subprocess.run(cmd, check=True, capture_output=True)
print("audio ->", os.path.join(OUT, "audio.wav"), "(target -16 LUFS)")
