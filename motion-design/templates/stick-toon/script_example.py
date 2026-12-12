#!/usr/bin/env python3
"""stick-toon example: "Dave vs Monday Morning" (16s, 4 beats).

Beat grid: 120bpm (0.5s beats), scenes change every 4s (8 beats).
Setup -> attempt -> fail -> reaction. Captions carry the joke;
Dave acts it out with expression swaps + physical reactions.

Run from this directory:
    python3 script_example.py
    # -> example_build/index.html, example_build/clicks.wav
Render:
    export TMPDIR=$HOME/workspace/motion-reels/.tmp
    cd example_build && npx hyperframes render -f 30 --format mp4 \
        -c index.html -o ../renders/dave-vs-monday.mp4
Mux the audible beat grid:
    ffmpeg -y -i ../renders/dave-vs-monday.mp4 -i clicks.wav \
        -c:v copy -c:a aac -shortest ../renders/dave-vs-monday-final.mp4
"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import motifs
from motifs import fx_ring, fx_zzz  # noqa: F401  (stacking demo imports)
from template import Film

DUR = 16.0
NIGHT, NIGHT_FLOOR = "#2B3A67", "#1E2A4E"
MORNING, MORNING_FLOOR = "#F7B267", "#E88B4A"
DAY, DAY_FLOOR = "#7BDFF2", "#4FB3D9"

film = Film(title="Dave vs Monday Morning", duration=DUR,
            assets_dir=os.path.join(HERE, "..", "..", "_shared"),
            sprites_dir="assets", seed=7, bpm=120)

# ---------------------------------------------------------------- scenes
film.close_scene("night1",
                 motifs.m_wash(NIGHT, NIGHT_FLOOR, 560, pid="wash1") +
                 motifs.m_moon(880, 280, 70, bg=NIGHT, pid="moon1") +
                 motifs.m_stars(60, 120, 960, 560, n=26, seed=7,
                                pid="stars1") +
                 motifs.m_bed(60, 900, 860, pid="bed1"))
film.fade("night1", 0, 0.4, 1)
film.fade("night1", 3.8, 4.2, 0)

film.close_scene("morning",
                 motifs.m_wash(MORNING, MORNING_FLOOR, 560, pid="wash2") +
                 motifs.m_sun(150, 300, 90, pid="sun1") +
                 motifs.m_ring_lines(885, 515, 95, pid="ring1"))
film.fade("morning", 3.9, 4.3, 1)
film.fade("morning", 7.8, 8.2, 0)

film.close_scene("day",
                 motifs.m_wash(DAY, DAY_FLOOR, 560, pid="wash3"))
film.fade("day", 7.9, 8.3, 1)
film.fade("day", 11.8, 12.2, 0)

film.close_scene("night2",
                 motifs.m_wash(NIGHT, NIGHT_FLOOR, 560, pid="wash4") +
                 motifs.m_moon(880, 280, 70, bg=NIGHT, pid="moon2") +
                 motifs.m_stars(60, 120, 960, 560, n=26, seed=11,
                                pid="stars2") +
                 motifs.m_bed(60, 900, 860, pid="bed2"))
film.fade("night2", 11.9, 12.3, 1)

# ------------------------------------------------------- dave + his props
film.character("dave", x=880, y=1124, h=760, default="sleepy")
# beat 1: already flopped in bed (instant place + flop at t=0)
film.move("dave", 0, 0.01, 880, 1124)
film.flop("dave", 0.01, dur=0.01, direction=-1)

film.prop("alarm", motifs.m_alarm(790, 420, 190, pid="alarm"))
film.prop("mug", motifs.m_mug(760, 1180, 170, pid="mug"))
film.prop("spill", motifs.m_spill(740, 1360, 220, pid="spill"))

# ------------------------------------------------ beat 1: setup (0-4)
film.zzz("z1", 300, 900, 0.6)
film.caption("c1", 0.4, 3.8, "monday. 6am.", punch=("6am.",))

# ------------------------------------------------ beat 2: attempt (4-8)
film.prop_show("alarm", 4.2)
fx_ring(film, "ring1", "alarm", 4.2, dur=1.4)
film.rise("dave", 4.5)
film.move("dave", 4.6, 0.7, 540, 1330)
film.hop("dave", 5.1, height=150)
film.express("dave", "determined", 5.1, pop=True)
film.prop_hide("alarm", 6.4)
film.caption("c2", 4.9, 7.8, "i've got this.", punch=("got", "this"))

# ------------------------------------------------ beat 3: fail (8-12)
film.prop_show("mug", 8.2)
film.prop_show("spill", 8.8)
film.express("dave", "shocked", 8.8, pop=True)
film.shake("dave", 8.9, dur=0.5, amp=26)
film.caption("c3", 9.3, 11.8, "nope.", punch=("nope",))
film.prop_hide("mug", 11.9)
film.prop_hide("spill", 11.9)

# ------------------------------------------------ beat 4: reaction (12-16)
film.move("dave", 12.3, 0.6, 880, 1124)
film.flop("dave", 12.45, dur=0.5, direction=-1)
film.express("dave", "sleepy", 12.6)
film.zzz("z2", 300, 900, 12.9)
film.caption("c4", 13.0, 15.7, "see you never.", punch=("never",))

# ----------------------------------------------------------------- build
outdir = os.path.join(HERE, "example_build")
os.makedirs(outdir, exist_ok=True)
film.build(os.path.join(outdir, "index.html"))
film.render_click_track(os.path.join(outdir, "clicks.wav"), accent_every=8)
for f in ("gsap.min.js", "Poppins-Bold.ttf"):
    shutil.copy(os.path.join(HERE, "..", "..", "_shared", f), outdir)
print("example_build ready:", outdir)
