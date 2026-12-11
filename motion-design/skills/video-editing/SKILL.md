---
name: video-editing
description: "Use when the user asks for 'edit this video', 'cut the footage', 'assemble the edit', says 'the pacing feels off', or asks to 'add overlays' to a video. Transcript-first programmatic editing: faster-whisper word timings feed an edl.json edit decision list, FFmpeg executes the cuts. Two-stage assembly (base structure first, polish second), hard cut rules, HTML/CSS overlays composited in FFmpeg, and a review loop that writes lessons back into the project's editing-standards doc."
version: 1.0
license: MIT
---

# Video Editing

## Related skills

- motion-reel-design — kinetic-typography reel builder (pacing and beat structure)
- script-studio — source scripts and voiceover the edit cuts against
- studio-audio — final mix, loudness normalization details
- caption-design — caption styling composited as overlays
- color-grading — the grade chain applied after the edit locks
- vfx-looks — stylistic overlays and looks layered in FINAL assembly
- publishing — delivery specs for the finished render

## When to use

- Assembling footage into a finished edit: cuts, pacing, overlays, grade, mix.
- The user says "edit this video", "cut the footage", "assemble the edit", "the pacing feels off", or "add overlays".
- Any edit with spoken content where word-level timing matters.

## Core rules

### Transcript-first editing

- Run faster-whisper on the audio to get word-level timings.
- Write the edit as **data first**: `edl.json` — the edit decision list holding clips, in/out points, and segment order.
- FFmpeg executes the cuts from `edl.json`. **Edit the data, not the timeline.** Re-cut by changing the JSON, not by re-doing the render.

### Two-stage assembly

1. **BASE assembly** — structure + pacing, rough cuts only. No overlays, no grade, no mix polish.
2. **FINAL assembly** — overlays, grade, mix — only after the base cut's pacing is approved.
- Never polish a broken structure.

### Cut rules

- Cut at phrase ends.
- Keep 0.2–0.3s natural pauses between phrases.
- NEVER touch dramatic pauses — they are the performance.
- Alternate zoom / punch-in per segment for visual rhythm.
- Never cut in the first second of the hook.
- Pace to speech, not music — one change per spoken beat.

### Intent-keyed transitions (tuzhechen2005/opus-video-skills, MIT)

Every transition needs a WHEN, not just a how. Six, each 0.45–0.6s, **never three of one kind in a row**:
- **Zoom-through** — zoom THROUGH the element the eye is currently on (tile → matrix).
- **Iris** — grow the next shot out of something that just lit up (a dot, a node).
- **Push** — same-level topic change; add nothing else.
- **Wipe** — a scan sweep already moving across the screen.
- **Slats** — rhythmic reveal on a bar.
- **Grid** — ending a section on a grid image.
"A is rendered frozen on its last frame, then B live" — in our pipeline: bake scene A's final state as a `tl.set` hold, then run B's entrance tweens. No live capture needed.

### Music-driven edit craft (iart-ai/beat-sync-editing, MIT)

For music-led sections (not speech-led): cut on 2/4/8-beat PHRASES, not every beat; `frames_per_beat = (60/BPM) * fps` with cumulative rounding (never per-step — drift compounds). **J-cut:** next shot's audio starts 4–12 frames early (pulls the viewer forward). **L-cut:** current audio trails 12–24 frames under the next shot (smooths the change). **Match cut:** outgoing/incoming share a shape, position, or motion vector. Speed-ramp INTO a hit with the slowest frame landing ON the beat, then snap back. Pacing arc: Establish (8–16 beats) → Develop (shortening) → Climax (1–2 beats, the drop) → Resolve (one long hold). **The single biggest visual lands on the drop.** Beats are computed in Python from librosa at build time → absolute timeline positions (`tl.addLabel` at phrase boundaries); speed ramps apply to pre-rendered clips via ffmpeg time-remap, never to GSAP capture tweens.

### Overlays

- Build lower-thirds, callouts, and stat cards as HTML/CSS.
- Screenshot them to PNG via headless Chrome.
- Composite the PNGs in FFmpeg.
- Design overlays like web pages, composite like film.

### Grade and loudness

- Grade via the chain: eq → curves → vignette → LUT (see the color-grading skill).
- Run loudnorm on the final mix for consistent loudness delivery.

### Review loop that writes back

- Every review writes its lessons into the project's editing-standards doc.
- The same mistake never ships twice.

## Do / Do Not

**Do:**
- Go transcript-first: word timings → edl.json → FFmpeg cuts.
- Build in two stages: base structure, then final polish.
- Keep natural 0.2–0.3s pauses.
- Write every review's lessons back into the editing-standards doc.

**Do Not:**
- Polish before the structure is sound.
- Cut dramatic pauses.
- Cut inside the hook's first second.
- Ship without the contact-sheet pass.

## Verify loop

- `edl.json` validates (clips, in/out points, order all present).
- Output decodes cleanly — ffprobe check passes.
- 2fps contact sheet reviewed: a director pass over pace, framing, and stillness.
- 3-frame check minimum: hook / mid / end.
- A/V sync check: FAILS the render if a cut misses the beat.
- Layout audit: fails the render if text collides with text or sits on objects.
- Editing-standards doc updated with any new lessons.

## References

- iart-ai/javascript-animation-skills — self-check with teeth, contact sheet
- Barty-Bart/motion-graphics — motion-broll cut rules
- iart-ai/tiktok-video-skills — 3-frame verify loop
