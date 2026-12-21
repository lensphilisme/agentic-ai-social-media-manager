"""Wave 59 data-integrity / failure-mode audit.

Proven before the fix (probe, FK-enforced SQLite):
- webhook: a second tick with a stale snapshot delivered again after
  the winner's claim lease committed (CAS did not require due-ness);
- quota retry_after_s was 84600 on both NY DST days (want 81000
  spring / 88200 fall);
- analytics naive bound in the DST gap silently shifted +1h;
- agent delete with a draft raised FK IntegrityError (500/orphan).
Plus: DM hourly-cap count+claim serialization, quota refunds on
non-typed start/enqueue/commit failures, scheduler DST slot pins.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest

from sqlalchemy import create_engine, event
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

    @event.listens_for(engine, "connect")
    def _fk(conn, _rec):  # Postgres enforces FKs; SQLite must opt in
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    return sessionmaker(engine, autoflush=False, expire_on_commit=False)


def _seed(db, user_id=1):
    from backend.models.agent import Agent
    from backend.models.page import Page
    from backend.models.user import User

    db.add(User(id=user_id, email=f"u{user_id}@t.local", password="x" * 12,
                plan="free", timezone="America/New_York",
                daily_text_limit=5, daily_image_limit=5))
    db.flush()
    db.add(Page(id=user_id, user_id=user_id, platform="facebook",
                page_id=str(100 + user_id), access_token="t",
                page_name=f"P{user_id}"))
    db.flush()
    db.add(Agent(id=user_id, user_id=user_id, page_id=user_id,
                 name=f"A{user_id}", status="active",
                 dm_automation_enabled=True, max_replies_per_hour=1))
    db.commit()


class WebhookClaimTests(unittest.TestCase):
    def test_stale_snapshot_cannot_deliver_after_claim_lease(self):
        from backend.external_access import attempt_delivery
        from backend.models.external_access import WebhookDelivery, WebhookEndpoint
        from backend.security.crypto import encrypt_token

        S = _sessions()
        db = S()
        _seed(db)
        db.add(WebhookEndpoint(id=1, user_id=1, url="https://example.com/h",
                               secret_encrypted=encrypt_token("s"),
                               event_types=["post.published"], enabled=True))
        db.flush()
        db.add(WebhookDelivery(id=1, endpoint_id=1, user_id=1,
                               event_type="post.published", event_id="e1",
                               payload={}, status="pending", attempts=0,
                               next_attempt_at=NOW))
        db.commit()
        # Second tick's snapshot, taken before the winner claims.
        db2 = S()
        stale = db2.get(WebhookDelivery, 1)
        calls = []

        class Resp:
            status_code = 200

        def post(url, body=None, headers=None, timeout=None):
            calls.append(url)
            return Resp()

        winner = attempt_delivery(db, db.get(WebhookDelivery, 1),
                                  post=post, now=NOW)
        self.assertEqual(winner.status, "delivered")
        self.assertEqual(len(calls), 1)
        # Stale snapshot: attempts/status unchanged by the claim, but
        # the row is no longer due / no longer pending in the DB.
        attempt_delivery(db2, stale, post=post, now=NOW)
        self.assertEqual(len(calls), 1, "duplicate webhook delivery")

    def test_claim_lease_alone_blocks_second_tick(self):
        # Winner claimed (lease committed) but has not POSTed yet:
        # status still pending, attempts still 0 — only due-ness
        # distinguishes the claim.
        from backend.external_access import attempt_delivery
        from backend.models.external_access import WebhookDelivery, WebhookEndpoint
        from backend.security.crypto import encrypt_token

        S = _sessions()
        db = S()
        _seed(db)
        db.add(WebhookEndpoint(id=1, user_id=1, url="https://example.com/h",
                               secret_encrypted=encrypt_token("s"),
                               event_types=["post.published"], enabled=True))
        db.flush()
        db.add(WebhookDelivery(id=1, endpoint_id=1, user_id=1,
                               event_type="post.published", event_id="e1",
                               payload={}, status="pending", attempts=0,
                               next_attempt_at=NOW))
        db.commit()
        db2 = S()
        stale = db2.get(WebhookDelivery, 1)
        db.query(WebhookDelivery).filter_by(id=1).update(
            {WebhookDelivery.next_attempt_at: NOW + timedelta(minutes=15)})
        db.commit()
        calls = []
        attempt_delivery(db2, stale,
                         post=lambda *a, **k: calls.append(1), now=NOW)
        self.assertEqual(calls, [])


class QuotaDstTests(unittest.TestCase):
    def test_retry_after_across_dst(self):
        from backend.security.quotas import quota_status

        user = SimpleNamespace(timezone="America/New_York")
        spring = quota_status(kind="text", used=5, limit=5, user=user,
                              now=datetime(2027, 3, 14, 5, 30,
                                           tzinfo=timezone.utc))  # 00:30 EST
        self.assertEqual(spring["retry_after_s"], 81000)  # 22.5h day
        fall = quota_status(kind="text", used=5, limit=5, user=user,
                            now=datetime(2027, 11, 7, 4, 30,
                                         tzinfo=timezone.utc))  # 00:30 EDT
        self.assertEqual(fall["retry_after_s"], 88200)  # 24.5h day
        normal = quota_status(kind="text", used=5, limit=5, user=user,
                              now=datetime(2026, 12, 20, 5, 30,
                                           tzinfo=timezone.utc))  # 00:30 EST
        self.assertEqual(normal["retry_after_s"], 84600)


class SchedulerDstTests(unittest.TestCase):
    def test_gap_skipped_ambiguous_once(self):
        from backend.scheduler.policy import ScheduleConfig, compute_next_slots

        gap = compute_next_slots(
            ScheduleConfig(type="custom", timezone="America/New_York",
                           times=["02:30"]),
            now_utc=datetime(2027, 3, 13, 12, tzinfo=timezone.utc),
            horizon_hours=48)
        self.assertEqual(gap, [datetime(2027, 3, 15, 6, 30,
                                        tzinfo=timezone.utc)])
        amb = compute_next_slots(
            ScheduleConfig(type="custom", timezone="America/New_York",
                           times=["01:30"]),
            now_utc=datetime(2027, 11, 6, 12, tzinfo=timezone.utc),
            horizon_hours=48)
        self.assertEqual(amb[0], datetime(2027, 11, 7, 5, 30,
                                          tzinfo=timezone.utc))  # fold=0 EDT
        self.assertEqual(len([s for s in amb if s.day == 7]), 1)


class AnalyticsBoundTests(unittest.TestCase):
    def test_gap_bound_rejected_ambiguous_first_occurrence(self):
        from fastapi import HTTPException

        from backend.api.routes.analytics import _parse_bound

        with self.assertRaises(HTTPException) as ctx:
            _parse_bound("2027-03-14T02:30",
                         timezone_name="America/New_York", end_of_day=False)
        self.assertEqual(ctx.exception.status_code, 400)
        amb = _parse_bound("2027-11-07T01:30",
                           timezone_name="America/New_York", end_of_day=False)
        self.assertEqual(amb, datetime(2027, 11, 7, 5, 30,
                                       tzinfo=timezone.utc))
        aware = _parse_bound("2027-03-14T02:30-05:00",
                             timezone_name="America/New_York",
                             end_of_day=False)
        self.assertEqual(aware, datetime(2027, 3, 14, 7, 30,
                                         tzinfo=timezone.utc))


class AgentDeleteTests(unittest.TestCase):
    def _delete(self, db):
        from backend.api.routes.influencers import delete_influencer

        req = SimpleNamespace()
        with patch("backend.api.routes.influencers.require_user",
                   return_value=SimpleNamespace(id=1)), \
                patch("backend.api.routes.influencers.effective_owner_id",
                      return_value=1):
            return delete_influencer(1, req, db)

    def test_history_blocks_instead_of_fk_500(self):
        from fastapi import HTTPException

        from backend.models.draft import Draft

        S = _sessions()
        db = S()
        _seed(db)
        db.add(Draft(id=1, agent_id=1, page_id=1, topic="d"))
        db.commit()
        with self.assertRaises(HTTPException) as ctx:
            self._delete(db)
        self.assertEqual(ctx.exception.status_code, 409)
        db.rollback()
        from backend.models.agent import Agent
        self.assertIsNotNone(db.get(Agent, 1))

    def test_config_only_agent_deletes_and_detaches_nullable(self):
        from backend.models.agent import Agent
        from backend.models.caption_job import CaptionJob
        from backend.models.feature_stack import DmSendAttempt
        from backend.models.keyword_action import KeywordAction

        S = _sessions()
        db = S()
        _seed(db)
        db.add(KeywordAction(id=1, agent_id=1, keyword="GUIDE",
                             dm_text="here", active=True))
        db.add(DmSendAttempt(id=1, agent_id=1, platform_comment_id="c1",
                             keyword="GUIDE", status="sent"))
        db.add(CaptionJob(id=1, user_id=1, agent_id=1, status="done",
                          source_path="x.mp4"))
        db.commit()
        self.assertEqual(self._delete(db), {"ok": True, "deleted": 1})
        self.assertIsNone(db.get(Agent, 1))
        self.assertEqual(db.query(KeywordAction).count(), 0)
        self.assertEqual(db.query(DmSendAttempt).count(), 0)
        self.assertIsNone(db.get(CaptionJob, 1).agent_id)


class DmCapTests(unittest.TestCase):
    def test_cap_counts_sending_and_blocks_second_comment(self):
        from backend.engagement.dm_automation import attempt_dm_for_comment
        from backend.models.agent import Agent
        from backend.models.feature_stack import DmSendAttempt
        from backend.models.keyword_action import KeywordAction
        from backend.models.page import Page

        S = _sessions()
        db = S()
        _seed(db)  # max_replies_per_hour=1
        db.add(KeywordAction(id=1, agent_id=1, keyword="GUIDE",
                             dm_text="Here is your guide.", active=True))
        db.add(DmSendAttempt(id=1, agent_id=1, platform_comment_id="c0",
                             keyword="GUIDE", status="sending"))
        db.commit()
        agent = db.get(Agent, 1)
        page = db.get(Page, 1)
        comment = SimpleNamespace(comment_id="c1", content="GUIDE please")
        result = attempt_dm_for_comment(
            db, agent=agent, page=page, comment=comment,
            capability={"capable": True, "permission": "pages_messaging"})
        db.commit()
        self.assertEqual(result["status"], "blocked")
        self.assertIn("cap", result["reason"])


class QuotaRefundPathTests(unittest.TestCase):
    """Source pins: refund on every no-work failure path."""

    def _src(self, rel):
        from pathlib import Path

        return (Path(__file__).resolve().parents[2] / rel).read_text()

    def test_refund_paths_present(self):
        captions = self._src("backend/api/routes/captions.py")
        # Wave 105: Wave 77/81 rewrote the caption start paths; the
        # refund pins moved with them (insert-failure refund on
        # transcribe/upload, dispatch-failure refund on burn-in).
        self.assertIn("Wave 59: a failed insert means no job was created",
                      captions)
        self.assertGreaterEqual(
            captions.count("refund_generation(owner_id, \"text\""), 3)
        gateway = self._src("backend/api/routes/gateway.py")
        self.assertIn("Wave 59: a non-gateway enqueue failure", gateway)
        manual = self._src("backend/api/routes/manual.py")
        self.assertIn("Wave 59: quota was reserved above", manual)
        dm = self._src("backend/engagement/dm_automation.py")
        self.assertIn("Wave 59: serialize cap-count + claim", dm)


if __name__ == "__main__":
    unittest.main()
