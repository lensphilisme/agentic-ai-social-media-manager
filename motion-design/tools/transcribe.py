#!/usr/bin/env python3
"""Transcribe audio to segments + word timings JSON — the format our builds consume.

Usage:
    transcribe.py AUDIO [--model small] [--language en] [--out whisper_words.json]

Studio standard settings: faster-whisper on CPU / int8, word_timestamps on,
VAD filter on. The output JSON has `segments` (each with its own `words`)
and a flat `words` list — caption cards and karaoke timings are built from it.

Notes:
- Default model is `small` (the studio default; `medium` for hard-to-hear lines).
- faster-whisper cannot transcribe Haitian Creole reliably. For Kreyòl audio,
  captions come from the script text (ground truth) and whisper is used for
  timings only — pass --language fr in that case.
"""
import argparse
import json

from faster_whisper import WhisperModel


def main():
    ap = argparse.ArgumentParser(description="Transcribe audio to word-timing JSON.")
    ap.add_argument("audio", help="audio/video file to transcribe")
    ap.add_argument("--model", default="small", help="whisper model (default: small)")
    ap.add_argument("--language", default=None,
                    help="language code, e.g. en or fr (default: auto-detect)")
    ap.add_argument("--out", default="whisper_words.json", help="output JSON path")
    args = ap.parse_args()

    model = WhisperModel(args.model, device="cpu", compute_type="int8")
    segments, info = model.transcribe(
        args.audio,
        language=args.language,
        word_timestamps=True,
        vad_filter=True,
    )

    segs, words = [], []
    for s in segments:
        sw = [{"word": w.word, "start": round(w.start, 3), "end": round(w.end, 3)}
              for w in (s.words or [])]
        segs.append({"start": round(s.start, 3), "end": round(s.end, 3),
                     "text": s.text.strip(), "words": sw})
        words.extend(sw)

    data = {"language": info.language, "duration": round(info.duration, 3),
            "segments": segs, "words": words}
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"{args.out}: {len(words)} words, {len(segs)} segments, "
          f"language={info.language}, duration={info.duration:.1f}s")


if __name__ == "__main__":
    main()
