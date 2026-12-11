# Postiz sidecar — how our system uses it

**Decision (user, 2026-11-28 23:47 EST): Postiz stays a separate self-hosted
sidecar. Its code is NEVER copied into our codebase.** Postiz is AGPL-3.0:
copying its code into our service and exposing that service over the network
would trigger AGPL source-disclosure duties for our code. Calling it over
HTTP as a separate service does not. Self-hosting is free (no licence fee);
Postiz Cloud ($29/mo+) is NOT used.

## What it is

Postiz (`vendor/postiz-app`, ~42,600 stars, AGPL-3.0) is a self-hosted social
media scheduler for 14 platforms (Instagram, TikTok, YouTube, Facebook, X,
LinkedIn, Threads, Bluesky, Mastodon, Reddit, Pinterest, Dribbble, Slack,
Discord), with a calendar, analytics, and an MCP server. It is our
multi-platform **Publisher**: the orchestrator's publish step will dispatch
to it instead of calling each platform's API directly.

## Running it (NOT on this VM — no Docker here)

Canonical deploy path: the **`postiz/` package** in the repo root
(`postiz/docker-compose.yml`, `postiz/.env.example`,
`postiz/health-check.sh`, `postiz/DEPLOY.md`). Copy that folder to a
Docker host and follow `postiz/DEPLOY.md` step by step — do not use the
old one-liner below or the repo-root `docker-compose.postiz.yml` on its
own; the package is derived from that file plus the vendor provider
credentials, with ports bound to localhost and a named volume for Redis.

```bash
cp -r postiz/ /opt/postiz/
cd /opt/postiz
cp .env.example .env   # fill in POSTIZ_JWT_SECRET and POSTIZ_DB_PASSWORD
docker compose up -d
./health-check.sh
```

App: http://127.0.0.1:4007 — API base: http://127.0.0.1:4007/api.
Connect each social account in the Postiz dashboard first (each platform
needs its own developer app + OAuth approval — see
`docs/PHASE3-PLATFORMS.md` for what each one requires), then create an org
API key for our backend.

Required env (see `postiz/.env.example`): `POSTIZ_JWT_SECRET`,
`POSTIZ_DB_PASSWORD`, plus one `*_CLIENT_ID` / `*_CLIENT_SECRET` pair per
social provider you connect, and optionally `OPENAI_API_KEY`.

## How our backend calls it

Thin client: `backend/integrations/postiz.py` (HTTP only, `httpx`).
Disabled unless `POSTIZ_ENABLED=true` + `POSTIZ_BASE_URL` + `POSTIZ_API_KEY`.

Auth: the org API key goes in the `Authorization` header verbatim (raw key,
not `Bearer`). Missing/invalid → 401.

Public API (`/api/public/v1`):

| Call | Purpose |
|---|---|
| `POST /posts` | Schedule or publish now. Body: `{ posts: [{ integration: {id}, value: [...] }], date?: ISO, type }` — omit `date` to publish immediately; `type: 'draft'` for a draft. |
| `GET /posts` / `DELETE /posts/:id` | List / delete posts |
| `GET /find-slot/:id` | Next free scheduling slot for an integration |
| `PUT /posts/:id/settings`, `/attachments`, `/status`, `/release-id` | Edit / reschedule / publish-now |
| `POST /upload`, `POST /upload-from-url` | Media upload |
| `GET /integrations`, `POST /integrations/connect` | Channel management |
| `GET /analytics/:integration`, `GET /analytics/post/:postId` | Analytics |
| `GET /is-connected`, `GET /me` | Health / identity |

MCP (alternative to REST): `POST /mcp` with `Authorization: Bearer <api-key>`,
tools include `integration.schedule.post`, `posts.list`, `post.analytics`.
Our backend uses REST first (`POST /public/v1/posts`); MCP is the fallback.

**Payload shape caveat:** the exact per-provider post body is validated
server-side; confirm the shape against the running instance's Swagger docs
before coding a new provider against it.

## Status

- Wired: `backend/integrations/postiz.py` (client, disabled by default).
- NOT enabled: no Postiz instance is running on this VM (no Docker), no API
  key exists, no platform is connected. Enabling it is a deployment step:
  run the sidecar, connect accounts, set the three env vars, flip
  `POSTIZ_ENABLED=true`.
