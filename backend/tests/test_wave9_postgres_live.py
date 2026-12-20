"""Wave 9: live-Postgres verification (opt-in, local throwaway only).

Wave 8 (test_wave8_postgres_dialect.py) proved the Postgres branches
compile and that the SQLite fallbacks behave; it could not prove a real
server accepts/executes them (server tzdata, type resolution, bytea
substring, advisory-lock contention, unique-index races, SKIP LOCKED).

This module closes that gap when a local Postgres is available:

    AGENTIC_TEST_PG_URL=postgresql://postgres@localhost:5432/agentic_test \
        .venv/bin/python -m unittest backend.tests.test_wave9_postgres_live -v

Safety contract (enforced, not just documented): the URL must point at
a local host (localhost / 127.0.0.1 / ::1 / a unix-socket directory)
AND a database whose name contains "test". Anything else -- in
particular any production/Neon URL -- is refused before connecting.
setUpClass DROPS and recreates the public schema of that throwaway
database, then runs the real migrations twice (idempotency).

Without AGENTIC_TEST_PG_URL every live test skips cleanly; the URL
guard tests always run. See docs/POSTGRES_VERIFICATION.md for how to
stand up a free local Postgres and the exact repro steps.
"""
from __future__ import annotations

import os
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave9_pg_live_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from sqlalchemy import create_engine, select, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

PG_URL = os.environ.get("AGENTIC_TEST_PG_URL", "").strip()
UTC = timezone.utc
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def assert_local_test_url(url: str) -> None:
    """Refuse anything that is not a local throwaway test database."""
    parsed = make_url(url)
    if not parsed.drivername.startswith("postgresql"):
        raise ValueError(f"AGENTIC_TEST_PG_URL must be postgresql, got {parsed.drivername!r}")
    socket_dir = str(parsed.query.get("host", ""))
    is_local = parsed.host in _LOCAL_HOSTS or socket_dir.startswith("/")
    if not is_local:
        raise ValueError(
            "AGENTIC_TEST_PG_URL host must be local (localhost/127.0.0.1/::1 "
            f"or a unix-socket dir); refusing {parsed.host!r}. Never point "
            "this at production/Neon.")
    if "test" not in (parsed.database or ""):
        raise ValueError(
            "AGENTIC_TEST_PG_URL database name must contain 'test' "
            f"(schema is dropped/recreated); refusing {parsed.database!r}.")


class LocalTestUrlGuardTests(unittest.TestCase):
    """Always run: the guard is what makes the live tests safe to keep."""

    def test_accepts_local_test_databases(self):
        for url in (
            "postgresql://postgres@localhost:5432/agentic_test",
            "postgresql+psycopg://postgres@127.0.0.1/agentic_test_pg",
            "postgresql://postgres@/agentic_test?host=/tmp/pgsock",
        ):
            assert_local_test_url(url)  # must not raise

    def test_refuses_remote_and_non_test_databases(self):
        for url in (
            "postgresql://u:p@ep-example.aws.neon.tech/neondb",      # prod-like
            "postgresql://u:p@db.example.com/agentic_test",          # remote, even if 'test'
            "postgresql://postgres@localhost:5432/agentic",          # local but not test
            "postgresql://postgres@localhost:5432/production",
            "sqlite:///./agentic_test.db",
        ):
            with self.assertRaises(ValueError, msg=url):
                assert_local_test_url(url)


@unittest.skipUnless(PG_URL, "AGENTIC_TEST_PG_URL not set (see docs/POSTGRES_VERIFICATION.md)")
class LivePostgresTests(unittest.TestCase):
    engine = None
    sessions = None
    server_version = None

    @classmethod
    def setUpClass(cls):
        assert_local_test_url(PG_URL)
        from backend.db.session import normalize_database_url

        cls.engine = create_engine(normalize_database_url(PG_URL), pool_pre_ping=True)
        with cls.engine.begin() as conn:
            cls.server_version = conn.execute(text("SHOW server_version")).scalar_one()
            conn.execute(text("DROP SCHEMA public CASCADE"))
            conn.execute(text("CREATE SCHEMA public"))
        # Real migrations, twice: first run creates everything on an
        # empty DB, second proves idempotency against a live server
        # (advisory xact lock, IF NOT EXISTS DDL, ON CONFLICT seeds).
        import backend.db.migrate as migrate

        with patch.object(migrate, "engine", cls.engine):
            migrate.run_migrations()
            migrate.run_migrations()
        cls.sessions = sessionmaker(cls.engine, autoflush=False)

    @classmethod
    def tearDownClass(cls):
        if cls.engine is not None:
            cls.engine.dispose()

    # -- helpers -------------------------------------------------------
    def _seed_user_page_agent(self, db, uid: int):
        from backend.models.agent import Agent
        from backend.models.page import Page
        from backend.models.user import User

        db.add(User(id=uid, email=f"u{uid}@local", password="x",
                    timezone="America/New_York"))
        db.flush()
        db.add(Page(id=uid, user_id=uid, platform="facebook",
                    page_id=str(uid), page_name="P", access_token="t"))
        db.flush()
        db.add(Agent(id=uid, user_id=uid, page_id=uid, name="A"))
        db.flush()

    # -- schema / migrations ------------------------------------------
    def test_migrations_created_tables_indexes_and_types(self):
        with self.engine.connect() as conn:
            tables = {r[0] for r in conn.execute(text(
                "SELECT tablename FROM pg_tables WHERE schemaname='public'"))}
            for expected in ("users", "posts", "analytics", "media_blobs",
                             "data_deletion_requests", "jobs", "topics",
                             "webhook_deliveries", "schema_revisions"):
                self.assertIn(expected, tables)
            indexes = {r[0] for r in conn.execute(text(
                "SELECT indexname FROM pg_indexes WHERE schemaname='public'"))}
            for expected in ("idx_posts_status_scheduled",
                             "ix_data_deletion_requests_request_key_hash"):
                self.assertIn(expected, indexes)
            types = {(r[0], r[1]): r[2] for r in conn.execute(text(
                "SELECT table_name, column_name, data_type "
                "FROM information_schema.columns WHERE table_schema='public'"))}
        self.assertEqual(types[("media_blobs", "data")], "bytea")
        self.assertEqual(types[("posts", "published_time")],
                         "timestamp with time zone")
        # Migration DDL declares JSONB; ORM JSON columns land as json.
        self.assertEqual(types[("webhook_deliveries", "payload")], "jsonb")

    # -- best-time timezone aggregation --------------------------------
    def test_best_time_tz_dst_and_latest_snapshot(self):
        from backend.analytics.queries import best_time_to_post
        from backend.models.analytics import Analytics
        from backend.models.post import Post

        uid = 910001
        with self.sessions() as db:
            self._seed_user_page_agent(db, uid)
            # 5 winter Mondays 09:30 EST (14:30 UTC) + 5 summer Mondays
            # 09:30 EDT (13:30 UTC): one local slot only if the server
            # applies DST via timezone(tz, timestamptz).
            mondays = [datetime(2026, 11, 2 + 7 * i, 14, 30, tzinfo=UTC)
                       for i in range(5)]
            mondays += [datetime(2026, 7, 6 + 7 * i, 13, 30, tzinfo=UTC)
                        for i in range(5)]
            for published in mondays:
                post = Post(agent_id=uid, page_id=uid, content="hi",
                            content_type="text", post_status="published",
                            published_time=published)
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
            result = best_time_to_post(db=db, user_id=uid,
                                       timezone_name="America/New_York")
        self.assertTrue(result["sufficient"], result)
        self.assertEqual(result["posts_analyzed"], 10)
        top = result["suggestions"][0]
        self.assertEqual((top["weekday"], top["hour"]), (0, 9), result)
        self.assertEqual(top["avg_engagement_points"], 10)  # latest, not 999

    def test_best_time_unknown_zone_falls_back(self):
        from backend.analytics.queries import _best_time_slot_sums, _zone

        with self.sessions() as db:
            slots = _best_time_slot_sums(
                db=db, user_id=910001, zone=_zone("Bogus/Zone"),
                timezone_name="Bogus/Zone")
        # UTC bucketing of the seeded posts: Mon 13:30 and 14:30 UTC.
        self.assertEqual(slots[(0, 13)][0], 5)
        self.assertEqual(slots[(0, 14)][0], 5)

    # -- media bytea range ---------------------------------------------
    def test_media_blob_range_binary_and_clamps(self):
        from backend.media_engine.storage.db import DbMediaStorage

        storage = DbMediaStorage(session_factory=self.sessions)
        data = bytes(range(256)) * 4  # includes NUL / 0xFF: true bytea
        storage.put_bytes(key="user_910002/clip.bin", data=data,
                          content_type="application/octet-stream")
        self.assertEqual(storage.get_bytes(key="user_910002/clip.bin")[0], data)
        self.assertEqual(storage.get_range(key="user_910002/clip.bin",
                                           start=2, end=5)[0], data[2:6])
        self.assertEqual(storage.get_range(key="user_910002/clip.bin",
                                           start=1020, end=None)[0], data[1020:])
        self.assertEqual(storage.get_range(key="user_910002/clip.bin",
                                           start=-4, end=3)[0], data[:4])
        self.assertEqual(storage.get_range(key="user_910002/clip.bin",
                                           start=5, end=2)[0], b"")
        self.assertEqual(storage.get_range(key="user_910002/clip.bin",
                                           start=99999, end=None)[0], b"")
        # Idempotent re-put + replace (quota advisory-lock path).
        storage.put_bytes(key="user_910002/clip.bin", data=data,
                          content_type="application/octet-stream")
        storage.put_bytes(key="user_910002/clip.bin", data=b"new",
                          content_type="application/octet-stream")
        self.assertEqual(storage.get_bytes(key="user_910002/clip.bin")[0], b"new")

    # -- advisory lock contention (cron overlap) -----------------------
    def test_cron_advisory_lock_contention_and_release(self):
        from backend.api.routes.cron import _AdvisoryLock

        with patch("backend.db.session.engine", self.engine):
            first, second = _AdvisoryLock(727001), _AdvisoryLock(727001)
            self.assertEqual(first.acquire(), "acquired")
            try:
                self.assertEqual(second.acquire(), "contended")
            finally:
                first.release()
            third = _AdvisoryLock(727001)
            self.assertEqual(third.acquire(), "acquired")
            third.release()

    # -- JSON payload extraction ---------------------------------------
    def test_json_payload_roundtrip_and_extract_cast(self):
        from backend.models.operations import Job

        uid = 910003
        with self.sessions() as db:
            self._seed_user_page_agent(db, uid)
            db.add(Job(id="wave9-job-1", user_id=uid, kind="text",
                       payload={"agent_id": uid, "nested": {"ok": True}},
                       fingerprint="f" * 64, status="queued"))
            db.commit()
            # ->> text extraction then integer cast (operations route).
            value = db.execute(
                select(Job.payload["agent_id"].as_integer())
                .where(Job.id == "wave9-job-1")).scalar_one()
            self.assertEqual(value, uid)
            row = db.get(Job, "wave9-job-1")
            self.assertEqual(row.payload["nested"], {"ok": True})

    # -- data-deletion unique race --------------------------------------
    def test_data_deletion_concurrent_duplicate_returns_winner_code(self):
        from backend.integrations.facebook.data_deletion import (
            ParsedSignedRequest, process_deletion_request,
            record_deletion_request)

        parsed = ParsedSignedRequest(
            facebook_user_id="wave9-fb-user", issued_at=1766000000,
            request_key_hash="ab" * 32)
        outcome: dict = {}

        def duplicate_delivery():
            try:
                with self.sessions() as db:
                    outcome["result"] = process_deletion_request(db, parsed)
                    db.commit()
            except Exception as exc:  # surfaced by assertion below
                outcome["error"] = exc

        with self.sessions() as winner:
            code = record_deletion_request(
                winner, parsed.facebook_user_id, {}, parsed.request_key_hash)
            winner.flush()  # uncommitted: duplicate must block, then lose
            thread = threading.Thread(target=duplicate_delivery)
            thread.start()
            time.sleep(0.5)  # let the duplicate reach the unique index
            winner.commit()
            thread.join(timeout=30)
        self.assertFalse(thread.is_alive(), "duplicate delivery hung")
        self.assertNotIn("error", outcome, outcome.get("error"))
        self.assertEqual(outcome["result"], (code, True))

    # -- scheduler: SKIP LOCKED claim + due-post query ------------------
    def test_topic_claim_skips_locked_row(self):
        from backend.models.topic import Topic
        from backend.topics.service import claim_next_topic

        uid = 910004
        with self.sessions() as db:
            self._seed_user_page_agent(db, uid)
            db.add(Topic(id=910401, agent_id=uid, title="locked newest",
                         status="new",
                         published_at=datetime(2026, 12, 19, tzinfo=UTC)))
            db.add(Topic(id=910402, agent_id=uid, title="free older",
                         status="new",
                         published_at=datetime(2026, 12, 18, tzinfo=UTC)))
            db.commit()
        with self.sessions() as holder:
            holder.execute(select(Topic).where(Topic.id == 910401)
                           .with_for_update())
            with self.sessions() as claimer:
                claimed = claim_next_topic(db=claimer, agent_id=uid)
            holder.rollback()
        self.assertIsNotNone(claimed)
        self.assertEqual(claimed.id, 910402)  # locked row skipped, not waited on

    def test_due_scheduled_posts_query_and_ilike(self):
        from sqlalchemy import or_

        from backend.models.post import Post

        uid = 910005
        now = datetime.now(UTC)
        with self.sessions() as db:
            self._seed_user_page_agent(db, uid)
            db.add(Post(agent_id=uid, page_id=uid, content="Due Wave9 post",
                        content_type="text", post_status="scheduled",
                        approved=True, scheduled_time=now - timedelta(hours=1)))
            db.add(Post(agent_id=uid, page_id=uid, content="future post",
                        content_type="text", post_status="scheduled",
                        approved=True, scheduled_time=now + timedelta(hours=1)))
            db.commit()
            due = db.execute(
                select(Post.id).where(
                    Post.agent_id == uid, Post.approved.is_(True),
                    Post.platform_post_id.is_(None),
                    or_(Post.post_status == "queued",
                        (Post.post_status == "scheduled")
                        & (Post.scheduled_time <= now)))
                .order_by(Post.scheduled_time.asc(), Post.id.asc())).scalars().all()
            self.assertEqual(len(due), 1)
            hits = db.execute(select(Post.id).where(
                Post.agent_id == uid,
                Post.content.ilike("%wave9%", escape="\\"))).scalars().all()
            self.assertEqual(hits, due)


if __name__ == "__main__":
    unittest.main()
