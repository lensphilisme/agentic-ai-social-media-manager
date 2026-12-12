# Kokoro TTS — installed on this VM (CPU, no GPU needed)

Installed Nov 9, 2026, after the user asked whether HunyuanVideo-Avatar,
ClearVoice, Kokoro and Dia could be downloaded for use. Hunyuan and Dia
cannot run here (no GPU). Kokoro can — installed and tested the same day
instead of re-asking.

## What is here

- Virtual env: `~/workspace/kokoro-tts/.venv/` (kokoro-onnx 0.6.1,
  onnxruntime 1.31.1, espeak-ng bundled via espeakng_loader — no apt needed)
- Model: `~/workspace/kokoro-tts/models/kokoro-v1.0.int8.onnx` (114 MB, int8
  — chosen for this VM's tight RAM) + `voices-v1.0.bin` (28 MB)
- Helper: `~/workspace/kokoro-tts/say.py`
- Test output: `~/workspace/kokoro-tts/bear-frog-test.wav` — 4.23 s, 24 kHz,
  voice af_heart: "Bear found one cookie, and Frog was hungry. So Bear
  split it in half." Verified with ffprobe Nov 9, 2026 ~21:36 UTC.

## Use it

```bash
~/workspace/kokoro-tts/.venv/bin/python ~/workspace/kokoro-tts/say.py "Your line here" out.wav af_heart
```

Voices are Kokoro v1.0 voices, e.g. `af_heart`, `af_bella`, `am_adam`,
`bf_emma`. Language is English only (`en-us`).

## Limits (do not work around silently)

- English only — no Kreyol. Kreyol narration still goes through the user's
  own voice / VoiceStudio path, not Kokoro.
- Narration/voiceover only — NOT for the films. Films keep their real clip
  voices (standing rule).
- Speed on this VM: ~16 s wall clock for a 4 s line, most of it model load.
  Batch lines in one process for longer scripts instead of one call per line.

## ClearVoice — NOT installed yet

Checked Nov 9, 2026: the `clearvoice` package needs the full PyTorch stack
(torch + torchaudio + torchvision, ~1 GB) and pins `numpy<2.0`, which
conflicts with this venv's numpy 2.5.4 — it needs its own separate venv and
a model download from ModelScope on first use. That is a bigger, slower
install; do it as its own step when the user wants a noisy recording
cleaned, not bundled silently into this one.
