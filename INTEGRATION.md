# Integration — what the vendor repos became inside this system

Wiring phase completed 2026-11-29 (Phase 2). Phase 1 (captions + LangGraph
orchestrator v2) is the core; everything here plugs into it. Full per-repo
inventory, commits and licences: `VENDOR.md`. Open-source research that
chose these repos: `OPEN-SOURCE-BLUEPRINT.md`.

## Rules that governed this wiring (user decisions)
- **LangGraph is THE orchestrator.** CrewAI is reference only — never a second orchestrator.
- **POSTIZ DECISION (user, 2026-11-28 23:47 EST): KEEP POSTIZ AS A SIDECAR.**
  Do not copy its code into our codebase under any circumstances. It stays a
  separate self-hosted service. Reasoning: Postiz is AGPL-3.0. Copying its
  code into our service and exposing that service over the network would
  trigger AGPL source-disclosure duties for our code. Calling it over HTTP
  as a separate service does not. Self-hosting is free (no licence fee);
  Postiz Cloud's $29/mo paid plans are NOT being used. A backend test
  (`backend/tests/test_integrations.py`) enforces this: no file under
  `backend/` may import from `vendor/`.
- **AGPL repos (Postiz, Postmill, Clips Kitty) are sidecars or reference-only** — never copied in.
- **Approval gate is admin-toggleable, default AUTONOMOUS.** The judge gate
  always applies — a failing draft never publishes, in either mode.
- **Workflow first:** the core must work before any new platform is ENABLED.
  Wiring a publisher does not turn it on; new platforms stay disabled behind
  a setting until verified live.
- **Unofficial APIs (TikTokApi) are research-only**, never production posting.
- **Repurposing guardrail:** only the influencer's own videos, licensed, or
  public-domain material. Voice/face cloning only with rights/consent.

## What was linked — by layer

### Discovery & trends (enabled, no keys needed)
| Piece | Reached via | Notes |
|---|---|---|
| Crawlee + Trafilatura | `backend/integrations/discovery.py` → `POST /api/integrations/discover/crawl` → Celery `integrations.crawl_urls` | Capped 1–100 requests; Trafilatura extracts article text, drops nav/boilerplate. Respect robots.txt / site ToS. |
| pytrends | `backend/integrations/trends.py` → `POST /api/integrations/trends` → Celery `integrations.trends` | **One fragile signal only** — unofficial Google Trends, breaks often. Never the sole basis for a topic. |
| TikTok research | `backend/integrations/tiktok_research.py` → `POST /api/integrations/tiktok/research` (admin) | Research ONLY — trending + hashtag search. Deliberately no posting function. |

### Video pipeline — long video → captioned shorts (enabled, local only)
| Piece | Reached via | Notes |
|---|---|---|
| yt-dlp ingest | `backend/video_pipeline/ingest.py` | **Own/licensed material ONLY** — `own_or_licensed=True` is enforced in code; a URL ingest without it raises. 2h cap. |
| faster-whisper transcription | Reuses Phase 1 `backend/captions/transcribe.py` (imported, not duplicated) | CPU, `tiny` model by default. |
| Moment scoring | `backend/video_pipeline/moments.py` | LLM scoring when an LLM key exists; otherwise a transparent heuristic (word count + question/exclamation + topic-keyword hits), always labelled with its method. |
| 9:16 reframe + caption burn-in | `backend/video_pipeline/clip.py` (FFmpeg centre-crop to 1080x1920 + Phase 1 `burn_in`) | Face-tracking noted as a later step. |
| Orchestration | `backend/video_pipeline/service.py` `long_to_shorts` → Celery `video_pipeline.long_to_shorts` → `POST /api/video-pipeline/long-to-shorts` | Clips land in `media/video_pipeline/<job_id>/` for review; nothing here publishes. |
| Patterns | MoneyPrinterTurbo (`main.py`/`cli.py`), Autoclip (`autoclip` CLI), AI-Youtube-Shorts-Generator (`main.py`, local mode = faster-whisper + LLM + ffmpeg) | Patterns only — no vendor code imported. |

**Proof (2026-11-29, `phase2-proof/`):** 40s test video (testsrc + the user's
real BoilerTune voiceover looped) → faster-whisper transcribed real words
("Every tune tells a story, but most analyzers never say a word.") →
heuristic scored 2 moments → 2 captioned 1080x1920 clips
(`media/video_pipeline/e4d44ca87c20/clip-1.mp4`, 39.97s; `clip-2.mp4`).
Transcription of a pure tone would be empty — that is honest behaviour, not
a failure; the proof used real speech.

### Templates (enabled)
| Piece | Reached via | Notes |
|---|---|---|
| Satori (MPL-2.0) | `frontend/web/src/app/api/templates/route.ts` — `POST /api/templates` | Templates `x-post` (1200x675) + `quote` (1080x1080); text caps 280/500; element tree built from JSON only (no raw HTML); returns PNG via sharp or SVG. **Verified live 2026-11-29:** X-post → 200, PNG 1200x675 (28,043 bytes); quote → 200, SVG 1080x1080. Proof in `phase2-proof/satori-xpost.png`. |
| Pillow templates | `backend/media_engine/providers/phase2_templates.py` → `MediaKind.headline_card` / `list_card` → `POST /api/media/generate` | Dark #0B0F0E + emerald/brass; `headline_card` (big serif headline + kicker), `list_card` (numbered tips, max 5). |

### Publishing (wired, ALL DISABLED by default — nothing publishes yet)
| Piece | Reached via | Needs |
|---|---|---|
| X (Tweepy) | `backend/integrations/x.py` → `POST /api/integrations/x/post` (admin) | X dev app + OAuth (`x_api_key`/`x_api_secret`/`x_access_token`/`x_access_token_secret`). Posting historically needs a paid X tier (~$200/mo). 280-char limit enforced. |
| YouTube (official Data API v3) | `backend/integrations/youtube.py` → `POST /api/integrations/youtube/upload` (admin) | Google Cloud OAuth client-secrets JSON (`youtube_credentials_file`). **Privacy defaults to `private`** — never public by accident. ~6 uploads/day quota. |
| Postiz sidecar | `backend/integrations/postiz.py` → `POST /api/integrations/postiz/schedule` (admin) | `postiz_enabled=true` + `postiz_base_url` + API key. Run it via `docker-compose.postiz.yml` (postiz :4007, postgres 17, redis 7.2, Temporal) — **not run on this VM (no Docker)**; see `POSTIZ.md`. Public API `/api/public/v1`, raw API-key auth. |
| Open-Dispatch | Audited only, NOT vendored | Our own wrappers already cover X/YouTube via official clients. Audit (v0.5.0, MIT): all 10 adapters real code, 0/10 live-verified; LinkedIn partial (image only via pre-uploaded `asset_urn`); YouTube only adapter with token refresh. See `VENDOR.md`. |

### Judge + voice/avatar
| Piece | Reached via | Status |
|---|---|---|
| Deterministic judge | `backend/orchestrator/judge.py` (Phase 1) | **Always on.** Threshold 60; hard fails (empty, placeholders, hashtag spam) can never be overridden. |
| AutoRubric (MIT) | `backend/integrations/autorubric_judge.py` | Optional LLM judge backend. Mirrors the Phase 1 criteria, same 0-100 / threshold-60 shape. Disabled without an LLM key and without the package (`pip install autorubric`, not in `backend/requirements.txt`). **Not yet called from `judge.py`** — the hook point is documented in the module docstring (3 lines at the `LLM_JUDGE_HOOK`); it was left unwired because Phase 1's owner subagent was still listed running when this was written, and its file must not be edited under it. Apply the hook once Phase 1 is confirmed settled. |
| Prometheus-eval (Apache-2.0) | Clone only | Batch judge calibration only, disabled by default; needs GPU/hosted inference. |
| Kokoro TTS (Apache-2.0) | `services/kokoro-tts/` — own venv, port 8880, `POST /v1/audio/speech` (OpenAI-compatible, WAV) | CPU mode. **Verified live 2026-11-29:** kokoro 0.9.4 + torch 2.9.1+cpu; first synthesis "Every tune tells a story." → 200, WAV 24 kHz mono, 2.15s (`phase2-proof/kokoro-test.wav`); `/health` shows `loaded: true`. Model (~300 MB) downloaded on first run. Install was rocky (see VENDOR.md: Errno 28, then a torch resolution failure, fixed by pinning `torch==2.9.1+cpu`). The service is wired to the backend via `kokoro_base_url` (currently unset = disabled in the main backend). |
| LivePortrait / SadTalker / OpenVoice / Coqui TTS | Clone only | **GPU-gated, disabled by default** (`avatar_enabled=false`). Heavy deps NOT installed on this CPU-only box. Voice/face cloning only with rights/consent. |

### Persona (reference only)
ElizaOS monorepo NOT adopted. Its character-file schema (`CharacterInput` /
`Character` / `CharacterSettings`) is extracted to `docs/PERSONA.md` as the
model for our influencer persona (name, bio, topics = niche, adjectives,
postExamples, style.post, knowledge). AutoViralAI likewise reference only:
its closed learning loop (two graphs, KB as learning memory, LLM-as-judge
ranking, 24h-delayed metrics check) is the pattern our LangGraph
orchestrator already implements.

### Remotion (custom licence, optional, disabled)
`LICENSE.md` is a custom two-tier licence: free for individuals, for-profit
organisations with up to 3 employees, and non-profits (even commercial —
videos/images made with it can be shipped); a Company License is required for
larger for-profits; you may not resell/relicense a derivative of Remotion.
A licence change is flagged for Remotion 5.0 (PR #3750) — re-check before a
major upgrade. Wire ONLY as an optional separate Node render service
(`remotion_enabled=false`, `remotion_service_url`); never a Python dependency.

## Settings (all new Phase 2 flags, `config/settings.py`)
`postiz_enabled=false`, `postiz_base_url`, `postiz_api_key`,
`x_api_key`/`x_api_secret`/`x_access_token`/`x_access_token_secret`,
`youtube_credentials_file`, `tiktok_ms_token`, `kokoro_base_url`,
`remotion_enabled=false` + `remotion_service_url`, `avatar_enabled=false`,
`video_pipeline_enabled=true`. Every wrapper fails loudly with a clear
message when its integration is unconfigured — never silently does nothing.

## API surface (new)
- `GET /api/integrations/status` — which integrations are configured/enabled (booleans only, no secrets).
- `POST /api/integrations/discover/crawl`, `POST /api/integrations/trends` — enqueue Celery tasks, return task id.
- `POST /api/integrations/x/post`, `/api/integrations/youtube/upload`, `/api/integrations/postiz/schedule`, `/api/integrations/tiktok/research` — admin only, manual use.
- `POST /api/video-pipeline/long-to-shorts` — enqueue the video pipeline (ownership flag enforced).
- All routes require auth; 401 without auth is a pass.

## Tests
- `backend/tests/test_integrations.py` — 13 tests: wrapper guards (no-key →
  clear error), yt-dlp ownership flag enforced, Trafilatura extraction,
  heuristic moment scoring, window transcript shifting, Pillow template PNGs,
  full reframe + caption-burn on a generated video (1080x1920 asserted),
  AGPL guard (no `backend/` file imports from `vendor/`).
- Full suite: **139 tests OK** (`.venv/bin/python -m unittest discover -s backend/tests`).

## What still needs the user
1. **The niche** (`topics`) — the single most important persona decision.
2. 5–10 `postExamples` in the influencer's own voice + adjectives + style rules (`docs/PERSONA.md`).
3. Platform credentials if/when a platform is enabled: X dev app + OAuth, Google Cloud OAuth client-secrets for YouTube, Postiz API key + a host with Docker for the sidecar.
4. An LLM key (OpenAI or litellm-supported) for LLM moment scoring and the AutoRubric judge — without it, heuristic scoring + the deterministic judge run, which is the current honest state.
5. A GPU host if avatars/talking heads are ever wanted (LivePortrait/SadTalker/OpenVoice/Coqui are clone-only here).
6. Confirm Phase 1 is settled, then apply the 3-line AutoRubric hook in `judge.py`.
7. The Kokoro model download (~300 MB) on first TTS run — and the install outcome in the final report.
