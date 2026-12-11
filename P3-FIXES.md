# P3 fixes + Phase 3 preparation

Completed 2026-11-29. The P0→P3 roadmap is fully built; this closes the
honest gaps P3 left open and prepares Phase 3 so it is one decision away.
Nothing here makes a user decision (Postiz host, first platform, niche,
keys) — those are still the user's.

Tests: **478 OK** full suite (462 baseline + 16 new in
`backend/tests/test_p3_fixes.py`), ~138s, no regressions. Verified
independently by the coordinator: full suite re-run, services healthy,
proof artefacts read back.

---

## 1. P3 gap fixes

### (a) Caption template stamping

`generate_ai_video()` (`backend/manual/video_service.py`) now accepts
optional `page_id`, `ab_test_id`, `db`. When `page_id` is given, both the
classic path and the moneyprinter path stamp the rendered video onto a
draft `Post` via `_stamp_video_post()`: agent, page, `media_url` /
`media_urls` = video path, the `template_key` used for the burn,
`ab_test_id` when given, `content_type="video"`, `post_status="draft"`,
not approved — rendering never publishes. The return shape keeps every
file path and adds `post_id` / `template_key` / `ab_test_id` alongside.

Without `page_id` the render is exactly as before: local artefact only,
no Post (`post_id: None`). Target validation (`_resolve_video_post_target`)
runs **before** any render: `ab_test_id` without a page, an unknown page,
or an unknown ABTest raises `ValueError` and creates nothing.

Manual endpoint wired: `AiVideoRequest` gains `page_id` / `ab_test_id`;
the route validates page selection (400) and passes `db` through;
`ValueError` → 400.

Proof: `p3-fixes-proof/stamped-post.json` — Post 1, `bold_pop`,
`ab_test_id: 1`, draft, media verified 1080×1920 h264+aac, 15.88s, real
Kokoro narration (script is a canned stand-in — no LLM key in this env).

### (b) `run_cycle_v2` niche argument

`run_cycle_v2(..., niche=None, word_timings=None)`; the niche is written
into graph state, so `judge_node` uses it first (state → agent's stored
niche → 5.0s default, unchanged). `judge_node` also passes supplied
`word_timings` to `score_draft` and records `state["payoff_threshold_s"]`
(observable in run results); `analyze_node` already read
`state["niche"]`, so it sees the run niche too. Judge default stays 5.0s;
no seed changed. `POST /orchestrator/run-v2` accepts optional `niche`
and passes it through.

Proof: `p3-fixes-proof/niche-run.json` — same draft + same ~60s-gap word
timings; `documentary` → threshold 180.0, judge 100.0, published; no
niche → threshold 5.0, judge 70.0 (hard fail), held.

### (c) Trend sub-score plumbing

New `trend_score_for_keywords(keywords)` in
`backend/integrations/trends.py`: mean of the latest
`interest_over_time` value per keyword (Google Trends 0–100 scale),
clamped, labelled in the docstring as one fragile signal; returns `None`
— never a fallback number — on failure, missing pytrends, or no data.
Results (successes **and** failures) are cached 5 min per keyword set
(`clear_trend_cache()` for tests), because Trends data is daily-scale,
pytrends rate-limits hard, and a fresh network call per run would add
seconds to every cycle. `judge_node` is the call point (trend is a
sub-score input, fetched where sub-scores are computed, for the run's
topic as one keyword phrase), guarded so a Trends failure can never fail
a run; the value is stored as `state["trend_score"]` and flows into
`compute_subscores` and the persisted `SubScore` row. No new trend
sources.

Proof: `p3-fixes-proof/trend-score.json` — **real pytrends call, no data:
`None`**. Google returned HTTP 411
(`RuntimeError: Google Trends unavailable ... code 411`), recorded
verbatim. The helper is proven with stubbed data (mean of latest values
→ 70.0, clamps to 100, `None` on failure/empty/no keywords, 5-min cache)
and the failure path is proven live. Trend is `None` everywhere live
until Google Trends is reachable from a machine with network access.

---

## 2. Phase 3 preparation (docs + deploy package — nothing enabled)

### Postiz sidecar deployment package — `postiz/`

- `docker-compose.yml` — Postiz + Postgres 17-alpine + Redis 7.2 +
  Temporal 1.26.2 + Temporal-Postgres 16; 5 named volumes, 2 networks,
  ports bound to 127.0.0.1 only. Derived from repo-root
  `docker-compose.postiz.yml`, extended with provider credentials from
  `vendor/postiz-app/.env.example` / `docker-compose.yaml`. Deliberate
  deltas (documented in-file and in DEPLOY.md): no Spotlight /
  Temporal-UI / admin-tools / Elasticsearch; Redis gets a named volume
  the old file lacked; image `ghcr.io/gitroomhq/postiz-app:latest`.
- `.env.example` — every variable the compose references (verified:
  all 43 `${VAR}` references exist in it, none missing), each with a
  one-line comment; placeholders only, no real secrets. Includes the
  backend half (`POSTIZ_ENABLED` / `POSTIZ_BASE_URL` / `POSTIZ_API_KEY`)
  marked as belonging in the main repo `.env`, not this file. Instagram
  has no separate pair — it goes through `FACEBOOK_APP_ID` /
  `FACEBOOK_APP_SECRET`.
- `health-check.sh` — polls `GET {base}/api/public/v1/is-connected`
  (the exact endpoint the client uses, verified in
  `backend/integrations/postiz.py::is_connected()`), raw API key in
  `Authorization` (not Bearer). Distinct messages for missing key /
  401 / unreachable / timeout; exit 0/1. Syntax-checked; test-run with
  no server present — correctly exits 1 with a clear FAIL (a live 200
  was not observed; no server exists yet).
- `DEPLOY.md` — step-by-step for a plain Docker VPS: prerequisites,
  copy/fill/up, first admin + `DISABLE_REGISTRATION=true`, org API key,
  connecting one account, pointing the backend at it, end-to-end
  verification, troubleshooting (port in use, DB-password mismatch
  requiring volume wipe, 401, JWT-secret change, OAuth redirect
  mismatch), plus an assumptions section.
- Validation: `docker` / `docker compose` are **not available on this
  VM** (`docker compose config` could not be run — recorded in
  DEPLOY.md). Compose YAML parsed with Python `yaml.safe_load`: parses
  cleanly; no hard-coded secrets (all via `${...:?}` / `env_file`).
- `POSTIZ.md` updated: the "Running it" section now points at `postiz/`
  as the canonical deploy path; the client/API reference is untouched.

Honest notes: Postiz image tag could not be pinned — vendor compose
uses `latest`; vendor checkout reports v1.47.0 but that is the checkout
snapshot, not a published image tag. `latest` is used and flagged
explicitly. Temporal 1.26.2 and `DB=postgresql` kept from the repo-root
file; vendor now ships 1.28.1 with `DB=postgres12`. Neither variant was
run live here. Exact Postiz dashboard labels for org/API-key creation
were not verified against a running instance — DEPLOY.md says to follow
the UI. Pre-existing quirk carried over and flagged:
`temporal-postgresql` uses the vendor's literal password `temporal`,
reachable only on the internal network.

### First-platform readiness checklists — `docs/PHASE3-PLATFORMS.md`

One section each for Instagram, TikTok, X, YouTube: developer-app needs,
review/approval + realistic timelines, credentials and where they go
(Postiz `.env` vs dashboard vs main `.env`), what is already wired
(Postiz covers the publish path; official APIs only — no unofficial
posting, ever), and what is NOT ready. No platform recommended — that is
the user's decision.

Key timeline findings (sources cited in the doc): Meta App Review up to
20 business days/round (Nov 2026, doubled from 10), full IG permission
set ~2–6 weeks; TikTok app review several days–2 weeks + separate
Content Posting audit, posts private until audit passes; X has no human
review but is pay-per-use only since Feb 2026 (old Basic $200 / Pro
$5,000 tiers closed to new signups — verify pricing at decision time);
YouTube OAuth verification ~3–5 vs ~10 business days by source,
compliance audit has **no published timeline** (reports: weeks–months),
uploads from post-Jul-2020 projects stay private until it passes.
Approval timelines vary by submission and rejections restart the clock.

---

## 3. What Phase 3 still needs from the user

- **Postiz host decision** — a Docker VPS (the `postiz/` package is
  ready to copy onto one) vs Postiz Cloud ($29/mo+, not used by default).
- **First platform after Facebook** — Instagram, TikTok, X, or YouTube
  (checklists in `docs/PHASE3-PLATFORMS.md`; developer-app approvals can
  take weeks — start early).
- **Niche + 5–10 example posts** in the influencer's own voice (still
  the single most important missing input).
- **Keys** — LLM key, Pexels key (stock footage), image-provider key
  (optional AI images).
- **Warm-vs-bold default tone** — still undecided.

## 4. Honest gaps that remain

- Trend is genuinely unavailable from this VM (Google 411 / blocked
  network). Plumbing proven with stubbed data + failure path proven
  live; a real score needs a networked host or a different trends source
  (not added — out of scope).
- No LLM key: proof/test scripts use canned stand-ins; voice + render
  are real. A live Studio `/ai-video` call still fails loudly without a
  key, as before.
- Per-run trend fetch cost: the 5-min cache bounds it to ~one failed call
  per 5 min per topic, but the first `judge_node` call in a fresh process
  still pays a few seconds of network timeout. If that ever matters, the
  fetch could move to the research node or an async job — not changed now.
- `flow` is still `None` for text drafts (no word timings in the graph);
  clip sub-score rows still have no producer; pacing measured updates
  still no-op until a timing-bearing metric exists; `run_cycle_v2` now
  accepts `niche`, closing that P3 gap.

Nothing committed or pushed.
