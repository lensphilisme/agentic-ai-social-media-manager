# raw_footage_topic_video — reusable video template

A standalone template for **comparison videos built from real raw
footage** — NOT a HyperFrames comp. There is no template to animate;
there is a pipeline to run honestly: source each side separately,
watch and match the moments, cut with ffmpeg, assemble in a fixed
layout, verify the finished cut. Proven by the example: "A street,
120 years apart" — Market Street 1906 vs a busy road in Dhaka today
(12s, 3 matched pairs, `script_example.py` with `REAL_SOURCES_DIR`).

## The method (the whole style in one paragraph)

1. **Source each side separately.** Search for raw footage for one
   subject at a time; never search for a finished video on the topic
   itself. Choose long-form raw footage with no commentary and no
   edit (uncut free-roam or gameplay) over a short clip or highlight
   reel. Record the source for each side before downloading anything
   — title and link — so the delivery can name its raw sources.
2. **Reject finished edits.** Any source that is already a comparison,
   a review, a ranking or a finished edit on the topic is rejected,
   even when it looks like a shortcut.
3. **Watch and match.** Watch the raw footage before cutting anything
   and pick the moments that match across the sides — the same kind of
   moment on each side (same kind of street, water, skyline, terrain
   or beach), kept in the same order on both sides. Note start/end
   times per side before building. Keep only moments actually watched
   and describable; drop a pair when one side has no true match.
4. **Build from the clips.** Cut the matched moments with ffmpeg and
   assemble in a fixed layout for the whole video — one subject left,
   one right, each side labeled on screen. Choose ONE audio track for
   the finished video and name that choice; never mix audio from both
   sides. Base cut first; overlays, grade and mix only after the
   matched pairs are set.
5. **Verify the finished cut.** Check the file decodes cleanly; pull
   frames from the start, middle and end to confirm labels and sides
   are correct. Confirm every clip came from the recorded raw sources
   and no segment came from a finished video on the topic. Deliver
   with the raw sources named and the matched pairs listed.

## The iron rule: the EDL is the video

The edit decision list (`REAL_EDL` in `script_example.py`) IS the
template's content — sources, timestamps, moments. Every new video
gets a fresh EDL from freshly watched footage. Reusing the example's
EDL for different footage is a failure, even if the pipeline is
correct.

## Making a new video (5 steps)

1. **Source:** one subject at a time, raw + uncut + no commentary.
   Record title + link + license for each side first. (Download with
   yt-dlp for YouTube sources — `--no-check-certificate` when the
   download otherwise fails certificate verification on this machine;
   direct download for Wikimedia Commons etc.)
2. **Watch:** pull frames across each source; write down the moments
   that match, with start/end times per side. Drop unmatched pairs.
3. **Copy `script_example.py`** → `script_myvideo.py`; set the
   sources (with licenses), the EDL, the side labels, the ONE audio
   track (a continuous stretch from one side, a licensed track, or a
   generated bed — named in the delivery, pre-normalized to −16 LUFS).
4. **Run it.** It ingests (ffprobe-validates), checks the EDL, cuts,
   assembles, verifies (decode + start/middle/end frames), and writes
   the review page (`example_build/index.html`) embedding the
   comparison with its sources and pairs.
5. **Review the cut** against the EDL — labels, sides, moments — then
   deliver with sources + pairs listed. (A per-video waiver of the
   frame check is possible for that video only, with a basic sanity
   check instead; a waiver never changes this rule.)

## Engine (`template.py`)

| Function | What it does |
|---|---|
| `ingest(path, label, title, url, license)` | ffprobe-validates a raw source; records it before any cut |
| `check_edl(a, b, edl)` | Same duration both sides per pair, in-range, one moment each |
| `assemble(a, b, edl, out_mp4, audio, audio_label, font, title)` | Trims + fixed left/right layout + labels + one audio track |
| `verify(out_mp4, times)` | Decode check + start/middle/end frames |
| `write_review_html(a, b, edl, out_html, ...)` | Review page: video + sources + pairs |

- **Layout (1080×1920):** title header, one 540×960 panel per side
  (center-cropped portrait slice of the source), pair-moment caption
  below the panels, source credits at the bottom. The left/right
  split is the skill's fixed layout, adapted to vertical — the panels
  are portrait slices because the delivery is a 9:16 reel.
- **Encode:** H.264, CRF 18, 30 fps. Audio pre-normalized to −16 LUFS.
- **Pair with video-editing** for cut, pacing, overlays and loudness
  once sourcing and matching are done — this template owns sourcing,
  matching and assembly, not the finish.

## What transfers from the skill — and what does not

Everything transfers: the method is the template. The one adaptation
is the layout (above): the skill was written for landscape, and the
delivery here is vertical — left/right becomes two portrait panels
instead of two landscape halves, and the caption/credits move to the
bands above and below. The fixed-layout rule itself is unchanged.

## What is missing (honest gaps)

- **No footage is bundled.** Raw sources are hundreds of megabytes
  and license-attributed per video, so they live outside the vendored
  tree (see the proof dir for this example's sources). The shipped
  example builds offline on **synthetic stand-in clips** — the
  pipeline is real, the moments are not. A real video always starts
  from freshly sourced, freshly watched footage.
- **No HyperFrames comp.** Deliberately: a footage-assembly method
  has no GSAP timeline, no word timings, no karaoke. `template.py`
  is an ffmpeg pipeline, and `example_build/index.html` is a review
  page (the module's build path requires an index.html), not a comp.
  The template's `kind` in the inventory is still "template" — it
  has a runnable example — but its proof is the assembled MP4, not a
  HyperFrames render.
- **Grade + mix are a second pass.** This template does the base cut
  + labels. Color grade, overlays beyond labels, and the final mix
  happen on the assembled output (video-editing skill), not here.

## Files

- `template.py` — the engine (ingest, EDL check, assemble, verify,
  review page)
- `script_example.py` — complete example (real EDL under
  `REAL_SOURCES_DIR`, synthetic stand-ins by default)
- `example_build/` — generated `comparison.mp4` + `index.html`
  (review page) + verify frames
- `../../_shared/` — Poppins Bold (drawtext font)
