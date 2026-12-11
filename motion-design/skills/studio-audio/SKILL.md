---
name: studio-audio
description: "Use when the user asks for 'add music to the video' or says 'sound effects', 'mix the audio', 'voiceover', 'the audio sounds bad', or 'master the audio'."
version: 1.0
license: MIT
---

# Studio Audio

End-to-end audio for reels and short-form video: music bed, voiceover, SFX, mix, and master. Every layer has a lane and a number.

## Related skills

- `motion-reel-design` — sound section; visual beats the audio must lock to.
- `script-studio` — the spoken script that voiceover and captions transcribe.
- `caption-design` — captions inherit word timings from this pipeline.
- `publishing` — platform delivery specs that constrain loudness and peak.
- `video-editing` — cut placement that should land on the tempo map.

## When to use

- The user says "add music to the video", "sound effects", "mix the audio", "voiceover", "the audio sounds bad", or "master the audio".
- Building the audio stack for a new render, or fixing a render whose audio feels off.
- Any deliverable that will be watched with sound on.

## The audio stack

Order of operations: music bed → voiceover → SFX → mix → master. Build in that order; never master a mix you haven't ducked, never mix a track without timings.

## Music bed lanes (pick one per project)

- **CC0 library tracks** — verified CC0 recordings. Cheapest, safest.
- **ElevenLabs compose** — generate a bed when the budget allows.
- **Suno workflow** — generate a bed when speed matters and the license fits the use.
- Never ship a track you can't re-license. A bed you can't re-license is a takedown waiting to happen.

## Voiceover ladder (quality → cost)

1. **Own recording** — record yourself when quality matters most.
2. **ElevenLabs** — climb down when budget or speed matters.
3. **Kokoro af_heart** — next rung down.
4. **edge-tts** — last resort; fast and free.

### Voice processing chain (in order)

1. High-pass filter
2. De-ess
3. Compress
4. EQ
5. Limit

Run them in this order; do not reorder.

## Word timings: the spine

- Everything — cuts, SFX hits, animation beats — positions against **Whisper / faster-whisper word timings**.
- Never eyeball sync. If an event isn't on the timing grid, it isn't placed.
- Word timings are the single source of truth for the whole timeline.
- **Exception — captions-decoupled-from-VO (#143):** the caption track may run as an INDEPENDENT affirmation layer (VO ends at 13.6s, captions continue to 20s+ on their own rhythm). Deliberate, not drift — use only when the captions carry their own message.
- **Mantra-acceleration ramp (#138):** final third runs word density 3–4× faster (130→200+ WPM); caption stack deepens with density; climax on the fastest chant, then 1–2s caption-less music tail. Grid the VO and multiply onset density in the final act.

## Beat mapping with librosa

- Detect kick/bass beats, build a drift curve, shift the visual beat grid to match the **ACTUAL drums**.
- Cuts land on downbeats via a **tempo map** — a measured grid, not a guess.
- If the music drifts (and it will), the grid drifts with it; nothing floats free.

## SFX cue map

- Build the **cue list from the timeline first**, before placing a single sound.
- Cue types and placement (levels relative to VO peak; timing relative to the visual event frame t=0):
  - **Hard cut → impact/cinematic hit. EXACTLY on t=0** (±50ms reads as sloppy; the ear forgives early, never late). −6 to −10 dB. Sound only meaningful cuts (section changes, punch-ins, reveals) — sounding every join turns the mix into a percussion track.
  - **Motion transition (slide/wipe/zoom) → whoosh. Starts 200–400ms BEFORE the cut, peaks ON the cut frame**, tail decays after; whoosh duration ≈ transition length (400–500ms typical). −10 to −12 dB. ≤2 whooshes per 60s film. Never repeat the identical whoosh twice — alternate variants or pitch ±5–10% (round-robin rule; kills listener fatigue).
  - **Pop-in / appear → pop.** On t=0, maybe 1 frame early; attack must be instant. −12 to −15 dB. Only for elements the eye should jump to.
  - **Reveal / title land → 3-layer impact** (see recipe below). Transients aligned to the sample at t=0; texture/debris staggered 1–4 frames LATE. The loudest sound in the film, still −3 to −6 dB under VO. Once per act — reserve the heaviest hit for the main reveal; routine reveals get lighter accents.
  - **Build-up → riser.** Ends EXACTLY ON t=0 with an **abrupt stop** (the stop is the effect), then the impact. 1–2s typical in short-form. Rises −20 dB → ≈−6 dB at the cut. Never under dialogue.
  - **UI click/tap → interface click.** On the frame the button *reacts*. −15 to −18 dB. Rotate 3+ variants.
  - **Ambience bed → ambience/rain/forest.** Starts at the cold open, continuous; **−20 dB or lower** under VO (felt, never heard); duck −4 dB more under VO. One bed per scene + sparse spot emitters every 8–15s at −25 dB.
  - **Silence / stop-down → nothing (or room tone).** 0.5–2s before a big hit: pull music + SFX out, leave VO or dead air. 0–9 stop-downs/min is the pro range. Contrast is what makes the hit big — the single highest-ROI move in sound design.
  - **Logo sting / end card → sting.** On the logo land; ring-out 1–3.5s; fade to true silence at the end.
- **sfx-kit `sync.at` rule**: every SFX is placed at an explicit sync point, never floated.
- **Ear-lead rule** (Barty-Bart/motion-graphics, MIT): SFX land ~10–20ms (2 frames) BEFORE the visual change — ears lead eyes. Whoosh starts 2 frames early, picked to match the move's length; risers END on the next hit (never start on it). In code: `sfx_time = visual_time − 0.066s`.
- **Measure the exported MP4, never the intermediate WAV.** Loudness and sync are verified on the final muxed file — intermediates lie.
- **Restraint (measured, not vibes)**: salient-hit density ≤1.86/s (median 1.25/s in pro refs). If the mix feels "not good", check density first — our Oct 2026 critique diagnosed a real mix at 2.00 hits/s: a density problem, not a quality problem.

### The 3-layer hit recipe (reveal impacts)

Frequency-slot the layers — never stack bass on bass:
1. **Thump** (sub, 40–120 Hz, MONO, no reverb): the gut-punch. From `booms-and-bass/` or a sine sub drop.
2. **Crack** (2–5 kHz transient, high-passed at 100 Hz): the violence. From `impacts/` or `cinematic-hits/`.
3. **Tail** (texture + reverb decay 1–3.5s, stereo wide): the space. Debris/foley air.
One layer owns the transient; soften the attack of the other two so they don't flam. High-pass everything except the thump at 30 Hz. Exactly ONE sub-bass element at a time.

## Real recordings only

- Never synthesize SFX in code.
- Use CC0 libraries; licence-check **every sound AT USE TIME**, not at download time.

## Ducking

- Music bed ducks under voiceover: **attack 80ms, release 350ms, −12 to −18dB reduction**.

## Mix priority

- **voiceover > SFX > music**. Music sits **−12dB** under SFX.
- If the music fights the voiceover, the music is too loud — always.

## Mastering

- **−16 LUFS integrated / true peak ≤ −1.5 dBTP** for social delivery, measured on the **exported MP4** (ffmpeg `ebur128` + `loudnorm`).
- **Stereo, not mono**: stereo music/ambience beds, pan SFX with the on-screen motion, keep the sub layer mono. (A real Oct 2026 critique flagged a fully-mono mix: L/R correlation 1.00 vs pro refs 0.58–0.86.)

## Studio audio toolchain (installed Oct 29, 2026, on this machine)

- Python venv: `~/workspace/.venv-studio/bin/` — use its binaries directly
  (e.g. `~/workspace/.venv-studio/bin/python`). Contains: `yt-dlp` (audio
  download from links), `faster-whisper` (word-level transcription),
  `librosa` (beat tracking), `huggingface_hub`, `earshot` (audio critique).
- `~/.local/bin/soniccraft` — declarative multi-track audio engine
  (timeline YAML → TTS + music + SFX + ducking + mastering).
- `ffmpeg` 8.1.2 (system) — assembly, `loudnorm`, `ebur128`, `adelay`,
  `amix`, `dynaudnorm`.
- SFX library: `~/workspace/studio-assets/sfx-kit/` — 320 CC0 sounds
  (48kHz/24-bit WAV) in 28 categories with `sounds.json` metadata
  (`use_for`, `avoid_for`, tags, `sync.at` placement rule: start the sound
  at the moment minus its sync.at).
- Music bank: `~/workspace/studio-assets/sfx-bank/` — open-source music beds
  by mood (sad, cinematic, tension/dark, ambient, upbeat, classical, tender)
  plus ambience and cinematic SFX, with `catalogue.json` (id, file, title,
  mood, license, duration_sec, verified). Licenses: Mixkit Free License (no
  attribution needed) and Kevin MacLeod tracks under CC-BY 3.0 — those REQUIRE
  the credit "Music: Kevin MacLeod (incompetech.com)" in CREDITS.txt and the
  video description. Pick beds by mood from the catalogue; never synthesize a
  bed when a real recording fits. (Mixkit preview MP3s occasionally truncate —
  ffprobe-verify before use; see the bank's build_bank.py.)

## SonicCraft

- Recommend as the declarative audio engine where it fits: describe the mix as data (lanes, cues, ducking) and let it render deterministically instead of hand-tuning fades.

## Verification (real earshot — installed, not "earshot-style")

earshot 0.4.0 lives at `~/workspace/.venv-studio/bin/earshot` (models cached). It uses AudioSet/CLAP tags + calibrated measurements — always pair with a headphone pass on the 5 riskiest timestamps.

1. **Ship gate**: `earshot critique <final-mix.wav> --video <render.mp4> --out /tmp/critique-<project>.json` — full critique, never `--fast` for the ship check (`--fast` skips the critical realness/music checks). Target: verdict `close` or better, ≥17/21 metrics in range, 0 critical, salient-hit density ≤1.86/s, ≥45% of visual events with an onset within ±100ms.
2. **SFX pick check**: `earshot match <sound.wav> "a cartoon boing sound effect" --alts "a UI click" "rain falling" --json` — forced-choice `strong`/`plausible` at p>95% before the sound reaches the mix. (`describe` top tags can mislabel — use `match` for decisions.)
3. **Forensic listen**: `earshot describe <mix.wav> --start 27.0 --end 28.0 --json` on the 5 riskiest timestamps.
4. **A/V sync**: `earshot timeline <render.mp4> --cues <cue-list.json> --detail high` — flags visual events with no sound within 100ms; or `earshot sheet` for an annotated PNG.
5. **Numbers**: `earshot measure <export.mp4> --light` — loudness/true peak/envelope.
6. **Custom reference profile** (once we have 5–10 reels the user likes): `earshot profile <refs...> --out ~/workspace/studio-assets/reference-profile.json`, then critique with `--profile` — the bundled 7 launch films otherwise misjudge our style.

## CREDITS.txt

- Every sound and track credited with its license, written next to the deliverable.

## Licensing gotchas

- "Royalty-free" ≠ CC0.
- Check the license at use time, not download time.
- Keep the license text with the project.
- **Approved CC0 source: BigSoundBank** (bigsoundbank.com — dual CC0 1.0 + WTFPL, verified Oct 2026, not Content-ID registered; a free account can generate a signed per-project license certificate if a distributor asks).
- **FORBIDDEN: BBC Sound Effects** — RemArc licence is non-commercial only.
- **Pixabay SFX** is the recommended gap-filler (free commercial use, no attribution; MP3 only, no indemnification).

## Do

- Cue list first — from the timeline, before placing sounds.
- Real CC0 recordings only.
- Measure LUFS on the export.
- Duck the music under the voiceover.
- Credit everything in CREDITS.txt.

## Do Not

- Synthesize SFX in code.
- Float SFX without sync points.
- Let music fight the voiceover.
- Ship without the 5-timestamp check.

## Verify loop

1. **ebur128 loudness + true peak** on the exported MP4 (−16 LUFS, −1.5 dBTP, true peak under −4 dBFS).
2. **A/B the mix against the cue map** — every cue present and on time.
3. **Headphone pass** on the 5 riskiest timestamps.
4. **CREDITS.txt complete** — every sound and track credited.

## References

- Barty-Bart/motion-graphics (sound-effects skill)
- iart-ai/javascript-animation-skills (soundtrack / tempo map, sync check)
- motion-reel-design (sound section)
