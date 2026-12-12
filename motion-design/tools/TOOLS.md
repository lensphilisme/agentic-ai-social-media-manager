# The toolchain — what actually runs the motion-design engine

The engine zip (templates + skills + HyperFrames scaffold) is only the code.
These are the programs the code drives, at the exact versions the studio runs
(verified live Dec 1, 2026). `setup.sh` rebuilds all of it; this file is the map.

| Tool | Version | Job in the pipeline | How the studio calls it |
|---|---|---|---|
| **ffmpeg** | 8.1.2 | Everything audio/video: clipping raw footage, muxing, frame pulls for QC, loudness mastering | Two-pass loudnorm to **−16 LUFS / ≤ −1.5 dBTP** (see `loudnorm.sh`). Never `-shortest` — use `-t` + apad/atrim. AAC muxing can add ~3 dB true peak: always re-measure the final file. |
| **faster-whisper** | 1.2.1 (ctranslate2 4.8.4) | Voiceover transcription + **word timings** — the master clock every caption and animation is synced to | `transcribe.py` in this zip: CPU/int8, model `small` (medium for hard lines), `word_timestamps=True`, VAD on. Output `whisper_words.json` feeds the caption/karaoke builders. |
| **yt-dlp** | 2026.10.26 | Pulling source reels and raw footage from YouTube/Instagram | Needs `--no-check-certificate` in this environment (SSL fails without it). For topic videos: long raw no-commentary footage only, never a finished comparison video. |
| **rembg** | 2.0.86 (onnxruntime 1.31.1) | Removing backgrounds from generated images so they animate as cutouts | **Always `new_session("u2net")`.** Plain `remove()` defaults to bria-rmbg (~1 GB) and OOM-kills the machine. Fallback if u2net fails: deterministic luminance keying (luminance ≤28 → alpha 0 + 2px Gaussian feather). |
| **Pillow / numpy** | 13.0.0 / 2.5.4 | Cutout peg-registration (uniform height, feet on one baseline), compositing helpers | Used by the genart pipeline before anything is animated. |
| **HyperFrames** | 0.8.217 (npm) | The render engine itself — HTML+GSAP compositions captured frame-by-frame into MP4 | In the engine zip. `export TMPDIR=<big disk>` first (/tmp is a 512 MB tmpfs here and fills up), then `npx --yes hyperframes@0.8.217 render -f 30 --format mp4 -c index.html -o out.mp4`. Clear `renders/work-*` before re-rendering after HTML edits. |
| **Kokoro TTS** (optional) | kokoro-v1.0 int8 onnx | Narration voice for explainers/cartoons — English only, CPU, never used for films | `kokoro/say.py` in this zip. The model file (~109 MB) is not included; the script expects it in `kokoro/models/`. |

## Not software, but part of the system
- **SFX banks** (~143 MB, not in either zip): `sfx-kit` (320 CC0 sounds) + `sfx-bank` (Mixkit). Real recorded sounds only — synthesized effects are rejected. BBC sounds are forbidden. Ask for them as a separate download if you want them.
- **Voiceover voices for films** came from the original reel audio or the Muse app's TTS (Aria/Helio) — those voices are a Muse platform feature, not a portable program, so they can't be zipped. Kokoro above is the local stand-in for narration.

## The one rule that governs all of it
Whisper (any model) **cannot transcribe Haitian Creole**. For Kreyòl videos the script text is the caption ground truth — verbatim, never invented — and whisper runs with `--language fr` for timings only. For English VO, the transcript is verified against the audio before a single caption is built.
