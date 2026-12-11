# Vendor repos — inventory & linking status

**User approval to install/link these repos:** granted 2026-11-28 23:41 EST
("go ahead and install/link these repos into the system anyway", after a
security warning that cloned code is untrusted and can run during install/build).
This file records that approval, every repo's source, its cloned commit, its
licence, and how it is linked — so nothing is ever installed silently.

**Rules (standing, from the user):**
- **LangGraph is THE orchestrator.** CrewAI is reference only — never a second orchestrator.
- **AGPL repos (Postiz, Postmill, Clips Kitty) are SIDECARS via their API only.**
  Never copy their code into our codebase (AGPL would force source disclosure).
- **POSTIZ DECISION (user, confirmed 2026-11-28 23:47 EST): KEEP POSTIZ AS A
  SIDECAR. Do not copy its code into our codebase under any circumstances.**
  It stays a separate self-hosted service. Reasoning: Postiz is AGPL-3.0 —
  copying its code into our service and exposing that service over the
  network would trigger AGPL source-disclosure duties for our code. Calling
  it over HTTP as a separate service does not. Self-hosting Postiz is free
  (no licence fee); Postiz Cloud's $29/mo paid plans are NOT being used.
- **Unofficial APIs (TikTokApi) are research-only**, never production posting.
  Production posting = official APIs + OAuth only. instagrapi was NOT cloned and is NOT added.
- **Human approval gate is admin-toggleable, default AUTONOMOUS.** The judge gate
  always applies — a failing draft never publishes, in either mode.
- **Workflow first:** the core must work before any new platform is ENABLED.
  Wiring a publisher does not turn it on; new platforms stay disabled behind a
  setting until verified live.
- **Do NOT build on:** AutoGen (archived), openPublish (abandoned), Zirelia (gone),
  ShortGPT (stale — reference only).

**How to read "Linked as":**
`pip library` = installed from PyPI into `.venv`, imported by our code.
`npm library` = installed from npm into `frontend/web`.
`vendor pattern` = code lives in `vendor/`, we reuse its patterns/entry points
via a new module in our codebase (never a blind copy).
`sidecar` = runs as a separate service, called over HTTP/MCP only.
`service` = separate microservice with its own venv/requirements.
`reference-only` = read for design, not imported, not run.
`GPU-gated` = cloned only; disabled by default; needs a GPU to run.

## Inventory (verified 2026-11-29 — commit SHAs from `git rev-parse HEAD`, licences read from each repo's LICENSE file)

| Repo (vendor dir) | Upstream | Commit | Licence | Linked as | Status |
|---|---|---|---|---|---|
| langgraph | github.com/langchain-ai/langgraph | 3e3dbd4 | MIT | pip library | Linked — the orchestrator (Phase 1, `graph_v2.py`) |
| faster-whisper | github.com/SYSTRAN/faster-whisper | 6cb639e | MIT | pip library | Linked — caption engine (Phase 1) |
| MoneyPrinterTurbo | github.com/harry0703/MoneyPrinterTurbo | 3491920 | MIT | vendor pattern | Linked — `backend/video_pipeline/` follows its patterns (entry: `main.py` + `cli.py`, FastAPI `app/`; subtitle/whisper orchestration). No vendor code imported. |
| postiz-app | github.com/gitroomhq/postiz-app | 6086870 | AGPL-3.0* | sidecar | Docs only — `docker-compose.postiz.yml` + `POSTIZ.md`; NOT run here (no Docker on this VM). *No LICENSE file in the shallow clone; AGPL-3.0 per upstream. |
| satori | github.com/vercel/satori | 074f0b3 | MPL-2.0 | npm library | Linked — template renderer `frontend/web/src/app/api/templates/route.ts` (X-post 1200x675 + quote 1080x1080), verified live 2026-11-29 (PNG + SVG 200s). |
| crawlee-python | github.com/apify/crawlee-python | 010ff57 | Apache-2.0 | pip library | Linked — `backend/integrations/discovery.py` (BeautifulSoupCrawler, capped requests). |
| trafilatura | github.com/adbar/trafilatura | f2345ea | Apache-2.0 | pip library | Linked — `backend/integrations/discovery.py` (article extraction). |
| kokoro | github.com/hexgrad/kokoro | dfb907a | Apache-2.0 | service | **Linked + verified live 2026-11-29** — separate TTS microservice `services/kokoro-tts/` (CPU mode, port 8880, OpenAI-compatible `/v1/audio/speech`). Installed kokoro 0.9.4 + torch 2.9.1+cpu (venv 1.5 GB). First synthesis worked: "Every tune tells a story." → 200, WAV 24 kHz mono, 2.15s (`phase2-proof/kokoro-test.wav`). Install history: first PyPI attempt failed with pip `Errno 28` (no space left) although the home disk had 135 GB free (cause never identified; the 512 MB `/tmp` tmpfs is a suspect); CPU-index torch resolution then failed (`ResolutionImpossible` after a read timeout on download.pytorch.org); fixed by pinning `torch==2.9.1+cpu` from the CPU index, then installing kokoro on top. |
| Kokoro-FastAPI | github.com/remsky/Kokoro-FastAPI | b59f648 | Apache-2.0 | service | Reference for the Kokoro service shape (our `services/kokoro-tts/server.py` is a smaller hand-written equivalent, same endpoint). |
| AI-Youtube-Shorts-Generator | github.com/Anil-matcha/AI-Youtube-Shorts-Generator | 4cfa5f0 | MIT | vendor pattern | Linked — `backend/video_pipeline/` (entry: `main.py` CLI, `--num-clips`, `--aspect-ratio 9:16`; its "local" mode = faster-whisper + LLM + ffmpeg, which is exactly our pipeline shape). |
| autoclip | github.com/artbyjazi/autoclip | 5d0eac3 | MIT | vendor pattern | Linked — `backend/video_pipeline/` (entry: `autoclip` console script → `autoclip.cli:app`; backend package `backend/autoclip`). |
| moviepy | github.com/Zulko/moviepy | 211e4b1 | MIT | pip library | Linked — video assembly (pin v2; installed 2.2.1). MIT confirmed in the clone's `LICENCE.txt` (Copyright (c) 2015 Zulko). |
| remotion | github.com/remotion-dev/remotion | 6a07b17 | Custom (Remotion License) | optional service | Licence verified — custom two-tier licence (`LICENSE.md`): free for individuals, for-profit organisations with **up to 3 employees**, and non-profits (even commercial use — videos/images made with it can be shipped); a Company License is required for larger for-profits. You may NOT copy/modify Remotion code to sell, rent, license, or sublicense your own derivative of Remotion. A licence change is flagged for Remotion 5.0 (PR #3750) — re-check before a major upgrade. Wire ONLY as an optional separate Node render service, disabled by default (`remotion_enabled=false`), never a Python dependency. |
| tweepy | github.com/tweepy/tweepy | c1978d6 | MIT | pip library | Linked — `backend/integrations/x.py` (needs X dev app + OAuth; posting historically needs a paid X tier). |
| crewAI | github.com/crewAIInc/crewAI | 77237ae | MIT | reference-only | Reference only — NEVER a second orchestrator. MIT confirmed (LICENSE body is the MIT text, © 2025 crewAI, Inc.). |
| AutoViralAI | github.com/kgarbacinski/AutoViralAI | 96338f3 | MIT | reference-only | Reference only — closed learning-loop pattern (already the LangGraph design). Two-graph split (creation + learning), KB as learning memory, LLM-as-judge ranking, 24h-delayed metrics check. |
| autorubric | github.com/delip/autorubric | db1a79a | MIT | optional judge | Linked — `backend/integrations/autorubric_judge.py` (CriterionGrader + LLMConfig, mirrors the Phase 1 judge criteria, same 0-100 / threshold-60 shape). MIT confirmed. Optional install only (`.venv/bin/pip install autorubric`); NOT in `backend/requirements.txt`. LLM judge only when an LLM key exists; the deterministic judge's hard fails always win. |
| Pillow | github.com/python-pillow/Pillow | a4617f5 | HPND | pip library | Linked — already a dependency; templates extended (`headline_card`, `list_card` in `media_engine/providers/phase2_templates.py`, wired in `engine.py`). |
| yt-dlp | github.com/yt-dlp/yt-dlp | da452a5 | Unlicense | pip library | Linked — `backend/video_pipeline/ingest.py`, **own/licensed material ONLY** (enforced by a source-ownership flag). |
| LivePortrait | github.com/KwaiVGI/LivePortrait | 9b294b3 | MIT | GPU-gated | Clone-only — disabled by default, requires GPU. |
| SadTalker | github.com/OpenTalker/SadTalker | cd4c046 | Apache-2.0 | GPU-gated | Clone-only — disabled by default, requires GPU, stale since 2024. |
| OpenVoice | github.com/myshell-ai/OpenVoice | 74a1d14 | MIT | GPU-gated | Clone-only — disabled by default, requires GPU; clone only voices you own/have rights to. MIT confirmed (LICENSE body is the MIT text, © 2024 MyShell.ai). |
| coqui-TTS | github.com/coqui-ai/TTS | dbf1a08 | MPL-2.0 | GPU-gated | Clone-only — disabled by default, requires GPU, maintenance stalled since 2024. MPL-2.0 confirmed (`LICENSE.txt`). |
| whisper | github.com/openai/whisper | 8609812 | MIT | reference-only | Reference only — faster-whisper supersedes it. |
| Open-Dispatch | github.com/Matthew-Selvam/Open-Dispatch | 1579b9d | MIT | reference-only (audited) | **Audit complete 2026-11-29 (v0.5.0): all 10 adapters are REAL code, 0/10 live-verified.** X (tweepy v2, no video, paid tier ~$200/mo), Bluesky (atproto, no video), Telegram (Bot API), Instagram (Graph v21, needs Meta review), LinkedIn (**PARTIAL** — image only via pre-uploaded `asset_urn`; documented `image_url` never read), Threads (Graph, 30s sleep stalls single-threaded worker), YouTube (Data API v3 resumable, only adapter with token refresh, ~6 uploads/day quota), TikTok (Content Posting API v2, PULL_FROM_URL, video only), Facebook (Graph v19), Discord (webhook, no file upload). **Decision: adapters NOT vendored into our code** — our own wrappers (`backend/integrations/x.py`, `youtube.py`) already cover X/YouTube via the official clients; the audit is recorded here and in INTEGRATION.md. If ever adopted, follow its adapter shape `publish(unit, account) -> (ok, post_id, error)`. MCP server present (`mcp_server.py`, stdio/SSE). |
| postmill-app | github.com/postmill-ai/postmill-app | 6bbea6f | AGPL-3.0 | reference-only | Reference only — design-canvas / Creative Suite pattern; never copy code (AGPL confirmed in LICENSE). |
| prometheus-eval | github.com/prometheus-eval/prometheus-eval | dcfb442 | Apache-2.0 | batch calibration | Disabled by default — batch judge calibration only; needs GPU/hosted inference. Apache-2.0 confirmed (LICENSE body). |
| ShortGPT | github.com/RayVentura/ShortGPT | 3df4e0f | MIT | reference-only | Reference only — stale since Feb 2025, ideas only. |
| clips-studio | github.com/ColinGPT9/clips-studio | 657312d | AGPL-3.0 | reference-only | Reference only — compare against Autoclip; never copy code (AGPL confirmed in LICENSE). |
| pytrends | github.com/GeneralMills/pytrends | a9984ff | Apache-2.0 | pip library | Linked — ONE trend signal only, flagged fragile (unofficial Google Trends). Apache 2.0 confirmed (`pyproject.toml`: `license = {text = "Apache 2.0"}`). |
| eliza | github.com/elizaOS/eliza | 29230c5 | MIT | reference-only | Reference only — character-file persona schema extracted to `docs/PERSONA.md` (from `packages/core/src/character.vibe` `CharacterInput` + `types/agent.vibe` `Character`/`CharacterSettings`). Monorepo NOT adopted. |
| TikTok-Api | github.com/davidteather/TikTok-Api | 3df209c | MIT | research-only | Linked — `backend/integrations/tiktok_research.py`, trends/scraping ONLY, never posting. |
| google-api-python-client | github.com/googleapis/google-api-python-client | 5a0ccef | Apache-2.0 | pip library | Linked — `backend/integrations/youtube.py` (official YouTube Data API). |

## What is NOT here (deliberately)
- `microsoft/autogen` — archived. Not cloned.
- `azeemkafridi/openpublish` — abandoned by its author. Not cloned.
- `antoniotrento/Zirelia` — repo gone (404). Not cloned.
- `subzeroid/instagrapi` — unofficial Instagram Private API, no licence. Not cloned, not added.
- `microsoft/agent-framework` — 404. Not cloned.
- `tokland/youtube-upload` — stale, superseded by the official Google client.
- `FujiwaraChoki/MoneyPrinter` — superseded by MoneyPrinterTurbo.
- `rhasspy/piper` — archived TTS, superseded by Kokoro.

## Licence-verification notes (completed 2026-11-29 — every licence read from the cloned files, not guessed)
- moviepy: MIT confirmed — clone has `LICENCE.txt` ("The MIT License (MIT)", © 2015 Zulko). The earlier "no LICENSE file" note was a filename miss (`LICENCE.txt`, not `LICENSE`).
- prometheus-eval: Apache-2.0 confirmed — LICENSE body is the Apache License v2.0 text (first line blank).
- crewAI: MIT confirmed — LICENSE body is the MIT text (© 2025 crewAI, Inc.).
- OpenVoice: MIT confirmed — LICENSE body is the MIT text (© 2024 MyShell.ai).
- SadTalker: Apache-2.0 confirmed — LICENSE body is the Apache License v2.0 text. Caveat: its preamble says "except for the third-party components listed below", but no such list appears in the 211-line LICENSE file — bundled third-party components / model checkpoints are not itemised and must be checked separately before redistribution.
- coqui-TTS: MPL-2.0 confirmed — clone has `LICENSE.txt` ("Mozilla Public License Version 2.0"). Note: MPL-2.0 is file-level copyleft (modified MPL files must stay MPL-2.0), not permissive like MIT/Apache — moot while it stays clone-only and GPU-gated.
- pytrends: Apache 2.0 confirmed — `pyproject.toml` declares `license = {text = "Apache 2.0"}`. Still one fragile signal only (unofficial Google Trends).
- remotion: custom Remotion License confirmed — `LICENSE.md`: free for individuals, for-profit organisations with up to 3 employees, and non-profits (even commercial); a Company License is required for larger for-profits; no reselling/relicensing a derivative of Remotion. A licence change is flagged for Remotion 5.0 (PR #3750) — re-check before a major upgrade. Not an OSI open-source licence; optional service only, disabled by default.
- Postiz: no LICENSE file in the shallow clone; AGPL-3.0 per upstream. Sidecar only, so the licence never touches our codebase.
- postmill-app / clips-studio: AGPL-3.0 confirmed (LICENSE headers). Reference only, never copy code.
- Open-Dispatch audit (2026-11-29): MIT confirmed; see its table row for the per-adapter verdicts.
