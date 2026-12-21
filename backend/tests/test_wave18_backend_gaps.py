"""Wave 18 backend gaps round 2: scheduler bounds/fairness, publishing
uncertain sweep, DM claim/cap, RSS starvation/health, quota refund,
analytics honesty, webhook claim/fairness, API-key path scopes,
export/import completeness."""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave18_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.models.base import Base
from config.settings import settings

if not settings.token_encryption_key:
    from cryptography.fernet import Fernet

    settings.token_encryption_key = Fernet.generate_key().decode()

NOW = datetime(2026, 12, 20, tzinfo=timezone.utc)


def _sessions():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return engine, sessionmaker(engine, autoflush=False, expire_on_commit=False)


def _seed(db, user_id=1):
    from backend.models.agent import Agent
    from backend.models.page import Page
    from backend.models.user import User

    db.add(User(id=user_id, email=f"u{user_id}@t.local", password="x" * 12,
                plan="free", timezone="UTC",
                daily_text_limit=5, daily_image_limit=5))
    db.flush()
    db.add(Page(id=user_id, user_id=user_id, platform="facebook",
                page_id=str(100 + user_id), access_token="tok",
                page_name=f"P{user_id}"))
    db.flush()
    db.add(Agent(id=user_id, user_id=user_id, page_id=user_id,
                 name=f"A{user_id}", status="active"))
    db.commit()


class SchedulerBoundsTests(unittest.TestCase):
    def test_bad_timezone_huge_values_do_not_crash_or_loop(self):
        from backend.scheduler.policy import ScheduleConfig, compute_next_slots

        slots = compute_next_slots(
            ScheduleConfig(type="frequency", timezone="Nope/Zone",
                           posts_per_day=100000),
            now_utc=NOW, horizon_hours=10 ** 9)
        self.assertTrue(slots)
        self.assertLessEqual(len(slots), 48 * 32)
        self.assertEqual(compute_next_slots(
            ScheduleConfig(type="custom", times=["9:00", "9:00", "bad", 7]),
            now_utc=NOW, horizon_hours=-5), [])
        dup = compute_next_slots(
            ScheduleConfig(type="custom", times=["9:00"] * 200),
            now_utc=NOW, horizon_hours=36)
        self.assertEqual(len(dup), len(set(dup)))


class PublishingFairnessTests(unittest.TestCase):
    def test_dispatch_round_robins_agents_and_sweeps_null_stale(self):
        from backend import publishing
        from backend.models.agent import Agent
        from backend.models.post import Post

        engine, sessions = _sessions()
        with sessions() as db:
            _seed(db, 1)
            _seed(db, 2)
            # Agent 1 backlog 150 due, agent 2 only 5 due later.
            for i in range(150):
                db.add(Post(agent_id=1, page_id=1, content=f"a{i}",
                            post_status="scheduled", approved=True,
                            scheduled_time=NOW - timedelta(hours=2)))
            for i in range(5):
                db.add(Post(agent_id=2, page_id=2, content=f"b{i}",
                            post_status="scheduled", approved=True,
                            scheduled_time=NOW - timedelta(hours=1)))
            wedged = Post(agent_id=1, page_id=1, content="wedged",
                          post_status="publishing", approved=True,
                          publish_started_at=None)
            db.add(wedged)
            db.commit()
            wedged_id = wedged.id
        dispatched = []
        with patch.object(publishing, "SessionLocal", sessions), \
                patch.object(publishing, "dispatch_post",
                             lambda pid: dispatched.append(pid) or True):
            result = publishing.dispatch_due_posts()
        self.assertEqual(result["enqueued"], 100)
        with sessions() as db:
            agent_of = {p.id: p.agent_id for p in db.query(Post).all()}
            self.assertEqual(db.get(Post, wedged_id).post_status, "uncertain")
        # Agent 2's 5 posts all dispatched despite agent 1's backlog.
        self.assertEqual(sum(1 for pid in dispatched if agent_of[pid] == 2), 5)


class DmSafetyTests(unittest.TestCase):
    def setUp(self):
        self.engine, self.sessions = _sessions()
        self.db = self.sessions()
        _seed(self.db, 1)
        from backend.models.agent import Agent
        from backend.models.comment import Comment
        from backend.models.keyword_action import KeywordAction
        from backend.models.page import Page
        from backend.models.post import Post
        from backend.security.crypto import encrypt_token

        page = self.db.get(Page, 1)
        page.access_token = encrypt_token("page-token")
        page.instagram_id = "999"
        self.agent = self.db.get(Agent, 1)
        self.agent.dm_automation_enabled = True
        self.agent.max_replies_per_hour = 15
        self.db.add(Post(id=30, agent_id=1, page_id=1, content="hi",
                         platform_post_id="fb", post_status="published"))
        self.db.add(Comment(id=40, post_id=30, comment_id="c-1",
                            content="GUIDE please"))
        self.db.add(KeywordAction(agent_id=1, keyword="GUIDE",
                                  dm_text="Here: https://example.com/g",
                                  active=True))
        self.db.commit()
        self.page = page
        from backend.models.comment import Comment as C
        self.comment = self.db.get(C, 40)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_empty_and_post_scoped_keywords_do_not_match(self):
        from backend.engagement.dm_automation import match_keyword_action
        from backend.models.keyword_action import KeywordAction

        self.db.add(KeywordAction(agent_id=1, keyword="", dm_text="x",
                                  active=True))
        self.db.add(KeywordAction(agent_id=1, keyword="HELLO", dm_text="x",
                                  active=True, post_id=999))
        self.db.commit()
        self.assertIsNone(match_keyword_action(
            self.db, agent_id=1, comment_text="say HELLO there"))
        self.assertIsNotNone(match_keyword_action(
            self.db, agent_id=1, comment_text="HELLO", post_id=999))

    def test_sending_claim_blocks_second_send_and_cap_counts_retry(self):
        from backend.engagement.dm_automation import attempt_dm_for_comment
        from backend.models.feature_stack import DmSendAttempt

        # A crash-orphaned claim: no second send, ever.
        self.db.add(DmSendAttempt(agent_id=1, platform_comment_id="c-1",
                                  keyword="GUIDE", status="sending"))
        self.db.commit()
        calls = []
        result = attempt_dm_for_comment(
            self.db, agent=self.agent, page=self.page, comment=self.comment,
            transport=lambda *a, **k: calls.append(a))
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(calls, [])

    def test_cap_uses_updated_at_of_retried_attempts(self):
        from backend.engagement.dm_automation import attempt_dm_for_comment
        from backend.models.feature_stack import DmSendAttempt

        self.agent.max_replies_per_hour = 1
        old = datetime.now(timezone.utc) - timedelta(days=2)
        row = DmSendAttempt(agent_id=1, platform_comment_id="other",
                            keyword="GUIDE", status="sent",
                            created_at=old,
                            updated_at=datetime.now(timezone.utc))
        self.db.add(row)
        self.db.commit()
        result = attempt_dm_for_comment(
            self.db, agent=self.agent, page=self.page, comment=self.comment,
            capability={"capable": True, "permission": "pages_messaging"},
            transport=lambda *a, **k: SimpleNamespace(
                status_code=200, json=lambda: {"message_id": "m1"}))
        self.assertEqual(result["status"], "blocked")
        self.assertIn("cap", result["reason"])


class RssTests(unittest.TestCase):
    def test_scan_past_known_entries_and_disabled_health_kept(self):
        from backend.models.topic import Topic
        from backend.models.topic_source import TopicSource
        from backend.topics import rss

        engine, sessions = _sessions()
        with sessions() as db:
            _seed(db, 1)
            src = TopicSource(agent_id=1, kind="rss", enabled=True,
                              config={"url": "https://example.com/feed"})
            db.add(src)
            db.flush()
            entries = []
            for i in range(35):
                entries.append(SimpleNamespace(
                    title=f"Story {i}", link=f"https://example.com/{i}"))
                if i < 30:
                    db.add(Topic(agent_id=1, source_id=src.id,
                                 title=f"Story {i}",
                                 url=f"https://example.com/{i}"))
            db.commit()
            parsed = SimpleNamespace(entries=entries,
                                     feed=SimpleNamespace(title="F"),
                                     bozo=False)
            with patch.object(rss, "fetch_feed", return_value=parsed):
                inserted = rss.ingest_rss_for_source(db=db, source=src,
                                                     max_items=30)
            self.assertEqual(inserted, 5)  # reached items 31-35
            # Disabled source: health state untouched.
            src.enabled = False
            src.consecutive_failures = 5
            src.last_error = "dead"
            db.commit()
            self.assertEqual(rss.ingest_rss_for_source(db=db, source=src), 0)
            db.refresh(src)
            self.assertEqual(src.consecutive_failures, 5)
            self.assertEqual(src.last_error, "dead")
            # Link key: default port + tracking params dedupe.
            self.assertEqual(
                rss._link_key("HTTPS://Example.com:443/a/?utm_x=1"),
                rss._link_key("https://example.com/a"))


class QuotaTests(unittest.TestCase):
    def test_refund_cross_midnight_and_bad_timezone(self):
        from backend.models.operations import GenerationUsage
        from backend.models.user import User
        from backend.security import quotas

        engine, sessions = _sessions()
        with sessions() as db:
            _seed(db, 1)
            user = db.get(User, 1)
            user.timezone = "Bogus/Zone"
            db.add(GenerationUsage(user_id=1, day="2026-12-19",
                                   kind="text", count=3))
            db.commit()
        with patch("backend.db.session.SessionLocal", sessions):
            quotas.reserve_generation(1, "text")  # bad tz: no crash
            # Refund for yesterday's reservation, explicit day.
            quotas.refund_generation(1, "text", day="2026-12-19")
        with sessions() as db:
            row = db.query(GenerationUsage).filter_by(day="2026-12-19").one()
            self.assertEqual(row.count, 2)
            today_rows = db.query(GenerationUsage).filter(
                GenerationUsage.day != "2026-12-19").all()
            self.assertEqual(sum(r.count for r in today_rows), 1)


class AnalyticsTests(unittest.TestCase):
    def test_avg_impressions_excludes_unmeasured_and_null_safe(self):
        from backend.analytics.queries import _averages, _metrics
        from backend.models.analytics import Analytics

        rows = [Analytics(post_id=1, likes=10, comments=0, shares=0,
                          impressions=100, engagement_rate=0.1,
                          engagement_points=10),
                Analytics(post_id=2, likes=5, comments=0, shares=0,
                          impressions=0, engagement_rate=0.0,
                          engagement_points=5)]
        self.assertEqual(_averages(rows)["avg_impressions"], 100)
        self.assertIsNone(_averages(rows[1:])["avg_impressions"])
        null_row = Analytics(post_id=3, likes=None, comments=None,
                             shares=None, impressions=None,
                             engagement_rate=None, engagement_points=None)
        self.assertEqual(_metrics(null_row)["likes"], 0)


class WebhookTests(unittest.TestCase):
    def setUp(self):
        self.engine, self.sessions = _sessions()
        self.db = self.sessions()
        _seed(self.db, 1)
        _seed(self.db, 2)
        from backend import external_access as ea

        self.ea = ea
        with patch.object(ea, "validate_webhook_url",
                          lambda url: url):
            self.endpoint, _ = ea.create_webhook(
                self.db, user_id=1, url="https://example.com/hook",
                event_types=["post.published"], enabled=True)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_delivered_row_never_redelivers(self):
        ea = self.ea
        ea.emit_event(self.db, user_id=1, event_type="post.published",
                      event_id="e1", data={"post_id": 1})
        from backend.models.external_access import WebhookDelivery

        delivery = self.db.query(WebhookDelivery).one()
        calls = []

        def post(url, body=None, headers=None, timeout=None):
            calls.append(url)
            return SimpleNamespace(status_code=200)

        ea.attempt_delivery(self.db, delivery, post=post)
        self.assertEqual(delivery.status, "delivered")
        ea.attempt_delivery(self.db, delivery, post=post)
        self.assertEqual(len(calls), 1)

    def test_process_due_round_robins_users(self):
        ea = self.ea
        from backend.models.external_access import WebhookDelivery

        for i in range(10):
            self.db.add(WebhookDelivery(
                endpoint_id=self.endpoint.id, user_id=1,
                event_type="post.published", event_id=f"u1-{i}",
                payload={}, status="pending", attempts=0,
                next_attempt_at=NOW))
        # Wave 19: delivery endpoint must belong to the delivery's
        # user, so user 2 gets its own endpoint in this fixture.
        with patch.object(ea, "validate_webhook_url", lambda url: url):
            endpoint2, _ = ea.create_webhook(
                self.db, user_id=2, url="https://example.com/hook2",
                event_types=["post.published"], enabled=True)
        self.db.add(WebhookDelivery(
            endpoint_id=endpoint2.id, user_id=2,
            event_type="post.published", event_id="u2-0",
            payload={}, status="pending", attempts=0,
            next_attempt_at=NOW))
        self.db.commit()
        seen = []

        def post(url, body=None, headers=None, timeout=None):
            seen.append(headers["X-Agentic-Event-Id"])
            return SimpleNamespace(status_code=200)

        result = ea.process_due_deliveries(self.db, limit=3, post=post,
                                           now=NOW + timedelta(minutes=1))
        self.assertEqual(result["attempted"], 3)
        self.assertIn("u2-0", seen)


class ApiKeyScopeTests(unittest.TestCase):
    def test_normalised_and_sensitive_paths_blocked_for_keys(self):
        from fastapi import HTTPException

        from backend import external_access as ea
        from backend.security.auth import _require_api_key_user

        engine, sessions = _sessions()
        with sessions() as db:
            _seed(db, 1)
            _row, plaintext = ea.create_api_key(
                db, user_id=1, name="k", scopes=["read", "write"],
                role="admin")

        def req(path, method="GET"):
            return SimpleNamespace(
                state=SimpleNamespace(), headers={}, method=method,
                url=SimpleNamespace(path=path), cookies={})

        with patch("backend.db.session.SessionLocal", sessions):
            for path in ("//team", "/api/./team", "/workspace/export",
                         "/operations/export.csv", "/dm-automation/agents/1",
                         "/account/api-keys"):
                with self.assertRaises(HTTPException, msg=path) as ctx:
                    _require_api_key_user(req(path), plaintext)
                self.assertEqual(ctx.exception.status_code, 403, path)
            user = _require_api_key_user(req("/analytics/overview"), plaintext)
            self.assertEqual(user.id, 1)


class ExportImportTests(unittest.TestCase):
    def test_round_trip_keyword_sources_agent_fields_dm_stays_off(self):
        from backend.models.keyword_action import KeywordAction
        from backend.models.topic_source import TopicSource
        from backend.workspace_features import export_workspace, import_workspace

        engine, sessions = _sessions()
        with sessions() as db:
            _seed(db, 1)
            from backend.models.agent import Agent
            from backend.models.user import User

            agent = db.get(Agent, 1)
            agent.caption_language = "es"
            agent.auto_reply_rules = {"tone": "warm"}
            agent.dm_automation_enabled = True
            db.add(KeywordAction(agent_id=1, keyword="GUIDE", action="dm",
                                 dm_text="hi", active=True))
            db.add(KeywordAction(agent_id=1, keyword="POSTONLY", action="dm",
                                 dm_text="hi", active=True, post_id=42))
            db.add(TopicSource(agent_id=1, kind="rss", enabled=True,
                               config={"url": "https://example.com/feed"}))
            db.commit()
            user = db.get(User, 1)
            payload = export_workspace(db, user)
        self.assertEqual(payload["manifest"]["keyword_actions"], 2)
        self.assertEqual(payload["manifest"]["topic_sources"], 1)
        self.assertEqual(payload["agents"][0]["caption_language"], "es")

        engine2, sessions2 = _sessions()
        with sessions2() as db:
            _seed(db, 1)
            from backend.models.user import User

            user = db.get(User, 1)
            result = import_workspace(db, user, payload,
                                      duplicate_policy="create")
            self.assertEqual(result["keyword_actions_created"], 1)
            self.assertEqual(result["topic_sources_created"], 1)
            self.assertTrue(any("DM automation was ON" in w
                                for w in result["warnings"]))
            self.assertTrue(any("POSTONLY" in w for w in result["warnings"]))
            from backend.models.agent import Agent

            imported = db.query(Agent).order_by(Agent.id.desc()).first()
            self.assertEqual(imported.caption_language, "es")
            self.assertEqual(imported.auto_reply_rules, {"tone": "warm"})
            self.assertFalse(imported.dm_automation_enabled)
            # Re-import dedupes keyword/source.
            result2 = import_workspace(db, user, payload,
                                       duplicate_policy="skip")
            self.assertEqual(result2["keyword_actions_created"], 0)
            self.assertEqual(result2["topic_sources_created"], 0)


if __name__ == "__main__":
    unittest.main()
