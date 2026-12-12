# Deploying the Postiz sidecar

Canonical deploy path for the Postiz sidecar (see `POSTIZ.md`). This package
is **docs + Docker config only** — it contains no Postiz code (AGPL-3.0; the
code is never copied into our repo) and no platform is enabled by deploying
it. It just runs the publisher service our backend will call later.

**Status: NOT deployed anywhere yet. Nothing in this folder has been run
live** — there is no Docker on the dev VM, so the compose file was validated
by YAML parsing only (see "Validation" at the bottom). The first real run
happens on the VPS the user picks (no host has been chosen).

## 0. Prerequisites

- A plain Docker VPS (any provider — **no host picked yet**): Docker Engine
  24+ with Compose v2 (`docker compose` subcommand), ~2 vCPU / 4 GB RAM
  minimum (Postiz + Postgres + Redis + Temporal), ~10 GB disk.
- Ports **4007** (Postiz) and **7233** (Temporal) free on the host, bound to
  localhost only by this compose file. For real OAuth callbacks you also
  need a **public URL** (domain + HTTPS reverse proxy, e.g. Caddy/nginx in
  front of `127.0.0.1:4007`) — the `http://127.0.0.1:4007` defaults work
  only for a localhost smoke test, not for connecting social accounts,
  because the platforms redirect back to `POSTIZ_MAIN_URL`.
- `curl` on the host (for `health-check.sh`).
- No paid keys needed for Postiz itself. Each social platform needs its own
  developer app — see `docs/PHASE3-PLATFORMS.md` before connecting anything.

## 1. Copy the folder

```bash
scp -r postiz/ <user>@<vps>:/opt/postiz/
ssh <user>@<vps>
cd /opt/postiz
```

## 2. Fill in `.env`

```bash
cp .env.example .env
# Edit .env and set at minimum:
#   POSTIZ_JWT_SECRET  — generate: openssl rand -base64 32
#   POSTIZ_DB_PASSWORD — a long random password, e.g. openssl rand -base64 32
#   POSTIZ_MAIN_URL / POSTIZ_FRONTEND_URL / POSTIZ_API_URL — the public URL
#     once the reverse proxy exists (leave 127.0.0.1 for a localhost test)
# Leave every provider's *_CLIENT_ID / *_CLIENT_SECRET empty until that
# platform's developer app exists (docs/PHASE3-PLATFORMS.md). Empty is valid.
```

Never commit `.env`, never paste it into chat, and never reuse the JWT
secret or DB password from another install.

## 3. Bring it up

```bash
docker compose up -d
docker compose ps            # all 5 services should show Up / healthy
docker compose logs -f postiz  # watch the first boot; first start takes a while
```

Expected: `postiz` on `127.0.0.1:4007`, Temporal on `127.0.0.1:7233`.
If you change `POSTIZ_MAIN_URL` later, restart: `docker compose up -d`.

## 4. Create the first admin / org

1. Open the Postiz URL in a browser (public URL, or `http://127.0.0.1:4007`
   if testing on the host itself).
2. Register the first account — this becomes the admin/org owner.
3. **Immediately after:** set `POSTIZ_DISABLE_REGISTRATION=true` in `.env`
   and restart (`docker compose up -d`), so nobody else can self-register.
   (The exact dashboard labels for registration/org setup vary by Postiz
   version — follow what the running UI shows; this step was not verified
   against a live instance.)

## 5. Create the org API key (for our backend)

In the Postiz dashboard, create an API key for the org (API / developer
settings area — exact label varies by version) and copy it once. This is
the `POSTIZ_API_KEY` our backend uses. Treat it like a password: it is
sent verbatim in the `Authorization` header (NOT `Bearer`) by
`backend/integrations/postiz.py`.

## 6. Connect one social account

1. First create that platform's developer app and fill its
   `*_CLIENT_ID` / `*_CLIENT_SECRET` pair into `.env`, then restart
   (`docker compose up -d`). Which app and how long approval takes is per
   platform — see `docs/PHASE3-PLATFORMS.md`. **Do this for one platform
   only to start.**
2. In the Postiz dashboard, add a channel for that platform and complete
   its OAuth flow. Confirm the channel shows as connected.

## 7. Point our backend at it

In the **main repo's** `.env` (NOT `postiz/.env`):

```env
POSTIZ_ENABLED=true
POSTIZ_BASE_URL=http://127.0.0.1:4007   # or the public URL, if the backend runs elsewhere
POSTIZ_API_KEY=<the org API key from step 5>
```

Then restart the backend. `POSTIZ_ENABLED` defaults to `false`; the client
(`backend/integrations/postiz.py`) refuses to run without all three values.

## 8. Verify end-to-end

```bash
cd /opt/postiz
./health-check.sh            # waits up to 60s for GET /api/public/v1/is-connected
```

Expected: `OK: Postiz answered 200 on /api/public/v1/is-connected ...`.
Then, as the test post:

1. In the Postiz dashboard, create a **draft** post on the connected
   channel first (no publish) and confirm it appears in the calendar/list.
2. Publish one real test post from the dashboard and confirm it lands on
   the platform.
3. Only then exercise our backend path (a draft via
   `backend/integrations/postiz.py` → `POST /api/public/v1/posts` with
   `type: "draft"`), and confirm the draft shows in Postiz before any
   live publish through our system.

## Troubleshooting

- **Port in use** (`Bind for 0.0.0.0:4007 failed` / address already in
  use): something else owns 4007 (or 7233). Find it (`ss -ltnp | grep
  4007`), stop it, or change the host-side port in `docker-compose.yml`
  (`"127.0.0.1:4008:5000"`) and update `POSTIZ_MAIN_URL` / `POSTIZ_API_URL`.
- **DB password mismatch** (`password authentication failed for user
  "postiz-user"`): `POSTIZ_DB_PASSWORD` in `.env` disagrees with the
  password baked into the `postiz-postgres-data` volume at first boot.
  Postgres only reads the password on first initialisation — fixing the
  value afterwards is NOT enough: stop the stack, remove the volume
  (`docker compose down -v` — **destroys all Postiz data**), correct
  `.env`, and bring it up again.
- **API key 401** from `health-check.sh` or the backend: the key is wrong,
  revoked, or belongs to a different org — re-create it in the dashboard
  (step 5) and update `POSTIZ_API_KEY`. Do NOT prefix it with `Bearer`;
  the client sends the raw key. A 401 can also mean the key was created
  before the JWT secret changed.
- **Postiz container restarts / never healthy**: check
  `docker compose logs postiz` and `docker compose logs postiz-postgres`.
  Common causes: Postgres not yet healthy (wait — first boot is slow),
  a wrong `DATABASE_URL`, or the Temporal service not ready (scheduled
  posts need it; the app itself can still answer health checks).
- **OAuth redirect fails** (`redirect_uri_mismatch`): `POSTIZ_MAIN_URL`
  must exactly match the URL registered in the platform's developer app,
  including scheme and port. Localhost URLs only work for localhost tests.
- **JWT secret changed**: all sessions and API keys issued under the old
  secret stop working — re-create the API key (step 5).
- **Temporal Postgres password**: `temporal-postgresql` uses the literal
  password `temporal` from the vendor/reference compose, reachable only
  on the internal `temporal-network` (not published to the host). Acceptable
  for a single-host sidecar; change it in the compose file if hardening.

## Assumptions / things not verified live

- Image tag is `ghcr.io/gitroomhq/postiz-app:latest` — the vendor compose
  uses `latest` and no pinned tag could be verified (vendor checkout
  reports v1.47.0, but that is the checkout snapshot, not a published
  image tag). Record the running version after first deploy; pin a dated
  tag only after confirming it exists on ghcr.io.
- Temporal is pinned at `1.26.2` as in the repo-root
  `docker-compose.postiz.yml`; the vendor copy now ships `1.28.1`, and
  the vendor file uses `DB=postgres12` where this package keeps the
  repo-root file's `DB=postgresql`. Neither variant was run live here.
- Elasticsearch / Temporal UI / admin-tools / Spotlight from the vendor
  compose are deliberately omitted (not needed for a single-purpose
  sidecar). If scheduled posts misbehave, the first thing to compare is
  the Temporal setup against `vendor/postiz-app/docker-compose.yaml`.
- Exact dashboard labels for org/API-key creation were not verified
  against a running instance — follow the UI at deploy time.
- No host, domain, or reverse proxy has been chosen; nothing here picks one.

## Validation (this VM, 2026-11-29)

- `docker` / `docker compose`: **not available on this VM**
  (`docker: command not found`). `docker compose config` could NOT be run.
- Compose file validated by parsing with Python `yaml.safe_load` (PyYAML
  6.0.1): parses cleanly; 5 services (`postiz`, `postiz-postgres`,
  `postiz-redis`, `temporal`, `temporal-postgresql`); 5 named volumes;
  2 networks; no hard-coded secret values in the file (all secrets via
  `${...:?}` / `env_file`).
- Cross-checked every `${VAR}` referenced in `docker-compose.yml` against
  `.env.example`: every variable is documented there with a placeholder.
- `health-check.sh`: `bash -n` syntax check passed; run with no server
  present it correctly reports FAIL (connection refused path) instead of
  a false OK — a live 200 was NOT observed (no server exists yet).
