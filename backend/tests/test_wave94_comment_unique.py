"""Wave 94: unique index on comments platform identity.

Closes the Wave 93 residual: comments.comment_id had no DB unique
constraint, so concurrent polls could insert duplicate inbox rows
(the publish sibling guard covered sends, not the inbox).

Key: (post_id, comment_id). post_id transitively scopes page +
account + tenant — two tenants who connected the same Page each
have their own Post row for the same platform post and must keep
separate comment rows; a bare comment_id unique would block the
second tenant and leak the first tenant's row into its poll.

Migration follows the Wave 61 pattern: model __table_args__ index
mirrored in migrate.UNIQUE_INDEXES, created best-effort in both
branches — legacy duplicates skip it with a warning instead of
bricking boot; clean + restart gains it. The poll insert path
treats IntegrityError as a dedupe hit and refreshes the winner
row with Wave 93 edit semantics.
"""
from __future__ import annotations

import os
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave94_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from sqlalchemy import create_engine, event, text  # noqa: E402
from sqlalchemy.exc import IntegrityError  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import backend.models  # noqa: E402,F401
from backend.models.agent import Agent  # noqa: E402
from backend.models.base import Base  # noqa: E402
from backend.models.comment import Comment  # noqa: E402
from backend.models.page import Page  # noqa: E402
from backend.models.post import Post  # noqa: E402
from backend.models.user import User  # noqa: E402


def seed(db):
    db.add(User(id=2, email="u@test", password="x" * 12, plan="free"))
    db.flush()
    db.add(Page(id=10, user_id=2, platform="facebook", page_id="111",
                page_name="Mine", access_token="enc"))
    db.flush()
    db.add(Agent(id=20, user_id=2, page_id=10, name="Mine",
                 status="active"))
    db.flush()
    db.add(Post(id=30, agent_id=20, page_id=10, content="Hello",
                platform_post_id="fb-post", post_status="published"))
    # Second tenant's own Post row for the same platform post.
    db.add(Post(id=31, agent_id=20, page_id=10, content="Hello",
                platform_post_id="fb-post", post_status="published"))
    db.commit()


class IndexShapeTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(self.engine, autoflush=False,
                               expire_on_commit=False)()
        seed(self.db)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_model_and_migrate_ddl_agree(self):
        from backend.db.migrate import UNIQUE_INDEXES

        index = next(i for i in Comment.__table__.indexes
                     if i.name == "uq_comments_post_comment_id")
        self.assertTrue(index.unique)
        self.assertEqual([c.name for c in index.columns],
                         ["post_id", "comment_id"])
        stmt = next(s for s in UNIQUE_INDEXES
                    if "uq_comments_post_comment_id" in s)
        self.assertIn("ON comments(post_id, comment_id)", stmt)
        self.assertIn("IF NOT EXISTS", stmt)

    def test_same_post_duplicate_blocked_other_post_allowed(self):
        self.db.add(Comment(post_id=30, comment_id="c1",
                            content="hi", reply_status="pending"))
        self.db.commit()
        # Same platform comment under another post (second tenant
        # on the same Page) is a different row, not a duplicate.
        self.db.add(Comment(post_id=31, comment_id="c1",
                            content="hi", reply_status="pending"))
        self.db.commit()
        self.db.add(Comment(post_id=30, comment_id="c1",
                            content="dupe", reply_status="pending"))
        with self.assertRaises(IntegrityError):
            self.db.commit()
        self.db.rollback()
        self.assertEqual(self.db.query(Comment).count(), 2)

    def test_postgres_ddl_for_model_index(self):
        from sqlalchemy.dialects import postgresql
        from sqlalchemy.schema import CreateIndex

        index = next(i for i in Comment.__table__.indexes
                     if i.name == "uq_comments_post_comment_id")
        ddl = str(CreateIndex(index).compile(
            dialect=postgresql.dialect()))
        self.assertIn("UNIQUE INDEX uq_comments_post_comment_id", ddl)
        self.assertIn("comments (post_id, comment_id)", ddl)


class MigrationSafetyTests(unittest.TestCase):
    def test_legacy_dupes_skip_not_brick_then_clean_gains_index(self):
        from backend.db.migrate import UNIQUE_INDEXES, _best_effort

        stmt = next(s for s in UNIQUE_INDEXES
                    if "uq_comments_post_comment_id" in s)
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        with engine.begin() as conn:
            # Legacy comments table (pre-Wave-94, no unique index)
            # already holding duplicate rows from concurrent polls.
            conn.execute(text(
                "CREATE TABLE comments (id INTEGER PRIMARY KEY, "
                "post_id INTEGER, comment_id VARCHAR(128), "
                "content TEXT)"))
            conn.execute(text(
                "INSERT INTO comments VALUES (1, 30, 'c1', 'a')"))
            conn.execute(text(
                "INSERT INTO comments VALUES (2, 30, 'c1', 'a')"))
            conn.execute(text(
                "INSERT INTO comments VALUES (3, 31, 'c1', 'a')"))
            # Duplicates present: best-effort skip, boot survives,
            # and the other-post row is not a duplicate.
            self.assertFalse(_best_effort(conn, stmt, "uq"))
            conn.execute(text("DELETE FROM comments WHERE id = 2"))
            self.assertTrue(_best_effort(conn, stmt, "uq"))
            # Re-run (every boot) is a no-op success.
            self.assertTrue(_best_effort(conn, stmt, "uq"))
            with self.assertRaises(IntegrityError):
                with conn.begin_nested():
                    conn.execute(text(
                        "INSERT INTO comments VALUES "
                        "(4, 30, 'c1', 'dupe')"))


class PollPathTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(self.engine, autoflush=False,
                               expire_on_commit=False)()
        seed(self.db)
        self.page = SimpleNamespace(platform="facebook",
                                    page_id="111", instagram_id=None)
        self.post = SimpleNamespace(id=30,
                                    platform_post_id="fb-post")

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def fetch(self, payload, post=None):
        from backend.engagement.comment_intelligence import pipeline

        client = MagicMock()
        client.get_post_comments = AsyncMock(return_value=payload)
        with patch.object(pipeline, "build_facebook_mcp_client",
                          return_value=client):
            return pipeline.fetch_and_store_comments(
                db=self.db, post=post or self.post, page=self.page)

    def test_poll_scoped_to_post_other_tenant_row_untouched(self):
        # Tenant A's row for c1 on post 30; polling post 31 (same
        # platform post, other tenant) must create its own row,
        # not refresh/park tenant A's.
        self.db.add(Comment(post_id=30, comment_id="c1",
                            content="original", reply_status="review",
                            category="criticism"))
        self.db.commit()
        created = self.fetch(
            {"data": [{"id": "c1", "message": "edited",
                       "from": {"id": "9", "name": "Ann"}}]},
            post=SimpleNamespace(id=31, platform_post_id="fb-post"))
        self.assertEqual(created, 1)
        rows = {r.post_id: r for r in self.db.query(Comment).all()}
        self.assertEqual(set(rows), {30, 31})
        self.assertEqual(rows[30].content, "original")
        self.assertEqual(rows[30].reply_status, "review")
        self.assertEqual(rows[31].content, "edited")

    def test_insert_race_loser_refreshes_winner_wave93_semantics(self):
        # Deterministic IntegrityError path: winner row already
        # committed (classified, draft written); the loser's
        # insert attempt must dedupe-hit and apply Wave 93 edit
        # refresh — new text, classification + draft reset.
        from backend.engagement.comment_intelligence import pipeline

        self.db.add(Comment(
            post_id=30, comment_id="c1", content="old question?",
            reply_status="review", sentiment="question",
            category="question", sentiment_label="neutral",
            classification_confidence=0.9,
            suggested_reply="draft for old text", like_count=1))
        self.db.commit()
        created = pipeline._store_new_comment(
            self.db, post_id=30, comment_id="c1", parent_id=None,
            author="Ann", message="edited into spam, buy now",
            like_count=5)
        self.db.commit()
        self.assertFalse(created)
        rows = self.db.query(Comment).all()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row.content, "edited into spam, buy now")
        self.assertEqual(row.like_count, 5)
        self.assertEqual(row.reply_status, "pending")
        self.assertIsNone(row.category)
        self.assertIsNone(row.sentiment)
        self.assertIsNone(row.suggested_reply)

    def test_insert_race_loser_does_not_unreply_winner(self):
        # Winner already replied: refresh updates text/likes but
        # never resets a replied row back to pending.
        from backend.engagement.comment_intelligence import pipeline

        self.db.add(Comment(
            post_id=30, comment_id="c1", content="thanks!",
            reply_status="replied", category="positive",
            like_count=1))
        self.db.commit()
        created = pipeline._store_new_comment(
            self.db, post_id=30, comment_id="c1", parent_id=None,
            author="Ann", message="thanks a lot!", like_count=3)
        self.db.commit()
        self.assertFalse(created)
        row = self.db.query(Comment).one()
        self.assertEqual(row.reply_status, "replied")
        self.assertEqual(row.category, "positive")
        self.assertEqual(row.content, "thanks a lot!")
        self.assertEqual(row.like_count, 3)


class ConcurrentPollTests(unittest.TestCase):
    def test_threaded_concurrent_polls_single_row(self):
        from backend.engagement.comment_intelligence import pipeline

        tmp = tempfile.mkdtemp(prefix="wave94-")
        engine = create_engine(
            f"sqlite:///{Path(tmp) / 'poll.db'}",
            connect_args={"check_same_thread": False, "timeout": 30})

        @event.listens_for(engine, "connect")
        def _pragmas(conn, _record):
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA busy_timeout=30000")

        Base.metadata.create_all(engine)
        sessions = sessionmaker(engine, autoflush=False,
                                expire_on_commit=False)
        with sessions() as db:
            seed(db)

        barrier = threading.Barrier(2)
        payloads = [
            {"data": [{"id": "c1", "message": "version A",
                       "like_count": 1,
                       "from": {"id": "9", "name": "Ann"}}]},
            {"data": [{"id": "c1", "message": "version B",
                       "like_count": 2,
                       "from": {"id": "9", "name": "Ann"}}]},
        ]
        counter = {"n": 0}
        counter_lock = threading.Lock()

        def make_client(_page):
            with counter_lock:
                payload = payloads[counter["n"] % 2]
                counter["n"] += 1

            async def get_post_comments(_pid):
                # Both polls fetched before either stores: the
                # insert race is real, not serialized by luck.
                barrier.wait(timeout=30)
                return payload

            client = MagicMock()
            client.get_post_comments = get_post_comments
            return client

        results, errors = [], []

        def poll():
            try:
                with sessions() as db:
                    created = pipeline.fetch_and_store_comments(
                        db=db,
                        post=SimpleNamespace(
                            id=30, platform_post_id="fb-post"),
                        page=SimpleNamespace(
                            platform="facebook", page_id="111",
                            instagram_id=None))
                    results.append(created)
            except Exception as exc:  # noqa: BLE001
                errors.append(repr(exc))

        with patch.object(pipeline, "build_facebook_mcp_client",
                          side_effect=make_client):
            threads = [threading.Thread(target=poll) for _ in range(2)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=60)

        self.assertEqual(errors, [])
        # Exactly one poll created the row; the other dedupe-hit.
        self.assertEqual(sorted(results), [0, 1])
        with sessions() as db:
            rows = db.query(Comment).all()
            self.assertEqual(len(rows), 1)
            # Winner's insert or loser's refresh — content and
            # like_count always from the same payload version.
            self.assertIn((rows[0].content, rows[0].like_count),
                          {("version A", 1), ("version B", 2)})
        engine.dispose()


if __name__ == "__main__":
    unittest.main()
