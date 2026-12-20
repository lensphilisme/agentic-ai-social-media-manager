# Pre-push checklist — waves 4–10 local stack (251-file manifest)

Snapshot push only, on the owner's word. Nothing here authorizes a push,
a post, or a dashboard change by itself. Companion docs:
[OPERATOR_RUNBOOK.md](OPERATOR_RUNBOOK.md) (deploy §2, env §3, rollback §4,
Meta §5–6, health §8), [DEPLOYMENT.md](DEPLOYMENT.md),
[MIGRATION_SAFETY.md](MIGRATION_SAFETY.md) (no downgrade — read before
rolling back), [META_APP_REVIEW.md](META_APP_REVIEW.md),
[BACKUP_RESTORE.md](BACKUP_RESTORE.md).

Live head at audit time: Wave 3 + content QA (pushed 2026-12-18).
Live proof still owed after this push: **one What-If video to Sofia with a
real visual + audible narration**, and **Instagram retry on post #4**
(Facebook post intact, never re-sent). The LISAYSBEAUTY carousel half was
already proven live (post #6, real bodies on all 6 slides).

## 0. Manifest freeze (audit snapshot, 2026-12-20)

Audited `~/workspace/godlevel-next-paths.txt` (251 lines) read-only:

- [ ] 251/251 paths exist, no duplicates, all UTF-8 text, none empty,
      no binaries, no `.env*`/key/credential filenames. ~3.65 MB total
      (168 `.py`, 60 `.tsx`, 8 `.ts`, 11 `.md`, 1 `.css`, 1 `.mjs`,
      1 `.json`, `backend/Dockerfile`).
- [ ] No token-shaped strings (AWS/GitHub/`sk-`/private-key/Bearer/Facebook
      token shapes). Literal secret/password/token assignments found only
      in test fixtures (short fake values) plus one help-text string in
      `backend/security/manage_user.py` — re-scan at freeze; a hit in
      non-test code stops the push.
- [ ] Every manifest `.py` parses (AST); every `backend.*` import in
      manifest files resolves to a file in the repo. (Static check only —
      the real gate is the full local test suite + frontend build.)
- [ ] No TODO/FIXME/XXX/HACK markers in manifest files.
- [ ] Only infra files in the manifest: `backend/Dockerfile` and
      `frontend/web/package.json`. `backend/requirements.txt` +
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
      - `backend/tests/test_ig_retry.py` — **decide**: test-only, mtime
        just after the live head; add it to the manifest or record why
        not. It covers the exact IG-retry path being proven live.
      - `frontend/web/next-env.d.ts`, `frontend/web/tsconfig.tsbuildinfo`,
        `.next-build/`, `*.db` test databases — generated noise, do NOT push.
      - This checklist and `scripts/live_proof.py` — add both to the
        manifest if they should ship with the snapshot.
      - Re-run the mtime scan at freeze: other wave-11 work may still be
        landing; anything source-like changed since the live head and
        not in the manifest is either added or explicitly waived.
- [ ] No manifest file predates the live head (oldest are the 7 Dec-18
      render/IG fix files; the other 244 are Dec-20). A file whose
      content is identical to live is harmless in a snapshot push, but
      mtime alone cannot prove content differs — the push tooling's own
      diff against live head is the authority. Check it shows no
      unexpected deletions.

### Dockerfile review (`backend/Dockerfile`, in manifest)

- `fonts-noto-core` added — libass/Chromium fallback so Arabic/Hebrew
  burned captions shape instead of tofu. Correct layer (same apt layer
  as ffmpeg/Node 22); image grows, build time grows. Accept.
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
- [ ] Local gates green on the frozen tree: full backend suite (one clean
      whole-suite run, not only targeted files), frontend lint/typecheck/
      build, template QA by inspecting actual slides/frames. Record the
      numbers; do not claim a template done on publish proof.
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
      `…/pages/connect/callback` exact, app icon set.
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
6. [ ] **What-If to Sofia (the owed proof):** create one What-If video
       for Sofia and publish. Watch the actual video where the owner can
       see it: real visual layer (not captions-only/blank frames),
       audible narration (edge-tts in production — unproven until this
       lands), captions readable, correct Page. Check Instagram too if
       cross-posting is on. Render crash/OOM or silent/caption-only
       output = FAIL, reported as failed with the log line, not retried
       blindly in a loop.
7. [ ] **IG retry post #4:** first look at Instagram itself — if the post
       already landed, do not retry. Otherwise retry Instagram only
       (`POST /posts/4/retry-instagram`, UI button, or
       `scripts/live_proof.py --retry-post-id 4
       --i-understand-this-posts-to-instagram` with
       `LIVE_PROOF_CONFIRM=retry-post-4`): Facebook must NOT be re-sent
       (verify no duplicate on the Page), Instagram result recorded
       either way. A repeat 2207076 goes to runbook §7.1 (probe/FB-CDN
       path, `PUBLIC_BASE_URL`, media codec) — one diagnosed retry, not
       a retry storm.
8. [ ] Record: commit, health output, What-If post id + where seen,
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

- Live Postgres behaviour, real screen-reader pass, and edge-tts in
  production are unproven until §5; local gates do not cover them.
- Free-tier ceilings: Render 512 MB (render OOM mitigations must stay:
  ultrafast/1-thread/+faststart), Neon ~0.5 GB with DB-media caps,
  GitHub Actions minutes for the cron clock.
- Meta: App Review approval, data-deletion callback registration, and
  Business Verification are dashboard/owner state, unverified from repo.
- Dependency freshness/vulns were audited offline only (lockfiles match
  manifests; no local vuln DB, no network audit run) — CI's pip/npm
  scans on the pushed commit are the check of record.
