"""Long-video → captioned shorts pipeline (Opus Clip / Crayo style).

Patterns borrowed from vendor/MoneyPrinterTurbo, vendor/autoclip and
vendor/AI-Youtube-Shorts-Generator (all MIT) — linked, not forked blindly.
The pipeline reuses Phase 1's caption engine (faster-whisper transcription
+ FFmpeg burn-in) instead of duplicating it.

Flow: ingest (yt-dlp, own/licensed material ONLY) -> transcribe (Phase 1)
-> moment scoring (LLM when a key exists, transparent heuristic otherwise)
-> 9:16 reframe + cut + caption burn-in (FFmpeg).

Nothing here publishes. Clips land in the media dir for review / the
orchestrator's judge gate.
"""
