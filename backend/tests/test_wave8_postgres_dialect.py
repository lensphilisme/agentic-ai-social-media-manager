"""Wave 8: Postgres-branch verification without a Postgres server.

No psql/postgres/docker is available in this environment, so the
Postgres paths are exercised two ways:

- compile-only: statements are built by the real code (fake sessions
  capture them) and compiled with SQLAlchemy's postgresql dialect,
  asserting the PG-specific SQL (timezone/extract, row_number window,
  bytea substring, advisory locks, ILIKE, FOR UPDATE SKIP LOCKED,
  JSON ->> cast, BYTEA/TIMESTAMPTZ DDL, migration statement shape);
- executed: the SQLite fallbacks run for real (best-time bucketing,
  latest-snapshot window, media bytea range slicing, private-accounts
  migration idempotency), pinning the semantics the PG branch must match.

What this cannot prove: that a live Postgres accepts/executes these
(server tzdata, type resolution, index limits). That still needs a
real PG (Neon branch or local install) — see the wave report.
"""
from __future__ import annotations

import ast
import os
import re
import unittest
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave8_pg_dialect_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from sqlalchemy import create_engine, func, select, text  # noqa: E402
from sqlalchemy.dialects import postgresql, sqlite  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402
from sqlalchemy.schema import CreateTable  # noqa: E402

import backend.models  # noqa: E402,F401
from backend.models import content_series, draft, draft_variant, notification  # noqa: E402,F401
from backend.models.base import Base  # noqa: E402

PG = postgresql.dialect()
LITE = sqlite.dialect()
UTC = timezone.utc


def pg_sql(stmt) -> str:
    return str(stmt.compile(dialect=PG))


class _FakeResult:
    def __init__(self, rows=(), first=None, scalar=None):
        self._rows = list(rows)
        self._first = first
        self._scalar = scalar

    def all(self):
        return self._rows

    def first(self):
        return self._first

    def scalar_one(self):
        return self._scalar

    def scalar_one_or_none(self):
        return self._scalar


class _FakeSession:
    """Captures statements; dialect name drives the branch under test."""

    def __init__(self, dialect_name, results=()):
        self.dialect_name = dialect_name
        self.results = list(results)
        self.statements = []
        self.params = []
        self.rollbacks = 0
        self.commits = 0
        self.added = []

    @property
    def dialect(self):
        return SimpleNamespace(name=self.dialect_name)

    def get_bind(self):
        return SimpleNamespace(dialect=SimpleNamespace(name=self.dialect_name),
                               connect=self._connect)

    @contextmanager
    def _connect(self):
        conn = MagicMock()
        conn.execution_options.return_value = conn
        yield conn

    def execute(self, stmt, params=None):
        self.statements.append(stmt)
        self.params.append(params)
        if self.results:
            result = self.results.pop(0)
            if isinstance(result, Exception):
                raise result
            return result
        return _FakeResult()

    def rollback(self):
        self.rollbacks += 1

    def commit(self):
        self.commits += 1

    def add(self, row):
        self.added.append(row)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class BestTimeDialectTests(unittest.TestCase):
    def _slots(self, db, tz_name="America/New_York"):
        from backend.analytics.queries import _best_time_slot_sums, _zone

        return _best_time_slot_sums(
            db=db, user_id=1, zone=_zone(tz_name), timezone_name=tz_name)

    def test_postgres_branch_compiles_timezone_extract_window_groupby(self):
        # Wave 105: aggregates also carry scoped_total (window count).
        row = SimpleNamespace(weekday=0, hour=9, posts=3, scoped_total=3,
                              sum_points=30,
                              sum_rated_rate=1.5, rated_posts=2)
        db = _FakeSession("postgresql", [_FakeResult([row])])
        slots = self._slots(db)
        self.assertEqual(slots, {(0, 9): [3, 30, 1.5, 2]})
        compiled = db.statements[0].compile(dialect=PG)
        sql = str(compiled)
        # Local-time conversion in DB: timezone(tz, timestamptz) then
        # extract isodow (Mon=1..Sun=7, minus 1 => Python weekday).
        self.assertIn("EXTRACT(isodow FROM timezone(", sql)
        self.assertIn("EXTRACT(hour FROM timezone(", sql)
        self.assertIn("AS INTEGER) - ", sql)  # isodow 1..7 minus 1 (bound param)
        self.assertIn(1, compiled.params.values())
        self.assertIn("America/New_York", compiled.params.values())
        # Latest-snapshot window + scoped cap + aggregation pushdown.
        self.assertIn("row_number() OVER (PARTITION BY analytics.post_id", sql)
        self.assertIn("GROUP BY", sql)
        self.assertIn("count(*)", sql)
        self.assertNotIn("strftime", sql)

    def test_postgres_unknown_zoneinfo_name_falls_back_to_utc_param(self):
        db = _FakeSession("postgresql", [_FakeResult([])])
        self.assertEqual(self._slots(db, "Bogus/Zone"), {})
        self.assertIn("UTC", db.statements[0].compile(dialect=PG).params.values())

    def test_postgres_tz_rejected_by_server_falls_back_to_python(self):
        # ZoneInfo accepts e.g. "localtime"/"Factory" and zones newer
        # than the server tzdata; Postgres timezone() raises for those.
        # The branch must roll back and bucket in Python, not 500.
        published = datetime(2026, 12, 14, 14, 30, tzinfo=UTC)  # Mon 09:30 EST
        db = _FakeSession("postgresql", [
            RuntimeError('time zone "localtime" not recognized'),
            # Wave 105: python-bucketing rows carry (scoped_total,
            # is_measured) after the metric columns.
            _FakeResult([(published, 10, 0.5, 100, 2, True),
                         (published, 20, 0.0, 0, 2, True)]),
        ])
        slots = self._slots(db, "America/New_York")
        self.assertEqual(db.rollbacks, 1)
        self.assertEqual(slots, {(0, 9): [2, 30, 0.5, 1]})

    def test_generic_dialect_python_bucketing(self):
        published = datetime(2026, 12, 14, 14, 30, tzinfo=UTC)
        db = _FakeSession("mysql", [_FakeResult(
            [(published, 7, 0.25, 10, 1, True)])])
        self.assertEqual(self._slots(db), {(0, 9): [1, 7, 0.25, 1]})

    def test_sqlite_branch_executes_and_matches_python_slots(self):
        from backend.analytics.queries import best_time_to_post
        from backend.models.agent import Agent
        from backend.models.analytics import Analytics
        from backend.models.page import Page
        from backend.models.post import Post
        from backend.models.user import User

        engine = create_engine("sqlite:///:memory:",
                               connect_args={"check_same_thread": False},
                               poolclass=StaticPool)
        Base.metadata.create_all(engine)
        sessions = sessionmaker(engine, autoflush=False)
        with sessions() as db:
            db.add(User(id=1, email="u@local", password="x",
                        timezone="America/New_York"))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="111",
                        page_name="P", access_token="t"))
            db.flush()
            db.add(Agent(id=1, user_id=1, page_id=1, name="A"))
            db.flush()
            # 10 measured posts, Mondays 09:30 EST (14:30 UTC), plus an
            # older snapshot per post that the window must discard.
            for i in range(10):
                post = Post(agent_id=1, page_id=1, content="hi",
                            content_type="text", post_status="published",
                            published_time=datetime(2026, 11, 2 + 7 * (i % 4),
                                                    14, 30, tzinfo=UTC))
                db.add(post)
                db.flush()
                db.add(Analytics(post_id=post.id, likes=0, comments=0,
                                 shares=0, impressions=100,
                                 engagement_rate=0.01, engagement_points=999,
                                 timestamp=datetime(2026, 12, 1, tzinfo=UTC)))
                db.add(Analytics(post_id=post.id, likes=1, comments=0,
                                 shares=0, impressions=100,
                                 engagement_rate=0.02, engagement_points=10,
                                 timestamp=datetime(2026, 12, 2, tzinfo=UTC)))
            db.commit()
            result = best_time_to_post(db=db, user_id=1,
                                       timezone_name="America/New_York")
        engine.dispose()
        self.assertTrue(result["sufficient"], result)
        self.assertEqual(result["posts_analyzed"], 10)
        top = result["suggestions"][0]
        self.assertEqual((top["weekday"], top["hour"]), (0, 9))
        self.assertEqual(top["avg_engagement_points"], 10)  # not 999


class AnalyticsWindowTests(unittest.TestCase):
    def test_latest_analytics_window_compiles_for_postgres(self):
        from backend.api.routes.operations import _latest_analytics

        sql = pg_sql(_latest_analytics())
        self.assertIn("row_number() OVER (PARTITION BY analytics.post_id "
                      "ORDER BY analytics.timestamp DESC, analytics.id DESC)", sql)

    def test_operations_union_and_json_extract_compile_for_postgres(self):
        from sqlalchemy import union_all

        from backend.api.routes.operations import _activity_sources, _alert_sources
        from backend.models.operations import Job

        for sources in (_activity_sources(1), _alert_sources(1)):
            sql = pg_sql(select(union_all(*sources).subquery()))
            self.assertIn("UNION ALL", sql)
        # JSON payload extraction must go through ->> (text) before the
        # integer cast; CAST(payload -> 'k' AS INTEGER) has no PG cast.
        sql = pg_sql(select(Job.payload["agent_id"].as_integer()))
        self.assertIn("->>", sql)
        self.assertIn("CAST(", sql)
        self.assertIn("AS INTEGER)", sql)

    def test_ilike_and_skip_locked_dialect_rendering(self):
        from backend.models.post import Post

        ilike = select(Post.id).where(Post.content.ilike("%x%", escape="\\"))
        self.assertIn("ILIKE", pg_sql(ilike))
        self.assertIn("lower(posts.content) LIKE lower(", str(ilike.compile(dialect=LITE)))

        locked = select(Post.id).with_for_update(skip_locked=True)
        self.assertIn("FOR UPDATE SKIP LOCKED", pg_sql(locked))
        # SQLite has no row locks: SQLAlchemy omits the clause (the
        # in-process locks / CAS claims are the guard there).
        self.assertNotIn("FOR UPDATE", str(locked.compile(dialect=LITE)))


class AdvisoryLockTests(unittest.TestCase):
    def _fake_engine(self, dialect_name, scalar=True):
        conn = MagicMock()
        conn.execute.return_value.scalar.return_value = scalar
        engine = SimpleNamespace(
            dialect=SimpleNamespace(name=dialect_name),
            connect=MagicMock(return_value=conn))
        return engine, conn

    def test_cron_lock_acquired_and_released_on_postgres(self):
        from backend.api.routes.cron import _AdvisoryLock

        engine, conn = self._fake_engine("postgresql", scalar=True)
        with patch("backend.db.session.engine", engine):
            lock = _AdvisoryLock(727001)
            self.assertEqual(lock.acquire(), "acquired")
            lock.release()
        sql = [str(c.args[0]) for c in conn.execute.call_args_list]
        self.assertEqual(sql, ["SELECT pg_try_advisory_lock(:k)",
                               "SELECT pg_advisory_unlock(:k)"])
        self.assertEqual(conn.execute.call_args_list[0].args[1], {"k": 727001})
        conn.close.assert_called()

    def test_cron_lock_contended_and_sqlite_fallback(self):
        from backend.api.routes.cron import _AdvisoryLock

        engine, conn = self._fake_engine("postgresql", scalar=False)
        with patch("backend.db.session.engine", engine):
            self.assertEqual(_AdvisoryLock(727002).acquire(), "contended")
        conn.close.assert_called()

        engine, _conn = self._fake_engine("sqlite")
        with patch("backend.db.session.engine", engine):
            self.assertEqual(_AdvisoryLock(727001).acquire(), "fallback")
        engine.connect.assert_not_called()

    def test_cron_lock_error_falls_back(self):
        from backend.api.routes.cron import _AdvisoryLock

        engine = SimpleNamespace(
            dialect=SimpleNamespace(name="postgresql"),
            connect=MagicMock(side_effect=RuntimeError("down")))
        with patch("backend.db.session.engine", engine):
            self.assertEqual(_AdvisoryLock(727001).acquire(), "fallback")

    def test_gateway_enqueue_takes_advisory_lock_only_on_postgres(self):
        from backend.gateway import service

        for dialect_name, expect_lock in (("postgresql", True), ("sqlite", False)):
            db = MagicMock()
            db.bind = SimpleNamespace(dialect=SimpleNamespace(name=dialect_name))
            db.query.return_value.filter.return_value.count.return_value = 0
            db.query.return_value.filter.return_value.filter.return_value.count.return_value = 0
            with patch.object(service, "sweep_expired", return_value=0):
                service.enqueue(db, kind="text", prompt={"p": "hi"}, user_id=1)
            sql = [str(c.args[0]) for c in db.execute.call_args_list]
            self.assertEqual(any("pg_advisory_xact_lock" in s for s in sql),
                             expect_lock, dialect_name)


class MediaBlobDialectTests(unittest.TestCase):
    def test_media_blobs_ddl_bytea_on_postgres_blob_on_sqlite(self):
        table = Base.metadata.tables["media_blobs"]
        self.assertIn("data BYTEA NOT NULL", str(CreateTable(table).compile(dialect=PG)))
        self.assertIn("data BLOB NOT NULL", str(CreateTable(table).compile(dialect=LITE)))
        # Best-time timezone() direction assumes timestamptz storage.
        published = Base.metadata.tables["posts"].c.published_time
        self.assertEqual(published.type.compile(PG), "TIMESTAMP WITH TIME ZONE")

    def test_all_tables_ddl_compiles_for_both_dialects(self):
        for table in Base.metadata.sorted_tables:
            for dialect in (PG, LITE):
                CreateTable(table).compile(dialect=dialect)  # must not raise

    def test_substring_range_sql_per_dialect(self):
        from backend.models.media_blob import MediaBlob

        stmt = select(func.substring(MediaBlob.data, 5, 10)).where(
            MediaBlob.key == "k")
        # PG bytea substring uses FROM/FOR form; SQLite substring() alias.
        self.assertIn("SUBSTRING(media_blobs.data FROM", pg_sql(stmt))
        self.assertIn("substring(media_blobs.data,", str(stmt.compile(dialect=LITE)))

    def _storage(self):
        from backend.media_engine.storage.db import DbMediaStorage

        engine = create_engine("sqlite:///:memory:",
                               connect_args={"check_same_thread": False},
                               poolclass=StaticPool)
        Base.metadata.create_all(engine)
        sessions = sessionmaker(engine, autoflush=False)
        return DbMediaStorage(session_factory=sessions), engine

    def test_get_range_sqlite_slicing_and_clamps(self):
        storage, engine = self._storage()
        try:
            storage.put_bytes(key="user_1/clip.bin", data=b"0123456789",
                              content_type="application/octet-stream")
            self.assertEqual(storage.get_range(key="user_1/clip.bin",
                                               start=2, end=5)[0], b"2345")
            self.assertEqual(storage.get_range(key="user_1/clip.bin",
                                               start=8, end=None)[0], b"89")
            # Negative start / inverted range: PG substring would error
            # or shift; clamped behaviour must match across dialects.
            self.assertEqual(storage.get_range(key="user_1/clip.bin",
                                               start=-4, end=3)[0], b"0123")
            self.assertEqual(storage.get_range(key="user_1/clip.bin",
                                               start=5, end=2)[0], b"")
            self.assertEqual(storage.get_range(key="user_1/clip.bin",
                                               start=99, end=None)[0], b"")
        finally:
            engine.dispose()

    def test_put_bytes_quota_advisory_lock_only_on_postgres(self):
        from backend.media_engine.storage.db import DbMediaStorage

        for dialect_name, expect_lock in (("postgresql", True), ("sqlite", False)):
            db = _FakeSession(dialect_name, [
                *([_FakeResult()] if expect_lock else []),  # advisory lock
                _FakeResult(first=None),      # existing-key lookup
                _FakeResult(scalar=0),        # total quota sum
                _FakeResult(scalar=0),        # owner quota sum
            ])
            storage = DbMediaStorage(session_factory=lambda: db)
            storage._table_ready = True  # DDL covered by compile tests
            storage.put_bytes(key="user_1/a.bin", data=b"abc",
                              content_type="application/octet-stream")
            sql = [str(s) for s in db.statements]
            self.assertEqual(any("pg_advisory_xact_lock" in s for s in sql),
                             expect_lock, dialect_name)
            self.assertEqual(db.commits, 1)
            self.assertEqual(len(db.added), 1)


class MigrationDialectTests(unittest.TestCase):
    def test_private_accounts_upgrade_postgres_statements(self):
        from backend.db.private_accounts_migration import record_versions, upgrade

        conn = _FakeSession("postgresql")
        upgrade(conn)
        record_versions(conn)
        sql = [str(s) for s in conn.statements]
        alters = [s for s in sql if s.startswith("ALTER TABLE")]
        self.assertTrue(alters)
        self.assertTrue(all("ADD COLUMN IF NOT EXISTS" in s for s in alters))
        self.assertTrue(any("JSONB NOT NULL DEFAULT '[]'" in s for s in alters))
        self.assertTrue(any("TIMESTAMP WITH TIME ZONE" in s for s in alters))
        self.assertTrue(any("ON CONFLICT(revision) DO NOTHING" in s for s in sql))

    def test_private_accounts_upgrade_sqlite_idempotent(self):
        from backend.db.private_accounts_migration import record_versions, upgrade

        engine = create_engine("sqlite:///:memory:",
                               connect_args={"check_same_thread": False},
                               poolclass=StaticPool)
        with engine.begin() as conn:
            for table in ("page_metrics", "users", "auth_sessions",
                          "posts", "comments", "pages"):
                conn.execute(text(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY)"))
            upgrade(conn)
            record_versions(conn)
            upgrade(conn)          # second run: no duplicate-column error
            record_versions(conn)  # ON CONFLICT keeps one row per revision
            count = conn.execute(
                text("SELECT count(*) FROM schema_revisions")).scalar_one()
        engine.dispose()
        self.assertEqual(count, 3)

    def test_postgres_migration_statements_shape(self):
        # run_migrations' PG statement list is a local; extract it via
        # AST and pin the dialect invariants a live PG would enforce.
        source = (Path(__file__).resolve().parents[1] / "db" / "migrate.py").read_text()
        tree = ast.parse(source)
        stmts = None
        for node in ast.walk(tree):
            if (isinstance(node, ast.AnnAssign)
                    and getattr(node.target, "id", "") == "stmts"):
                stmts = [el.value for el in node.value.elts
                         if isinstance(el, ast.Constant)]
        self.assertIsNotNone(stmts)
        self.assertGreater(len(stmts), 100)
        for stmt in stmts:
            self.assertTrue(stmt.strip().endswith(";"), stmt[:80])
            for sqlite_ism in ("PRAGMA", "strftime", "AUTOINCREMENT"):
                self.assertNotIn(sqlite_ism, stmt)
            if "JSONB DEFAULT" in stmt:
                self.assertIn("::jsonb", stmt, stmt[:80])
        # The migration transaction serializes on an advisory xact lock.
        self.assertIn("pg_advisory_xact_lock(1942194107)", source)

    def test_perf_indexes_reference_real_tables_and_columns(self):
        from backend.db.migrate import PERF_INDEXES

        names = set()
        for stmt in PERF_INDEXES:
            match = re.fullmatch(
                r"CREATE INDEX IF NOT EXISTS (\w+) ON (\w+)\(([\w, ]+)\)", stmt)
            self.assertIsNotNone(match, stmt)
            name, table, columns = match.groups()
            self.assertNotIn(name, names)
            names.add(name)
            self.assertTrue(table in Base.metadata.tables, stmt)
            for column in columns.split(","):
                self.assertIn(column.strip(),
                              Base.metadata.tables[table].c, stmt)


class DatabaseUrlTests(unittest.TestCase):
    def test_bare_postgres_urls_pin_psycopg_driver(self):
        from backend.db.session import normalize_database_url

        self.assertEqual(
            normalize_database_url("postgresql://u:p@host/db"),
            "postgresql+psycopg://u:p@host/db")
        self.assertEqual(
            normalize_database_url("postgres://u:p@host/db"),
            "postgresql+psycopg://u:p@host/db")
        # Explicit driver / other schemes pass through untouched.
        for url in ("postgresql+psycopg://u:p@host/db",
                    "postgresql+psycopg2://u:p@host/db",
                    "sqlite:///./dev.db"):
            self.assertEqual(normalize_database_url(url), url)

    def test_normalized_url_builds_postgres_engine_without_connecting(self):
        from backend.db.session import normalize_database_url

        engine = create_engine(
            normalize_database_url("postgresql://u:p@localhost:1/db"))
        try:
            self.assertEqual(engine.dialect.name, "postgresql")
            self.assertEqual(engine.dialect.driver, "psycopg")
        finally:
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
