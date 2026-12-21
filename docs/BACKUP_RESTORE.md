# Backup / restore drill + soak (Wave 9, panel + parts in Wave 10)

Two different things protect data here. Do not confuse them:

1. **Database backup** (operator, `pg_dump`/Neon PITR) — the only
   complete backup. With `MEDIA_STORAGE=db`, durable media
   (`media_blobs`) is inside the dump. See OPERATOR_RUNBOOK §9.
   **UNVERIFIED:** Neon plan backup/PITR retention is dashboard config.
2. **In-app workspace export** (`GET /workspace/export`) — a portable
   per-user JSON file: agents, pages (never tokens), posts, comments,
   keyword/DM rules, topic sources + topics, content series + parts,
   ideas, template preferences + user styles, media pool/asset
   metadata, settings, caption presets, and a media manifest with bytes.
   `POST /workspace/import` restores it into an account whose Pages
   are already reconnected.

## What the export carries (and what it does not)

- Agents (all settings), pages as portable refs
  (`platform` + `page_id`, no access tokens, no AI keys — ever),
  posts (≤5,000), comments (≤5,000), keyword actions (incl.
  post-scoped, remapped to restored posts), topic sources + topics,
  content series + parts (parts re-link to restored posts), content
  ideas, template preferences, user template styles, media pool /
  media asset metadata (bytes travel in the media section),
  timezone/limits/AI provider name/onboarding/caption presets, and a
  `manifest` with counts for restore verification. Every section
  dedupes on re-import, so importing the same file twice is a no-op;
  a corrupt section warns by name and is skipped, never a 500.
- **Media:** manifest entries for every durable blob the user owns
  (≤200 entries: key, content type, size, sha256) with base64 bytes
  included oldest-first up to **3 MiB raw total** (~4 MiB encoded, so
  the file still fits the Backup panel's 5 MB import limit and the
  API's 16 MiB request cap). Entries past the cap are listed with
  `omitted_reason` and their sha256 — never silently dropped. A
  library bigger than the cap restores its bytes from the database
  backup, not this file.
- Not carried: Page tokens, AI keys, sessions, other tenants' data,
  analytics history, RSS health/backoff state (sources restart
  clean), post publish idempotency keys, jobs/logs. Reconnect Pages
  and re-save AI keys after a restore. DM automation and agent
  running state never switch themselves on via import (warned).

## Import / restore semantics

- Imported agents always start **paused**. Pages are never created;
  agents re-link to already-connected Pages by portable ref.
- Media bytes restore into the importer's namespace: keys embedding
  the old user/agent ids are remapped (`user_<old>/` →
  `user_<new>/`, `agent_<old>/` → the imported agent), sha256 is
  verified, the storage caps (32 MiB/file, 350 MiB total,
  175 MiB/owner) are enforced, and import **never overwrites**
  different bytes already stored under the target key. Media whose
  agent was not imported is skipped with a named warning (ownership
  cannot be proven). Post `media_url`s are rewritten to match.
- Posts/comments restore only with **`restore_posts: true`** on the
  import request. The Backup panel sends it from an explicit opt-in
  checkbox ("Also restore posts and comments", off by default, with
  the plain-language warning that nothing posts automatically) and
  shows a restore summary afterwards: restored / skipped / deduped
  (already-present subset) / media-omitted counts, plus the named
  list of media files that were not in the file. When on: published posts
  restore as published history (platform ids kept, deduped —
  re-importing the same file creates nothing twice);
  scheduled/queued/in-flight posts restore as **unapproved drafts**
  so a restore can never re-fire the old queue at Meta; pending
  comments restore as `review`, never auto-replied. Reschedule and
  re-approve deliberately after verifying the restore.

## Large media libraries: download in parts (Wave 10)

A single file carries ≤3 MiB of media bytes. The panel's "Download
backup in parts" button instead walks `GET /workspace/export?media_offset=N`:
each part greedily packs media entries (oldest-first) up to the same
3 MiB cap and reports `media_chunk.next_offset`, so every file that
fits in one part travels exactly once across the parts. Part 1
carries posts/comments; later parts carry agents/settings + media
only (duplicate agents are skipped on import, media re-links through
them). Import the parts **in order** into an account whose Pages are
reconnected, ticking the posts opt-in for part 1 only. A single file
larger than 3 MiB cannot ride in any part: it is listed as omitted
with its sha256 in the part where it falls and in the panel, and its
bytes come from the original account or the database backup.

## Drill (automated, local, no prod data)

`backend/tests/test_wave9_backup_soak.py::BackupRestoreDrillTests`
seeds a workspace (2 agents, 2 pages, 4 posts across
published/scheduled/draft/failed, 3 comments, 3 media blobs, plus a
second tenant), exports to a JSON file, wipes to a fresh database
with a **different user id**, reconnects the Pages, imports with
`restore_posts: true`, and verifies: manifest counts, no tokens or
other-tenant data in the file, agents paused and re-linked, settings
and presets applied, post statuses demoted as above, comment states,
media sha256 identical under remapped keys with the real serving
owner gate passing, and idempotent re-import.

Measured on the drill fixture (2026-12-20, local SQLite):
**RTO ≈ 0.3 s** for export + wipe + import, backup file 7,603 bytes
(2 agents / 4 posts / 3 comments / 3 small blobs). That is a
mechanics proof at fixture scale, not a production RTO: a real
restore is dominated by `pg_dump`/`pg_restore` size, Page
reconnection, and operator verification. Prove one real encrypted
backup restore before relying on it (OPERATOR_RUNBOOK §9).

Manual drill steps for an operator:

1. Export from the source account; record the manifest counts.
2. Restore into an isolated database/account first; reconnect Pages
   there; keep automation off (imported agents are paused anyway).
3. Import with `restore_posts: true`; compare the result counts
   (`agents_created`, `posts_created`, `comments_created`,
   `media_restored`) and warnings against the manifest.
4. Spot-check media previews (owner gate), then re-approve/reschedule
   drafts deliberately. Only then point production at it.

## Seven-day soak (simulated, fake Meta)

Same test file, `SevenDaySoakTests`: 3 agents/pages, 7 simulated
days × (cron tick + repeat tick), fake Graph/RSS/LLM at the e2e
simulation's seams, daily quota rows reset each simulated midnight.
Each day the buffer refills (12 posts day 0 including the future
buffer slot, 9/day after; 1 scheduled buffer post per agent held
throughout), the repeat tick creates and publishes nothing, and one
audience comment is auto-replied exactly once (pipeline rerun is a
no-op).

Measured 2026-12-20: 14 ticks, 66 posts (63 published, 3 buffer),
63 Facebook posts at the fake Graph with unique platform ids and
generation keys, 7 comments / 7 replies, 252 topics (upper bound:
the fake feed returns 6 fresh items per agent per fetch, where a
real feed would dedupe), SQLite size 1,175,552 bytes,
tracemalloc growth after day-0 warm-up **0.91 MiB** (peak 5.39 MiB),
`ru_maxrss` growth 1,408 KiB. No duplicate publishes.

Media at cap (`MediaQuotaAtCapTests`): filling the per-owner cap
exactly, the next write is refused with the 507
`MediaQuotaExceededError` naming `MEDIA_DB_MAX_OWNER_BYTES`;
per-file overflow is 413; existing bytes are intact and nothing is
evicted silently (honest-refusal design); replacing a file with
smaller bytes frees quota and writes succeed again.

## Drill round 2 (Wave 22)

`backend/tests/test_wave22_backend.py::BackupDrillRound2Tests` adds:
parts imported **out of order** still restore everything (agents
dedupe by name, media re-links, posts restore when part 1 lands
last; scheduled posts still never re-fire); corrupt payloads
(non-object, wrong/missing/boolean/float `schema_version`) are
refused with nothing created; a mid-import failure is **atomic**
(no half-restored agent/media/posts, clean retry then succeeds);
and a 300-post + 4-media fixture (RTO ≈ 3.6 s local SQLite,
239 KB file, 2026-12-20) with manifest counts verified. Import
remains one transaction — a failure anywhere rolls the whole
restore back, so re-running the same file is always the recovery.
