"""Kokoro TTS on this VM (CPU, ONNX int8). Usage: say.py "text" out.wav [voice]"""
import sys, wave
import numpy as np
from kokoro_onnx import Kokoro

MODEL = "/home/hatch/workspace/kokoro-tts/models/kokoro-v1.0.int8.onnx"
VOICES = "/home/hatch/workspace/kokoro-tts/models/voices-v1.0.bin"

text = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else "/home/hatch/workspace/kokoro-tts/test.wav"
voice = sys.argv[3] if len(sys.argv) > 3 else "af_heart"

kokoro = Kokoro(MODEL, VOICES)
samples, sr = kokoro.create(text, voice=voice, speed=1.0, lang="en-us")
pcm = (np.asarray(samples) * 32767).astype(np.int16)
with wave.open(out, "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes(pcm.tobytes())
print(f"OK voice={voice} sr={sr} seconds={len(pcm)/sr:.2f} file={out}")
