---
name: ai-presenter
description: "Use when the user asks for 'AI talking head', 'AI presenter', 'make a spokesperson video', 'lip sync the avatar', or 'AI host for this video'."
version: 1.0
license: MIT
---

# AI Presenter

AI talking-head and spokesperson videos: script → narration audio → portrait/performance → lip-synced video → QA → delivery.

## Related skills

- **script-studio** — the script that feeds the narration.
- **studio-audio** — narration recording, mixing, and the final master clock.
- **caption-design** — captions, which the QA pipeline checks against the final audio.
- **video-editing** — delivery of the lip-synced video into the edit timeline.
- **character-3d** — for a stylized/3D host instead of a photoreal presenter.
- **publishing** — final delivery formats and upload.

## When to use

- User wants a human-looking presenter, host, or spokesperson for a video.
- A script needs to be turned into a lip-synced talking-head performance.
- A script changed but the performance is good: re-dub new audio over the existing footage instead of regenerating.

## Core rules

- **Finished narration is the MASTER CLOCK.** Every visual, cut, caption, and overlay is positioned against the FINAL narration audio. This single rule kills lip-sync drift — nothing is timed to a draft read.
- **Provider-neutral pipeline.** Each stage is defined by its inputs and outputs, not by a vendor. Swap providers without rewriting the pipeline:
  1. Script → 2. Narration audio (finished) → 3. Portrait / performance → 4. Lip-synced video → 5. QA → 6. Delivery.
- **fal-lip-sync as the quick path.** Portrait image + audio in, lip-synced video out. Also handles re-dubs: new audio over old footage when the script changes but the performance is good.
- **persona.json — identity persistence.** The character's identity file: face reference, voice reference, wardrobe, style notes. Carry it across every run so the presenter is the same person in every video. Version it.
- **Cost estimate BEFORE paid batches.** Price the batch from the provider's rate card, confirm the total with the user, then run. Never surprise-bill.
- **9-stage QA pipeline — no stage skipped on paid renders:**
  1. Identity check — the presenter matches persona.json.
  2. Lip-sync check — lips match every plosive in the final audio.
  3. Eye-line — gaze direction is correct and consistent.
  4. Hands / artifacts — no warped teeth, melting hands, or uncanny artifacts.
  5. Audio sync — video and audio aligned end to end.
  6. Background stability — no drifting, shimmering, or morphing background.
  7. Caption match — captions match the final narration word for word.
  8. Brand check — wardrobe, style notes, and brand rules respected.
  9. Final watch-through — full-speed pass with sound before shipping.

## Do

- **Rotating-persona VO (#139):** one continuous narration where the speaker's face hard-cuts to a DIFFERENT AI person per VO sentence — the identity swap IS the scene transition (inverse of the host-character anchor). Keep framing, lighting, and caption position constant; only the face changes. Proven: 3 personas + phone demo.

- Lock the narration first; nothing is timed until the narration is final.
- Keep persona.json versioned and referenced on every run.
- Estimate cost before paid runs and confirm the total with the user.
- Run all 9 QA stages on every paid render.

## Do Not

- Time visuals, cuts, or overlays to draft audio.
- Skip QA on paid renders — no exceptions.
- Change the face mid-series; identity must persist across every video.
- Ship uncanny artifacts (warped teeth, melting hands, drifting background).

## Verify loop

Watch the final at full speed with sound: lips match every plosive, identity matches persona.json, background is stable, no artifacts anywhere. QA checklist signed off per render before delivery.

## References

- Pipeline skill — provider-neutral by design; stages are defined by inputs/outputs so vendors can be swapped.
