# Kokoro TTS microservice

Separate TTS service — own venv, own port (8880), OpenAI-compatible endpoint.
It never enters the main backend's dependencies.

- Model: Kokoro-82M (Apache-2.0), downloaded from Hugging Face on first use (~300 MB).
- Voices: Kokoro voice ids, e.g. `af_heart`, `af_bella`, `am_adam`, `am_michael`, `bf_emma`, `bm_george`.
- CPU mode. Only use voices you have rights to — never clone a real person's voice without consent (voice *cloning* itself lives in OpenVoice, GPU-gated, not here).

## Run

```bash
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
./venv/bin/python -m uvicorn server:app --host 127.0.0.1 --port 8880
```

Then set `KOKORO_BASE_URL=http://127.0.0.1:8880` in the main backend's env.
Without that setting the backend treats Kokoro as disabled
(`GET /integrations/status` shows `kokoro_tts.enabled: false`).

## API

- `GET /health` → `{"ok": true, "loaded": <bool>}`
- `POST /v1/audio/speech` — body `{"model": "kokoro", "input": "...", "voice": "af_heart", "response_format": "wav"}` → WAV audio (24 kHz). Only `wav` is supported.

## Install notes (2026-11-29, this VM)

- First attempt (`pip install kokoro ...` from PyPI) failed with
  `OSError: [Errno 28] No space left on device`, although the home disk had
  135 GB free — the cause was never identified (the 512 MB `/tmp` tmpfs is a
  suspect for pip's build/unpack temp files).
- Retry used the CPU-only torch index (`--index-url https://download.pytorch.org/whl/cpu`)
  with `TMPDIR` on the home disk. The CPU torch resolution failed
  (`ResolutionImpossible`, after a read timeout on `download.pytorch.org`),
  so the fallback install pulls the standard PyPI torch (CUDA bundle, large
  download) — see the wiring final report for the outcome. If it fails again,
  the reliable retry is a pinned CPU torch:
  `./venv/bin/pip install torch==2.9.1+cpu --index-url https://download.pytorch.org/whl/cpu`
  followed by `./venv/bin/pip install -r requirements.txt`.
