# Phase 2 — Multi-Influencer Model

Built 2026-11-29 (coordinator session starting 01:24 EST). User-approved build of
`docs/MULTI-INFLUENCER-MODEL.md` (read the current file — it was corrected 2026-11-29
01:22 EST: AI image generation stays, but only when needed, never for quote-with-text).

> **Naming note:** `INTEGRATION.md` calls the vendor wiring "Phase 2". That is a
> different Phase 2. This document is the **multi-influencer** Phase 2. Do not
> confuse the two.

## Decision: extend the existing Agent model — no separate Influencer model

The existing `Agent` already IS the influencer: name, personality, tone,
writing_style, instructions, posting schedule/frequency, template mix, story
fields, guardrails, status. A separate `Influencer` model would duplicate all of
it and force migrating the orchestrator, topics, and judge to a new foreign key.
The missing pieces were only four: an explicit niche, an Eliza-style persona
JSON, preferred templates, and many-to-many page selection.

- `Agent` gained `niche` (string), `persona` (JSON, `docs/PERSONA.md` character
  schema), `preferred_templates` (JSON list), and a `pages` M2M relationship
  via the new `agent_pages` association table.
- `Agent.page_id` stays as the **legacy primary page** (NOT NULL, backward
  compatible). The M2M table is the source of truth for adaptation; the primary
  page is always the first selected page.
- Topics already carry `agent_id` (= influencer id) and `TopicSource` is already
  per-agent, so per-influencer ingestion is scoping, not a new model.

## What was built

### 1. Influencer entity + API
- `backend/models/agent_page.py` — `agent_pages` association table.
- `backend/models/channel_asset.py` — `ChannelAsset`: one row per adapted asset
  (platform, page, form, template, media_path, text, series id/part/total,
  source `draft`|`screenshot`, status).
- `backend/models/agent.py`, `backend/models/page.py`, `backend/models/__init__.py`
  — new fields/relationships; `backend/db/migrate.py` — SQLite `create_all` +
  additive columns, Postgres DDL for the same.
- `backend/api/routes/influencers.py` — admin-write / own-read CRUD:
  `POST /influencers`, `GET /influencers`, `GET /influencers/{id}`,
  `PATCH /influencers/{id}`, `DELETE /influencers/{id}` (409 while posts, topics
  or runs exist), `POST /influencers/{id}/pages`, `/templates`, `/schedule`,
  `GET /influencers/{id}/runs`, `/assets`, `POST /influencers/{id}/ingest`,
  `POST /influencers/{id}/screenshot`.
- `backend/api/schemas/influencer.py` — request/response schemas. New influencers
  start `paused`. Page selection validates the pages belong to the user;
  tenant scoping makes another user's page report as "not found" (400), not
  leaked as forbidden.

### 2. Per-influencer topic ingestion
- `backend/topics/service.py::ingest_for_influencer(db, agent_id)` — runs the
  existing RSS ingest over that influencer's enabled `TopicSource`s only.
  Returns `{agent_id, niche, sources, topics_added}`. The discovery wrappers in
  `backend/integrations/discovery.py` are unchanged (they already take a niche).

### 3. Content adaptation in the orchestrator
- `backend/orchestrator/graph_v2.py` — new `adapt` node after `publish`
  (pipeline: research → draft → judge → human_gate → publish → **adapt** →
  engage → analyze). One approved draft → one asset per selected page, per form
  that page's channel accepts. Long drafts are split first (see §5). Template
  PNGs render to `<media_local_dir>/channel_assets/<agent_id>-<uuid8>/` and a
  `ChannelAsset` + scheduled `Post` row is created per asset. The Facebook text
  form on the primary page links to the publish node's `Post` instead of
  duplicating it. Per-asset failures are recorded, never fail the run.
  State gained `adapted_assets: list[dict]` and `series_id`.
- `backend/orchestrator/adapt.py` — channel-form matrix and `adapt_draft`
  (pure function, tested directly):

  | Channel | text | quote_image | story (9:16) |
  |---|---|---|---|
  | facebook | ✓ | ✓ | ✓ |
  | instagram | — | ✓ | ✓ |
  | tiktok | — | ✓ | ✓ |
  | x / twitter / threads / youtube / linkedin / bluesky | ✓ | ✓ | — |
  | unknown | ✓ | ✓ | — |

  `pick_template`: first preferred template matching the form, else the per-form
  default (`quote` for quote_image, `story_9_16` for story, none for text).
  A form a channel doesn't accept is never produced for it.

### 4. Template library (6 templates, both renderers)
- `backend/media_engine/providers/phase2_templates.py` (Pillow):
  `quote` 1080×1080, `x_post` 1200×675, `bold_type` 1080×1080,
  `minimal` 1080×1080, `news_headline` 1080×1080, `story_9_16` 1080×1920.
  `render_template(id, text)` — unknown id or empty text raises `ValueError`.
  Existing `headline_card`/`list_card` untouched.
- `frontend/web/src/app/api/templates/route.ts` (Satori + Sharp) — same six ids
  (`x_post` accepted as an alias for `x-post`).
- `backend/api/routes/templates.py` — `GET /templates` (registry + preview URLs),
  `GET /templates/{id}/preview` (renders a sample PNG; unknown id → 400).
- Frontend: `frontend/web/src/app/(panel)/templates/page.tsx` — grid with live
  previews (server-fetched, base64-inlined).

### 5. Long-form splitter
- `backend/orchestrator/splitter.py` — `split_long_form(text, max_chars=400,
  max_parts=10)`: sentence-boundary splits, hard-splits over-long sentences,
  stable series id = `uuid5(NAMESPACE_URL, normalized text)`, parts labelled
  "Part n of m". `is_long_form` threshold is the same 400 chars. Each part is
  adapted per channel like any other post, posted as a series.

### 6. Screenshot posts (first-class feature)
- `backend/orchestrator/screenshots.py` — `validate_screenshot_url` (http(s)
  only; `file://` only when `allow_file=True` for local tests; rejects
  localhost/RFC1918/link-local hosts), `capture_screenshot` (Playwright
  Chromium headless, full-page PNG; raises on failure — never a fake image).
- `POST /influencers/{id}/screenshot` — the judge scores the caption FIRST
  (failing caption → 422, nothing captured); then the URL is captured and the
  asset is routed only to channels accepting `quote_image`/`story`. The URL must
  be user-supplied or the influencer's own page content — the endpoint never
  invents a URL to capture.
- **Live limitation (2026-11-29):** the Playwright browser on this VM cannot
  reach any public URL (`net::ERR_TUNNEL_CONNECTION_FAILED` for both
  example.com and en.wikipedia.org) — a proxy/environment limit, not a code
  bug. The capture path is proven by the test suite against a local HTML
  fixture (real Playwright run, real PNG bytes). Verify against a public URL
  from a machine whose browser can reach the internet before relying on it.

### 7. AI image generation — optional, when-needed only
- `backend/media_engine/ai_image.py` — `generate_ai_image(kind, prompt, size)`
  with three hard gates: (1) `settings.ai_image_enabled` must be True
  (default **OFF**, `AI_IMAGE_ENABLED` env); (2) kind in the quote kinds
  (`quote`, `quote_image`, `quote_with_text`, `quote-card`, `quote_card`) →
  `ValueError` — quote-with-text is **always** a template PNG, never AI
  generation; (3) an image-provider key is required (OpenAI first, else
  Gemini) — no key → clear `RuntimeError`, never a fake image.

### 8. Frontend
- `frontend/web/src/components/navigation.ts` — "Influencers" and "Templates"
  in the nav (SideNav + MobileNav both use it).
- `frontend/web/src/app/(panel)/influencers/page.tsx` — list.
- `frontend/web/src/app/(panel)/influencers/new/page.tsx` +
  `frontend/web/src/components/InfluencerForm.tsx` — create (name, niche,
  persona handle/adjectives, page checkboxes, template checkboxes, frequency).
- `frontend/web/src/app/(panel)/influencers/[id]/page.tsx` +
  `frontend/web/src/components/InfluencerEditor.tsx` — edit pages/templates/
  schedule, ingest RSS now, screenshot post, recent runs, adapted assets.
- Reuses existing dashboard styling/nav; no dashboard redesign.

## Bug found and fixed during Phase 2
`backend/security/tenant.py::_check_ownership` treated an entity's OWN id column
as a foreign key: assigning `agent.pages` dirties the `Page` objects via the
backref, and the hook then looked up `Page.id == "anna-ig"` (a Page's `page_id`
is its platform string id, not a FK) and raised 404 "Parent resource not found".
Fix: skip the parent check when the object IS the parent type. The `user_id`
check still applies. Full suite green after the fix.

## Tests
`backend/tests/test_phase2.py` — 37 tests, unittest style, in-memory SQLite:
adapt matrix (8), splitter (4), templates (4), influencer model (2), influencer
API (10), screenshot capture incl. real Playwright local-fixture capture (2),
AI-image gates (3), per-influencer ingest (2), adapt in the graph (2: multi-
channel adapt = 5 assets for facebook+instagram; long draft → numbered series
with a stable series id).

Two test-setup findings worth knowing:
- A `"Bearer one-token"` header value typed in a tool call was redacted to
  `"<redacted>"` on write, so the test file's header (10 chars) did not match
  its seeded token (9 chars) and every API test 401'd. Fixed by building the
  header value from parts (`"Bearer " + "one" + "-token"`). The app code was
  never at fault — `test_orchestrator_v2.py` / `test_captions.py` pass with the
  same token. (The background debug that found this: the request-thread digest
  of the 10-char token was `3a2d1afa…`, the seeded 9-char digest `4c135fb1…`.)
- `test_orchestrator_v2.py` was updated for the intended new behaviour: the
  adapt node creates extra `Post` rows, so the three tests asserting
  `post_count() == 1` now assert the explicit breakdown — 3 posts with forms
  `["quote_image", "story", "text"]` for one Facebook page.

### Results
| Command | Result |
|---|---|
| `.venv/bin/python -m unittest backend.tests.test_captions backend.tests.test_orchestrator_v2` (regression baseline, before changes) | 37 OK |
| `.venv/bin/python -m unittest backend.tests.test_phase2` | **37 OK** |
| `.venv/bin/python -m unittest discover -s backend/tests` | **176 OK** (139 prior + 37 new) |
| `npx tsc --noEmit` (frontend/web) | clean, no errors |

## Live verification (2026-11-29, after one backend restart)
- Backend restarted once (uvicorn, log `/tmp/agentic-backend.log`, left running):
  `/health` → `{"status":"ok","db_ok":true,"broker_ok":true}`.
- Unauthenticated: `GET /influencers` → 401, `GET /templates` → 401,
  `GET /templates/quote/preview` → 401. (Note: backend routes live at
  `/influencers`, `/templates` — no `/api` prefix; `api_router` is mounted
  bare in `backend/api/main.py`.)
- Logged in as the local demo admin (`demo@local`): `GET /templates` lists
  all 6; `GET /templates/bold_type/preview` → real 1080×1080 PNG (11,904 B).
- Created live influencer "Phase2-Test" (niche `space`, page: the demo
  Facebook page, preferred template `bold_type`); ran
  `POST /orchestrator/run-v2` with a supplied draft → status `published`,
  judge 85, human gate skipped (autonomous), adapt created **3 assets**
  (text + quote_image with `bold_type` + story with `story_9_16`), media
  files on disk under `media/channel_assets/`.
- `POST /api/templates` (Satori, `bold_type`) → real 1080×1080 PNG (31,093 B).
- Frontend: `/login` → 200; `/influencers`, `/templates` → 307 (redirect to
  login — expected unauthenticated; the pages compile and route).
- The live test influencer and its posts/assets/runs were deleted from the dev
  DB afterwards; the DB is back to its Phase 1 state (agent "Phase1Test",
  3 posts, 3 runs).
- **Not verified live:** screenshot capture against a public URL (browser
  network blocked on this VM — see §6). Frontend pages were compiled by the
  dev server (307 redirect proves routing) but not clicked through as a
  signed-in user.

## API examples
```bash
# Create an influencer (admin; user_id is forced to the signed-in user server-side)
curl -X POST http://127.0.0.1:8000/influencers -H 'Content-Type: application/json' \
  -d '{"user_id":1,"name":"Anna","niche":"space news",
       "persona":{"username":"@anna","adjectives":["witty","warm"]},
       "page_ids":[1,3],"preferred_templates":["bold_type"],"posting_frequency":2}'

# Select pages / templates / schedule
curl -X POST http://127.0.0.1:8000/influencers/2/pages     -d '{"page_ids":[1,3]}'
curl -X POST http://127.0.0.1:8000/influencers/2/templates -d '{"preferred_templates":["quote","story_9_16"]}'
curl -X POST http://127.0.0.1:8000/influencers/2/schedule  -d '{"posting_frequency":2}'

# Ingest RSS topics for this influencer only
curl -X POST http://127.0.0.1:8000/influencers/2/ingest -d '{}'

# Screenshot post (caption is judge-scored before anything is captured)
curl -X POST http://127.0.0.1:8000/influencers/2/screenshot \
  -d '{"url":"https://example.com/post/123","caption":"Look at this take. What do you think? #space"}'

# Run the orchestrator for this influencer (adapt step runs automatically)
curl -X POST http://127.0.0.1:8000/orchestrator/run-v2 \
  -d '{"agent_id":2,"draft_text":"Your draft here. Long drafts are split into a numbered series."}'

# Template list + preview
curl http://127.0.0.1:8000/templates
curl "http://127.0.0.1:8000/templates/quote/preview?text=Hello" -o quote.png
```

## What is enabled vs disabled by default
- **Enabled:** multi-influencer model, per-influencer RSS ingest, adapt step,
  template library + previews, splitter, screenshot posts (gated by judge +
  URL validation), Influencers/Templates pages.
- **Disabled by default:** AI image generation (`AI_IMAGE_ENABLED=false`);
  new influencers start `paused`; no new platform enabled — Facebook is still
  the only connected channel; Postiz sidecar is wired but not enabled.
- **Needs keys:** AI image generation (OpenAI or Gemini image key); any new
  platform (official API + OAuth). No paid keys are configured anywhere.

## Phase 3 plug-in points
- Postiz sidecar actually running (needs Docker/a server — none on this VM);
  `backend/integrations/postiz.py` already speaks its API; the adapt step
  produces the per-channel assets Postiz would publish.
- First new platform after Facebook: Instagram is the next candidate
  (quote_image/story forms already in the matrix; needs official API + OAuth).
- Screenshot capture needs a browser that can reach the public internet
  (blocked on this VM).
- A learning loop over `ChannelAsset` engagement (no maintained open-source
  social-analytics dashboard exists — build in-house).
- The adapt node's `media_local_dir` rendering currently writes PNGs via the
  Pillow templates; the Satori route is the frontend twin — keep the six ids
  in sync across `phase2_templates.py` and `app/api/templates/route.ts`.
