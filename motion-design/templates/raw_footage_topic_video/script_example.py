#!/usr/bin/env python3
"""Example script for the raw_footage_topic_video template.

Two modes:

REAL (the proof): set REAL_SOURCES_DIR to a directory holding the two
recorded raw sources — market-street-1906.webm (public domain) and
dhaka-busy-road.webm (CC BY-SA 4.0, ROCKY) — and the script builds the
real comparison "A street, 120 years apart" from the watched, matched
EDL below (3 pairs x 4s = 12s). See
motion-template-map-proof/raw_footage_topic_video/PROOF.md for the
watch notes and the source links.

SYNTHETIC (the default, offline): no sources on disk, so the script
generates two short synthetic "raw" clips with ffmpeg and runs the
same pipeline (ingest -> EDL -> cut -> assemble -> verify) on them.
The output is a PIPELINE CHECK, not a real comparison — the review
page says so. This is what the module's example-build path runs: it
must work with no network and no licensed footage (no .mp4 may live
in the vendored tree — see README.md).

One audio track for the finished video, named in the delivery: real
mode uses 12s of continuous Dhaka street ambience (5-17s, normalized
to -16 LUFS); synthetic mode is silent.

Run:
    python3 script_example.py
    REAL_SOURCES_DIR=.../sources python3 script_example.py
Then: open example_build/index.html (review page) and play
example_build/comparison.mp4.
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from template import ingest, assemble, verify, write_review_html

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "example_build")
os.makedirs(OUT, exist_ok=True)
FONT = os.path.join(HERE, "..", "..", "_shared", "Poppins-Bold.ttf")
SOURCES_DIR = os.environ.get("REAL_SOURCES_DIR", "")

# ---------------- the watched, matched EDL (real mode) ----------------
# Pair order is the same on both sides; each side is chronological.
# Watched before cutting (see PROOF.md watch notes). Every timestamp
# below was checked with -ss frame grabs, not the fps contact sheet
# (whose frames are offset by the file's start time):
#   1. The street ahead, full of traffic — Market t=30 (carriages ahead
#      on the tracks), Dhaka t=5 (traffic flowing down the road).
#   2. A big vehicle passes close alongside — Market t=210 (a streetcar
#      passes close on the left), Dhaka t=14 (red double-decker bus
#      passes close on the right).
#   3. Traffic comes straight at the camera — Market t=505 (a carriage
#      comes head-on down the tracks), Dhaka t=45 (cars approach in the
#      near lanes).
REAL_EDL = [
    {"id": 1, "moment": "The street ahead, full of traffic",
     "a": (30.0, 34.0), "b": (5.0, 9.0)},
    {"id": 2, "moment": "A big vehicle passes close alongside",
     "a": (210.0, 214.0), "b": (14.0, 18.0)},
    {"id": 3, "moment": "Traffic comes straight at the camera",
     "a": (505.0, 509.0), "b": (45.0, 49.0)},
]


def _synthetic_clips():
    """Two 12s generated stand-in clips (test patterns, visibly distinct).

    Stand-ins ONLY — labeled as such everywhere. No real moment can be
    matched in a test pattern; the EDL below is the pipeline's shape,
    not a real match.
    """
    a_path = os.path.join(OUT, "synth-a.mp4")
    b_path = os.path.join(OUT, "synth-b.mp4")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
         "-i", "testsrc2=size=640x360:rate=30:duration=12",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", a_path], check=True)
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
         "-i", "testsrc2=size=640x360:rate=30:duration=12",
         "-vf", "hflip,hue=h=90", "-c:v", "libx264", "-pix_fmt",
         "yuv420p", b_path], check=True)
    return a_path, b_path


def main():
    if SOURCES_DIR:
        # ---------------- REAL mode ----------------
        a = ingest(os.path.join(SOURCES_DIR, "market-street-1906.webm"),
                   label="MARKET ST · 1906",
                   title="A Trip Down Market Street (1906), Miles Brothers",
                   url="https://commons.wikimedia.org/wiki/File:A_Trip_Down_Market_Street_(High_Res).webm",
                   license="Public domain")
        b = ingest(os.path.join(SOURCES_DIR, "dhaka-busy-road.webm"),
                   label="DHAKA · TODAY",
                   title="A busy road in Dhaka, by ROCKY",
                   url="https://commons.wikimedia.org/wiki/File:A_busy_road_in_Dhaka.webm",
                   license="CC BY-SA 4.0 (attribution: ROCKY)")
        edl = REAL_EDL
        title = "A STREET, 120 YEARS APART"
        # One audio track: 12s of continuous Dhaka ambience (5-17s),
        # pre-normalized to -16 LUFS by the proof driver.
        audio = os.path.join(SOURCES_DIR, "dhaka-ambience-norm.wav")
        audio_label = ("Dhaka street ambience, 5-17s, one continuous "
                       "track (CC BY-SA 4.0, ROCKY)")
        notes = ("Real footage, watched before cutting. No segment "
                 "comes from a finished video on the topic.")
        assert os.path.isfile(audio), \
            f"missing pre-normalized ambience: {audio}"
    else:
        # ---------------- SYNTHETIC mode ----------------
        a_path, b_path = _synthetic_clips()
        a = ingest(a_path, label="SIDE A · SYNTHETIC",
                   title="Generated test pattern A (ffmpeg testsrc2)",
                   url="", license="Generated — no license needed")
        b = ingest(b_path, label="SIDE B · SYNTHETIC",
                   title="Generated test pattern B (testsrc2, flipped)",
                   url="", license="Generated — no license needed")
        edl = [
            {"id": 1, "moment": "Stand-in pair 1 (no real moment)",
             "a": (0.0, 4.0), "b": (0.0, 4.0)},
            {"id": 2, "moment": "Stand-in pair 2 (no real moment)",
             "a": (4.0, 8.0), "b": (4.0, 8.0)},
            {"id": 3, "moment": "Stand-in pair 3 (no real moment)",
             "a": (8.0, 12.0), "b": (8.0, 12.0)},
        ]
        title = "SYNTHETIC STAND-IN — PIPELINE CHECK"
        audio, audio_label = None, "none (silent stand-in)"
        notes = ("SYNTHETIC STAND-IN: generated test patterns, not real "
                 "footage. The pipeline (ingest -> EDL -> cut -> assemble "
                 "-> verify) is real; the moments are not. Run with "
                 "REAL_SOURCES_DIR set for the real comparison.")

    out_mp4 = os.path.join(OUT, "comparison.mp4")
    assemble(a, b, edl, out_mp4, audio=audio, audio_label=audio_label,
             font=FONT, title=title)
    result = verify(out_mp4)
    write_review_html(a, b, edl, os.path.join(OUT, "index.html"),
                      audio_label=audio_label, notes=notes, title=title)
    print(f"comparison: {result['duration']:.2f}s, "
          f"verify frames: {result['frames']}")
    print("review at", os.path.join(OUT, "index.html"))


if __name__ == "__main__":
    main()
