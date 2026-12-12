"""Kokoro TTS microservice — OpenAI-compatible /v1/audio/speech, CPU mode.

Separate service (own venv, own port 8880) so the heavy torch dependency
never enters the main backend. Model: Kokoro-82M (Apache-2.0), downloaded
from Hugging Face on first use (~300 MB). Voices are Kokoro voice ids
(e.g. af_heart, af_bella, am_adam, am_michael, bf_emma, bm_george).
Only use voices you have rights to — never clone a real person's voice
without consent (voice *cloning* itself lives in OpenVoice, GPU-gated).

Run:
  python -m venv venv && ./venv/bin/pip install -r requirements.txt
  ./venv/bin/python -m uvicorn server:app --host 127.0.0.1 --port 8880

Then set KOKORO_BASE_URL=http://127.0.0.1:8880 in the main backend.
"""
from __future__ import annotations

import io

import numpy as np
import soundfile as sf
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="Kokoro TTS", version="0.1.0")

_PIPELINE = None


class SpeechRequest(BaseModel):
    model: str = "kokoro"
    input: str = Field(min_length=1, max_length=5000)
    voice: str = "af_heart"
    response_format: str = "wav"


def _pipeline():
    global _PIPELINE
    if _PIPELINE is None:
        try:
            from kokoro import KPipeline
        except ImportError as exc:
            raise RuntimeError(
                "kokoro is not installed in this service venv "
                "(pip install -r requirements.txt)"
            ) from exc
        # lang_code 'a' = American English. First call downloads the model.
        _PIPELINE = KPipeline(lang_code="a")
    return _PIPELINE


@app.get("/health")
def health() -> dict:
    return {"ok": True, "loaded": _PIPELINE is not None}


@app.post("/v1/audio/speech")
def speech(payload: SpeechRequest):
    if payload.response_format != "wav":
        raise HTTPException(400, "Only response_format=wav is supported by this service")
    try:
        pipeline = _pipeline()
        chunks: list[np.ndarray] = []
        for _, _, audio in pipeline(payload.input, voice=payload.voice):
            chunks.append(np.asarray(audio))
    except Exception as exc:
        raise HTTPException(400, f"Kokoro synthesis failed: {exc}")
    if not chunks:
        raise HTTPException(400, "Kokoro produced no audio for that input")
    audio = np.concatenate(chunks)
    buf = io.BytesIO()
    sf.write(buf, audio, 24000, format="WAV")
    buf.seek(0)
    from fastapi.responses import Response

    return Response(content=buf.read(), media_type="audio/wav")
