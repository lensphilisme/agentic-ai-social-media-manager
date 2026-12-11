---
name: caption-design
description: "Use when the user asks for 'add captions' or says 'karaoke captions', 'word by word captions', 'burn in subtitles', or 'captions look bad'."
version: 1.0
license: MIT
---

# Caption Design

Burned-in captions for short-form video: karaoke/word-by-word style, matched to the video's type system, proofread before burn-in. 85% of viewers watch muted — captions are the voice for them.

## Related skills

- `typography-design` — type system tokens (font, weight, accent color) the captions inherit.
- `studio-audio` — Whisper word timings originate here; captions consume them.
- `motion-reel-design` — display type the captions must not collide with.
- `video-editing` — burn-in and export steps.
- `publishing` — per-platform UI chrome that defines safe zones.

## When to use

- The user says "add captions", "karaoke captions", "word by word captions", "burn in subtitles", or "captions look bad".
- Any deliverable where captions are part of the design, not an accessibility afterthought.

## Karaoke / word-by-word pipeline

- **Whisper word timings → ASS subtitle file → libass burn-in via FFmpeg.** One pipeline, no manual timing.
- Word timings are the source of truth; caption events are derived, never hand-placed.

## Active-word styling

- The currently spoken word is **tinted in the accent color + slightly enlarged**.
- Past words dim to the base color.
- The eye follows the voice — styling carries the attention, not decoration.

## Style-from-screenshot matching

- Captions inherit the video's type system: **same font, weight, and accent color** as the tokens file (`typography-design`).
- Captions are design, not an afterthought. If they don't match the video's type, they look pasted on.

## Custom dictionary for proper nouns

- Feed Whisper a `dictionary.txt` vocabulary list (names, brands, product terms) so proper nouns transcribe correctly the first time.

## Proofread pass

- Whisper hallucinates. **Read every caption against the audio before burn-in.**
- Fix proper nouns, numbers, and homophones — the three places it fails most.

## Safe-zone placement

- Captions live inside the center safe box, clear of platform UI: **top ~120px, bottom ~320px on 9:16**.
- Never let captions collide with on-screen display type — offset or restyle when they share a beat.

## Per-platform caption specs

- TikTok / Reels / Shorts each get **positioned and sized for their UI chrome**.
- **One caption file per platform** when the safe zones differ.

## Caption density

- Keep pace with speech. If words flash faster than readable, **simplify the caption text** — captions may condense the spoken line. Readability beats verbatim.

## Do

- Word timings as the source of truth.
- Match the type system (font, weight, accent color).
- Proofread against the audio.
- Dictionary for proper nouns.

## Do Not

- Ship unproofed Whisper output.
- Place captions under platform UI.
- Let captions fight display type.

## Verify loop

1. Watch the captioned export at **full speed** — every word highlights in sync, no word lingers past its spoken end.
2. Proper nouns spelled right.
3. No collisions with display type or UI zones.

## References

- iart-ai/tiktok-video-skills (85%-muted viewing, caption behavior)
- typography-design (type system tokens)
