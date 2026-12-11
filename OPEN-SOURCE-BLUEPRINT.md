# Autonomous Influencer — Open-Source Blueprint

**Date:** 2026-11-29 · **Base system:** `agentic-ai-social-media-manager` (FastAPI + Celery + Postgres + Next.js, Facebook-only today, verified running locally 2026-11-28)
**How this was built:** every repo below was verified live against the GitHub API on 2026-11-29. Stars / license / last-push are as returned that day, rounded. I spot-checked the 8 biggest picks again myself — 7 matched exactly, the 8th (`Anil-matcha/AI-Youtube-Shorts-Generator`) returned HTTP 200 from the API on re-check after a transient parse failure.
**Do not treat star counts as live** — re-check before depending on any repo.

## The vision, in one paragraph

A full automated agent that runs by itself like an influencer, with **no human decision necessary** — a human only monitors. It posts to every social platform possible (images, stories, videos, Reels/Shorts/TikTok), it has a deep, robust engine for manual *and* autonomous video and post creation, it can create AI video/film from templates, image-post templates (X template, quote template, carousel, meme), it **judges its own output** before posting, and it scrapes the whole internet for its niche, repurposes video, and trims long video into captioned shorts — Opus Clip / Crayo.ai style.

## Target architecture (what we're building toward)

```
Niche / trend discovery          Persona / memory
  Crawlee + Trafilatura            ElizaOS character-file model
  pytrends (fragile)               Postgres + vector memory
  TikTokApi (research only)                |
         |                                     v
         +-->  ORCHESTRATOR (LangGraph OR CrewAI — pick ONE)
                    |
      +-------------+-------------+-------------+-------------+
      |             |             |             |             |
   Researcher   Creator       Critic/Judge   Publisher    Analyst
   (topics)     (script+media) (Autorubric)  (Postiz /    (learn from
                               + Prometheus)  Open-Dispatch  real metrics)
                                              adapters)
      |             |                           |
   Video engine  Template engine          Platforms:
   MoneyPrinter  Satori + Pillow +        FB Graph, IG Graph,
   Turbo +       Remotion                 X/Tweepy, TikTok
   Autoclip /    (X/quote/carousel)       Content Posting API,
   AI-Shorts     MoviePy/FFmpeg           YouTube Data API,
   Generator                              Threads, LinkedIn
   faster-whisper (captions)
   Kokoro TTS (+ OpenVoice clone)
   LivePortrait / SadTalker (avatar, GPU-gated)
```

**Current system gaps this fills:** only Facebook · no Instagram/TikTok/X/YouTube/Threads · text/image only, no video engine · no long→short repurposing · no template system (quote/X/carousel) · no self-judge · no trend scraping beyond RSS · hand-rolled orchestrator loop instead of a durable agent graph · no voice/avatar.

## Tier 1 — adopt first (highest value, lowest risk)

| Repo | Stars | License | What to borrow | Integration path |
|---|---|---|---|---|
| [langchain-ai/langgraph](https://github.com/langchain-ai/langgraph) | ~45,500 | MIT | Durable agent graph: research → draft → media → judge gate → publish → engage → analyse, state in Postgres, human approval as a graph interrupt | Replace/augment the hand-rolled Celery orchestrator loop. One orchestrator framework only — LangGraph **or** CrewAI, not both. |
| [SYSTRAN/faster-whisper](https://github.com/SYSTRAN/faster-whisper) | ~27,100 | MIT | Word-level transcription + timestamps — the caption engine for everything video | Celery worker. Feeds captions, clip boundaries, highlight scoring. CPU-viable. |
| [harry0703/MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo) | ~146,000 | MIT | End-to-end "topic → finished captioned short": script → voiceover → visuals → edit, incl. word-by-word subtitle styles | Design reference + reusable subtitle/TTS-timestamp paths for the autonomous video engine. Needs LLM/TTS/image keys to do anything real. |
| [gitroomhq/postiz-app](https://github.com/gitroomhq/postiz-app) | ~42,600 | AGPL-3.0 | Per-platform OAuth + publish adapters for 14 platforms, calendar, analytics, MCP server | Run as a **sidecar service** and call its REST/MCP API from FastAPI — do NOT copy its code in (AGPL). Blueprint for our own adapters. |
| [vercel/satori](https://github.com/vercel/satori) | ~14,200 | MPL-2.0 | HTML/CSS → SVG template renderer — X posts, quote cards, carousels, OG images | Template engine for image posts. Define each template once as HTML/CSS, render to SVG → PNG. Fits Next.js or a small Node render service. |
| [apify/crawlee-python](https://github.com/apify/crawlee-python) | ~9,700 | Apache-2.0 | Niche web scraping with structured LLM extraction (Pydantic), Playwright for JS pages | Celery worker feeding the existing topic-discovery pipeline. Respect robots.txt / ToS / rate limits. |
| [adbar/trafilatura](https://github.com/adbar/trafilatura) | ~7,250 | Apache-2.0 | Clean article text + metadata extraction (strips nav/ads/boilerplate) | After Crawlee fetches a page — clean input for the LLM instead of raw HTML. |
| [hexgrad/kokoro](https://github.com/hexgrad/kokoro) (+ [remsky/Kokoro-FastAPI](https://github.com/remsky/Kokoro-FastAPI)) | ~10,400 (~5,700) | Apache-2.0 | Small, natural TTS (82M params, CPU-capable) + OpenAI-compatible FastAPI wrapper with caption timestamps | The influencer's voiceover. Pair with OpenVoice only when a cloned voice is actually needed. |

## Tier 2 — adopt next

| Repo | Stars | License | What to borrow |
|---|---|---|---|
| [Anil-matcha/AI-Youtube-Shorts-Generator](https://github.com/Anil-matcha/AI-Youtube-Shorts-Generator) | ~6,600 | MIT | Whole Opus-style pipeline: LLM viral-moment scoring, Whisper transcription, FFmpeg/OpenCV vertical crop + face tracking. Closest to the Opus/Crayo goal. Needs LLM key + FFmpeg, CPU/GPU-heavy. |
| [artbyjazi/autoclip](https://github.com/artbyjazi/autoclip) | ~600 | MIT | Local-first clipper: long video → transcribed → LLM picks moments → 9:16 speaker-tracked captioned clips. FastAPI + FFmpeg + Whisper — maps cleanly onto our stack. Small project, verify clip quality on real niche footage first. |
| [Zulko/moviepy](https://github.com/Zulko/moviepy) | ~15,200 | MIT | Python video-editing engine (compose clips, text, effects, audio; FFmpeg underneath). Render engine for templates, caption overlays, trims, assembly. Queue in Celery, never in the request path; pin v2 API. |
| [remotion-dev/remotion](https://github.com/remotion-dev/remotion) | ~76,400 | Custom (not MIT) | Videos as React code — quote videos, kinetic type, branded templates, with a preview player the Next.js dashboard can embed. **Licence check first:** free for individuals / for-profits up to 3 employees, company licence above that; may not resell a derivative. Separate Node render service. |
| [tweepy/tweepy](https://github.com/tweepy/tweepy) | ~11,200 | MIT | The X publisher — thin client in `integrations/x.py`, mirroring the Facebook MCP integration. Needs X dev app + OAuth; posting historically needs a paid X tier — confirm current pricing. |
| [crewAIInc/crewAI](https://github.com/crewAIInc/crewAI) | ~61,300 | MIT | Alternative orchestrator to LangGraph: Researcher → Creator → Visual Artist → Poster → Analyst crew, each with role/goal/backstory (= persona system). Pick **one** orchestrator. Heavier and harder to debug than LangGraph. |
| [kgarbacinski/AutoViralAI](https://github.com/kgarbacinski/AutoViralAI) | ~50 | MIT | Closest existing autonomous loop template: research → generate → publish → measure → improve, Telegram approval gate = the "human only monitors" pattern. Threads-only so far, small — architecture reference, not a platform. |
| [delip/autorubric](https://github.com/delip/autorubric) | ~75 | Unconfirmed | **The self-judge loop.** Rubric-score every draft (hook, clarity, niche fit, brand safety, caption accuracy, no hallucinated claims), gate publishing on a threshold, auto-regenerate on fail, store score + reasons in Postgres. Very small/new — unproven, confirm licence, judge is only as good as its rubric + judge model. |
| [python-pillow/Pillow](https://github.com/python-pillow/Pillow) | ~14,000 | HPND | Already in our backend (`Pillow>=10.4`). Extend `media_engine`: quote/meme/carousel renderers, text wrapping, auto-fit fonts, safe areas, brand fonts/colours, multi-slide export. |
| [yt-dlp/yt-dlp](https://github.com/yt-dlp/yt-dlp) | ~211,400 | Unlicense | Source-video fetcher for repurposing. **Use only for the influencer's own uploads, licensed, or public-domain material** — downloading other creators' videos violates platform ToS and can infringe copyright. |

## Tier 3 — later / optional / GPU-gated

| Repo | Stars | License | Notes |
|---|---|---|---|
| [KwaiVGI/LivePortrait](https://github.com/KwaiVGI/LivePortrait) | ~19,600 | MIT | Animate a still portrait with motion from a driving video. Better motion than SadTalker. GPU needed; portrait-only; needs a voiceover track added after — it animates, it doesn't speak. |
| [OpenTalker/SadTalker](https://github.com/OpenTalker/SadTalker) | ~14,200 | Apache-2.0 | Photo + voiceover → talking-head video. Cheapest avatar path, but stale since mid-2024, GPU recommended, dated quality vs newer models. |
| [myshell-ai/OpenVoice](https://github.com/myshell-ai/OpenVoice) | ~38,400 | MIT | Instant voice cloning — convert a base TTS voice into the influencer's voice from a short clip. Needs a base TTS voice first; GPU recommended; **only clone voices you own / have rights to.** |
| [coqui-ai/TTS](https://github.com/coqui-ai/TTS) | ~46,300 | MPL-2.0 | XTTS v2 voice cloning from ~6s of audio. Maintenance stalled since Aug 2024 — verify the fork before building on it; GPU + large downloads. |
| [openai/whisper](https://github.com/openai/whisper) | ~113,700 | MIT | Reference transcription model. Use as fallback/benchmark — faster-whisper is the same models, faster. |
| [Matthew-Selvam/Open-Dispatch](https://github.com/Matthew-Selvam/Open-Dispatch) | ~23 | MIT | "One API to dispatch to 10 platforms", Python/FastAPI-shaped — best stack fit of any scheduler. Very new, single maintainer, 23 stars: verify each adapter actually posts before relying on it; some may be stubs. |
| [postmill-ai/postmill-app](https://github.com/postmill-ai/postmill-app) | ~354 | AGPL-3.0 | Design-canvas + video-timeline Creative Suite, 46 media tools, 45+ channels, per-channel format variants from one file. The reference for the manual + autonomous creation engine. 4 months old — design reference / possible sidecar, not a dependency yet. |
| [prometheus-eval/prometheus-eval](https://github.com/prometheus-eval/prometheus-eval) | ~1,125 | Apache-2.0 | Open judge models for offline/batch scoring + calibrating Autorubric scores against real engagement. Ageing (last push Apr 2025), needs GPU/hosted inference, LLM judges have known biases — calibrate, don't trust blindly. |
| [RayVentura/ShortGPT](https://github.com/RayVentura/ShortGPT) | ~8,200 | MIT | Channel-automation concepts (script → voice → edit → upload loop). Stale since Feb 2025 — borrow ideas, don't build on it. |
| [ColinGPT9/clips-studio](https://github.com/ColinGPT9/clips-studio) | ~750 | AGPL-3.0 | "Clips Kitty" long→short clipper, active. AGPL copyleft — licence check before integrating code directly. Compare against Autoclip on the same test videos. |
| [GeneralMills/pytrends](https://github.com/GeneralMills/pytrends) | ~3,700 | Unconfirmed | Google Trends signal for the trend scorer. Unofficial, aggressively rate-limited, **stale since Aug 2024** — one signal only, never the sole trend source. |
| [elizaOS/eliza](https://github.com/elizaOS/eliza) | ~19,900 | MIT | Character-file persona + persistent memory + plugins. Borrow the persona-schema and memory concepts; do NOT adopt the monorepo (huge, crypto-associated, pivoted toward Java). |
| [davidteather/TikTok-Api](https://github.com/davidteather/TikTok-Api) | ~6,800 | MIT | Unofficial TikTok wrapper — **research/scraping only** (trends, competitors, viral sounds). Not a posting API. For posting use TikTok's official Content Posting API. |
| [googleapis/google-api-python-client](https://github.com/googleapis/google-api-python-client) | ~9,000 | Apache-2.0 | Official Google client for the YouTube Data API — use this for YouTube uploads, not unofficial uploaders. |

## Do NOT build on

- **Archived:** `microsoft/autogen` (archived; use its multi-agent *ideas* only). Its presumed successor `microsoft/agent-framework` returned 404 — verify separately.
- **Abandoned:** `azeemkafridi/openpublish` (author archived it Sep 2026 in favour of a hosted product — copy its publish-matrix spec, not its code). `rhasspy/piper` TTS is archived — Kokoro supersedes it.
- **404 / gone:** `antoniotrento/Zirelia` — canonical repo is gone (a 1-star fork exists). Its published architecture is still a useful reference (persona in one YAML, GPT-4 + FLUX.1 images, ChromaDB memory, FastAPI + Celery + Redis + Postgres — identical to ours) and its warning stands: warm up new X accounts slowly or they get shadowbanned.
- **Unofficial APIs for production posting:** `subzeroid/instagrapi` (Instagram Private API, ~7,200★, no licence) and `TikTokApi` — ToS violations, action-blocks/bans, break on platform changes. Throwaway/test accounts and research only. Production posting = official Graph / Content Posting APIs.
- **Stale:** ShortGPT (Feb 2025), SadTalker (Jun 2024), Coqui TTS (Aug 2024), pytrends (Aug 2024), Prometheus-eval (Apr 2025).
- **Licence traps:** AGPL-3.0 (Postiz, Postmill, Clips Kitty, openPublish) — using as a separate service via API is fine; copying code into our service and exposing it over the network can trigger source-disclosure duties. Remotion's custom licence (≤3 employees free). MPL-2.0 (Satori, Coqui) — share modifications to the library itself. No-licence repos (instagrapi, some others) — unclear reuse rights until a licence is confirmed.

## Gaps — no good open-source repo found

- **No dedicated social-analytics learning dashboard** was found that is maintained and worth adopting. Build the learning loop in-house: judge scores + real platform analytics in Postgres, correlate, retrain rubric weights.
- **No credible maintained "quote image generator" / "X post template generator"** repo with real stars — top hits were stale 2015–2019 meme tools or 0–1-star toys. Satori + Pillow + Remotion above are the verified way to build those templates instead.
- Also verified but overlapping, not listed as main picks: `Scrapy/scrapy`, `newspaper3k`, `openai/evals`, `EleutherAI/lm-evaluation-harness`, `ggerganov/whisper.cpp`, `FujiwaraChoki/MoneyPrinter` (superseded by MoneyPrinterTurbo).

## Build order (suggested)

1. **Captions first** — faster-whisper in a Celery worker → word timestamps → caption burn-in (MoviePy/FFmpeg). Unblocks shorts *and* template videos.
2. **Orchestrator** — pick LangGraph *or* CrewAI; one influencer = one durable workflow (research → draft → media → judge gate → publish → engage → analyse), state in Postgres, human approval as an interrupt.
3. **Long→short** — Autoclip / AI-Youtube-Shorts-Generator pipeline as a Celery job type (transcribe → LLM moment scoring → 9:16 reframe → captioned clips).
4. **Template video + image posts** — MoneyPrinterTurbo orchestration as reference; Satori + Pillow for X/quote/carousel templates; Remotion for React video templates (licence check first).
5. **Multi-platform publishing** — Postiz as sidecar (or Open-Dispatch adapters, verified one by one); Tweepy for X; official APIs for Meta/TikTok/YouTube. One platform at a time, verified live.
6. **Discovery + judge + learning** — Crawlee + Trafilatura for niche scraping; Autorubric gate before every publish; Prometheus-eval for batch calibration; correlate judge scores with real engagement in Postgres.
7. **Voice + avatar last** — Kokoro-FastAPI for narration; OpenVoice/XTTS only when a cloned influencer voice is needed; LivePortrait/SadTalker as a GPU-gated optional worker (highest compute, lowest reliability).

## Guardrails (non-negotiable)

- **Repurposing:** only the influencer's own videos, licensed, or public-domain material. Never download-and-repost other creators' work.
- **Voice/face cloning:** only voices/faces you own or have explicit rights to.
- **Platforms:** official APIs + OAuth for production posting. Unofficial APIs = research / throwaway accounts only.
- **Judge gate:** nothing publishes without passing the rubric (hook, niche fit, brand safety, factual accuracy). Failed drafts regenerate, they don't ship.
- **Warm-up:** new accounts post slowly at first — aggressive automation gets shadowbanned.
- **Keys/cost:** most of this needs LLM + TTS + image/video provider keys. Budget them per influencer before turning autonomy on.

## Open decisions (need the user)

1. **Niche / influencer persona** — what does this influencer talk about, in what voice? Everything (trend sources, templates, judge rubrics) hangs off this.
2. **First platform** — Facebook is already wired; is Instagram or TikTok next, or X?
3. **Orchestrator** — LangGraph or CrewAI?
4. **GPU?** — avatar + fast video work wants a GPU; CPU-only is fine for captions, templates, and posting.
5. **Keys** — OpenAI / Gemini / ElevenLabs / Pexels: which providers, and whose keys?
