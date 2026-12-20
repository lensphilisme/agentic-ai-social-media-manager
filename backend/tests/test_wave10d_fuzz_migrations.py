"""Wave 10 child D: API input fuzzing + migration upgrade safety.

Fuzz: in-process TestClient against a seeded workspace; boundary /
unicode / huge / null / wrong-type inputs across the main routes must
answer clean 4xx (plain ``detail``), never 500. Cases here are the
regressions for bugs the Wave 10 fuzz sweep found, plus a compact
sweep so the class of bug stays covered.

Migrations: a pre-wave schema fixture (core tables with only their
original columns, real rows incl. legacy duplicates) must upgrade in
place — data preserved, schema converged to the models, rerun
idempotent. Downgrade honesty lives in docs/MIGRATION_SAFETY.md.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/wave10d_test.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from unittest.mock import patch

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.db import migrate
from backend.models.base import Base

# Pre-wave core schema: only the columns those tables originally had.
# Everything else must arrive via migrations. Rows include the legacy
# states that used to break upgrades: duplicate platform_post_id (the
# unique index did not exist yet) and an empty queued post.
OLD_SCHEMA = {
    "users": "id INTEGER PRIMARY KEY, email VARCHAR(255), password VARCHAR(255)",
    "pages": ("id INTEGER PRIMARY KEY, user_id INTEGER, platform VARCHAR(50),"
              " page_id VARCHAR(128), access_token TEXT, page_name VARCHAR(255)"),
    "agents": ("id INTEGER PRIMARY KEY, user_id INTEGER, page_id INTEGER,"
               " name VARCHAR(255), status VARCHAR(50) DEFAULT 'active'"),
    "posts": ("id INTEGER PRIMARY KEY, agent_id INTEGER, page_id INTEGER,"
              " content TEXT, content_type VARCHAR(50) DEFAULT 'text_post',"
              " post_status VARCHAR(50) DEFAULT 'draft',"
              " platform_post_id VARCHAR(128), scheduled_time TIMESTAMP,"
              " published_time TIMESTAMP"),
    "comments": ("id INTEGER PRIMARY KEY, post_id INTEGER,"
                 " comment_id VARCHAR(128), content TEXT,"
                 " reply_status VARCHAR(50) DEFAULT 'pending',"
                 " created_at TIMESTAMP, like_count INTEGER DEFAULT 0"),
    "topics": ("id INTEGER PRIMARY KEY, agent_id INTEGER, title TEXT,"
               " status VARCHAR(50) DEFAULT 'new', created_at TIMESTAMP"),
    "topic_sources": ("id INTEGER PRIMARY KEY, agent_id INTEGER,"
                      " kind VARCHAR(50), config TEXT DEFAULT '{}',"
                      " enabled INTEGER DEFAULT 1, created_at TIMESTAMP"),
    "drafts": ("id INTEGER PRIMARY KEY, agent_id INTEGER, page_id INTEGER,"
               " topic TEXT, status VARCHAR(50) DEFAULT 'pending',"
               " created_at TIMESTAMP"),
    "draft_variants": ("id INTEGER PRIMARY KEY, draft_id INTEGER,"
                       " variant_index INTEGER DEFAULT 0, content TEXT,"
                       " created_at TIMESTAMP"),
    "engagement_tasks": ("id INTEGER PRIMARY KEY, user_id INTEGER,"
                         " agent_id INTEGER, action_type VARCHAR(50),"
                         " target_url TEXT,"
                         " status VARCHAR(50) DEFAULT 'proposed',"
                         " created_at TIMESTAMP"),
    "agent_action_logs": ("id INTEGER PRIMARY KEY, agent_id INTEGER,"
                          " action_type VARCHAR(50), target_id TEXT,"
                          " created_at TIMESTAMP"),
    "page_metrics": ("id INTEGER PRIMARY KEY, page_id INTEGER,"
                     " fan_count INTEGER, timestamp TIMESTAMP"),
    "analytics": "id INTEGER PRIMARY KEY, post_id INTEGER, timestamp TIMESTAMP",
    "auth_sessions": ("token_hash VARCHAR(128) PRIMARY KEY, user_id INTEGER,"
                      " expires_at TIMESTAMP, created_at TIMESTAMP"),
    "jobs": ("id INTEGER PRIMARY KEY, kind VARCHAR(64),"
             " status VARCHAR(32) DEFAULT 'pending', created_at TIMESTAMP"),
}


def _old_schema_engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    with engine.begin() as conn:
        for table, cols in OLD_SCHEMA.items():
            conn.execute(text(f"CREATE TABLE {table} ({cols})"))
        conn.execute(text("INSERT INTO users VALUES (1, 'a@test', 'hash')"))
        conn.execute(text(
            "INSERT INTO pages VALUES (1, 1, 'facebook', '111', 'tok', 'P')"))
        conn.execute(text("INSERT INTO agents VALUES (1, 1, 1, 'A', 'active')"))
        conn.execute(text(
            "INSERT INTO posts (id, agent_id, page_id, content, post_status,"
            " platform_post_id) VALUES"
            " (1, 1, 1, 'hello', 'published', 'fb_1'),"
            " (2, 1, 1, '', 'queued', NULL),"
            " (3, 1, 1, 'legacy duplicate', 'published', 'fb_1')"))
        conn.execute(text(
            "INSERT INTO comments (id, post_id, comment_id, content)"
            " VALUES (1, 1, 'c1', 'hi')"))
        conn.execute(text("INSERT INTO topics (id, agent_id, title)"
                          " VALUES (1, 1, 't')"))
        conn.execute(text("INSERT INTO drafts (id, agent_id, page_id, topic)"
                          " VALUES (1, 1, 1, 'd')"))
        conn.execute(text("INSERT INTO draft_variants (id, draft_id, content)"
                          " VALUES (1, 1, 'v')"))
    return engine


class MigrationUpgradeTests(unittest.TestCase):
    def setUp(self):
        self.engine = _old_schema_engine()
        self.addCleanup(self.engine.dispose)

    def _migrate(self):
        with patch.object(migrate, "engine", self.engine):
            migrate.run_migrations()

    def test_old_schema_upgrades_with_data_preserved(self):
        # Used to crash every boot: CREATE UNIQUE INDEX over the legacy
        # duplicate platform_post_id raised out of run_migrations.
        with self.assertLogs("backend.db.migrate", level="WARNING") as logs:
            self._migrate()
        self.assertTrue(any("uq_posts_platform_post_id" in line
                            for line in logs.output), logs.output)
        with self.engine.connect() as conn:
            posts = conn.execute(text(
                "SELECT id, content, post_status, platform_post_id"
                " FROM posts ORDER BY id")).fetchall()
            # Data preserved; the one documented mutation: the empty
            # queued post is failed by the safety update.
            self.assertEqual(posts, [(1, "hello", "published", "fb_1"),
                                     (2, "", "failed", None),
                                     (3, "legacy duplicate", "published", "fb_1")])
            self.assertEqual(conn.execute(text(
                "SELECT email FROM users WHERE id = 1")).scalar(), "a@test")
            self.assertEqual(conn.execute(text(
                "SELECT name FROM agents WHERE id = 1")).scalar(), "A")
            # Legacy primary page backfilled into the M2M selection.
            self.assertEqual(conn.execute(text(
                "SELECT agent_id, page_id FROM agent_pages")).fetchall(),
                [(1, 1)])
            self.assertEqual(conn.execute(text(
                "SELECT count(*) FROM schema_revisions")).scalar(), 3)
            # Defaults landed for converged columns.
            self.assertEqual(conn.execute(text(
                "SELECT caption_language, hashtags_per_post FROM agents"
                " WHERE id = 1")).fetchone(), ("en", 4))

    def test_schema_converges_to_models(self):
        self._migrate()
        inspector = inspect(self.engine)
        tables = set(inspector.get_table_names())
        for name, table in Base.metadata.tables.items():
            self.assertIn(name, tables)
            have = {c["name"] for c in inspector.get_columns(name)}
            want = {c.name for c in table.columns}
            self.assertEqual(want - have, set(), f"{name} missing columns")

    def test_rerun_is_idempotent(self):
        self._migrate()
        with self.engine.connect() as conn:
            before = {t: conn.execute(
                text(f"SELECT count(*) FROM {t}")).scalar()
                for t in ("users", "pages", "agents", "posts", "comments",
                          "agent_pages", "schema_revisions")}
        self._migrate()
        self._migrate()
        with self.engine.connect() as conn:
            after = {t: conn.execute(
                text(f"SELECT count(*) FROM {t}")).scalar()
                for t in before}
        self.assertEqual(before, after)

    def test_unique_index_arrives_once_duplicates_cleaned(self):
        self._migrate()
        with self.engine.begin() as conn:
            conn.execute(text("UPDATE posts SET platform_post_id = 'fb_3'"
                              " WHERE id = 3"))
        self._migrate()
        indexes = {i["name"] for i in inspect(self.engine).get_indexes("posts")}
        self.assertIn("uq_posts_platform_post_id", indexes)

    def test_fresh_database_migrates_and_reruns(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                               poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        with patch.object(migrate, "engine", engine):
            migrate.run_migrations()
            migrate.run_migrations()
        inspector = inspect(engine)
        for name, table in Base.metadata.tables.items():
            have = {c["name"] for c in inspector.get_columns(name)}
            self.assertEqual({c.name for c in table.columns} - have, set(), name)


class ApiFuzzTests(unittest.TestCase):
    """Regressions from the Wave 10 sweep (~9,500 in-process requests:
    every GET route with extreme path/query values, wholly-invalid
    bodies on every write route, per-field wrong types on CRUD routes).
    """

    BIG = "99999999999999999999999999"  # beyond int64

    @classmethod
    def setUpClass(cls):
        from backend.models.agent import Agent
        from backend.models.comment import Comment
        from backend.models.engagement_task import EngagementTask
        from backend.models.page import Page
        from backend.models.post import Post
        from backend.models.user import User
        from backend.security.auth import hash_password
        from config.settings import settings

        cls._rate = settings.rate_limit_per_minute
        settings.rate_limit_per_minute = 1000000
        cls.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(cls.engine)
        cls.sessions = sessionmaker(cls.engine, autoflush=False)
        cls.password = "test-password-1234"
        with cls.sessions() as db:
            db.add(User(id=1, email="one@test.local",
                        password=hash_password(cls.password)))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="111",
                        access_token="tok", page_name="P"))
            db.flush()
            db.add(Agent(id=1, user_id=1, page_id=1, name="A1"))
            db.flush()
            db.add(Post(id=1, agent_id=1, page_id=1, content="hello",
                        post_status="draft"))
            db.add(Comment(id=1, post_id=1, comment_id="c1", content="hi"))
            db.add(EngagementTask(id=1, user_id=1, agent_id=1,
                                  action_type="comment",
                                  target_url="https://example.com/x"))
            db.commit()
        cls.patches = [patch("backend.db.session.SessionLocal", cls.sessions)]
        for mod in ("auth", "orchestrator", "captions", "gateway"):
            cls.patches.append(
                patch(f"backend.api.routes.{mod}.SessionLocal", cls.sessions))
        for p in cls.patches:
            p.start()
        from backend.api.main import create_app
        from fastapi.testclient import TestClient
        cls.client = TestClient(create_app(), raise_server_exceptions=False)
        resp = cls.client.post("/auth/login", json={
            "email": "one@test.local", "password": cls.password})
        assert resp.status_code == 200, resp.text

    @classmethod
    def tearDownClass(cls):
        from config.settings import settings
        cls.client.close()
        for p in cls.patches:
            p.stop()
        settings.rate_limit_per_minute = cls._rate
        cls.engine.dispose()

    def assertClean4xx(self, resp, label=""):
        self.assertGreaterEqual(resp.status_code, 400, f"{label}: {resp.text[:200]}")
        self.assertLess(resp.status_code, 500, f"{label}: {resp.text[:200]}")
        self.assertIn("detail", resp.json(), label)

    def test_huge_ids_are_422_not_500(self):
        # OverflowError from the DB driver used to escape as a bare 500
        # on every route taking an id.
        for url in (f"/posts/{self.BIG}", f"/agents/{self.BIG}/activity",
                    f"/pages/{self.BIG}", f"/influencers/{self.BIG}",
                    f"/posts?agent_id={self.BIG}",
                    f"/analytics/top-posts?agent_id={self.BIG}",
                    f"/comments?agent_id={self.BIG}",
                    f"/topics?agent_id={self.BIG}"):
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 422, f"{url}: {resp.text[:200]}")
            self.assertIsInstance(resp.json()["detail"], str)

    def test_extreme_dates_are_422_not_500(self):
        for url in ("/analytics/weekly-report?week_start=9999-12-31T23:59:59Z",
                    "/analytics/weekly-report/export?week_start=9999-12-31",
                    "/posts?since_iso=9999-99-99",
                    "/calendar?from_iso=9999-12-31&to_iso=0001-01-01"):
            self.assertClean4xx(self.client.get(url), url)

    def test_pagination_extremes(self):
        for url in ("/posts?limit=-1", "/posts?limit=0",
                    f"/posts?limit={self.BIG}", "/posts?offset=-5",
                    "/agents/1/activity?limit=99999",
                    "/analytics/top-posts?limit=-1&days=99999",
                    "/dashboard/overview?days=0"):
            self.assertClean4xx(self.client.get(url), url)

    def test_agent_unhashable_enum_fields(self):
        # story_template/status/schedule-type as [] or {} raised
        # TypeError inside the validator's set-membership check.
        for payload in ({"story_template": []}, {"story_template": {}},
                        {"status": []}, {"status": {}},
                        {"posting_schedule": {"type": []}},
                        {"posting_schedule": {"type": {}}}):
            resp = self.client.patch("/agents/1", json=payload)
            self.assertEqual(resp.status_code, 422, f"{payload}: {resp.text[:200]}")

    def test_influencer_patch_nulls_and_bounds(self):
        # Explicit nulls were setattr onto NOT NULL columns -> 500 on
        # commit. Omit-to-keep is the rule, as with /agents.
        for field in ("name", "description", "niche", "watermark_enabled",
                      "watermark_text", "personality", "tone",
                      "posting_frequency", "page_ids", "persona"):
            resp = self.client.patch("/influencers/1", json={field: None})
            self.assertEqual(resp.status_code, 422, f"{field}: {resp.text[:200]}")
        for bad in (0, -5, 49, 10 ** 20):
            resp = self.client.patch("/influencers/1",
                                     json={"posting_frequency": bad})
            self.assertEqual(resp.status_code, 422, f"{bad}: {resp.text[:200]}")

    def test_manual_draft_unknown_content_type(self):
        resp = self.client.post("/manual/draft", json={
            "agent_id": 1, "topic": "x", "content_type": "y" * 6000})
        self.assertEqual(resp.status_code, 422, resp.text[:200])

    def test_nan_and_infinity_bodies_are_422(self):
        # Python json accepts NaN/Infinity; the validation error embeds
        # the non-finite float and the default 422 response itself
        # failed to serialize -> 500.
        for method, url, raw in (
                ("POST", "/posts/bulk", b'{"action":"approve","ids":[NaN]}'),
                ("POST", "/posts/bulk",
                 b'{"action":"schedule","ids":[1],"scheduled_time":Infinity}'),
                ("PATCH", "/posts/1", b'{"scheduled_time":Infinity}'),
                ("PATCH", "/agents/1", b'{"posting_frequency":NaN}')):
            resp = self.client.request(
                method, url, content=raw,
                headers={"Content-Type": "application/json"})
            self.assertEqual(resp.status_code, 422, f"{url} {raw}: {resp.text[:200]}")

    def test_no_ai_provider_is_clean_400(self):
        # suggest-reply / draft generate / engagement suggest-text let
        # the provider RuntimeError escape as a bare 500.
        boom = RuntimeError("No AI providers configured. Set AI_PROVIDER=muse")
        cases = (
            ("backend.api.routes.comments.ContentGenerationEngine",
             "POST", "/comments/1/suggest-reply", None),
            ("backend.api.routes.drafts.ContentGenerationEngine",
             "POST", "/drafts/generate", {"agent_id": 1, "topic": "x"}),
            ("backend.api.routes.engagement.ContentGenerationEngine",
             "POST", "/engagement/tasks/1/suggest-text", {"regenerate": True}),
        )
        for target, method, url, body in cases:
            with patch(target) as engine_cls:
                engine_cls.return_value.generate.side_effect = boom
                resp = self.client.request(method, url, json=body)
            self.assertEqual(resp.status_code, 400, f"{url}: {resp.text[:200]}")
            self.assertIn("No AI providers", resp.json()["detail"])

    def test_invalid_bodies_and_wrong_types_never_500(self):
        writes = [
            ("POST", "/agents"), ("PATCH", "/agents/1"),
            ("POST", "/posts"), ("PATCH", "/posts/1"),
            ("POST", "/posts/bulk"), ("POST", "/pages/connect"),
            ("PATCH", "/influencers/1"), ("POST", "/topics/sources"),
            ("POST", "/comments/bulk"), ("PATCH", "/account"),
            ("POST", "/engagement/tasks"), ("POST", "/series"),
        ]
        for method, url in writes:
            for body in (None, [1, 2], "x", 5, True,
                         {"zzz": "y" * 20000}, {"a": None}):
                resp = self.client.request(method, url, json=body)
                self.assertLess(resp.status_code, 500,
                                f"{method} {url} {str(body)[:30]}: {resp.text[:200]}")
            resp = self.client.request(
                method, url, content=b"{not json",
                headers={"Content-Type": "application/json"})
            self.assertEqual(resp.status_code, 422, f"{method} {url} malformed")

    def test_huge_and_unicode_strings(self):
        resp = self.client.post("/posts", json={
            "agent_id": 1, "page_id": 1, "content": "z" * 200000})
        self.assertEqual(resp.status_code, 422, resp.text[:200])
        resp = self.client.post("/posts", json={
            "agent_id": 1, "page_id": 1, "content": None})
        self.assertEqual(resp.status_code, 422)
        resp = self.client.get("/posts", params={"q": "\x00\x01\U0001f600" * 500})
        self.assertLess(resp.status_code, 500, resp.text[:200])
        resp = self.client.get("/posts/1", headers={
            "X-Workspace-Owner-Id": self.BIG})
        self.assertClean4xx(resp, "workspace header")

    def test_create_all_includes_every_model_table(self):
        # draft/draft_variant/engagement_task/agent_action_log were
        # missing from backend.models imports, so create_all-only
        # databases lacked those tables entirely.
        tables = set(inspect(self.engine).get_table_names())
        for name in ("drafts", "draft_variants", "engagement_tasks",
                     "agent_action_logs"):
            self.assertIn(name, tables)


if __name__ == "__main__":
    unittest.main()
