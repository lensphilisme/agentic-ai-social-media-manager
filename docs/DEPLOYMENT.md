# Private Facebook manager deployment

The production compose stack requires `POSTGRES_PASSWORD`, the frontend's HTTPS
origin in `CORS_ALLOW_ORIGINS`, `TOKEN_ENCRYPTION_KEY` (a Fernet key), and a random
`PROXY_SHARED_SECRET`. The same proxy secret is passed
only to the Next.js server and backend. Never prefix it with `NEXT_PUBLIC_`.
Use a URL-safe database password or percent-encode it in an explicit connection URL.
There are no production fallback credentials. Keep account provisioning closed;
use `python -m backend.security.manage_user --help` inside the backend container.

Terminate HTTPS at a reverse proxy in front of the frontend and redirect HTTP to
HTTPS. Enable HSTS at that boundary only after HTTPS works for the whole host.
Secure session cookies are mandatory in the production compose configuration.
The frontend binds to loopback on port 3000 for a reverse proxy on the Docker host.
The backend port also binds to loopback. The frontend uses the Docker network for backend access. PostgreSQL
and Redis ports bind to loopback. Restrict host access with the OS firewall.
Do not trust arbitrary client `X-Forwarded-For` headers. Uvicorn starts with
`--no-proxy-headers`; the Next server signs gateway identities with a fresh HMAC
that binds the HTTP method and path. Backend requests must carry that signature
when `PROXY_SHARED_SECRET` is configured.

Gateway HMAC v2 (Wave 22) also binds `sha256(body)` and a single-use nonce
(`x-agentic-signature-version: 2`), so a captured signature cannot be replayed
with a substituted body, and an exact replay inside the 30 s freshness window
is refused by the instance that saw the original (the nonce cache is
per-process; body-binding holds on every instance). Rollout: deploy backend
and frontend in any order — the backend accepts legacy v1 signatures while
`GATEWAY_HMAC_REQUIRE_V2` is unset/false, and a declared-v2 request never
falls back to v1. Once the v2 frontend is live everywhere, set
`GATEWAY_HMAC_REQUIRE_V2=true` on the backend to close the compat window.
Frontend rollback lever: `PROXY_HMAC_VERSION=1` on the frontend re-emits v1
(only works while the backend window is open). Set the optional
`TRUSTED_CLIENT_IP_HEADER` to the SAME header name on the frontend and the
backend, only when the HTTPS gateway overwrites that header on every request
and direct access to Next.js is blocked. The frontend accepts only a single
well-formed IP from it as the signed rate-limit identity (chains/junk fall
back to the shared `gateway` bucket), and backend production startup rejects
malformed names and credential/identity headers. Otherwise leave it unset on
both and use account rate limiting. Never set it to an unverified
client-controlled header: callers could mint fresh rate-limit buckets.

Backend, workers and frontend run without root. Backend containers drop Linux
capabilities and prohibit privilege escalation. Keep the media and beat volumes
writable by UID 10001. The Node runtime uses the image's `node` user. The PostgreSQL
and Redis images manage their own service users; do not override their startup
users without testing volume permissions.

The migration service validates production configuration before applying changes.
It must complete before the API and workers start and is the sole
production schema runner; API `AUTO_MIGRATE` is disabled. Back up first, run new
migrations on a restored copy, and verify application compatibility before a
production upgrade. Restart workers after deploying changed task code. Inspect
queued/uncertain deliveries before recovery; a timed-out external write must not
be blindly resent.

## Autonomous agents without a worker (free-cron tick)

The free production deployment is a single web service — no Celery worker,
no beat — so nothing fires the orchestrator/scheduler by itself. Instead an
external free cron POSTs to the backend every ~5 minutes:

```
POST /internal/cron/tick
X-Cron-Secret: <CRON_SECRET>
```

Set `CRON_SECRET` (long random value, >= 32 chars) on the backend only.
Unset means the endpoint returns 503 — it is never open. A wrong secret
returns 401. This route is exempt from the gateway HMAC (an external cron
cannot sign it); the secret is its auth, and attempts are rate-limited.

Each tick runs, eagerly in-process, the work beat would — but ordered so a
due post never waits behind slow generation: publish-due first (own thread,
`CRON_PUBLISH_DEADLINE_S`, default 120), then generation-job recovery, the
scheduler (RSS refresh, batch-create each active agent's buffered scheduled
posts into future slots), publish-due again, and — when
`ORCHESTRATOR_ENABLED=true` — per-agent cycles, publish-due again, per-agent
engagement, and analytics. Optional steps are not started after
`CRON_TICK_BUDGET_S` (default 240), and at most
`CRON_TICK_MAX_GENERATION_SLOTS` (default 2) generations start per tick
across scheduler + agent cycles; the rest defer to the next tick. A tick
that arrives while a previous tick is still running does not stack
generation (`{"skipped": "already_running"}`) but still runs the
publish-due phase. Tick/publish mutual exclusion uses a Postgres advisory
lock when available, with an in-process lock fallback. Queue
filling/publishing are idempotent, so a 5-minute cadence is safe. The
response is a small JSON summary with per-step counts and duration.

Free cron options:

- **GitHub Actions** (repo is public): `.github/workflows/cron-tick.yml`
  runs on a `*/5 * * * *` schedule and POSTs with the `CRON_SECRET`
  repository secret. Set the same value in the backend env and in
  GitHub repo Settings -> Secrets and variables -> Actions. Note GitHub
  schedules can be delayed several minutes under load and are disabled
  after 60 days without repo activity on forks; `workflow_dispatch`
  allows a manual run.
- **cron-job.org** (free): create a job POSTing to
  `https://agentic-ai-backend-nffo.onrender.com/internal/cron/tick` every
  5 minutes with the `X-Cron-Secret` header.

Cold start: the free backend sleeps after ~15 minutes idle, so the first
tick after a quiet period can take ~40s while it wakes — give the cron
client a generous timeout (the workflow uses 180s and retries once). The
5-minute ping also keeps the service mostly awake during the day.

## Durable media on the free tier (Render + Neon) and PUBLIC_BASE_URL

The Render web-service disk is **ephemeral**: media written to local disk
is lost on every redeploy/restart. The default media storage therefore
keeps bytes in the Postgres database that already persists (Neon):

- `MEDIA_STORAGE` — `db` | `local` | `s3` | `auto` (default). `auto`
  picks `s3` when `S3_BUCKET` + `S3_ACCESS_KEY_ID` +
  `S3_SECRET_ACCESS_KEY` are all set, otherwise `db` in production on
  Postgres, otherwise `local` (dev). **On Render, set
  `MEDIA_STORAGE=db` explicitly, or remove the variable — do not leave
  `MEDIA_STORAGE=local` there**, or media keeps dying with the disk.
- `db` stores one `media_blobs` row per storage key (`key`,
  `owner_user_id`, `content_type`, `size_bytes`, `sha256`, `data`
  bytea, timestamps). `/media-files/<key>` URLs are unchanged; the
  serving route checks the same owner/signature rules, supports HTTP
  `Range` (206, sliced in SQL), and falls back to a local file when no
  blob exists. A local file read while in `db` mode is lazily copied
  into the DB (best-effort) so direct-to-disk writers also become
  durable once previewed/published.
- Caps (Neon free is ~0.5 GB total including app data; defaults leave
  headroom and writes past a cap fail with a clear error, never a
  silent drop): `MEDIA_DB_MAX_FILE_BYTES` (default 33554432 = 32 MiB),
  `MEDIA_DB_MAX_TOTAL_BYTES` (default 367001600 = 350 MiB),
  `MEDIA_DB_MAX_OWNER_BYTES` (default 183500800 = 175 MiB per owner).
  Re-storing identical bytes under the same key is a no-op. When caps
  start biting, move to S3-compatible storage (`MEDIA_STORAGE=s3` +
  the `S3_*` variables) — no code change, same URLs.
- Import media that still exists on a local disk into the DB (run in a
  Render shell before it is wiped, or locally against the same
  `DATABASE_URL`): `python -m backend.media_engine.storage.migrate_local`
  (`--root <dir>`, `--dry-run`). Idempotent by sha256; re-running
  imports nothing new; over-cap files are reported and exit non-zero.

Instagram video cross-posting needs a public signed media URL:

- Set on the **backend** service: `PUBLIC_BASE_URL=https://agentic-ai-backend-nffo.onrender.com`
  (exact value for the current deployment; use your custom domain
  instead if you add one).
- If unset, the backend falls back to `RENDER_EXTERNAL_URL`, which
  Render injects automatically, so signed URLs work on Render even
  before you set it. Explicit `PUBLIC_BASE_URL` wins.
- If neither resolves **and** Instagram cross-posting is enabled (a
  Page with a linked Instagram account + an agent with cross-posting
  on), startup logs a warning and `GET /health` includes it in a
  `warnings` array. Health itself does not fail for this.

Exact Render setup for durable media + IG video (backend service env):
`MEDIA_STORAGE=db`, `PUBLIC_BASE_URL=https://agentic-ai-backend-nffo.onrender.com`.
No new account, bucket, or paid service is required. The `media_blobs`
table is created by migrations (`AUTO_MIGRATE`) and, as a safety net,
on first media write/read.

## Live Muse gateway (AI without a paid API account)

With `AI_PROVIDER=muse`, text generation does not call OpenAI/Anthropic/
Gemini. Instead each model call is queued as a `gateway_requests` row
(kind `text` | `image` | `video`) and the user's personal agent (Muse)
answers it:

- `GET /internal/gateway/pending-count` — public, returns only
  `{"pending": n}`. Muse's hook polls this (detectors carry no
  secrets) and wakes the agent when work is waiting. Rate-limited.
- `POST /internal/gateway/claim` — `X-Cron-Secret` auth (same
  `CRON_SECRET` as the cron tick; unset = 503, wrong = 401). Claims up
  to N oldest pending requests and returns their prompts.
- `POST /internal/gateway/respond` — same auth. JSON
  `{id, response_text}` for text, `{id, media_url}` or a multipart
  `id` + `file` upload for image/video (stored via media storage, so
  the app gets a normal `/media-files/...` URL).
- `POST /internal/gateway/fail` — same auth, `{id, error}`.

These routes are exempt from the gateway HMAC like the cron tick; the
shared secret is their auth (pending-count excepted, count only).
Prompt content is untrusted data: it is answered as model output only,
never executed or treated as agent instructions. Queue depth
(`MUSE_GATEWAY_MAX_PENDING`, default 20; per user
`MUSE_GATEWAY_MAX_PENDING_PER_USER`, default 8 — text rows carry their
owner), prompt size (`MUSE_GATEWAY_MAX_PROMPT_CHARS`), params size
(`MUSE_GATEWAY_MAX_PARAMS_BYTES`), and request lifetime are capped;
stale requests expire lazily. Claims and respond/fail transitions are
compare-and-set: concurrent claims are disjoint, and respond/fail after a
terminal state or expiry returns 409 (empty or kind-mismatched answers and
non-http(s)/non-`/media-files/` media URLs return 422) without writing any
uploaded file. Status reads are owner-only, including for system rows.
Logs never contain prompts or secrets.

Latency expectations: each call waits for an agent wake-up —
seconds-to-minutes, not milliseconds. The text provider waits up to
`MUSE_GATEWAY_TIMEOUT_S` (default 240), then raises a timeout-class
error so the fallback chain uses Gemini/OpenAI/Anthropic when a key is
configured. Image/video generation is asynchronous for the UI:
`POST /gateway/media` (signed-in user) enqueues and returns a request
id; `GET /gateway/requests/{id}` polls status/result. Suitable for
batch/scheduled content (a few posts per agent per day), not for
instant interactive generation or mass parallel volume. This gateway
serves only this deployment's own app — do not share or resell access.

## Facebook Login (Meta app)

Facebook Login lets a signed-in user connect every Page they manage (plus
each Page's linked Instagram professional account) without pasting tokens.
It is optional: with the variables below unset, `GET
/pages/facebook/oauth/status` reports `configured: false`, the OAuth
endpoints return 503, and the manual token-paste flow keeps working.

Set these on the **backend service only** (never as `NEXT_PUBLIC_` frontend
variables; the secret must not reach the browser):

- `META_APP_ID` and `META_APP_SECRET` — from the Meta app dashboard
  (App settings → Basic).
- `META_OAUTH_REDIRECT_URI` — defaults to
  `https://agentic-ai-social-media-manager.vercel.app/pages/connect/callback`.
  Override only if the frontend moves, and keep it identical everywhere.

Meta app dashboard setup (developers.facebook.com → your app):

1. Add the **Facebook Login** product. Under Facebook Login → Settings, add
   the redirect URI above to **Valid OAuth Redirect URIs**, character for
   character, and enable Client OAuth Login and Web OAuth Login.
2. Under App settings → Basic, set:
   - Privacy Policy URL:
     `https://agentic-ai-social-media-manager.vercel.app/privacy`
   - Terms of Service URL:
     `https://agentic-ai-social-media-manager.vercel.app/terms`
   - User Data Deletion: Data Deletion Callback URL
     `https://agentic-ai-backend-nffo.onrender.com/facebook/data-deletion-callback`
     (backend host — Meta POSTs the signed_request there; it returns a
     confirmation code + status URL). The human-readable instructions page
     stays at `https://agentic-ai-social-media-manager.vercel.app/data-deletion`.
   - App icon: download `https://agentic-ai-social-media-manager.vercel.app/app-icon-1024.png`
     (1024×1024, generated from text SVG in `frontend/web/src/lib/app-icon.ts` —
     no binary icon ships in the repo) and upload it.
3. The login dialog requests `pages_show_list`, `pages_read_engagement`,
   `pages_manage_posts`, `pages_manage_engagement`, `instagram_basic`, and
   `instagram_content_publish` — exactly the permissions the publishing and
   comment code uses, nothing broader. For people who hold no role in the
   Meta app, Meta requires App Review (advanced access) for these
   permissions before they can complete the flow; until then only app
   admins, developers, and testers can connect this way, and everyone else
   uses the manual flow.
4. Keep the app secret only in the backend environment. Rotating it also
   invalidates any in-flight login state (10-minute lifetime), which is
   expected.

Operational note: between discovery and the user picking Pages, the
discovered Page tokens are held in backend memory behind an opaque,
single-use, account-bound handle with a 10-minute TTL — they are never sent
to the browser and never written to the database unless selected. A backend
restart inside that window, or running more than one backend instance
without a shared store, invalidates outstanding handles; the user simply
starts Facebook Login again.

## Repeatable fixture verification

Run `python scripts/verify-release.py` with Docker available. This creates a unique
`mar-release-<random>` compose project, supplies an empty env file, and exposes no
host ports. It builds a non-root backend, applies migrations twice to disposable
PostgreSQL, checks tenant isolation and API authentication/readiness, and queues
a local Pillow render over Redis. It checks the completed job and the image through
the private media route, then restores PostgreSQL and the generated PNG into a
second database and volume. It verifies both restored contents and reruns
migrations. Cleanup targets only that generated fixture project.

No Facebook or AI calls occur in these checks. Real publishing, permissions,
provider billing, S3 policy and live Page reconciliation require separate opt-in
acceptance on a dedicated test Page. These fixture checks do not prove provider
availability or production load capacity.

## Backup and recovery

For production, schedule encrypted PostgreSQL `pg_dump --format=custom` backups
and a consistent backup of the media volume (or enable private S3 versioning and
retention). Record the application version and schema revision with each backup.
Keep backups outside the Docker host. Back up encryption keys separately with
restricted access: page tokens and TOTP secrets cannot be recovered without them.
Never commit keys, database dumps or session data to the repository.

Restore into a new isolated database and volume first. Run `pg_restore
--exit-on-error --no-owner`, restore media, apply the matching application's
migrations, and confirm ownership checks, previews, account access and record
counts. Keep automation disabled throughout restoration. Reconcile in-flight
external actions before enabling workers. Only switch production after the
restored instance is verified. The fixture script exercises the mechanics;
operators must also prove restoration of an actual encrypted backup before launch.

CI runs backend regressions, frontend lint/type/build checks, Python/npm
vulnerability scans, redacted secret scanning, and the disposable stack test.
Docker and CI install the versions in `backend/requirements.lock`. Refresh that
file after dependency changes with `uv pip compile backend/requirements.txt
--python-version 3.12 --universal --no-annotate -o backend/requirements.lock`, then
rerun regressions and scans. The fixture build omits the Chromium download because
the fixture uses local image rendering. The production image installs Chromium
for the capture tool. Resolve scan failures before release.
