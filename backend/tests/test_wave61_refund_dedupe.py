"""Wave 61: exactly-once quota refunds + durable gateway dedupe.

Closes the Wave 59 schema residuals:
(a) refund_generation had no idempotency token — a double refund
    stole another reservation's unit (floored at 0);
(b) gateway enqueue dedupe on SQLite was best-effort under a
    same-instant race — now a partial unique index on the active
    dedupe identity makes the insert itself the arbiter, and
    enqueue treats losing that race as a dedupe hit.
"""
from __future__ import annotations

import os
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave61_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from sqlalchemy import create_engine, event, text  # noqa: E402
from sqlalchemy.exc import IntegrityError  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import backend.models  # noqa: E402,F401
from backend.models.base import Base  # noqa: E402
from config.settings import settings  # noqa: E402

if not settings.token_encryption_key:
    from cryptography.fernet import Fernet

    settings.token_encryption_key = Fernet.generate_key().decode()


def _sessions(engine=None):
    engine = engine or create_engine(
        "sqlite://", connect_args={"check_same_thread": False},
        poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def _fk(conn, _rec):  # Postgres enforces FKs; SQLite must opt in
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    return engine, sessionmaker(engine, autoflush=False,
                                 expire_on_commit=False)


def _seed_user(db, user_id=1):
    from backend.models.user import User

    db.add(User(id=user_id, email=f"u{user_id}@t.local",
                password="x" * 12, plan="free", timezone="UTC",
                daily_text_limit=10, daily_image_limit=10))
    db.commit()


def _used(sessions, user_id=1, kind="text"):
    from backend.models.operations import GenerationUsage

    with sessions() as db:
        return sum(r.count for r in db.query(GenerationUsage)
                   .filter_by(user_id=user_id, kind=kind))


class RefundTokenTests(unittest.TestCase):
    def setUp(self):
        self.engine, self.sessions = _sessions()
        self.addCleanup(self.engine.dispose)
        with self.sessions() as db:
            _seed_user(db)
        patcher = patch("backend.db.session.SessionLocal", self.sessions)
        patcher.start()
        self.addCleanup(patcher.stop)
        from backend.security import quotas

        self.quotas = quotas

    def test_double_refund_same_token_is_noop_and_steals_nothing(self):
        token_a = self.quotas.reserve_generation(1, "text")
        token_b = self.quotas.reserve_generation(1, "text")
        self.assertTrue(token_a and token_b and token_a != token_b)
        self.assertEqual(_used(self.sessions), 2)
        self.assertTrue(
            self.quotas.refund_generation(1, "text", token=token_a))
        self.assertEqual(_used(self.sessions), 1)
        # Second refund of the same token: no-op, B's unit intact.
        self.assertFalse(
            self.quotas.refund_generation(1, "text", token=token_a))
        self.assertEqual(_used(self.sessions), 1)
        # B still refunds normally, exactly once.
        self.assertTrue(
            self.quotas.refund_generation(1, "text", token=token_b))
        self.assertFalse(
            self.quotas.refund_generation(1, "text", token=token_b))
        self.assertEqual(_used(self.sessions), 0)

    def test_unknown_or_mismatched_token_never_moves_counter(self):
        token = self.quotas.reserve_generation(1, "text")
        self.assertFalse(self.quotas.refund_generation(
            1, "text", token="no-such-token"))
        self.assertFalse(self.quotas.refund_generation(
            1, "image", token=token))  # kind mismatch
        self.assertFalse(self.quotas.refund_generation(
            2, "text", token=token))  # owner mismatch
        self.assertEqual(_used(self.sessions), 1)
        self.assertTrue(
            self.quotas.refund_generation(1, "text", token=token))
        self.assertEqual(_used(self.sessions), 0)

    def test_amount_reservation_refunds_its_full_amount_once(self):
        token = self.quotas.reserve_generation(1, "image", 3)
        self.assertEqual(_used(self.sessions, kind="image"), 3)
        self.assertTrue(self.quotas.refund_generation(
            1, "image", amount=1, token=token))  # token amount wins
        self.assertEqual(_used(self.sessions, kind="image"), 0)
        self.assertFalse(self.quotas.refund_generation(
            1, "image", amount=3, token=token))

    def test_legacy_reservation_without_token_refunds_once(self):
        from backend.models.operations import GenerationUsage

        today = datetime.now(timezone.utc).date().isoformat()
        with self.sessions() as db:  # pre-Wave-61 charge, no token row
            db.add(GenerationUsage(user_id=1, day=today, kind="text",
                                   count=2))
            db.commit()
        self.assertTrue(self.quotas.refund_generation(1, "text"))
        self.assertEqual(_used(self.sessions), 1)
        # Repeat tokenless legacy refund must not steal the 2nd unit.
        self.assertFalse(self.quotas.refund_generation(1, "text"))
        self.assertEqual(_used(self.sessions), 1)

    def test_tokenless_refund_consumes_oldest_reservation_each_time(self):
        # Stale-job recovery path: no token at hand, one refund per
        # real reservation, bounded by reservations that exist.
        self.quotas.reserve_generation(1, "text")
        self.quotas.reserve_generation(1, "text")
        self.assertTrue(self.quotas.refund_generation(1, "text"))
        self.assertTrue(self.quotas.refund_generation(1, "text"))
        self.assertEqual(_used(self.sessions), 0)
        self.assertFalse(self.quotas.refund_generation(1, "text"))


class GatewayDedupeIndexTests(unittest.TestCase):
    def setUp(self):
        self.engine, self.sessions = _sessions()
        self.addCleanup(self.engine.dispose)
        self.db = self.sessions()
        self.addCleanup(self.db.close)

    def _row(self, row_id, **kw):
        from backend.models.gateway_request import GatewayRequest

        defaults = dict(id=row_id, kind="text", status="pending",
                        user_id=7, prompt_json={}, params_json={},
                        dedupe_hash="h" * 64, dedupe_opt_out=False,
                        expires_at=datetime.now(timezone.utc)
                        + timedelta(minutes=5))
        defaults.update(kw)
        return GatewayRequest(**defaults)

    def test_partial_unique_index_blocks_active_duplicate_only(self):
        self.db.add(self._row("a"))
        self.db.commit()
        # Same identity, still active -> index rejects.
        self.db.add(self._row("b"))
        with self.assertRaises(IntegrityError):
            self.db.commit()
        self.db.rollback()
        # Different owner = different work, never shared/blocked.
        self.db.add(self._row("c", user_id=8))
        self.db.commit()
        # Opt-out duplicate is deliberate: allowed.
        self.db.add(self._row("d", dedupe_opt_out=True))
        self.db.commit()
        # Terminal rows leave the partial index: a fresh identical
        # request may enqueue after the first completes.
        self.db.query(type(self._row("x"))).filter_by(id="a").update(
            {"status": "done"})
        self.db.commit()
        self.db.add(self._row("e"))
        self.db.commit()

    def test_system_bucket_null_owner_also_dedupes(self):
        # COALESCE(user_id, -1): NULL owners are not "distinct".
        self.db.add(self._row("a", user_id=None))
        self.db.commit()
        self.db.add(self._row("b", user_id=None))
        with self.assertRaises(IntegrityError):
            self.db.commit()
        self.db.rollback()

    def test_concurrent_enqueue_single_row(self):
        # Real file DB + WAL so threads genuinely race the insert.
        from backend.gateway import service
        from backend.models.gateway_request import GatewayRequest

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "gw.db"
            engine = create_engine(
                f"sqlite:///{path}",
                connect_args={"check_same_thread": False, "timeout": 30})

            @event.listens_for(engine, "connect")
            def _wal(conn, _rec):
                cur = conn.cursor()
                cur.execute("PRAGMA journal_mode=WAL")
                cur.execute("PRAGMA busy_timeout=30000")
                cur.close()

            Base.metadata.create_all(engine)
            sessions = sessionmaker(engine, autoflush=False,
                                    expire_on_commit=False)
            results, errors = [], []
            barrier = threading.Barrier(6)

            def worker():
                try:
                    with sessions() as db:
                        barrier.wait(timeout=10)
                        row = service.enqueue(
                            db, kind="text",
                            prompt={"system_prompt": "s",
                                    "user_prompt": "same intent"},
                            user_id=7)
                        results.append(row.id)
                except Exception as exc:  # noqa: BLE001
                    errors.append(exc)

            threads = [threading.Thread(target=worker) for _ in range(6)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=30)
            self.assertEqual(errors, [])
            self.assertEqual(len(results), 6)
            self.assertEqual(len(set(results)), 1)
            with sessions() as db:
                self.assertEqual(db.query(GatewayRequest).count(), 1)
            engine.dispose()

    def test_opt_out_enqueue_still_duplicates(self):
        from backend.gateway import service
        from backend.models.gateway_request import GatewayRequest

        first = service.enqueue(
            self.db, kind="text",
            prompt={"system_prompt": "s", "user_prompt": "u"}, user_id=7)
        fresh = service.enqueue(
            self.db, kind="text",
            prompt={"system_prompt": "s", "user_prompt": "u"},
            params={"dedupe": False}, user_id=7)
        self.assertNotEqual(first.id, fresh.id)
        self.assertTrue(fresh.dedupe_opt_out)
        # A later normal enqueue dedupes onto the eligible row,
        # never the opt-out row.
        again = service.enqueue(
            self.db, kind="text",
            prompt={"system_prompt": "s", "user_prompt": "u"}, user_id=7)
        self.assertEqual(again.id, first.id)
        self.assertEqual(self.db.query(GatewayRequest).count(), 2)


class MigrationSafetyTests(unittest.TestCase):
    def test_index_ddl_idempotent_and_legacy_dupes_skip_not_brick(self):
        from backend.db.migrate import UNIQUE_INDEXES, _best_effort

        stmt = next(s for s in UNIQUE_INDEXES
                    if "uq_gateway_active_dedupe" in s)
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        with engine.begin() as conn:
            # Legacy table shape (pre-Wave-61 columns) + the new
            # column as the additive ALTER would leave it, with
            # active duplicates from the old race already present.
            conn.execute(text(
                "CREATE TABLE gateway_requests (id VARCHAR(36) "
                "PRIMARY KEY, kind VARCHAR(16), status VARCHAR(16), "
                "user_id INTEGER, dedupe_hash VARCHAR(64), "
                "dedupe_opt_out BOOLEAN NOT NULL DEFAULT 0)"))
            for row_id in ("a", "b"):
                conn.execute(text(
                    "INSERT INTO gateway_requests VALUES "
                    f"('{row_id}', 'text', 'pending', 7, 'h', 0)"))
            # Duplicates present: best-effort skip, boot survives.
            self.assertFalse(_best_effort(conn, stmt, "uq"))
            conn.execute(text(
                "DELETE FROM gateway_requests WHERE id = 'b'"))
            self.assertTrue(_best_effort(conn, stmt, "uq"))
            # Re-run (every boot) is a no-op success.
            self.assertTrue(_best_effort(conn, stmt, "uq"))

    def test_converge_adds_opt_out_column_to_legacy_table(self):
        from backend.db.migrate import converge_missing_columns

        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        with engine.begin() as conn:
            conn.execute(text(
                "CREATE TABLE gateway_requests (id VARCHAR(36) "
                "PRIMARY KEY, kind VARCHAR(16) NOT NULL DEFAULT 'text', "
                "status VARCHAR(16) NOT NULL DEFAULT 'pending', "
                "user_id INTEGER, prompt_json JSON NOT NULL DEFAULT '{}', "
                "params_json JSON NOT NULL DEFAULT '{}', "
                "response_text TEXT, media_url TEXT, error TEXT, "
                "dedupe_hash VARCHAR(64), created_at TIMESTAMP, "
                "expires_at TIMESTAMP, claimed_at TIMESTAMP, "
                "completed_at TIMESTAMP)"))
            conn.execute(text(
                "INSERT INTO gateway_requests (id) VALUES ('legacy')"))
            added = converge_missing_columns(conn)
            self.assertIn("gateway_requests.dedupe_opt_out", added)
            value = conn.execute(text(
                "SELECT dedupe_opt_out FROM gateway_requests "
                "WHERE id = 'legacy'")).scalar()
            self.assertIn(value, (0, False))
            # Idempotent: second pass adds nothing for this table.
            added2 = converge_missing_columns(conn)
            self.assertNotIn("gateway_requests.dedupe_opt_out", added2)

    def test_postgres_ddl_for_model_index(self):
        from sqlalchemy.dialects import postgresql
        from sqlalchemy.schema import CreateIndex

        from backend.models.gateway_request import GatewayRequest

        index = next(i for i in GatewayRequest.__table__.indexes
                     if i.name == "uq_gateway_active_dedupe")
        ddl = str(CreateIndex(index).compile(dialect=postgresql.dialect()))
        self.assertIn("UNIQUE INDEX", ddl)
        self.assertIn("coalesce(user_id, -1)", ddl.lower())
        self.assertIn("status IN ('pending', 'processing')", ddl)
        self.assertIn("dedupe_opt_out = FALSE", ddl)


if __name__ == "__main__":
    unittest.main()
