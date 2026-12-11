# Hardening Build — autonomous influencer, no-human-interaction pass

Built 2026-11-29 (coordinator session starting 02:13 EST). Four workstreams:
A design research, B template bank, C human-voice prompt pack, D manual Studio
parity. Nothing committed or pushed. Phase 1 + Phase 2 (176 tests) is the base;
this build adds 69 tests → **245 total, all passing** (verified by the
coordinator: `.venv/bin/python -m unittest discover -s backend/tests`, 40.9 s;
`npx tsc --noEmit` clean).

## A. Design research — `docs/DESIGN-SPECS.md`
Public sources only (no login walls, no private data). Confirms the five
canvas sizes with two corrections: X link card is 1200×**628** (not 630), and
Facebook quote cards should be square/portrait — 1200×630 is for link
previews only. Safe zones (60 px minimum edge padding at 1080 wide; story
text inside the central 1080×1330 block), font ranges (headline 48–96 px,
quote hero 70–90 px, small-print floor 24 px), line lengths (body ~30–45 cpl
inside images), WCAG AA contrast (4.5:1 normal / 3:1 large), watermark
placement (bottom-right default, 3–5% of width, 40–60% opacity), full
carousel anatomy (cover → context → one idea per slide → summary → single-CTA
end), story placement. Limits: X/IG/Facebook post pages are login-walled — no
individual post was opened; X-card anatomy comes from card-generator tools
and specs, not a live X page; Meta's docs were not fetched directly — re-verify
against Meta's Ads Guide before locking the spec; 3:4 (1080×1440) API
acceptance should be re-checked before shipping it.

## B. Template bank — 22 templates, both engines
`docs/TEMPLATE-BANK.md` has the full list. Original 6 + 16 new:
`minimal_dark`, `minimal_white`, `serif_quote`, `portrait_quote` 1080×1350,
`x_post_light`, `x_post_square`, `gradient_bar`, `gradient_top_bar`,
`stat_card`, `question_card`, `question_binary`, `carousel_cover` /
`carousel_body` / `carousel_end` (1080×1350, one family —
`render_carousel_set()` returns cover + N body + end), `mono_type`,
`story_headline` 1080×1920. Families: minimal, bold typography, serif quote,
X-style, news headline, story, gradient bar, stat, question/poll, carousel.
Every template renders in **both** Pillow (`backend/media_engine/providers/
phase2_templates.py`) and Satori (`frontend/web/src/app/api/templates/route.ts`).
X-card fix: name font 24 px → 32 px (spec 30–34).

**Fonts — bundled locally, all OFL-1.1** (`backend/media_engine/fonts/` +
`frontend/web/public/fonts/`, sources in `backend/media_engine/fonts/README.md`,
fetched 2026-11-29 from google/fonts `main` @ `5026800714d07231937d92eb4cceabf06e05d74e`):
Archivo (variable), Archivo Black, Inter (variable), IBM Plex Mono Regular +
Bold, Source Serif 4 + Italic (variable), plus pre-vendored Playfair Display,
Montserrat, Oswald, Caveat. No hotlinking at render time. Gotcha found by
visual check: Montserrat's default `wght` axis is 100 (Thin), so Pillow pins
`wght` to 400 unless asked; Satori can't set variation axes, so Satori body
text uses Inter instead. Layouts match; glyph shapes differ slightly.

**Colors:** every template takes per-render text / accent / background params;
per-influencer defaults live on the Agent (`template_colors` JSON) and flow
through the adapt step and manual renders. Palettes pass WCAG AA ≥ 4.5:1
(asserted in tests).

**Watermark:** per-influencer (`watermark_enabled` default True,
`watermark_text` = handle, `watermark_position` bottom-right default,
optional `watermark_logo` local path). Rendered on template PNGs and on
burned-in video captions (FFmpeg `drawtext` in `backend/captions/burn.py`).
Tests prove ON changes pixels and OFF is byte-identical to plain. No
logo-upload endpoint yet — logo is a local-path field only.

**Registry:** `GET /templates` entries carry name, family, engines, sizes,
fonts, palette, preview text, carousel-family flag; `GET /templates/{id}/preview`
accepts colour + watermark query params; `GET /templates/carousel/set` renders
a whole set. Frontend Templates page shows all 22 with live previews, palette
swatches, fonts, engines, spec refs.

## C. Human-voice prompt pack — `backend/prompts/` (version 1)
Provider-agnostic text files the engine actually loads (not docs-only):
`system.md` (core + 6-step self-check incl. re-reading the draft against the
banned list), `facebook.md` / `x.md` / `instagram.md` / `story.md` (caption
formulas: hook first, story beats, one question/CTA ending, length targets,
hashtag + emoji rules), `tone_bold.md` / `tone_warm.md` / `tone_news.md`,
`banned_patterns.md` — **54 entries**, the single source of truth (every
brief-required tell plus research extras: leverage, seamless, robust, pivotal,
"let's dive in", etc., each with a one-line why).
`backend/prompts/loader.py`: `load_pack()`, `pack_versions()`,
`banned_patterns()`, `find_banned()` / `scan_text()`, `resolve_platform()` /
`resolve_tone()` (clean fallback facebook/warm), `compose_system_prompt(
platform, tone, persona, agent_name, agent_style_text)` — core + platform
formula + tone + persona block (username, adjectives, bio, topics, up to 5
post examples, style.post rules, per `docs/PERSONA.md`).
`ContentGenerationEngine._generate` composes the system prompt from the pack
and passes it to the provider (OpenAI/Gemini/Anthropic/local — same text).
`docs/HUMAN-VOICE.md` states the rules in plain words.
Caveats: the banned list is referenced by name in the prompt, NOT pasted in
(pasting it would put every banned word into the prompt text); the
deterministic judge is the backstop that catches a banned draft. No live
generation verified (no keys) — whether a real model follows the self-check
still needs a keyed run. Default tone skews bold (`ViralPostSpec.tone`
defaults to `["funny", "engaging", "short"]` → bold); if warm should be the
true default, the spec default or resolution order needs a decision. Agent
style text is appended verbatim — a banned word inside an agent's own fields
would reach the prompt (no sanitising, by design).

## D. Manual Studio parity — whatever the AI can do, the user can do by hand
New `backend/api/routes/manual.py` (prefix `/manual`) + `backend/manual/
service.py` + `backend/manual/video_service.py`, reusing the orchestrator's
services (one code path — no duplicated engine). Frontend: `ManualStudio`
component in the existing Studio page; Scheduler page links to it.

| Manual action | Endpoint | Reuses |
|---|---|---|
| Type a post (text, template, pages, post now / schedule) | `POST /manual/typed` | `Post` model + `dispatch_post` + guardrails; `render_template` |
| Prompt/topic → draft (judge-scored, shown) | `POST /manual/draft`, `POST /manual/draft/approve` | `ContentGenerationEngine` + `judge.score_draft` |
| Link → post | `POST /manual/link` | `integrations/discovery.extract_article` (Trafilatura) + engine + judge |
| Link/prompt → AI video | `POST /manual/ai-video` | engine (`reel_script`) → Kokoro TTS → FFmpeg + `captions/burn.burn_in` |
| Long video → shorts | `POST /manual/long-to-shorts` (202) + `GET /manual/long-to-shorts/{task_id}` | existing `video_pipeline.long_to_shorts` Celery task |
| Upload media | `POST /manual/upload` | `LocalMediaStorage.put_bytes` → `/media-files/manual_uploads/user_<id>/…` |
| Pages picker | `GET /manual/pages?agent_id=` | `Agent.pages` M2M (Phase 2) |

Rules enforced: typed manual posts bypass the judge (user's own words,
guardrails only); every AI-assisted draft is judge-scored, score + reasons
returned, failing drafts held (422 on approve, nothing created); scheduling
reuses the existing scheduled-Post mechanism (`post_status="scheduled"` +
`scheduled_time`); page selection validated against the influencer's selected
pages (unknown → 400). AI video without keys → clear 400, never a fake video.

## Verification (coordinator, 2026-11-29)
| Check | Result |
|---|---|
| `.venv/bin/python -m unittest discover -s backend/tests` | **245 OK** (176 + 23 manual + 15 prompt pack + 31 template bank), 40.9 s |
| `npx tsc --noEmit` (frontend/web) | clean, exit 0 |
| Migrations on dev SQLite | new Agent columns present (`template_colors`, `watermark_enabled`, `watermark_text`, `watermark_position`, `watermark_logo`) |
| Backend restarted once (uvicorn, log `/tmp/agentic-backend.log`, left running) | `/health` → `{"status":"ok","db_ok":true,"broker_ok":true}` |
| Unauthenticated | `GET /templates`, `/manual/pages`, `/influencers` → 401 |
| Authenticated (demo@local) | `GET /templates` → 22 entries; `GET /templates/stat_card/preview` → 200, real 1080×1080 PNG (17,376 B); `GET /manual/pages?agent_id=1` → the influencer's Facebook page |
| Frontend | `/login` → 200; Templates + Studio pages screenshotted signed-in (see below) |
| Kokoro TTS :8880 | found DOWN during verification (no process; likely died under load); restarted, `/health` → 200 (model loads lazily on first synthesis) |

Screenshots (signed in as demo@local, 1440×900):
- `wiring-proof/hardening-templates.png` — Templates page, 22 templates, live
  previews, palette swatches, spec refs.
- `wiring-proof/hardening-studio.png` — Studio page, "Manual Studio — do it
  by hand" with influencer + page picker and type-a-post box.

## Enabled / disabled by default
- Enabled: 22-template bank (Pillow + Satori), local fonts, per-render colours,
  watermark (ON by default, per influencer), prompt pack v1 (loaded by the
  engine for every generation), manual Studio (all flows), carousel sets.
- Disabled by default: AI image generation (`AI_IMAGE_ENABLED=false`); AI
  video needs LLM + Kokoro keys (clear error without them); no new platform
  enabled — Facebook only; Postiz sidecar wired but not enabled.
- Judge gate always applies to AI drafts (manual typed posts exempt — user's
  own words). Approval gate toggleable, default autonomous.

## What still needs keys / GPU / approvals / the user
- An LLM key: live generation (does the model follow the prompt pack's
  self-check?), LLM moment scoring, AI video render path end-to-end.
- Kokoro TTS configured (`KOKORO_BASE_URL`) for AI-video voice; the service
  itself is up on :8880 but the backend flag is unset = disabled in the main
  backend.
- A GPU host for avatars/talking heads (still clone-only, gated off).
- Platform approvals + a Docker host for the Postiz sidecar before any new
  platform is enabled (Phase 3).
- Decisions: warm vs bold as the true default tone; the influencer's niche +
  5–10 post examples in their own voice (still the single most important
  missing input).
- Re-checks flagged by research: Meta's Ads Guide before locking design
  specs; 3:4 (1080×1440) API acceptance; screenshot capture against a public
  URL from a machine whose browser reaches the internet (VM proxy limit,
  known since Phase 2).
