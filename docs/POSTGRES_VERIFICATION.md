# Postgres verification (local, free, throwaway)

Production runs on Postgres (Neon); local dev and most tests run on
SQLite. Wave 8 (`backend/tests/test_wave8_postgres_dialect.py`) proved
the Postgres branches *compile* and the SQLite fallbacks behave.
Wave 9 added `backend/tests/test_wave9_postgres_live.py`, which proves
the same paths against a **real local server** — when one is available.

**Never point any of this at production/Neon or any real database.**
The live test enforces that: `AGENTIC_TEST_PG_URL` must be a local host
(`localhost` / `127.0.0.1` / `::1` / unix-socket dir) and a database
whose name contains `test`, or it refuses before connecting. It drops
and recreates that database's `public` schema.

## What the live test exercises

- Real migrations (`backend/db/migrate.py: run_migrations`) on an empty
  database, **twice** (idempotency: advisory xact lock, `IF NOT EXISTS`
  DDL, `ON CONFLICT` seeds), plus table/index/column-type checks
  (`bytea`, `timestamptz`, migration-declared `jsonb`).
- Best-time aggregation: `timezone(tz, timestamptz)` + `extract(isodow)`
  with DST (winter EST and summer EDT Mondays land in one 09:00
  America/New_York slot), latest-analytics `row_number()` window, and
  the unknown-zone UTC fallback.
- Media blobs: binary `bytea` round-trip, SQL substring range reads
  with the same clamps as SQLite, idempotent re-put / replace under the
  quota advisory lock.
- Cron advisory lock: acquire → second holder gets `contended` →
  release → re-acquire (the overlap guard for cron ticks).
- JSON payload `->>` extraction + integer cast (operations route shape).
- Data-deletion idempotency race: a concurrent duplicate delivery
  blocks on the unique `request_key_hash` index, loses, and returns the
  winner's confirmation code with `replayed=True`.
- Scheduler: topic claim `FOR UPDATE SKIP LOCKED` skips a row locked by
  another transaction; due-scheduled-posts query; `ILIKE` search.

## Run it (any local Postgres)

You need a throwaway database whose name contains `test`, e.g.
`agentic_test`. With a Postgres already installed locally:

```bash
createdb agentic_test   # or: psql -c 'CREATE DATABASE agentic_test'
AGENTIC_TEST_PG_URL=postgresql://postgres@localhost:5432/agentic_test \
  .venv/bin/python -m unittest backend.tests.test_wave9_postgres_live -v
```

No local Postgres installed? Free options, no signup, nothing paid:

- **Docker** (if available): run a stock `postgres` image bound to
  localhost only, create `agentic_test`, use the URL above.
- **Embedded binaries via pip** (`pgserver` package): ships real
  Postgres binaries in a wheel; run it from a scratch venv outside the
  repo (e.g. under `/tmp`), start a server with its data directory
  under `/tmp`, create `agentic_test`, and point
  `AGENTIC_TEST_PG_URL` at its localhost port or unix-socket directory
  (`postgresql://postgres@/agentic_test?host=/tmp/<socket-dir>`).
  Delete the scratch venv/data dir afterwards; do not add it to the
  repo requirements — it is a verification tool, not a dependency.
- A distro package (`postgresql`) if you have sudo and want it kept.

Without `AGENTIC_TEST_PG_URL` the live tests skip cleanly (the URL-guard
tests still run), so the normal suite is unaffected:

```bash
.venv/bin/python -m unittest backend.tests.test_wave9_postgres_live \
  backend.tests.test_wave8_postgres_dialect
```

## Status / evidence log

- Wave 8 (2026-12-19/20): no `psql`/`postgres`/`docker` in the build
  environment; compile-level + SQLite-executed coverage only (23 tests).
- Wave 9 (2026-12-20): same environment still has no Postgres binary or
  Docker. The embedded route was attempted: the `pgserver` 0.1.4 wheel
  (11.3 MB, manylinux x86_64) downloads fine from PyPI into `/tmp`, so
  the route is viable where package installation is permitted — but in
  this environment the downloaded package was flagged by an
  execution-risk check and was **not installed or run** pending
  explicit approval. So as of Wave 9 the live test above is written,
  guarded, and skip-verified, but **has not yet been executed against a
  real server**. First run (embedded or otherwise) should record here:
  date, Postgres server version, test count/result, and any bug found.
- Remaining gap until that first live run: server tzdata behaviour,
  type resolution, and index/DDL acceptance on a real Postgres are
  still inferred from compilation, not observed. Production Neon
  behaviour (pooler, `sslmode`, version specifics) is out of scope for
  this local check by design.
