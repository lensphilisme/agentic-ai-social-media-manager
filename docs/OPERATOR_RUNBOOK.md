# Operator runbook

Day-to-day operations for the Agentic AI Social Media Manager production
deployment: what runs where, how it is deployed and rolled back, every
environment variable, health checks, quotas, backup/export, and the known
failure modes with their fixes.

Companion docs: [DEPLOYMENT.md](DEPLOYMENT.md) (deployment detail, free-cron
tick, durable media, gateway, Facebook Login setup),
[META_APP_REVIEW.md](META_APP_REVIEW.md) (App Review submission pack),
[OPERATIONS.md](OPERATIONS.md) (activity/alerts/export API).

**Verification note (2026-12-19; §12 added Wave 49 sync, extended Wave 65 sync for Waves 13–62, Wave 78 sync for Waves 13–76, Wave 102 sync 2026-12-21 for Waves 13–99, Wave 112 sync 2026-12-21 for Waves 100–112 and Wave 119 sync 2026-12-21 for Waves 106–116 (no Wave 117/118 log entry at that sync) — §12 items are live only after that push):** claims below were checked against the
code and config in this repo (`config/settings.py`, `.env.example`,
`backend/Dockerfile`, `.github/workflows/cron-tick.yml`, route code).
Anything that lives only in a provider dashboard (Vercel/Render/Neon/GitHub
settings) or was not re-checked live is marked **UNVERIFIED**. No secret
values appear in this document — names and purposes only. Never paste a
secret value into chat, a commit, or this file.

## 1. Architecture

```
Browser
  |
  v
Vercel — Next.js frontend (frontend/web/)
  https://agentic-ai-social-media-manager.vercel.app
  - Same-origin proxy route /api/backend/[...path] forwards to the backend,
    HMAC-signing requests with PROXY_SHARED_SECRET (frontend server only).
  |
  v
Render — FastAPI backend, single free web service (backend/, uvicorn :8000)
  https://agentic-ai-backend-nffo.onrender.com
  - No Celery worker/beat in production; background work runs in-process.
  - Ephemeral disk: anything written locally is lost on redeploy/restart.
  |
  +--> Neon — PostgreSQL (app data + media blobs when MEDIA_STORAGE=db)
  +--> Meta Graph API — Facebook Pages + linked Instagram professional accounts
  +--> AI providers — Muse gateway (AI_PROVIDER=muse) and/or
  |    Gemini / OpenAI / Anthropic / Groq keys
  +--> edge-tts — free in-process narration (no key, no extra service)

GitHub Actions (.github/workflows/cron-tick.yml)
  - POSTs /internal/cron/tick every 5 minutes (X-Cron-Secret header).
    This is the production clock: publish-due, scheduler, agent cycles,
    engagement, analytics. See §7.4.
```

Key properties, verified in code:

- **Frontend** is Next.js (`frontend/web/package.json`); it never holds
  backend secrets. Server-side env only (`API_BASE_URL`,
  `PROXY_SHARED_SECRET`); anything prefixed `NEXT_PUBLIC_` is shipped to
  the browser.
- **Backend** is FastAPI (`backend/api/main.py`), containerised by
  `backend/Dockerfile` (Python 3.12, ffmpeg, Node 22, Playwright Chromium).
  The image copies `backend/`, `config/`, `data/` (niche/viral banks),
  `motion-design/`, and `facebook-mcp-server/*.py` — a new top-level
  directory the backend reads at runtime must be added to the Dockerfile
  or it will 500 in production.
- **Database** is PostgreSQL on Neon via `DATABASE_URL`. Migrations are
  additive (`python -m backend.db.migrate`, no Alembic downgrade path);
  `AUTO_MIGRATE` runs them at API startup when enabled. There is **no
  down-migration**: rollback of schema means restoring a backup (§4, §9).
- **Media** on Render must be `MEDIA_STORAGE=db` (bytes in Postgres
  `media_blobs`, served at `/media-files/<key>` with Range support) or
  `s3`. `local` on Render loses media on every redeploy. `auto` picks
  `s3` if fully configured, else `db` in production on Postgres, else
  `local`. Detail: [DEPLOYMENT.md](DEPLOYMENT.md) "Durable media".
- **Redis/Celery** exist for the Docker Compose deployment
  (`docker-compose.yml`, workers + beat) but are **not** part of the free
  production deployment; the cron tick replaces beat. `/health` still
  reports `broker_ok` (true when `CELERY_ALWAYS_EAGER` is on, else it
  pings `REDIS_URL`) — see §8.
- **Autonomy defaults:** the human approval gate defaults to autonomous
  (`REQUIRE_HUMAN_APPROVAL=false`, per-agent override in guardrails); the
  self-judge gate always applies. Do not claim "nothing publishes without
  human approval" unless the gate has actually been turned on.

**UNVERIFIED (dashboard-only, not in repo):** there is no `vercel.json`,
`render.yaml`, or Neon config in this repo, so the Vercel project's root
directory/build settings, the Render service's build/start commands, plan,
region and auto-deploy branch, and the Neon project's plan/branch/backup
settings cannot be confirmed from code. Confirm them in each dashboard
before relying on them; if you change them, record the change here.

## 2. Deploy

Production deploys are driven by pushing to GitHub; Vercel (frontend) and
Render (backend) each rebuild from the pushed commit. **UNVERIFIED:** the
exact auto-deploy branch/trigger per service is dashboard config (see §1).

### 2.1 Snapshot push procedure (summary)

Work is built and gated locally in waves and pushed as one snapshot when
the owner gives the word — not pushed incrementally while building.
**UNVERIFIED:** there is no snapshot/push script in this repo; the steps
below are the operating convention, not an automated pipeline. Re-verify
against the actual push tooling before a release.

1. **Freeze the manifest.** List every changed/added file in the wave
   (including binaries/assets and `backend/requirements.lock` if
   dependencies changed). Nothing outside the manifest ships; nothing in
   it is left behind.
2. **Gate locally.** Backend test suite, frontend lint/typecheck/build,
   and template/content QA (inspect actual slides/frames — publishing
   proof alone is not a pass). Fix to zero known bugs before pushing.
3. **Check env impact.** Any new env var in `config/settings.py` must be
   added to `.env.example` (name + purpose, no value) and to the table in
   §3, and set in the Render/Vercel dashboards **before** the push if the
   new code requires it at startup.
4. **Push once, on the owner's word.** One push of the whole manifest.
   If an approval card/tap is required and it times out, say so plainly
   and re-send — a dead card never takes effect.
5. **Watch both deploys.** Vercel deployment reaches Ready; Render deploy
   finishes and the service restarts cleanly (check Render logs for
   migration/startup errors).
6. **Verify live (§8).** `GET /health` on the backend, frontend loads,
   login works, cron tick succeeds (GitHub Actions run green or manual
   `workflow_dispatch`), gateway pending-count responds. Then prove the
   wave's actual feature with real output (a post/slide/frame you can
   see), not just delivery IDs.
7. **Record it.** Note commit SHA, date, and what was proven live. If
   live proof fails, say which part failed — do not report the wave as
   done on local gates alone.

### 2.2 Local / Docker Compose

- No-Docker dev: `.env.nodocker` (see `backend/README.md`).
- Compose: `docker compose up --build -d` runs Postgres, Redis, a one-shot
  `migrate` service, API, workers, beat, frontend. Production Compose
  requirements and hardening: [DEPLOYMENT.md](DEPLOYMENT.md).
- Disposable release fixture: `python scripts/verify-release.py`
  (migrations twice, tenant isolation, backup/restore mechanics; no
  Facebook/AI calls).

## 3. Environment variables

Names and purposes only — **never record values here**. Source of truth:
`config/settings.py` (backend), `.env.example`, and
`frontend/web/src` (`process.env`). "Where" = which service's dashboard
holds it. Secrets must never get a `NEXT_PUBLIC_` prefix.

### 3.1 Core / backend (Render)

| Name | Purpose |
|---|---|
| `ENVIRONMENT` | Runtime environment label (e.g. production vs local); secure cookies auto-enable outside local/dev/test. |
| `DATABASE_URL` | PostgreSQL connection string (Neon in prod). Secret. |
| `REDIS_URL` | Redis for Celery/rate limits in Compose deployments; not the prod clock (cron tick is). |
| `PUBLIC_BASE_URL` | Backend public origin for signed media URLs Instagram fetches. On Render set to the backend URL; falls back to `RENDER_EXTERNAL_URL` (injected by Render) when unset. |
| `RENDER_EXTERNAL_URL` | Injected by Render automatically; do not set by hand. |
| `TOKEN_ENCRYPTION_KEY` | Fernet key encrypting stored Page tokens/TOTP secrets. Required; keep across restarts, back up separately (§9). Secret. |
| `PREVIOUS_TOKEN_ENCRYPTION_KEY` | Old Fernet key, only during key rotation (see `backend/README.md`). Secret. |
| `ALLOW_LEGACY_PLAINTEXT_TOKENS` | Temporary migration opt-in for old plaintext Page tokens; keep `false` normally. |
| `PROXY_SHARED_SECRET` | HMAC secret between Next.js proxy and backend. Same value on frontend (server-side) and backend. Secret. |
| `TRUSTED_CLIENT_IP_HEADER` | Optional; same header name on frontend **and** backend, only if the HTTPS edge overwrites it on every request and direct Next.js access is blocked. Otherwise leave unset (§ DEPLOYMENT.md). |
| `CORS_ALLOW_ORIGINS` | Allowed browser origins (the frontend HTTPS origin in prod). |
| `RATE_LIMIT_PER_MINUTE` | Base API rate limit (default 120; read/gateway limits floor at 600, login 10, cron 30 — `backend/api/main.py`). |
| `AUTH_SESSION_HOURS` | Session lifetime (default 12). |
| `AUTH_COOKIE_SECURE` | Secure session cookies; required behind HTTPS in prod. |
| `AUTO_MIGRATE` | Run additive migrations at API startup. Off in Compose (dedicated migrate service); on for the single Render service. |
| `ENV_FILE` | Optional explicit env-file path override (local dev). |
| `POSTGRES_PASSWORD` | Compose-only Postgres password. Secret. |
| `CELERY_ALWAYS_EAGER` | Dev/test: run Celery tasks in-process (no Redis/worker). |
| `DEV_BACKGROUND_TICKS` / `DEV_ORCHESTRATOR_INTERVAL_SECONDS` | Dev-only in-process orchestrator loop. Never in prod. |
| `GENERATION_CONCURRENCY` | Per-user concurrent generation cap (default 2; §10). |
| `ORCHESTRATOR_ENABLED` | Enables per-agent cycles in tick/beat (default true). |
| `REQUIRE_HUMAN_APPROVAL` | Global human approval gate; default `false` = autonomous (per-agent override exists). |
| `AI_IMAGE_ENABLED` | AI image generation master switch; default off (quote images are always template PNGs). |

### 3.2 Cron tick + Muse gateway (Render; `CRON_SECRET` also in GitHub Actions secrets)

| Name | Purpose |
|---|---|
| `CRON_SECRET` | Shared secret for `POST /internal/cron/tick` and `/internal/gateway/*` (header `X-Cron-Secret`). Long random value, ≥32 chars. Unset = endpoints 503; wrong = 401. Same value in Render env and GitHub repo Actions secret. Secret — rotate by changing both places, never via chat. |
| `CRON_TICK_BUDGET_S` | Budget after which optional tick work is not started (default 240). |
| `CRON_TICK_MAX_GENERATION_SLOTS` | Max generations started per tick across agents (default 2); rest defer. |
| `CRON_PUBLISH_DEADLINE_S` | How long a tick waits on publish-due before moving on (default 120; publishing continues in background). |
| `MUSE_GATEWAY_TIMEOUT_S` | How long a gateway text call waits for the agent before falling back (default 240). |
| `MUSE_GATEWAY_MAX_PENDING` | Global gateway queue cap (default 20). |
| `MUSE_GATEWAY_MAX_PENDING_PER_USER` | Per-account gateway queue cap (default 8). |
| `MUSE_GATEWAY_MAX_PROMPT_CHARS` | Prompt size cap at enqueue (default 60000). |
| `MUSE_GATEWAY_MAX_PARAMS_BYTES` | Serialized params cap at enqueue (default 16384). |

### 3.3 Meta / Facebook Login (Render only — never frontend)

| Name | Purpose |
|---|---|
| `META_APP_ID` | Meta app id (App settings → Basic). Both id+secret unset = Facebook Login disabled (503), manual token flow still works. |
| `META_APP_SECRET` | Meta app secret; also verifies the data-deletion callback `signed_request`. Backend only. Secret. |
| `META_OAUTH_REDIRECT_URI` | Must match a Valid OAuth Redirect URI in the Meta dashboard character for character. Default is the production `/pages/connect/callback` URL. |
| `FACEBOOK_GRAPH_API_VERSION` | Graph API version (default `v23.0`). |
| `FACEBOOK_MCP_SERVER_PATH` / `FACEBOOK_MCP_PYTHON` | Facebook MCP server location/interpreter (local/Compose). |

### 3.4 AI providers (Render; per-user keys saved in-app override these)

| Name | Purpose |
|---|---|
| `AI_PROVIDER` | `openai` \| `anthropic` \| `gemini` \| `groq` \| `muse` (live gateway, no paid key). |
| `OPENAI_API_KEY` / `OPENAI_TEXT_MODEL` / `OPENAI_IMAGE_MODEL` (+ `*_FALLBACKS`) | OpenAI key and model selection. Key is secret. |
| `ANTHROPIC_API_KEY` / `ANTHROPIC_TEXT_MODEL` | Anthropic fallback. Key is secret. |
| `GEMINI_API_KEY` / `GEMINI_TEXT_MODEL` / `GEMINI_VISION_MODEL` / `GEMINI_VIDEO_MODEL` / `GEMINI_IMAGE_MODEL` / `GEMINI_IMAGEN_*_MODEL` / `GEMINI_VEO_*_MODEL` | Gemini key and per-capability models. Key is secret. |
| `GROQ_API_KEY` / `GROQ_TEXT_MODEL` | Groq (free tier). Key is secret. |
| `STABILITY_API_KEY` + `STABILITY_*` | Optional StabilityAI image service. Key is secret. |
| `STABLE_DIFFUSION_API_URL` | Optional local Automatic1111 endpoint. |
| `FAL_API_KEY` / `FAL_MODEL` / `FAL_IMAGE_MODEL` / `FAL_RESOLUTION` / `FAL_MAX_CLIPS` / `FAL_POLL_TIMEOUT_S` / `FAL_POLL_INTERVAL_S` / `AI_VIDEO_PROVIDER` | Optional paid AI-video engine (fal.ai). No key = clear error, never a fake video. Key is secret. |

### 3.5 Media storage (Render)

| Name | Purpose |
|---|---|
| `MEDIA_STORAGE` | `auto` (default) \| `db` \| `local` \| `s3`. On Render: `db` (or unset/auto) — never `local`. |
| `MEDIA_LOCAL_DIR` | Local media directory (dev/Compose volume). |
| `MEDIA_DB_MAX_FILE_BYTES` | Per-file DB media cap (default 32 MiB). |
| `MEDIA_DB_MAX_TOTAL_BYTES` | Total DB media cap (default 350 MiB; Neon free ≈0.5 GB incl. app data). |
| `MEDIA_DB_MAX_OWNER_BYTES` | Per-owner DB media cap (default 175 MiB). Writes past a cap fail loudly; nothing is silently evicted. |
| `S3_ENDPOINT_URL` / `S3_REGION` / `S3_BUCKET` / `S3_ACCESS_KEY_ID` / `S3_SECRET_ACCESS_KEY` / `S3_PUBLIC_BASE_URL` | Optional S3-compatible storage; keep the bucket private. Keys are secret. |

### 3.6 Voice / video (Render)

| Name | Purpose |
|---|---|
| `TTS_PROVIDER` | `auto` (default: Kokoro if configured, else free edge-tts) \| `kokoro` \| `edge` \| `none` (narration off, clear error). |
| `KOKORO_BASE_URL` | Optional Kokoro TTS microservice; unset in prod, edge-tts covers narration. |
| `TTS_TIMEOUT_S` | Per-attempt TTS timeout (default 120). |
| `WHISPER_MODEL` / `WHISPER_DEVICE` / `WHISPER_COMPUTE_TYPE` / `CAPTION_MAX_CHARS` | Caption transcription settings (CPU-safe defaults). |
| `REMOTION_ENABLED` / `REMOTION_SERVICE_URL`, `AVATAR_ENABLED`, `VIDEO_PIPELINE_ENABLED` | Optional video subsystems; avatar is GPU-gated, off on CPU. |

### 3.7 Optional platform integrations (off by default; enable only with credentials + review)

`POSTIZ_ENABLED` / `POSTIZ_BASE_URL` / `POSTIZ_API_KEY`,
`X_API_KEY` / `X_API_SECRET` / `X_ACCESS_TOKEN` / `X_ACCESS_TOKEN_SECRET`,
`YOUTUBE_CREDENTIALS_FILE`, `TIKTOK_MS_TOKEN` (research only, never
posting). All keys/tokens are secret.

### 3.8 Frontend (Vercel)

| Name | Purpose |
|---|---|
| `API_BASE_URL` | Backend origin the Next.js server proxy forwards to. Server-side only. |
| `NEXT_PUBLIC_API_BASE_URL` | Public fallback/base for API calls; browser-visible — never put a secret here. |
| `PROXY_SHARED_SECRET` | Same value as backend (§3.1). Server-side only, no `NEXT_PUBLIC_` prefix. Secret. |
| `TRUSTED_CLIENT_IP_HEADER` | Same value as backend, only under the §3.1 conditions. |
| `NEXT_PUBLIC_DEMO_USER_ID` | Demo user id used by some pages (defaults to 1). Browser-visible; not a credential. |

## 4. Rollback

Decide first whether the bad deploy touched **schema or data** — that
changes everything, because migrations are additive-only with no downgrade.
Full detail — what breaks on old code, irreversible changes, and the
backup-first procedure: [MIGRATION_SAFETY.md](MIGRATION_SAFETY.md).

1. **Stop the bleeding.** If agents are publishing wrongly, pause them
   (per-agent pause in the UI, or `ORCHESTRATOR_ENABLED=false` on Render
   + restart) before rolling back. Do not blindly re-send timed-out
   external writes: a post marked `uncertain` must be reconciled against
   Facebook first (`POST /posts/{id}/reconcile`, see `backend/README.md`);
   an Instagram retry never re-sends Facebook (§7.1).
2. **Frontend (Vercel):** promote the previous known-good deployment in
   the Vercel dashboard (Deployments → previous → Promote), or push a
   revert commit. **UNVERIFIED:** dashboard steps/retention depend on the
   Vercel plan; confirm a previous deployment still exists before
   relying on this.
3. **Backend (Render):** redeploy the previous known-good commit (Render
   dashboard rollback/redeploy, or push a revert). **UNVERIFIED:** same
   dashboard caveat. Watch logs through startup + migrations.
4. **Schema/data:** additive migrations usually let old code run against
   the new schema. If the deploy corrupted data or a migration is
   incompatible, restore the pre-deploy backup into an isolated database
   first, verify, then switch (§9). Never hand-edit production tables to
   "undo" a migration without a backup.
5. **Env vars:** if the release added/changed env vars, revert them in
   the dashboards as part of rollback; a stale required var can keep the
   old code from starting, and a removed secret breaks auth silently.
6. **Verify:** §8 checks, plus confirm the cron tick is green again and
   no post is stuck `uncertain`/`retrying` from the bad window.
7. **Record** what was rolled back, to which commit, and what data (if
   any) was lost or reconciled.

## 5. Meta App Review

Full pack: **[META_APP_REVIEW.md](META_APP_REVIEW.md)** — permissions and
why each is needed, app-settings checklist, paste-ready reviewer
instructions, screencast script, privacy/terms/data-deletion check, and
pre-submission blockers. Summary of the operator steps:

1. Until advanced access is approved, only app admins/developers/testers
   can complete Facebook Login; everyone else uses the manual token flow.
   Do not add unapproved scopes to `FACEBOOK_LOGIN_SCOPES`
   (`backend/integrations/facebook/oauth.py`) for general users.
2. Submission 1 = the six permissions requested today
   (`pages_show_list`, `pages_read_engagement`, `pages_manage_posts`,
   `pages_manage_engagement`, `instagram_basic`,
   `instagram_content_publish`). Submission 2 (messaging, IG insights,
   Page Public Content Access) only in the release that adds those scopes.
3. Owner tasks before submitting: app settings/URLs/icon per the
   checklist, reviewer app account + Facebook test user + test Page with
   linked IG professional account (seeded), screencast recorded on the
   test Page, Business Verification if the dashboard requires it.
   Credentials go only in Meta's own test-user fields — never in the repo.
4. A human submits in the Meta App Dashboard; nothing is submitted
   automatically. **UNVERIFIED:** current review status/approval state
   lives in the dashboard, not the repo — check there, not here.

## 6. Data-deletion callback registration

Two distinct URLs — do not mix them up:

| What | URL |
|---|---|
| Data Deletion **Callback** URL (Meta POSTs `signed_request` here) | `https://agentic-ai-backend-nffo.onrender.com/facebook/data-deletion-callback` |
| Data Deletion **Instructions** URL (human-readable page) | `https://agentic-ai-social-media-manager.vercel.app/data-deletion` |

Register in Meta App Dashboard → App settings → Basic → User Data
Deletion: choose the callback option and paste the callback URL (backend
host, not the Vercel frontend). Also set Privacy Policy
`https://agentic-ai-social-media-manager.vercel.app/privacy` and Terms
`https://agentic-ai-social-media-manager.vercel.app/terms` there, and the
Valid OAuth Redirect URI
`https://agentic-ai-social-media-manager.vercel.app/pages/connect/callback`
under Facebook Login → Settings.

How it behaves (verified in `backend/api/routes/data_deletion.py`): the
callback verifies the `signed_request` HMAC-SHA256 with `META_APP_SECRET`,
deletes the Facebook connection data for that app-scoped user id (stored
Page tokens, linked Instagram ids, Meta-fetched comments/analytics/metrics;
agents paused, queued posts cancelled; app account and user-created
content kept), and returns `{url, confirmation_code}` with status at
`/facebook/data-deletion-status/<code>`. Caveat: Pages connected by manual
token paste (or before the app-scoped id was stored) have no stored
app-scoped id and cannot be matched by the callback until reconnected via
Facebook Login — disconnect/account deletion covers them.

**Replay / freshness (Wave 8 decision).** A `signed_request` is a bearer
credential, so the callback also checks its `issued_at`: older than
**7 days**, or more than **5 minutes** in the future (clock skew), is
rejected `400` with the same generic error as a bad signature. The
window is deliberately wide — Meta retries failed callbacks and this
backend has multi-day outage modes (free-tier pause/spin-down), so a
minutes-tight window could reject a genuine deletion request and retain
data the person asked to delete. That is safe because delivery is
idempotent: each request is keyed by a unique hash of
(app-scoped id, `issued_at`), and an exact replay inside the window
returns the **original** confirmation code while deleting, counting, and
recording nothing again — a captured copy replayed after the person
reconnects cannot disconnect the new connection. A genuinely new Meta
request carries a new `issued_at` and deletes normally. Tradeoff
accepted: a first delivery (or replay) arriving more than 7 days after
`issued_at` is rejected; if the original already succeeded, the deletion
stands and its status URL keeps working, and the person can always
re-request deletion in Facebook settings or by email. Constants:
`MAX_SIGNED_REQUEST_AGE_SECONDS` / `MAX_FUTURE_SKEW_SECONDS` in
`backend/integrations/facebook/data_deletion.py` — tighten only if
Meta's retry horizon and our worst outage are both known to be shorter.
**UNVERIFIED:** whether the callback URL is currently registered in the
dashboard — confirm there after any domain/host change, and re-register
if the backend URL ever changes.

## 7. Troubleshooting

### 7.1 Instagram error 2207076 (media download failed)

Meaning: Instagram's fetcher could not download the media URL it was
given. Verified causes/handling in `backend/integrations/instagram.py`:

- **Signed backend URL rejected / cold start:** Instagram's fetcher
  rejects the signed backend URL in production and a spun-down free-tier
  backend can exceed Meta's fetch timeout. The code therefore prefers an
  **unpublished Facebook Page video → Meta CDN `source` URL**, polling
  until the FB video reports `ready` (handing IG a not-yet-processed video
  also yields 2207076), and only falls back to the signed URL after a
  Range probe (`bytes=0-1023`) proves 200/206 + content-type and wakes the
  backend. Logs record probe host/status/content-type — never the
  signature.
- **Check first:** `PUBLIC_BASE_URL` set to the backend origin (or
  `RENDER_EXTERNAL_URL` present) — `/health` `warnings` flags this when
  IG cross-posting is enabled without it. Then `MEDIA_STORAGE=db` (media
  actually durable), Page token valid, IG account is professional and
  linked, `instagram_content_publish` granted.
- **Retry correctly:** use the post's Instagram retry
  (`POST /posts/{id}/retry-instagram`). It retries **only** Instagram —
  Facebook is never re-sent — and only from `failed`/`retrying` state
  (already-published or in-flight returns 409). Before retrying, check
  Instagram itself: if the post actually landed, do not retry.
- If it still fails, read the backend log line for the probe/FB-upload
  path; a persistent failure with a good probe usually means the media
  itself (codec/container/size) — re-render and retry with the new file.

### 7.2 TTS / edge-tts (narration failures)

Chain (`backend/video_pipeline/tts.py`): `TTS_PROVIDER=auto` → Kokoro if
`KOKORO_BASE_URL` set, else free in-process **edge-tts** (no key; calls
Microsoft's Edge read-aloud endpoint; `edge-tts==7.4.2` pinned in
requirements). `kokoro`/`edge` pin one provider; `none` disables
narration with a clear error. Failures raise `TTSError` naming each
provider tried — narration never silently becomes silence/placeholder.

- "edge-tts is not installed" → the deployed image/requirements are
  stale; check `backend/requirements.lock` includes edge-tts and redeploy.
- edge-tts network/timeout errors → egress to Microsoft's endpoint is
  blocked or slow; check `HTTPS_PROXY` if the host requires a proxy
  (honoured when set), raise `TTS_TIMEOUT_S`, retry. Two bounded attempts
  per provider already happen.
- "ffmpeg is not installed" converting MP3→WAV → image problem; ffmpeg is
  installed in `backend/Dockerfile`, so a missing ffmpeg means the wrong
  image is running.
- Kokoro configured but dead → in `auto` it falls back to edge-tts; if
  pinned `kokoro`, fix/remove `KOKORO_BASE_URL` or set `TTS_PROVIDER=auto`.
- **UNVERIFIED:** edge-tts narration in production specifically — prove
  it with one real narrated video landing live before claiming it works;
  local tests mock the provider.

### 7.3 Render OOM / render crashes (free tier, 512 MB)

Verified mitigations in code — do not remove them:

- Every libx264 encode uses `-preset ultrafast -threads 1` and
  `-movflags +faststart` (captions, clip, assemble, moneyprinter,
  ai_video). Bare libx264 defaults balloon memory and OOM-kill the 512 MB
  web process mid-render; a test asserts no encode lacks `ultrafast`.
- faster-whisper is not loaded in the web process on small hosts
  (estimated timings instead); media serving slices Ranges in SQL instead
  of loading whole blobs.
- Crashed/OOM-killed renders leave jobs `running`; live renders heartbeat
  `updated_at` every 30 s, and jobs silent >10 min are failed as
  interrupted with quota refunded (`backend/api/routes/manual.py`) —
  "Render interrupted (server restarted) — resume or re-run."

Operator checks: Render logs for OOM/restart around the failure time;
whether two heavy renders overlapped (`GENERATION_CONCURRENCY`, cron
generation slots); input size/resolution. Fixes in order: reduce
concurrency, shorten/downscale the render, split the job — and only then
consider a paid instance. **UNVERIFIED:** current Render plan/memory is
dashboard config; the 512 MB figure comes from code comments for the
free tier.

### 7.4 Cron tick not firing / agents idle

Path: GitHub Actions `*/5 * * * *` → `POST /internal/cron/tick` with
`X-Cron-Secret` → publish-due first, then recovery/scheduler/agent
cycles/engagement/analytics within `CRON_TICK_BUDGET_S`.

- **503 "cron tick not configured"** → `CRON_SECRET` unset on Render.
- **401 "invalid cron secret"** → GitHub Actions secret ≠ Render
  `CRON_SECRET`. Rotate both to the same new value (dashboards only).
- **Workflow failing before the POST** → `CRON_SECRET` repository secret
  missing (workflow exits with that message).
- **Slow first tick (~40 s+)** → free backend cold start after idle; the
  workflow retries once with a long timeout. Persistent timeouts: check
  Render logs/health; a tick stuck in gateway generation returns
  `{"skipped": "already_running"}` for overlapping ticks but still
  publishes due posts — that response is healthy, not an error.
- **No runs at all** → GitHub schedule delays under load are normal;
  schedules are disabled after 60 days without repo activity on forks.
  Use `workflow_dispatch` for a manual tick. **UNVERIFIED:** GitHub
  Actions included-minutes/billing state is account config — check it
  there; a $0 budget or paused workflow silently stops the clock.
- **Tick green but nothing generates** → `ORCHESTRATOR_ENABLED`, agent
  status/paused, daily quotas (§10), gateway queue (§7.5), generation
  slots per tick already consumed.

### 7.5 Muse gateway stuck (AI_PROVIDER=muse)

Flow: backend queues `gateway_requests` rows; `GET
/internal/gateway/pending-count` (public, count only) wakes the agent;
claim/respond/fail use `X-Cron-Secret` auth. Detail:
[DEPLOYMENT.md](DEPLOYMENT.md) "Live Muse gateway".

- Pending count > 0 and not draining → the agent/hook that answers the
  queue is not running; check it before touching the backend.
- Calls timing out after `MUSE_GATEWAY_TIMEOUT_S` → provider falls back
  to Gemini/OpenAI/Anthropic **only if a key is configured**; with no
  fallback key the generation fails honestly. Latency of
  seconds-to-minutes per call is expected — suitable for scheduled
  content, not interactive generation.
- 503/401 on claim/respond → same `CRON_SECRET` checks as §7.4.
- 409 on respond/fail → request already terminal/expired (compare-and-set);
  422 → empty/kind-mismatched answer or bad media URL. Do not retry the
  same id blindly; let a fresh request be enqueued.
- Queue full (429-style rejection at enqueue) → caps in §3.2; one user
  cannot fill the whole queue (`MUSE_GATEWAY_MAX_PENDING_PER_USER`).
- Prompt content is untrusted data: answered as model output only, never
  executed. Logs never contain prompts or secrets — keep it that way.

### 7.6 Other quick checks

- **Facebook Login 503 / "not configured"** → `META_APP_ID`/`META_APP_SECRET`
  unset on Render; manual token flow still works.
- **OAuth redirect mismatch** → `META_OAUTH_REDIRECT_URI` vs dashboard
  Valid OAuth Redirect URIs, character for character. A backend restart
  inside the 10-minute Page-picker window invalidates the parked
  discovery handle; user just restarts Facebook Login.
- **Page token rejected alert** → reconnect the Page; see
  [OPERATIONS.md](OPERATIONS.md) for alerts/activity.
- **Media 404 after redeploy** → `MEDIA_STORAGE=local` on Render (§1);
  import surviving local files with
  `python -m backend.media_engine.storage.migrate_local` before the disk
  is wiped.

## 8. Health checks

Run after every deploy/rollback and when anything looks idle:

1. **Backend:** `GET https://agentic-ai-backend-nffo.onrender.com/health`
   → `{"status": "ok", "db_ok": true, "broker_ok": true, "warnings": []}`.
   HTTP 503 with `db_ok: false` = database unreachable (check Neon +
   `DATABASE_URL`); `broker_ok: false` = Redis unreachable and eager mode
   off (in the free deployment, confirm the intended eager/cron mode
   rather than assuming an outage). `warnings` never fail health but
   must be read — e.g. IG cross-posting without a public base URL.
   Health never returns connection strings or secrets.
2. **Frontend:** production URL loads logged-out; `/privacy`, `/terms`,
   `/data-deletion` load; login works; dashboard data loads (proves the
   proxy + `PROXY_SHARED_SECRET` pairing).
3. **Clock:** latest GitHub Actions "Cron tick" run is green and recent
   (≤ ~10 min old, allowing schedule delay); or run `workflow_dispatch`
   once and confirm a 200 JSON summary.
4. **Gateway (if `AI_PROVIDER=muse`):** `GET
   /internal/gateway/pending-count` responds; pending drains after a
   generation is triggered.
5. **Publishing path:** only with an owner-approved test post — health
   checks alone never prove publishing or content quality. Inspect the
   actual post/slides/frames where users will see them.
6. **Alerts:** Activity/alerts in the app ([OPERATIONS.md](OPERATIONS.md));
   stale worker heartbeat alerts only fire after a heartbeat was once
   observed — missing initial telemetry is not proof of outage.

**UNVERIFIED:** no external uptime monitor is configured in this repo;
if one exists (provider dashboard), record it here.

## 9. Backup and export

- **Database (Neon):** schedule encrypted `pg_dump --format=custom`
  backups outside the hosting provider, recording app version + schema
  state with each. **UNVERIFIED:** Neon plan backup/PITR retention is
  dashboard config — confirm it there; do not assume point-in-time
  recovery exists on the current plan.
- **Media:** with `MEDIA_STORAGE=db`, media is inside the database dump.
  With `local`/Compose, back up the media volume consistently with the
  DB; with S3, enable private versioning/retention.
- **Keys:** back up `TOKEN_ENCRYPTION_KEY` separately with restricted
  access — without it, stored Page tokens and TOTP secrets are
  unrecoverable even with a perfect DB restore. Never commit keys, dumps,
  or session data.
- **Restore drill:** restore into a new isolated database/volume first
  (`pg_restore --exit-on-error --no-owner`), restore media, apply the
  matching app's migrations, verify ownership checks/previews/record
  counts, keep automation disabled throughout, reconcile in-flight
  external actions, only then switch production. The fixture script
  (`scripts/verify-release.py`) proves mechanics, not your actual backup
  — prove one real encrypted backup restore before relying on it.
- **In-app export (not a backup):** `GET /operations/export.csv`
  (activity/reporting export, max 10,000 rows / 16 MiB; see
  [OPERATIONS.md](OPERATIONS.md)) and workspace export/import
  (`GET /workspace/export`, never contains tokens) move user-level data,
  not the whole system. They do not replace DB backups. Workspace
  export carries agents/pages/posts/comments/settings plus a media
  manifest with bytes capped at 3 MiB raw (omitted files listed with
  sha256); import restores media under remapped keys and, only with
  `restore_posts: true`, post/comment history demoted so nothing
  re-publishes. Automated drill + 7-day soak, measured RTO and the
  manual drill steps: [BACKUP_RESTORE.md](BACKUP_RESTORE.md)
  (`backend/tests/test_wave9_backup_soak.py`).

## 10. Quotas and limits

Verified in code/config; provider-side quotas are marked UNVERIFIED.

| Limit | Value / source |
|---|---|
| Daily text/image generation per user | `daily_text_limit` / `daily_image_limit` on the account; reserved before work (attempts count), resets midnight in the user's timezone; only an admin can raise. Exhausted → 429 (`backend/security/quotas.py`). |
| Generation concurrency per user | `GENERATION_CONCURRENCY` (default 2); 12-minute leases; crashed/stale jobs refund quota. |
| Cron tick generation | `CRON_TICK_MAX_GENERATION_SLOTS` (default 2) starts per tick; `CRON_TICK_BUDGET_S` 240; publish-due deadline 120. |
| Gateway queue | 20 global / 8 per user pending; prompt 60,000 chars; params 16,384 bytes (§3.2). |
| DB media caps | 32 MiB/file, 350 MiB total, 175 MiB/owner (defaults, §3.5). Neon free ≈0.5 GB total incl. app data — when caps bite, move to S3, don't just raise caps into the Neon ceiling. |
| API rate limits | `RATE_LIMIT_PER_MINUTE` base (default 120); read/gateway floor 600/min, login 10/min, verification 8/min, cron 30/min. |
| Request/export size | 16 MiB request cap; operations export 10,000 rows / 16 MiB. |
| Posting pacing | Per-agent `posting_frequency` (posts/day → minimum spacing) and engagement caps (replies/likes per hour) are agent settings, enforced in workflow/engagement code. |
| Instagram carousel | 2–10 images; caption truncated to the IG limit with a flag. |
| Render free tier | Sleeps when idle (~15 min, ~40 s cold start), 512 MB memory, ephemeral disk — per code comments/docs. **UNVERIFIED** against the current dashboard plan. |
| Vercel / Neon / GitHub Actions / Meta / AI-provider quotas | **UNVERIFIED** — plan limits, included minutes, Graph API rate limits, and provider billing caps live in each provider dashboard. Check there before a launch or a volume increase; a billing cap or exhausted minutes stops deploys, the cron clock, or generation without any code change. |

## 11. Open / unverified items for the operator

Confirm in dashboards and update this file (no secret values):

- [ ] Vercel project: root directory, build settings, auto-deploy branch,
      deployment retention for rollback, plan limits.
- [ ] Render service: build/start commands, plan/memory, region,
      auto-deploy branch, rollback retention, env vars match §3.
- [ ] Neon project: plan, storage ceiling, backup/PITR retention.
- [ ] GitHub Actions: included minutes/billing budget for the cron tick.
- [ ] Meta dashboard: App Review status, data-deletion callback
      registered (§6), redirect URI exact, app mode.
- [ ] Snapshot push tooling: no script in repo — document the actual
      manifest/push mechanism used for releases (§2.1).
- [ ] External uptime monitoring, if any (§8).
- [ ] Last real backup restore drill date (§9).

## 12. Waves 13–116 operator notes (local stack, live after next push)

Status/manifest: `docs/GODLEVEL_STATUS.md`; freeze procedure:
`docs/PRE_PUSH_CHECKLIST.md`. New surfaces an operator will meet:

- **Resilience dashboard** (Waves 36/38): provider fallback chains,
  quota bars, cache hit rates, gateway queue metrics. Attempt/cooldown
  metrics are process-local by design (labelled this-process; a Render
  restart resets them, multi-worker would each show their own) — do
  not treat a reset as data loss. Dashboard is manual-refresh.
- **Jobs / notifications / webhook deliveries** (Wave 37): Activity
  page job list (search, status chips, cancel queued single/bulk,
  retry failed/canceled as a NEW job — original untouched, allowance
  warning first); notification centre search/severity facets, bulk
  mark read/unread, "Mark matching read" scopes to the active filter;
  delivery log search/status/endpoint filters, Retry now gets a fresh
  attempt budget and runs synchronously in-request (receiver timeout
  bounds it). Polling is first-page merge; deeper pages refresh on
  manual reload.
- **PWA / offline** (Wave 41): a waiting service worker no longer
  seizes tabs — users get a "new version ready / Reload now / Later"
  banner, so a deploy cannot swap code under a half-filled form; if a
  user reports stale UI after deploy, ask them to tap Reload now (or
  Account → Clear offline shell). Install banner snoozes 14 days after
  "Not now"; iOS shows Share-sheet steps. The SW never caches `/api/`
  or page HTML. Perf budgets (`test:pwa`/`test:perf`) run in
  `.github/workflows/checks.yml` — a red Release-checks job after push
  may be a budget breach, not a code break; budgets never auto-raise,
  raising one is a deliberate reviewed change (`docs/PERFORMANCE.md`).
- **Design/a11y guards** (Waves 40/42/43/45): `test:a11y` bans
  hardcoded palette classes app-wide and checks the full contrast
  matrix both themes — CI red on a colour class means use a theme
  token (`color-mix` precedent), not an exemption. Real screen-reader
  and real-device passes are still owed (§11).
- **Backend perf** (Wave 44): template catalog cached 300s (a skill
  file edited on a live box appears within 5 min; deploys restart
  anyway); posts/agents/calendar `summary=true` is wired (Wave 46;
  default responses unchanged); new indexes are `IF NOT EXISTS`
  best-effort — check boot logs per checklist §4, not live-PG verified.
- **Payload trimming round 2** (Wave 50): agents/new lists summary rows
  and lazily fetches one full agent config on pick; operations/activity
  + alerts and agent-health send `summary=true` (names/detail sentences
  deduplicated into feed-level maps, restored client-side); the
  dashboard quota bar uses `quota_only=true`. All opt-in — default API
  responses are unchanged, so an external consumer sees no break.
- **Content quality** (Waves 13C/16/20/39, QA round 3 Wave 54,
  neuron/raw Wave 57, What-If 106/115, template QA 111): judge
  hard-fails title-only carousels and caption-only video (majority
  of sampled frames must carry a visual; filler/repeated/lorem
  slide bodies and empty story text hard-fail); the Sofia What-If
  rendered skill-faithfully **locally** (all 8 beats, hard cuts,
  scale trick) — the live skill-faithful render is still the
  post-push proof, caption groups run ~1s mean and there is no BGM
  until a licensed track is supplied; CJK cards need the Dockerfile `fonts-noto-cjk`
  in this stack. Emoji are stripped in Pillow cards (no colour-emoji
  font) — known, labelled; motion captions keep them. Neuronvisuals
  now pages long beats instead of dropping the ending (over-length
  scripts fail with a regeneration hint); raw_footage rotates multiple
  clip pairs — still pool-conditional on real footage existing.
- **UI language EN/ES/HT** (Waves 47/55/62/80/110/112): language
  toggle in the panel header and Account → Appearance; per-device,
  independent of caption language (read HT, post EN). Chrome plus
  deep bodies for Studio Manual/AI, Comments, Scheduler calendar,
  Agents, Notifications and Influencers (list, header/intro, editor,
  detail, create wizard) are localized; help topic bodies, dashboard
  widgets, most other page bodies, agent wizard chrome, shared
  TemplatePicker/CaptionStylesPanel bodies and backend notification
  text stay English. ES/HT is
  **not native-speaker reviewed** — do not advertise full
  localization. ES/HT dictionaries lazy-load as separate chunks;
  a stored ES/HT choice holds first paint briefly (~50–60ms local,
  capped 1.5s) rather than flashing English. Frontend gate snapshot
  (Waves 90/96–98, moving tree — rerun frozen before push): eslint
  0 errors / 0 warnings, `test:a11y` OK (175 tsx at Wave 113),
  `test:perf` PASS
  (Wave 113: 0 near-limit routes, topics 88.1% / agents/new 87.0% /
  growth/team 84.4% of 52kB; total static JS 89.6% of 850kB is the
  tightest check) — treat a budget breach as shared-chunk growth
  to fix, not a budget to raise.
- **Generated PWA icons** (Wave 51): there are no icon PNGs in the
  repo/manifest (100% text). `/app-icon-{192,512,maskable-512,1024}.png`
  are build-time generated routes from `src/lib/app-icon.ts`; URLs are
  unchanged. For the Meta app icon, download `/app-icon-1024.png` from
  the live site. `test:pwa` fails if a binary icon reappears in
  `public/`. Real-device install prompt is still unproven.
- **Cold start / waking UX** (Wave 58): a sleeping free-tier backend
  now shows a root skeleton, then a "waking up" banner with elapsed
  time (login included), instead of a false error/blank page; client
  GETs wait 60s and session checks retry through a ~40s Render wake.
  Worst case is ~80s of waking messaging before the root error
  boundary — that trade is deliberate. Identical in-flight writes are
  deduplicated client-side (double-click cannot duplicate a
  key/webhook/post). If a user reports "stuck waking", check Render
  service state before treating it as a frontend bug.
- **Deep links / URL state** (Wave 60): tabs and filters are
  deep-linkable across account/studio/engagement/templates/comments/
  activity/series/pages (e.g. `/account?tab=security`); switching
  pushes history so Back/Forward restore the view; invalid parameter
  values fall back and are scrubbed from the URL. Support can ask for
  the exact URL to reproduce a view. Wave 64 finished coverage:
  agents filter/search/sort, calendar view+anchor date, topics
  tabs/filters and editor `?tab=`/`?section=` are deep-linkable too,
  and invalid analytics filter params are scrubbed. Topics
  source-health/trend/page and calendar agenda sort/page/search are
  not URL-synced.
- **Data integrity** (Waves 59/61): webhook delivery claim is
  lease-CAS (a stale second tick can no longer re-POST); deleting an
  agent with history returns 409 instead of orphaning/FK-500, config
  rows detach/delete in one transaction; DM hourly cap is serialized
  per agent; quota refunds happen on any no-work failure and are
  token-idempotent (`generation_reservations` — a double refund is a
  no-op and cannot steal another reservation); gateway enqueue dedupe
  is backed by the partial unique index `uq_gateway_active_dedupe`.
  Migration safety: all additive; if legacy active gateway duplicates
  exist the index is skipped with a boot warning (clean duplicates +
  restart to gain it; advisory lock covers enqueue meanwhile), and a
  pre-migration DB degrades to tokenless refunds rather than breaking
  generation. Generation-concurrency count+reserve is serialized per
  user+kind (Wave 63 slot; Postgres advisory lock cross-process), so
  concurrent enqueues admit exactly the cap and 429s never charge;
  caption burn-in counts as active work too (Wave 77).
- **Tenant/input fuzz fixes** (Waves 67/68): webhook endpoints and
  delivery logs are admin+ only, reads included — viewer/editor
  members get 403 and an honest admin-only panel (endpoint URLs can
  carry credentials; that was the leak). Signed media URLs are served
  outside the session router: a valid signature for the exact key (or
  the owning workspace's session) is the auth, so Instagram's
  session-less fetch works and a tampered signature 401s — if IG
  cross-post media fails after deploy, check `PUBLIC_BASE_URL` before
  suspecting the signature. Validation errors no longer echo abusive
  input; deep/poison JSON, control chars, non-finite floats and SSRF
  spellings (alternate IP forms, `.internal`/`.local`) are rejected
  4xx with no partial write.
- **Malformed-API hardening** (Waves 66/69/70): every panel and the
  session shape sanitise API answers at the fetch boundary. A whole
  payload in the wrong shape shows an honest error + Try again (never
  a white screen, never made-up zeros); bad rows inside a good
  payload are dropped with a visible count while good rows render.
  Created-post/key/secret/invite confirmations require real IDs — an
  "unconfirmed, check before retrying" message means the action may
  have landed; look before re-sending. A malformed `/auth/me` shows
  the error boundary, not a login loop or a phantom user.
- **Bundle/visual/mobile** (Waves 71–73): lazy panels, deferred
  notification bell (badge/polling start on hover/focus/click or
  ≤1.2s idle) and dynamic side nav keep every route ≥4kB under its
  sync-JS budget; total static JS grew slightly from async-chunk
  duplication. The unlayered-CSS cascade bug is fixed (utilities win
  over component classes again — a `hidden` action button now really
  hides). Phone header is one sticky 53px bar (content from ~60px,
  was ~230px): Sign out + Help live in the More drawer, +Idea in the
  Create sheet, language is a native select (codes), theme is a cycle
  button (segmented controls return at md+ and in Account).
- **New-user journey + session expiry** (Waves 75/76): connect →
  create influencer → first post → schedule is 20 clicks with a next
  step on every success/partial screen and a resume bar for
  mid-setup returners. Signed-out deep links redirect through
  `/login?next=` back to the exact view (internal paths only). If a
  session expires mid-work, a banner says drafts on the device are
  kept and Sign-in returns to the same view; the agent wizard
  autosaves and offers draft restore after re-login. The banner chunk
  loads async, so a 401 in the first moments shows only the form
  error.
- **Waves 77–99 operator-visible changes:** captions burn-in counts
  as active work and failed-with-transcript re-burns (77/81);
  wrong-language drafts held by the `language=` judge wiring (82);
  backup export/import roundtrips the full workspace (second import
  creates 0; secrets, analytics history and live idempotency fields
  are never exported — a DB backup is still the complete copy) (88);
  RSS/topics dedupe is exact across feeds, quiet feeds no longer get
  their stored URL rewritten by discovery, `Retry-After` is honoured
  (7d cap, never shortens backoff) (92/95); feed health is honest —
  seed sources read "Seed list", a `last_success_at` >15min in the
  future reads "Clock skew" / "Last fetched: in the future", in
  EN/ES/HT in the Topics UI, and the topics table Title column is
  readable at 1280 (Published column shows at 2xl+, mobile cards
  always) (95/96/98); edited comments reclassify before any
  auto-reply, hidden/own comments park skipped, DM unconfirmed
  delivery lands `uncertain` and is **never auto-retried** — check
  Meta manually before reconciling (93); comments carry the
  `uq_comments_post_comment_id` unique index on
  `(post_id, comment_id)` — if boot logs show it skipped, legacy
  duplicate rows exist: clean them and restart (94); durable media
  caps (32MiB/file, 350MiB total, 175MiB/owner) hold under
  concurrent uploads, identical pool uploads dedupe by sha256,
  corrupt blobs refuse full reads instead of serving bad bytes,
  signed URLs with ttl≤0 mint nothing (99).
- **Waves 100–116 operator-visible changes:** toasts/banners never
  block the primary action underneath (pointer-events-none bodies,
  controls only; help hint auto-hides 20s) (100); gateway claim
  lease recovers dead workers' rows to pending, media quota refunds
  exactly once on fail/expire/timeout (101); frozen gates ran clean
  at Wave 105 (backend 2185 OK, frontend PASS) — rerun after
  Waves 106–116 before push; influencer list search/filter/sort +
  bulk pause/start via atomic `POST /influencers/bulk` (cap 50,
  per-item results, PATCH fallback), Comments/Engagement live
  search, 20/50/100 page sizes, Esc-clear on remaining panel
  searches (107/110); media validation failures charge no quota and
  return 400 not 500, media saves are atomic, ignoring a replied
  comment is 409 (108); extreme date bounds return 400/422, single
  comment pin enforced by `uq_comments_one_pinned_per_post` (check
  boot logs for a skipped index like the Wave 94 one) (109);
  influencer editor/detail/create localized EN/ES/HT (112);
  What-If skill-faithful local render + caption/character/coast
  polish, p4 rerun closed (106/115); motion 12 + video 5 + story 5
  frame-inspected, judge escapes closed (111); banners/Growth/
  Topics-RSS/wizard steps lazy-split, perf headroom restored (113);
  `watermark_logo` is own-media only — a foreign/path logo value
  is rejected at write, dropped on import, and never renders from
  a legacy row (114); agent/influencer and 19-schema field bounds,
  gateway-respond `media_url` SSRF/traversal/foreign-media
  rejected, X/YouTube admin media paths confined to the media
  root (116).
- **Operator steps after the push** (checklist §2/§4): once the v2
  frontend is live, set `GATEWAY_HMAC_REQUIRE_V2=true` on the backend
  to close the v1 HMAC window (never before the v2 frontend deploys);
  download the Meta app icon from the live `/app-icon-1024.png`; read
  boot logs for skipped `uq_gateway_active_dedupe` /
  `uq_comments_post_comment_id` / `uq_comments_one_pinned_per_post`.
  Remaining pre-push gates: one clean whole-suite rerun on the final
  frozen tree (Wave 105 ran 2185 OK before Waves 106–116) and a
  frozen frontend gate rerun (eslint/tsc/build/a11y/pwa/perf). Live
  Postgres, real screen reader, real-device check/install,
  native-speaker ES/HT review and skill-faithful What-If visuals
  remain unproven.
