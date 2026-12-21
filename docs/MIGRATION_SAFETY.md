# Migration & downgrade safety

Honest summary: **there is no downgrade support.** Migrations
(`backend/db/migrate.py`, `backend/db/private_accounts_migration.py`) are
additive-only and run automatically at startup (`AUTO_MIGRATE`, default
on). There is no Alembic, no `downgrade()` anywhere, and no versioned
step you can run backwards. `schema_revisions` records that the additive
revisions ran; it is a marker, not a rollback mechanism. Rolling back
means redeploying older code and, if that is not enough, restoring a
backup. This document says what breaks, what is irreversible, and the
backup-first procedure. Operator context: [OPERATOR_RUNBOOK.md](OPERATOR_RUNBOOK.md)
§4 (rollback) and §9 (backup); restore drill: [BACKUP_RESTORE.md](BACKUP_RESTORE.md).

## How upgrades work (so the failure modes make sense)

On every boot, in one transaction (Postgres: serialized by an advisory
lock), migrations:

1. `Base.metadata.create_all` — creates **missing tables only**. It never
   alters an existing table.
2. `private_accounts_migration.upgrade` — additive columns for
   users/posts/comments/pages/auth_sessions/page_metrics.
3. An explicit list of `ADD COLUMN IF NOT EXISTS` / `CREATE TABLE IF NOT
   EXISTS` / `CREATE INDEX IF NOT EXISTS` statements (Postgres) or the
   SQLite equivalents.
4. `converge_missing_columns` (Wave 10) — adds any model column an older
   table is still missing, with the model's type and scalar default.
   A `NOT NULL` column with no default is added **nullable** (it cannot
   be added `NOT NULL` to a populated table) and logged.
5. Two data writes (see "irreversible" below): empty queued/scheduled
   posts are marked `failed`; `agent_pages` is backfilled from each
   agent's legacy primary page.
6. Unique/perf indexes are **best-effort** (Wave 10): if legacy data
   already contains duplicates (e.g. two posts with the same
   `platform_post_id`), that index is skipped with a loud log warning
   instead of crashing every boot. Clean the duplicates and restart to
   get the index. Until then the uniqueness guarantee does **not** hold —
   check the boot log for `could not create uq_…` after upgrading an old
   database.
7. `record_versions` stamps `schema_revisions`.

Re-running migrations is idempotent (verified by
`backend/tests/test_wave10d_fuzz_migrations.py`, including upgrade from a
pre-wave schema fixture with data). Idempotent does not mean reversible.

## What breaks when you roll back (old code, new schema)

Additive schema usually lets old code run: extra tables/columns/indexes
are ignored by SQLAlchemy models that don't know them. The exceptions —
things that actually break or silently change behaviour:

- **Data written by new code is invisible or wrong to old code.**
  Examples: posts scheduled/approved under new rules, `agent_pages`
  selections (old code reads only the legacy primary `agents.page_id`,
  so multi-page agents silently shrink to one page), evergreen/AB/
  Instagram fields, API keys and webhooks (old code has no routes for
  them; keys simply stop working), media in `media_blobs` (old code
  without `MEDIA_STORAGE=db` support cannot serve those bytes — posts
  referencing them render broken media).
- **Encrypted values.** Page tokens, per-user AI keys and TOTP secrets
  are Fernet-encrypted with `TOKEN_ENCRYPTION_KEY`. Old code with a
  different/absent key cannot read them; rotating or losing the key is
  equivalent to losing the tokens (reconnect Pages, re-save keys,
  re-enroll TOTP). Never roll back the key separately from the data.
- **Sessions and auth state.** Newer `auth_sessions`/`users` columns
  (TOTP, recovery codes, limits) are ignored by old code — meaning
  **2FA stops being enforced** if you roll back past its introduction
  while the columns remain. Treat a rollback as a security change, not
  just a code change.
- **Behavioural data writes already applied** (next section) are not
  undone by old code.
- **Frontend/backend skew.** The Vercel frontend and Render backend roll
  back independently; a new frontend against an old backend (or vice
  versa) can 404/422 on routes/fields that only exist on one side.
  Roll both back to a matched pair, or neither.
- **Env vars.** Releases add env vars; old code may ignore a required
  new var (feature silently off) or a removed var may break old code's
  startup. Diff env vars as part of the rollback (runbook §4.5).
- **In-flight external actions.** A post marked `uncertain`/`publishing`
  during the bad window must be reconciled against Facebook before any
  re-send, whichever code version you end on. Rollback does not make a
  duplicate publish safe.

## Irreversible changes (no undo, even with old code)

- **Empty-content posts marked `failed`** by the migration safety update
  (queued/scheduled posts with NULL/blank content). The original status
  is not recorded anywhere; restoring means editing those posts back by
  hand or restoring a backup.
- **`agent_pages` backfill** — additive and harmless, but there is no
  record of which rows were backfilled vs chosen by a user.
- **Data-deletion requests** (`data_deletion_requests`): the deletion
  itself is the point; only a hash of the Facebook user id is kept.
  A backup restore that resurrects deleted user data must re-apply
  deletions — check this table after any restore.
- **Anything published to Facebook/Instagram**, comments replied to,
  DMs sent: external side effects no database operation recalls.
- **Token/key rotation or re-encryption**, password changes, TOTP
  enrollment: old credentials do not come back.
- **Columns added nullable by convergence** (NOT NULL in the model, no
  default): existing rows hold NULL. New code paths that assume a value
  may need a manual backfill; the migration log names each such column
  (`adding <table>.<column> as nullable`).

## Backup-first procedure (before any risky upgrade or rollback)

1. **Pause automation** if the change could publish wrongly
   (`ORCHESTRATOR_ENABLED=false` + restart, or pause agents). Note any
   `uncertain` posts to reconcile later.
2. **Take a real backup**: `pg_dump --format=custom` of the production
   database, stored encrypted outside the hosting provider, labelled
   with app commit + date. With `MEDIA_STORAGE=db` the media bytes are
   in the dump; with local/S3 storage, snapshot the media volume/bucket
   consistently with the DB. Confirm Neon PITR retention in the
   dashboard — do not assume it exists (**UNVERIFIED** in this repo).
3. **Back up `TOKEN_ENCRYPTION_KEY` separately** (restricted access,
   never in the repo or the same place as the dump). A dump without the
   key cannot recover Page tokens/TOTP/AI keys.
4. **Prove the backup** when the stakes justify it: restore into an
   isolated database (`pg_restore --exit-on-error --no-owner`), run the
   target version's migrations against the copy, check row counts,
   ownership, and that the app boots. The automated fixture drill
   (`test_wave9_backup_soak.py`) proves mechanics, not your backup.
5. **Upgrade**: deploy, watch boot logs for migration warnings
   (`could not create uq_…`, `converged missing columns`,
   `adding … as nullable`), then run the runbook §8 health checks.
6. **Rollback, if needed**: prefer redeploying the previous matched
   frontend+backend pair against the (additive) schema. Only restore
   the backup if data is corrupted or old code cannot run — and accept
   that a restore **loses everything written since the backup**
   (posts, comments, connections, deletions — re-apply
   `data_deletion_requests` after). Restore into an isolated database
   first, verify, keep automation off, reconcile in-flight posts, then
   switch.
7. **Record** what was deployed/rolled back, to which commit, which
   warnings appeared, and what data (if any) was lost or reconciled.

## What is NOT supported (do not improvise these in production)

- No `downgrade` command, no dropping "new" columns/tables by hand to
  simulate one. Hand-dropping columns destroys the data in them and
  can break constraints/indexes the old code still relies on.
- No editing `schema_revisions` to force a re-run; migrations are
  idempotent, so just restart.
- No running two app versions against one database during a rollback
  window beyond a brief deploy overlap — both run migrations at boot
  and the older one does not know the newer data semantics.

## Upgrade fixtures round 2 (Wave 22)

`backend/tests/test_wave22_backend.py::MigrationFixturesRound2Tests`
covers the shapes Wave 10's pre-wave fixture did not: a
**partial/interrupted** schema (some later columns already present,
only the first `schema_revisions` stamp recorded), legacy
duplicates in *every* unique-indexed column at once
(`platform_post_id`, `generation_key`, `request_key`, page ref —
each index skipped with a named warning, none bricks boot;
`uq_posts_request_key` was made best-effort in this wave, it
previously raised), an unknown table/column from another branch
preserved untouched, whitespace-only scheduled posts failed by the
safety update, row checksums identical before/after, rerun
idempotent, and a file-backed DB upgraded, closed, reopened and
re-migrated. Still SQLite-proven only; live Postgres remains the
unproven leg (see POSTGRES_VERIFICATION.md).
