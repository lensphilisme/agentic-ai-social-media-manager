# Pre-push checklist — waves 13–116 local stack (570-file manifest at Wave 119 docs sync)

Snapshot push only, on the owner's word. Nothing here authorizes a push,
a post, or a dashboard change by itself. Companion docs:
[OPERATOR_RUNBOOK.md](OPERATOR_RUNBOOK.md) (deploy §2, env §3, rollback §4,
Meta §5–6, health §8), [DEPLOYMENT.md](DEPLOYMENT.md),
[MIGRATION_SAFETY.md](MIGRATION_SAFETY.md) (no downgrade — read before
rolling back), [META_APP_REVIEW.md](META_APP_REVIEW.md),
[BACKUP_RESTORE.md](BACKUP_RESTORE.md).

Live head at audit time: Waves 4–12 + skill-alignment fixes (sync-record
entries through `e6da290`, `4aed3ea`, `77daa776`; verify against GitHub at
freeze). Live proof PASSED 2026-12-20: Sofia What-If post #7 (free-tier
render, edge-tts narration, Facebook + Instagram), post #4 Instagram retry
via resumable upload (Facebook never re-sent), LISAYSBEAUTY carousel post
#6 real bodies on all 6 slides. Still owed after this push: a
**skill-faithful** What-If visual live (post #7 visuals were procedural
local-motion, not the zack-d-style skill visuals). Waves 63–99 are
folded in at the Wave 102 sync (incl. Wave 80 deep i18n, Wave 88
backup roundtrip, Wave 90 frontend gate, Waves 92–95 RSS/engagement,
Wave 96 feedState mirror, Wave 97 eslint 0/0, Wave 98 topics table,
Wave 99 media soak). Waves 100 (frontend toast click-through) and
101 (backend gateway lease/quota-refund soak) landed after the
Wave 102 sync / Wave 103 audit; Wave 104 folded them in at 549 files.
Wave 105 ran the frozen gates clean (backend 2185 OK, frontend PASS);
Waves 106–116 landed after (What-If skill-faithful local render +
residuals, influencer list/bulk + i18n, media/date-bound hardening,
template QA motion/video/story, frontend perf headroom, watermark/
SSRF/path + bounds hardening), taking the manifest to 570 — frozen
gates must rerun on the final tree. Wave 119 synced the docs to
Waves 106–116; no Wave 117/118 log entry exists at this sync.

## 0. Manifest freeze (audit snapshot, Wave 119 docs sync 2026-12-21)

Audited `~/workspace/godlevel-next-paths.txt` (570 lines) read-only;
`.bin` is the same list NUL-separated with a trailing NUL (verified
txt == bin at Wave 104; re-verify once more on the frozen tree).
Sync record verified present, last entry
`77daa776` (65 paths) — local bookkeeping, not remote proof:

- [ ] 570/570 paths exist, no duplicates, none empty, no
      `.env*`/key/credential filenames (`.env.example` is names-only —
      re-check it carries no values). **0 binaries — every file is
      UTF-8 text** (549 at Wave 104; +3 Wave 108, +1 each Waves
      107/109/110/112, +3 Wave 106, +4 Wave 113, +1 Wave 114,
      +3 Wave 116, +1 Wave 111, +2 Wave 115).
- [x] **Binary question (Wave 41, resolved Wave 51):** the snapshot
      push is text-only, so the PWA icons no longer ship as PNG
      files. The artwork is text SVG in
      `frontend/web/src/lib/app-icon.ts`; route handlers at
      `frontend/web/src/app/app-icon-{192,512,maskable-512,1024}.png/
      route.ts` rasterize exact-size PNGs at build time
      (force-static, sharp). URLs unchanged, so manifest/SW/offline/
      layout needed no edits. `test:pwa` now FAILS if a binary icon
      reappears in `public/` or a route's size/maskable flag drifts
      from the manifest; `test:perf` measures the generated PNG
      bytes + IHDR dimensions in the build output.
- [ ] No token-shaped strings (AWS/GitHub/`sk-`/private-key/Bearer/Facebook
      token shapes). Literal secret/password/token assignments found only
      in test fixtures (short fake values) plus one help-text string in
      `backend/security/manage_user.py` — re-scan at freeze; a hit in
      non-test code stops the push. (Pattern scans at Waves 104/105
      and per-wave since — GitHub/AWS/`sk-`/private-key/Google/Slack/
      JWT shapes — clean; re-scan all 570 at freeze.)
- [ ] Every manifest `.py` parses (AST); every `backend.*` import in
      manifest files resolves to a file in the repo. (Static check only —
      the real gate is the full local test suite + frontend build.)
- [ ] No TODO/FIXME/XXX/HACK markers in manifest files.
- [ ] Infra files in the manifest: `backend/Dockerfile`,
      `frontend/web/package.json` (adds `test:pwa`/`test:perf` scripts,
      no new deps at Wave 41), `.github/workflows/checks.yml` (runs
      `test:a11y` + `test:pwa` before build, `test:perf` after — watch
      GitHub Actions minutes; budgets never auto-raise), `.env.example`,
      `frontend/web/public/{sw.js,manifest.webmanifest,offline.html}`. `backend/requirements.txt` +
      `backend/requirements.lock` are **not** in the manifest and were
      last touched 2026-12-17 — they already pin `edge-tts==7.4.2` and
      `rembg==2.0.86`, and every `requirements.txt` entry is in the lock
      (159 locked packages). If anyone edits requirements before the
      push, the refreshed lock MUST join the manifest or the image will
      not include the change (the Dockerfile installs the lock only).
- [ ] `frontend/web/package-lock.json` is **not** in the manifest; its
      root deps and locked versions match `package.json` exactly
      (next 16.4.6, react/react-dom 19.2.3, animejs 4.5.0, satori 0.63.2,
      sharp 0.35.6, tailwind 4.2.1, typescript 5.9.3, eslint 9.39.4), so
      no lock update ships. If `package.json` deps change before the
      push, regenerate and add the lock.
- [ ] Changed-locally-but-not-in-manifest scan (mtime ≥ live head):
      - (Resolved since the waves 4–10 audit: IG retry is proven live,
        post #4; keep its tests in the manifest if present.)
      - `frontend/web/next-env.d.ts`, `frontend/web/tsconfig.tsbuildinfo`,
        `.next-build/`, `*.db` test databases — generated noise, do NOT push.
      - This checklist and `scripts/live_proof.py` — add both to the
        manifest if they should ship with the snapshot.
      - Wave 74/77 files owed at the Wave 78 audit are now in the
        manifest (incl. `backend/models/caption_job.py`), as are
        Wave 80's `lib/i18n-deep.ts`, `lib/calendar-time.ts`,
        `components/LocalizedDeep.tsx`, `DeferredScheduler.tsx`,
        `DeferredComments.tsx`, Wave 90's `FormKitToast.tsx`, Wave 96's
        `lib/idea-ux.ts` / `FormKitConfirm.tsx` / `DateTimePresets.tsx`,
        and the Wave 88/92/93/94/95/99/101 backend test modules.
        Waves 100/101 landed and are in the manifest (Wave 104 mtime
        scan: every marathon-changed source-text file is listed; the
        only changed-but-excluded files are generated noise — `*.db`
        test databases, `next-env.d.ts`, `tsconfig.tsbuildinfo`).
        (Wave 78 mtime audit for
        reference: 64 `media/` artifacts + 12 `*.db` binaries
        excluded, 30 already-live sync-record files, 2 generated.)
      - Re-run the mtime scan at freeze: anything source-like changed
        since the live head and not in the manifest is either added
        or explicitly waived.
      - The manifest includes already-live files (snapshot idempotent);
        the push tool's diff vs live head must show no unexpected
        deletions or reversions of `4aed3ea`/`77daa776` fixes.
- [ ] Mtime alone cannot prove content differs from live — the push
      tooling's own diff against live head is the authority.

### Dockerfile review (`backend/Dockerfile`, in manifest)

- `fonts-noto-core` + `fonts-noto-cjk` (Wave 39) — libass/Chromium/
  Pillow fallback so Arabic/Hebrew/CJK burned captions and cards shape
  instead of tofu/stripped text. Same apt layer as ffmpeg/Node 22;
  image and build time grow. Accept; CJK card rendering in prod is
  only proven after this deploy.
- edge-tts is **not** installed by the Dockerfile directly; it arrives
  via `requirements.lock` (`edge-tts==7.4.2`, already locked Dec 17).
  Verify the built image actually contains it (runbook §7.2) — a stale
  lock is the known failure mode.
- Known accepted risks, not blockers: NodeSource `curl | bash` and
  unpinned apt packages (ffmpeg/fonts/nodejs) make builds
  non-reproducible; the rembg u2net pre-download is best-effort
  (`|| echo WARNING`) so a failed model fetch still builds and then
  downloads ~176 MB on first use at runtime; Playwright Chromium
  install makes the image large and the free-tier build slow. Watch the
  Render build log for the u2net warning and for OOM during build.
- `.dockerignore` excludes `.env*` (except example), `*.db`, `media/`,
  `.next-build/` — `COPY backend` therefore does not ship test DBs or
  env files. Keep it that way.

## 1. Before the push

- [ ] Owner's push word received for this exact manifest. If an approval
      card times out, it is dead — say so and re-send; never assume it landed.
- [ ] Local gates green on the frozen tree: full backend suite (one
      clean whole-suite run — Wave 105 ran **2185 tests OK,
      skipped=18** on the then-frozen tree, but Waves 106–116 changed
      code after it, so **rerun clean on the final tree**),
      frontend gate rerun on the frozen tree — eslint src+scripts
      **0 errors / 0 warnings** (Wave 97, re-proven Waves 100/105),
      typecheck/build, `test:a11y` (175 tsx at Wave 113) +
      `test:pwa` PASS / `test:perf` PASS (48 checks / 37 routes,
      0 near-limit at Wave 113 — topics 88.1%, agents/new 87.0%,
      growth/team 84.4%; total static JS 89.6% of 850kB is the
      tightest check — a breach
      is a shared-chunk
      growth signal, not a reason to raise the budget), template QA
      by inspecting actual slides/frames (round 3 Wave 54,
      neuron/raw Wave 57, What-If Waves 106/115, motion/video/story
      Wave 111). Backend modules from Waves 63/67/68
      (concurrency slot, tenant fuzz, input fuzz), 77/81–86 (burn
      accounting, re-burn/quota peek, language wiring, scheduler
      soak, hook-bait, motion quota deferral, analytics ground
      truth), 88/92/93/94/95/99 (backup roundtrip, RSS soak,
      engagement soak, comments unique index, Retry-After/health,
      media soak), 101 (gateway claim lease, quota-token refund,
      enqueue cap, cache/HMAC soak — 22 tests), 108 (media quota/
      atomicity, comment ignore), 109 (date bounds, pin index) and
      110 (influencer bulk), 106 (What-If sync), 111 (template QA),
      114 (security fuzz) and 116 (bounds/paths) must be in the
      whole-suite run, not just their wave batches; Wave 100's toast
      click-through (Playwright 116/116 real clicks) is part of the
      frozen frontend gate. Record the
      numbers; do not claim a template done on publish proof.
      Exact freeze commands (run only on the frozen tree, no parallel
      waves; clean frontend build — delete stale `.next-build` first,
      Wave 100 saw stale incremental CSS):
      1. Re-run the §0 manifest audit: 0 dupes, all exist, all UTF-8
         text, no binaries/secrets, txt == bin (NUL-delimited, trailing
         NUL), mtime scan 0 source files missing.
      2. Backend whole suite (from repo root, no `-t`):
         `.venv/bin/python -m unittest discover -s backend/tests`
      3. Frontend gate (from `frontend/web`):
         `npm run lint && npx tsc --noEmit && npm run test:a11y && npm run test:pwa && npm run build && npm run test:perf`
         (eslint 0/0; perf budgets never raised.)
- [ ] Backup first (MIGRATION_SAFETY.md): encrypted `pg_dump --format=custom`
      of production (media bytes are inside it while `MEDIA_STORAGE=db`),
      labelled with the pre-push commit + date, stored outside the
      provider. Confirm Neon PITR retention in the dashboard — do not
      assume it. Back up `TOKEN_ENCRYPTION_KEY` separately, restricted
      access, never in the repo or chat.
- [ ] Note any posts currently `uncertain`/`publishing`/`retrying`
      (incl. post #4's Instagram state) so the bad-window reconciliation
      list exists before anything changes.
- [ ] Pause nothing yet — but know the stop lever: per-agent pause, or
      `ORCHESTRATOR_ENABLED=false` on Render + restart.

## 2. Environment (verify in dashboards; values never in repo/chat)

Already set live (verify, don't re-enter blindly):

- [ ] Render backend: `PUBLIC_BASE_URL=https://agentic-ai-backend-nffo.onrender.com`
      (signed media URLs Instagram fetches; `RENDER_EXTERNAL_URL` is only
      the fallback) and `MEDIA_STORAGE=db` (never `local` on Render —
      ephemeral disk). `/health` `warnings` flags the IG/public-URL case.
- [ ] Render backend: `DATABASE_URL`, `TOKEN_ENCRYPTION_KEY`,
      `PROXY_SHARED_SECRET`, `CRON_SECRET` (≥32 chars; same value in
      GitHub Actions secrets), `AI_PROVIDER=muse`, `META_APP_ID` /
      `META_APP_SECRET` (backend only, never `NEXT_PUBLIC_*`),
      `META_OAUTH_REDIRECT_URI` matching the dashboard exactly,
      `TTS_PROVIDER` unset/`auto` (edge-tts narration; `none` would
      silently kill the What-If proof), `ORCHESTRATOR_ENABLED` as intended.
- [ ] Vercel frontend: `API_BASE_URL`, `PROXY_SHARED_SECRET` (same value
      as backend, server-side only), no secret under any `NEXT_PUBLIC_*`.
- [ ] Any env var new in this stack is in `.env.example` (name + purpose)
      and runbook §3, and set in the dashboard **before** the push if
      startup requires it. Diff `config/settings.py` against live.
- [ ] After the push, once the v2 frontend is confirmed live: set
      `GATEWAY_HMAC_REQUIRE_V2=true` on the Render backend to close
      the v1 gateway-HMAC compat window (Wave 22). Do NOT set it
      before the v2 frontend deploys — v1-signed requests would fail.
      Rollback lever if needed: `PROXY_HMAC_VERSION=1` on the frontend
      (only works while REQUIRE_V2 is off).
- [ ] GitHub Actions cron-tick: workflow enabled, minutes/budget not
      exhausted (a $0 budget or paused workflow stops the prod clock).

## 3. Meta dashboard (owner actions; code cannot do these)

- [ ] Data Deletion **Callback** URL registered:
      `https://agentic-ai-backend-nffo.onrender.com/facebook/data-deletion-callback`
      (backend host). The instructions page stays
      `https://agentic-ai-social-media-manager.vercel.app/data-deletion`.
      Registration is UNVERIFIED from the repo — confirm in
      App settings → Basic → User Data Deletion after this deploy, since
      the callback code ships in this stack. Do not test it with a real
      user's signed_request; the unit tests cover verification/replay.
- [ ] Privacy `…/privacy`, Terms `…/terms`, redirect URI
      `…/pages/connect/callback` exact, app icon set — download
      `/app-icon-1024.png` from the **live site** and upload it
      (generated from text SVG by a build-time route, Wave 51; there
      is no icon file in the repo to upload).
- [ ] App Review: Submission 1 = the six current scopes
      (`pages_show_list`, `pages_read_engagement`, `pages_manage_posts`,
      `pages_manage_engagement`, `instagram_basic`,
      `instagram_content_publish`). Until advanced access is approved,
      only app-role holders can Facebook-Login; manual token flow is the
      fallback. Do NOT add Submission-2 scopes (`pages_messaging`,
      `instagram_manage_messages`, `instagram_manage_insights`, Page
      Public Content Access) in this push. Pack + screencast script:
      META_APP_REVIEW.md. Business Verification / reviewer accounts /
      screencast are owner tasks, not push blockers unless the owner
      says otherwise.

## 4. Push + deploy watch

- [ ] Push the frozen manifest once. Record commit SHA + time.
- [ ] Vercel deployment Ready; Render deploy finished; read Render boot
      logs for migration warnings (`could not create uq_…`,
      `converged missing columns`, `adding … as nullable`) and the
      rembg/u2net warning. A skipped unique index means that guarantee
      does not hold until duplicates are cleaned and the service restarts.
      Specifically `uq_gateway_active_dedupe` (Wave 61): if legacy
      active gateway duplicates exist on Neon the index is skipped
      with a warning instead of bricking boot — clean the duplicate
      active rows and restart to gain it (the Postgres advisory lock
      still covers enqueue meanwhile). The Wave 61
      `generation_reservations` table + `dedupe_opt_out` column are
      additive; pre-migration degradation is tokenless refunds, never
      a boot failure. Likewise `uq_comments_post_comment_id`
      (Wave 94, on `(post_id, comment_id)`): legacy duplicate comment
      rows skip the index with a warning — clean them and restart to
      gain it; the publish sibling guard covers sends meanwhile.
- [ ] Frontend and backend are a matched pair — never leave a new
      frontend against the old backend (or vice versa) longer than the
      deploy overlap; routes/fields 404/422 across the skew.

## 5. Live proof (run in this order; script: `scripts/live_proof.py`)

Read-only first — `python3 scripts/live_proof.py --dry-run`, then without
`--dry-run`:

1. [ ] `GET /health` → `status ok`, `db_ok true`, `warnings []`
       (read warnings; they don't fail health). 503/`db_ok false` = stop,
       fix Neon/`DATABASE_URL` before anything else.
2. [ ] `GET /internal/gateway/pending-count` → `{"pending": n}`; after a
       triggered generation it rises, then drains to 0. Stuck pending =
       gateway agent/hook not answering (runbook §7.5), not a push success.
3. [ ] Frontend logged-out: `/privacy`, `/terms`, `/data-deletion` load;
       login works; dashboard data loads (proves proxy secret pairing).
4. [ ] Cron tick: latest GitHub Actions run green and recent, or one
       `workflow_dispatch`; 200 JSON summary, not 401/503.
5. [ ] **Carousel body check:** generate/publish one carousel (or inspect
       the newest): open every slide image — cover and end included —
       each carries real body text, none title-only.
       `scripts/live_proof.py --carousel-post-id <id>` reports body
       lengths, but eyes on the slides decide.
6. [ ] **Skill-faithful What-If (the owed visual proof):** post #7
       already proved free-tier render + edge-tts narration + FB/IG
       publish (2026-12-20); its visuals were procedural, not the
       template's skill visuals. Create one What-If for Sofia and watch
       the actual video where the owner can see it: skill-faithful
       visual layer (stylised 3D, hard cuts, silent no-text scenes per
       the template skill), audible narration, captions readable,
       correct Page + Instagram. Render crash/OOM or
       silent/caption-only/procedural-fallback output = FAIL, reported
       as failed with the log line, not retried blindly in a loop.
7. [ ] **IG retry regression:** post #4's Instagram retry already
       landed (2026-12-20) — do NOT retry it. Only if a new post's IG
       leg fails: look at Instagram itself first, retry Instagram only,
       Facebook must NOT be re-sent. A 2207076 goes to runbook §7.1 —
       one diagnosed retry, not a retry storm.
8. [ ] **Wave 63–76 regressions:** signed media URL fetches without a
       session (valid signature 200, tampered 401 — Wave 67 mount
       move; this is what Instagram cross-post relies on); webhook
       list/deliveries return 403 for a viewer/editor workspace member
       and the panel shows the admin-only state; concurrent generation
       enqueues respect the cap with no quota leak on 429; signed-out
       deep link (e.g. `/scheduler?view=week`) returns via
       `/login?next=` to the exact URL and `//evil` next lands on
       `/dashboard`; phone header is one bar (content starts ~60px,
       not ~230px); session expiry mid-form shows the expired banner
       and drafts survive re-login.
9. [ ] **Wave 77–89 regressions:** ES/HT deep screens render localized
       (Studio Manual/AI, Comments, Scheduler calendar, Agents,
       Notifications — help bodies/dashboard widgets staying English
       is expected, not a failure); failed captions burn with a saved
       transcript re-burns, without one it asks to transcribe first;
       a confidently wrong-language draft is held with the reason;
       dead-token scheduled post waits and publishes once after
       reconnect; analytics weekly numbers do not change when a later
       snapshot lands.
10. [ ] **Wave 90–99 regressions:** Topics source health shows seed /
       clock-skew states (not never-fetched/healthy) with EN/ES/HT
       labels, future last-fetched reads "in the future", topics
       table Title column is readable at 1280 (Published hidden until
       2xl is expected); a feed returning `Retry-After` backs off at
       least that long; edited comments reclassify instead of
       auto-replying on stale text, DM unconfirmed delivery lands
       `uncertain` and is not resent; boot log shows no skipped
       `uq_comments_post_comment_id`; media caps hold under
       concurrent upload, identical pool upload dedupes, corrupt
       blob reads refuse instead of serving bad bytes.
11. [ ] **Wave 100–101 regressions:** with a toast/banner visible
       (rate-limit, offline, session-expired, PWA, help hint), the
       primary action underneath it still takes the click — only the
       toast's own buttons do; help hint auto-hides ~20s unmarked;
       PWA "Not now" dismisses in-session. Gateway: a generation
       whose worker dies after claim returns to pending after its
       lease (text 300s, image/video 600s) and `pending-count` shows
       it recoverable instead of stuck at 0; a failed/expired media
       generation refunds its quota reservation exactly once (no
       double refund on repeat sweep, no charge kept for media never
       made); concurrent enqueues respect the per-user cap.
12. [ ] **Wave 105–116 regressions:** influencer list search/filter/
       sort + per-card and bulk pause/start work (bulk is one
       `POST /influencers/bulk`, failures named and stay selected);
       Comments/Engagement search is live, page size 20/50/100
       sticks; Esc clears panel searches (ApiKeys/Webhooks/
       MediaPools/Growth/HookLibrary); a media request that fails
       validation charges no image quota and returns 400 not 500;
       extreme date bounds (`9999-12-31`) return 400/422 not 500;
       pinning a second comment moves the single pin; ignoring a
       replied comment is 409; ES/HT render the influencers header,
       editor, detail and create wizard localized (help bodies and
       shared template/caption panels staying English is expected);
       What-If renders all beats with hard cuts on sentence
       boundaries and captions matching visuals (106/115 — live
       skill-faithful visual is §5's proof, not assumed); motion/
       video/story templates carry real visuals (majority of frames),
       filler/lorem slide bodies and empty story text are refused
       (111); rate-limit/offline/slow banners still appear on panel
       and non-panel routes after the lazy split (113); a foreign or
       path `watermark_logo` is rejected/dropped and never renders
       another tenant's file (114); oversized agent/influencer fields
       422 cleanly, gateway-respond private/traversal/foreign
       `media_url` is rejected (116).
13. [ ] Record: commit, health output, What-If post id + where seen,
       IG retry outcome, carousel slide check, gateway drain. Anything
       not seen is listed as not proven.

## 6. Rollback plan (honest version)

There is **no DB downgrade**: migrations are additive-only, no Alembic,
no `downgrade()` (MIGRATION_SAFETY.md). Rollback = older code on the
newer schema, or backup restore. In order:

1. Stop the bleeding: pause agents / `ORCHESTRATOR_ENABLED=false` +
   restart if publishing wrongly. Reconcile `uncertain` posts against
   Facebook before any re-send; IG retry never re-sends Facebook.
2. Frontend: promote the previous known-good Vercel deployment (confirm
   it still exists — retention is plan-dependent, UNVERIFIED from repo).
3. Backend: redeploy the previous known-good commit on Render (or push a
   revert). Watch startup/migration logs. Roll frontend+backend as a
   matched pair.
4. Env: revert any env changes made for this release in both dashboards.
   Never roll back `TOKEN_ENCRYPTION_KEY` separately from the data —
   losing/rotating it orphans Page tokens/TOTP/AI keys.
5. Schema/data: additive schema usually lets old code run; known breaks
   are new-code data old code can't see (multi-page `agent_pages`
   shrinking to the legacy primary page, API keys/webhooks gone,
   `media_blobs` media unservable by pre-`MEDIA_STORAGE=db` code) and
   2FA no longer enforced by pre-2FA code. Only if data is corrupted:
   restore the pre-push backup into an isolated DB first, verify, keep
   automation off, reconcile in-flight posts, re-apply
   `data_deletion_requests`, then switch — accepting loss of everything
   written since the backup.
6. Irreversible regardless: anything published to Facebook/Instagram,
   DMs/comments sent, data deletions, token/key rotation, empty posts
   the migration marked `failed`.
7. Verify with §5 steps 1–4, confirm cron green, record what was rolled
   back to which commit and what data was lost/reconciled.
8. Never hand-drop columns/tables to simulate a downgrade, never edit
   `schema_revisions`, never run two versions against one DB beyond the
   brief deploy overlap.

## 7. Remaining risks at audit time

- Waves 100–116 are in the 570-file manifest. Wave 105 ran the
  frozen gates clean (backend 2185 OK, frontend PASS), but Waves
  106–116 landed after it, so the frozen whole-suite + frontend gate
  rerun (eslint 0/0, perf headroom ≥4kB/route, clean build — Wave 100
  saw stale incremental CSS in a hardlink copy) is owed again on the
  final tree. Wave 100 residuals:
  toasts visually cover the label underneath while visible (clicks
  pass through), expiry-misclick window, undo pause-on-hover only over
  its buttons. Wave 101 residuals: lease recovery can duplicate work
  from a merely-slow worker (answer exactly-once), text-generation
  quota kept on total provider-chain failure, legacy tokenless gateway
  rows refund nothing, SQLite enqueue lock + HMAC v2 nonce cache are
  per-process. Waves 108–110 residuals:
  influencer bulk cap 50/call (larger selections PATCH-fallback),
  media partial-provider success charges the full reservation by
  design, live-Postgres pin-lock/index unproven. Waves 106/111/115
  residuals: What-If caption groups ~1s mean, no BGM without a
  licensed track, eclipse Moon exits frame; gateway-art/pool
  skill visuals are labelled local stand-ins, not proven.
  Wave 113: total static JS 89.6% of budget. Waves 114/116:
  gateway/health rows outside tenant criteria by design, responses
  intentionally unbounded, external https gateway media fetched
  public-only via `safe_get`. No Wave 117/118 log entry at the
  Wave 119 docs sync.
  (Wave 77 closed the old burn-in-counting residual: `burning` counts
  as active work; Wave 81 added failed-transcript re-burn.)
- Live Postgres behaviour (incl. Wave 44 indexes, the Wave 61
  dedupe index / refund-token table, the Wave 63 advisory lock, the
  Wave 94 comments unique-index race, the Wave 99 media
  advisory-lock race and the Wave 101 gateway claim/enqueue races —
  mocked/SQLite locally, not live-PG proven),
  real screen-reader pass,
  real-device visual check + PWA install prompt, native-speaker ES/HT
  review (i18n chrome + deep bodies — Wave 80 Studio/Comments/
  Scheduler/Agents/Notifications, Wave 110/112 influencers — are not
  native-reviewed; help bodies, dashboard widgets, most other page
  bodies and shared template/caption panels stay English), and
  skill-faithful What-If visuals are unproven until §5;
  edge-tts in production IS proven (post #7). Local gates do not
  cover the rest.
- Free-tier ceilings: Render 512 MB (render OOM mitigations must stay:
  ultrafast/1-thread/+faststart), Neon ~0.5 GB with DB-media caps,
  GitHub Actions minutes for the cron clock.
- Meta: App Review approval, data-deletion callback registration, and
  Business Verification are dashboard/owner state, unverified from repo.
- Dependency freshness/vulns were audited offline only (lockfiles match
  manifests; no local vuln DB, no network audit run) — CI's pip/npm
  scans on the pushed commit are the check of record.
