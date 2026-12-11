# Deep Dive 01 — The Hormozi Caption Style, Frame by Frame (Reconstructed)

**What this is:** a caption-by-caption / cut-by-cut reconstruction of the Alex Hormozi
short-form style, built from published frame-by-frame breakdowns — NOT from watching a
specific Hormozi video in this pass. No video was watched directly; no timestamps below
refer to a single verified video. Timestamps are a reconstructed 30-second talking-head
clip assembled from the rules in the sources, so a future editor can check a real clip
against them.
**Sources:** Ascynd, "Hormozi Captions: Free Preset + Exact Font & Color"
(ascynd.io/en/blog/hormozi-captions); Choppity, "Free Alex Hormozi Video Editing Style"
(choppity.com/tools/recreate-video-editing-style/alex-hormozi/ — "every frame analysed
below comes from his actual content"); ClipFlame, "How to Make Alex Hormozi Style
Captions"; Creator Autopilot, "Hormozi-Style Captions for Podcast Clips (2026)".
**Date found:** 2026-11-29.

## The style in one paragraph

One person, one camera, dark background, no B-roll. Big ALL-CAPS words snap on in time
with speech — 1–3 words at a time, white with a thick black stroke, exactly one keyword
per beat in yellow. Jump cuts every 1–3 seconds between a medium shot and a tighter
close-up. Punch-ins of 10–20% on emphasis. Zero dead air. The hook is a bold or
contrarian statement in the first frame, captions already on screen.

## Exact spec (1080×1920)

| Element | Value | Source |
|---|---|---|
| Font | Montserrat Black (fallback Anton; older clips TheBoldFont; newer Anton) | Ascynd; Creator Autopilot |
| Case | ALL CAPS | all four |
| Size | 100 px ≈ 12% of frame height (range 80–120 px) | Ascynd |
| Fill | `#FFFFFF` pure white | Ascynd |
| Highlight | `#FFD93D` yellow, one word per beat; green `#39FF14` on money content | Ascynd |
| Stroke | `#000000` pure black, 8–12 px (preset 10 px) | Ascynd |
| Letter spacing | 0 to −2% | Ascynd |
| Words on screen | 1–3 per beat | Ascynd; ClipFlame |
| Per-word display | 200–500 ms | Ascynd |
| Position | Y ≈ 1250 px, ~65% down (60–70% band) | Ascynd |
| Animation | Instant pop-in, optional ≤105% scale. "No bounce, no zoom, no spin, no fade." | Ascynd |
| Choppity variant | Word-by-word pop-in with subtle bounce; active word yellow, previous white; 2–4 words visible | Choppity |

## Reconstructed 30-second timeline (illustrative — check against a real clip)

| Time | Picture | Caption on screen | Sound / edit note |
|---|---|---|---|
| 0:00–0:01 | Medium shot, dark background, face fills ≥60% of frame | First beat: 1–2 words, e.g. "STOP" (keyword yellow) | Hook = bold statement, no greeting, no branding. Captions from frame 1. |
| 0:01–0:03 | Jump cut → tighter close-up | Next 2–3 words snap in word by word | Cut lands on an emphasis word. |
| 0:03–0:06 | Close-up holds | Beats continue, 1 keyword yellow per beat | Speech-driven rhythm; cuts follow emphasis, not a timer. |
| 0:06–0:08 | Punch-in 110–120% on the number/claim | The number word in yellow | Punch-in lasts 1–3 s, then back. |
| 0:08–0:12 | Jump cut → medium shot | New sentence, new beat | Alternating medium/close-up makes each jump read as a second camera. |
| 0:12–0:20 | Medium/close-up alternating every 1–3 s | Word-by-word throughout | No pauses, no fillers — all removed in post (Choppity). |
| 0:20–0:27 | Slow push-in 100% → ~118% across a long explanatory sentence | Keyword per beat, yellow | Push adds energy without a cut. |
| 0:27–0:30 | Close-up, punch-in on the payoff line | Payoff word yellow; caption holds a beat after the line | End on the punchline; short pause lets the caption land. |

## What the breakdowns agree on — and where they differ

- **Agree:** heavy condensed sans, ALL CAPS, white + black stroke, yellow keyword,
  1–3 words, lower-middle placement, fast jump cuts, no dead air.
- **Differ:** Ascynd says no bounce/zoom animation; Choppity's frame analysis reports a
  subtle bounce on the pop-in and 2–4 words visible (vs Ascynd's 1–3). The style has
  changed across editors and years — the font itself shifted (TheBoldFont → Anton).
  The constant is the category, not any single file.
- **Font honesty:** "There is no single official answer, and anyone who tells you
  there is one is guessing" (Ascynd). Do not claim a specific font file is "Hormozi's font".

## Color grade (Choppity frame analysis)

High contrast, warm skin tones against a nearly black background, crushed blacks. The
dark background is doing half the caption work — white/yellow text pops because nothing
behind it competes. Soft key light on the face, minimal fill. This is a lighting/set
choice as much as a grade.

## Why it works (per the sources)

- 92% of mobile video watched with sound off (Verizon Media/Publicis, via Ascynd) —
  captions do the audio's job.
- Word-by-word timing creates a rhythmic pull that holds the eye; one yellow keyword
  per beat tells the viewer which word matters without reading the whole line.
- Jump cuts every 1–3 s eliminate dead space and maintain urgency; subtle zooms add
  visual variety from a single camera angle.

## What to steal for our engine

Template T1 in `docs/CAPTION-MONEYPRINTER-SPEC.md` is this style, parameter for
parameter. The two things most imitations get wrong: highlighting more than one word
per beat, and using a dark-grey stroke instead of pure black (it vanishes after
platform re-compression).

## Limits of this analysis

No Hormozi video was watched frame-by-frame in this pass. The timeline above is a
synthesis of the four breakdowns' rules, not a transcript of a real clip. The
retention figures (92% sound-off, 55.7% impressions, 40% views) are vendor-cited via
Ascynd, not independently verified. A future pass should watch 3–5 real Hormozi clips
and check: words-per-beat distribution, actual highlight rate (is it really exactly
one per beat?), and cut intervals.
