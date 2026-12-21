"""Wave 83 scheduler/autonomous soak round 2 (local simulation only).

Multi-day simulated tick run with fake clock/providers: multiple
agents/pages/timezones, DST transitions, quota exhaustion mid-day,
provider failures/fallback + backoff, gateway timeouts, page token
expiry, duplicate tick overlap, restart mid-publish.

Invariants asserted throughout: no double-post, no lost scheduled
post without an honest failure/deferred state, fairness across
agents, backoff respected, audit rows complete for every terminal
publish outcome.

Bugs this round found + fixed (each has a regression test here):
1. dispatch candidate window was due-ordered: one agent with >1000
   manual queued posts filled it and other agents' due posts never
   became candidates (starvation).
2. Queued-but-not-yet-due rows occupied dispatch batch slots every
   tick, halving due throughput until their slot arrived.
3. Page token dying mid-publish was terminal "failed" (scheduled
   post lost); now it requeues like the pre-send credential check
   and publishes after reconnect.
4. Only successful publishes wrote an AgentActionLog audit row;
   failed/uncertain/stale-swept outcomes had none.
5. A later shorter provider failure shortened an existing longer
   cooldown (900s quota backoff cut to 30s).
6. Cron agent cycles/engagement always ran in id order, so a budget
   that died early deferred the same later agents every tick.
7. Quota-exhausted owners' slots kept retrying the doomed reserve
   and burned the shared per-tick generation cap, starving others.
"""
from __future__ import annotations

import threading
import time
import unittest
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import backend.models  # noqa: F401
from backend import publishing
from backend.integrations.facebook.results import (
    FacebookAPIError, FacebookCredentialError)
from backend.models.agent import Agent
from backend.models.agent_action_log import AgentActionLog
from backend.models.base import Base
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.scheduler.policy import ScheduleConfig, compute_next_slots

UTC = timezone.utc


def _factory(tmpfile: str | None = None):
    if tmpfile:
        engine = create_engine(
            f"sqlite:///{tmpfile}",
            connect_args={"check_same_thread": False, "timeout": 30})

        @event.listens_for(engine, "connect")
        def _wal(dbapi_conn, _rec):  # noqa: ANN001
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA busy_timeout=30000")
            cur.close()
    else:
        engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, expire_on_commit=False)


class _DbBase(unittest.TestCase):
    def setUp(self):
        self.engine, self.factory = _factory()
        self.db = self.factory()
        self._n = 0

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def make_agent(self, name=None, *, tz="UTC", status="active",
                   user=None, daily_text_limit=100):
        self._n += 1
        name = name or f"agent{self._n}"
        if user is None:
            user = User(email=f"{name}@soak.local", password="x" * 12,
                        timezone=tz, daily_text_limit=daily_text_limit)
            self.db.add(user)
            self.db.flush()
        page = Page(user_id=user.id, platform="facebook",
                    page_id=f"fb-{name}-{self._n}", page_name=name,
                    access_token="tok")
        self.db.add(page)
        self.db.flush()
        agent = Agent(user_id=user.id, page_id=page.id, name=name,
                      status=status, guardrails={},
                      content_mix={"text": 100},
                      posting_schedule={"type": "custom",
                                        "timezone": tz,
                                        "times": ["09:00", "17:00"]})
        self.db.add(agent)
        self.db.flush()
        self.db.commit()
        return user, page, agent

    def make_post(self, agent, page, **overrides):
        values = dict(agent_id=agent.id, page_id=page.id,
                      content="A perfectly valid soak post body",
                      approved=True, post_status="queued")
        values.update(overrides)
        post = Post(**values)
        self.db.add(post)
        self.db.commit()
        return post

    def stored(self, post_id):
        self.db.expire_all()
        return self.db.get(Post, post_id)

    def audit(self, post_id=None):
        q = self.db.query(AgentActionLog)
        if post_id is not None:
            q = q.filter(AgentActionLog.target_id == str(post_id))
        return q.all()


class DstPolicySoakTests(unittest.TestCase):
    """Slot maths across DST in both hemispheres + odd offsets."""

    def test_spring_forward_gap_time_is_skipped_not_shifted(self):
        # America/New_York 2026-03-08: 02:30 does not exist.
        cfg = ScheduleConfig(type="custom", timezone="America/New_York",
                             times=["02:30", "09:00"])
        slots = compute_next_slots(
            cfg, now_utc=datetime(2026, 3, 7, 12, tzinfo=UTC),
            horizon_hours=72)
        local = [s.astimezone(ZoneInfo("America/New_York")) for s in slots]
        mar8 = [t for t in local if t.day == 8]
        self.assertEqual([(t.hour, t.minute) for t in mar8], [(9, 0)])
        # Neighbouring days keep both wall times.
        mar9 = sorted((t.hour, t.minute) for t in local if t.day == 9)
        self.assertEqual(mar9, [(2, 30), (9, 0)])

    def test_fall_back_repeated_hour_fires_once(self):
        # America/New_York 2026-11-01: 01:30 happens twice; fire once.
        cfg = ScheduleConfig(type="custom", timezone="America/New_York",
                             times=["01:30"])
        slots = compute_next_slots(
            cfg, now_utc=datetime(2026, 10, 31, 12, tzinfo=UTC),
            horizon_hours=72)
        nov1 = [s for s in slots
                if s.astimezone(ZoneInfo("America/New_York")).day == 1]
        self.assertEqual(len(nov1), 1)
        # First occurrence is EDT (UTC-4) -> 05:30 UTC.
        self.assertEqual(nov1[0], datetime(2026, 11, 1, 5, 30, tzinfo=UTC))

    def test_multi_zone_multi_day_slots_unique_monotonic(self):
        zones = ["America/New_York", "America/St_Johns", "Europe/London",
                 "Asia/Kathmandu", "Australia/Sydney", "Pacific/Auckland",
                 "America/Port-au-Prince", "Not/AZone"]
        total = 0
        for zone in zones:
            cfg = ScheduleConfig(type="custom", timezone=zone,
                                 times=["00:30", "09:00", "23:30"])
            # A full DST-crossing fortnight in each hemisphere.
            for start in (datetime(2026, 3, 1, tzinfo=UTC),
                          datetime(2026, 10, 25, tzinfo=UTC)):
                slots = compute_next_slots(cfg, now_utc=start,
                                           horizon_hours=24 * 14)
                total += len(slots)
                self.assertEqual(slots, sorted(set(slots)), zone)
                self.assertTrue(all(s > start for s in slots), zone)
                if zone != "Not/AZone":
                    wall = {(s.astimezone(ZoneInfo(zone)).hour,
                             s.astimezone(ZoneInfo(zone)).minute)
                            for s in slots}
                    self.assertTrue(
                        wall <= {(0, 30), (9, 0), (23, 30)}, (zone, wall))
        self.assertGreater(total, 600)

    def test_quota_retry_after_is_dst_correct(self):
        from backend.security.quotas import quota_status

        user = SimpleNamespace(timezone="America/New_York")
        # Spring-forward day is 23h: at 00:30 EST, reset is 22.5h away.
        spring = quota_status(
            kind="text", used=5, limit=5, user=user,
            now=datetime(2026, 3, 8, 5, 30, tzinfo=UTC))
        self.assertEqual(spring["state"], "exhausted")
        self.assertEqual(spring["retry_after_s"], int(22.5 * 3600))
        # Fall-back day is 25h: at 00:30 EDT, reset is 24.5h away.
        fall = quota_status(
            kind="text", used=5, limit=5, user=user,
            now=datetime(2026, 11, 1, 4, 30, tzinfo=UTC))
        self.assertEqual(fall["retry_after_s"], int(24.5 * 3600))


class DispatchFairnessTests(_DbBase):
    def _dispatch(self, sent):
        with patch.object(publishing, "SessionLocal", self.factory), \
                patch.object(publishing, "dispatch_post",
                             lambda pid: sent.append(pid) or True):
            return publishing.dispatch_due_posts()

    def test_manual_flood_cannot_starve_other_agents(self):
        # Regression 1: >1000 queued manual posts from A must not
        # push B's due scheduled posts out of the candidate window.
        _, pa, aa = self.make_agent("flood")
        _, pb, ab = self.make_agent("victim")
        now = datetime.now(UTC)
        self.db.add_all([
            Post(agent_id=aa.id, page_id=pa.id, content=f"A{i}",
                 approved=True, post_status="queued")
            for i in range(1005)])
        b_posts = [self.make_post(
            ab, pb, post_status="scheduled",
            scheduled_time=now - timedelta(minutes=5)) for _ in range(5)]
        self.db.commit()
        sent: list[int] = []
        result = self._dispatch(sent)
        self.assertEqual(result["enqueued"], 100)
        for post in b_posts:
            self.assertIn(post.id, sent)

    def test_queued_future_rows_do_not_waste_batch_slots(self):
        # Regression 2: A's 100 queued-but-future rows must not eat
        # half of every batch while B has 100 due posts.
        _, pa, aa = self.make_agent("future")
        _, pb, ab = self.make_agent("due")
        now = datetime.now(UTC)
        self.db.add_all([
            Post(agent_id=aa.id, page_id=pa.id, content=f"F{i}",
                 approved=True, post_status="queued",
                 scheduled_time=now + timedelta(hours=3))
            for i in range(100)])
        self.db.add_all([
            Post(agent_id=ab.id, page_id=pb.id, content=f"B{i}",
                 approved=True, post_status="scheduled",
                 scheduled_time=now - timedelta(minutes=1))
            for i in range(100)])
        self.db.commit()
        sent: list[int] = []
        result = self._dispatch(sent)
        self.assertEqual(result["enqueued"], 100)
        b_ids = {p.id for p in self.db.query(Post)
                 .filter(Post.agent_id == ab.id)}
        self.assertEqual(len(b_ids & set(sent)), 100)

    def test_batch_round_robin_across_agents(self):
        agents = [self.make_agent(f"rr{i}") for i in range(4)]
        now = datetime.now(UTC)
        for _u, page, agent in agents:
            self.db.add_all([
                Post(agent_id=agent.id, page_id=page.id, content="x",
                     approved=True, post_status="scheduled",
                     scheduled_time=now - timedelta(minutes=60 - i))
                for i in range(50)])
        self.db.commit()
        sent: list[int] = []
        self._dispatch(sent)
        self.assertEqual(len(sent), 100)
        owner = {p.id: p.agent_id for p in self.db.query(Post)}
        counts = Counter(owner[pid] for pid in sent)
        self.assertEqual(sorted(counts.values()), [25, 25, 25, 25])


class PublishOutcomeAuditTests(_DbBase):
    def _client(self, side_effect=None, result=None):
        client = MagicMock()
        client.post_to_facebook = AsyncMock(
            side_effect=side_effect,
            return_value=result or {"id": "fb-1"})
        return client

    def _publish(self, post_id, client):
        with patch.object(publishing, "SessionLocal", self.factory), \
                patch.object(publishing, "build_facebook_mcp_client",
                             return_value=client):
            return publishing.publish_prepared_post(post_id)

    def test_token_expiry_mid_publish_requeues_then_publishes(self):
        # Regression 3: credential death mid-send is not terminal.
        _, page, agent = self.make_agent("token")
        now = datetime.now(UTC)
        post = self.make_post(
            agent, page, scheduled_time=now - timedelta(minutes=1))
        result = self._publish(post.id, self._client(
            side_effect=FacebookCredentialError("rejected")))
        self.assertTrue(result["skipped"])
        stored = self.stored(post.id)
        self.assertEqual(stored.post_status, "queued")
        self.assertIn("Reconnect", stored.error_message)
        self.assertEqual(
            [r.action_type for r in self.audit(post.id)],
            ["publish_deferred"])
        # Page stamped as credential-issue: dispatch holds it...
        page_row = self.db.get(Page, page.id)
        page_row.credential_issue_at = now
        self.db.commit()
        sent: list[int] = []
        with patch.object(publishing, "SessionLocal", self.factory), \
                patch.object(publishing, "dispatch_post",
                             lambda pid: sent.append(pid) or True):
            publishing.dispatch_due_posts()
        self.assertNotIn(post.id, sent)
        # ...and after reconnect it dispatches and publishes once.
        page_row.credential_issue_at = None
        self.db.commit()
        with patch.object(publishing, "SessionLocal", self.factory), \
                patch.object(publishing, "dispatch_post",
                             lambda pid: sent.append(pid) or True):
            publishing.dispatch_due_posts()
        self.assertIn(post.id, sent)
        result = self._publish(post.id, self._client())
        self.assertTrue(result["ok"])
        stored = self.stored(post.id)
        self.assertEqual(stored.post_status, "published")
        self.assertEqual(
            [r.action_type for r in self.audit(post.id)],
            ["publish_deferred", "publish_post"])

    def test_failed_and_uncertain_outcomes_write_audit_rows(self):
        # Regression 4.
        _, page, agent = self.make_agent("audit")
        failed = self.make_post(agent, page)
        self._publish(failed.id, self._client(
            side_effect=FacebookAPIError("no")))
        self.assertEqual(self.stored(failed.id).post_status, "failed")
        rows = self.audit(failed.id)
        self.assertEqual([r.action_type for r in rows], ["publish_failed"])
        self.assertEqual(rows[0].detail["status"], "failed")

        uncertain = self.make_post(agent, page)
        # Gateway/transport timeout: outcome unknown, never resent.
        self._publish(uncertain.id, self._client(
            side_effect=TimeoutError("gateway timed out")))
        self.assertEqual(self.stored(uncertain.id).post_status, "uncertain")
        rows = self.audit(uncertain.id)
        self.assertEqual([r.action_type for r in rows], ["publish_failed"])
        self.assertEqual(rows[0].detail["status"], "uncertain")
        # A second publish attempt is a no-op (no double-post, no
        # second audit row).
        client = self._client()
        self.assertTrue(self._publish(uncertain.id, client)["skipped"])
        client.post_to_facebook.assert_not_called()
        self.assertEqual(len(self.audit(uncertain.id)), 1)

    def test_restart_mid_publish_sweeps_uncertain_with_audit(self):
        _, page, agent = self.make_agent("restart")
        post = self.make_post(
            agent, page, post_status="publishing",
            publish_started_at=datetime.now(UTC) - timedelta(hours=2))
        sent: list[int] = []
        with patch.object(publishing, "SessionLocal", self.factory), \
                patch.object(publishing, "dispatch_post",
                             lambda pid: sent.append(pid) or True):
            publishing.dispatch_due_posts()
        stored = self.stored(post.id)
        self.assertEqual(stored.post_status, "uncertain")
        self.assertNotIn(post.id, sent)  # never resent after restart
        rows = self.audit(post.id)
        self.assertEqual([r.action_type for r in rows], ["publish_failed"])
        self.assertEqual(rows[0].detail["status"], "uncertain")
        # Sweeping again does not duplicate the audit row.
        with patch.object(publishing, "SessionLocal", self.factory), \
                patch.object(publishing, "dispatch_post",
                             lambda pid: sent.append(pid) or True):
            publishing.dispatch_due_posts()
        self.assertEqual(len(self.audit(post.id)), 1)


class OverlapConcurrencyTests(unittest.TestCase):
    """Duplicate tick overlap against a real file DB (WAL)."""

    def test_concurrent_publish_and_dispatch_send_once(self):
        import tempfile, os

        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        engine, factory = _factory(path)
        try:
            db = factory()
            user = User(email="overlap@soak.local", password="x" * 12)
            db.add(user)
            db.flush()
            page = Page(user_id=user.id, platform="facebook",
                        page_id="fb-overlap", page_name="o",
                        access_token="tok")
            db.add(page)
            db.flush()
            agent = Agent(user_id=user.id, page_id=page.id, name="o",
                          status="active", guardrails={})
            db.add(agent)
            db.flush()
            posts = []
            now = datetime.now(UTC)
            for i in range(20):
                post = Post(agent_id=agent.id, page_id=page.id,
                            content=f"overlap post {i}", approved=True,
                            post_status="scheduled",
                            scheduled_time=now - timedelta(minutes=1))
                db.add(post)
                posts.append(post)
            db.commit()
            post_ids = [p.id for p in posts]
            db.close()

            sends: Counter = Counter()
            sends_lock = threading.Lock()

            async def fake_send(content):
                await __import__("asyncio").sleep(0.01)
                with sends_lock:
                    sends[content] += 1
                return {"id": f"fb-{content}"}

            client = MagicMock()
            client.post_to_facebook = fake_send

            def eager_dispatch(pid):
                publishing.publish_prepared_post(pid)
                return True

            errors: list[BaseException] = []

            def tick():
                try:
                    publishing.dispatch_due_posts()
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)

            with patch.object(publishing, "SessionLocal", factory), \
                    patch.object(publishing, "build_facebook_mcp_client",
                                 return_value=client), \
                    patch.object(publishing, "dispatch_post",
                                 eager_dispatch):
                threads = [threading.Thread(target=tick)
                           for _ in range(6)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join(timeout=60)
            self.assertEqual(errors, [])
            self.assertEqual(len(sends), 20)
            self.assertTrue(all(v == 1 for v in sends.values()), sends)
            db = factory()
            statuses = Counter(
                p.post_status for p in db.query(Post)
                .filter(Post.id.in_(post_ids)))
            self.assertEqual(statuses, Counter({"published": 20}))
            logs = db.query(AgentActionLog).filter(
                AgentActionLog.action_type == "publish_post").count()
            self.assertEqual(logs, 20)
            db.close()
        finally:
            engine.dispose()
            for suffix in ("", "-wal", "-shm"):
                try:
                    __import__("os").unlink(path + suffix)
                except OSError:
                    pass


class ProviderFallbackBackoffTests(unittest.TestCase):
    def setUp(self):
        from backend import provider_resilience as pr

        self.pr = pr
        pr.reset_metrics()
        self.addCleanup(pr.reset_metrics)

    def test_cooldown_never_shortens(self):
        # Regression 5.
        pr = self.pr
        pr.record_attempt(
            "groq", ok=False, latency_s=0, now=1000.0,
            err=pr.ProviderError("groq", "quota", retry_after_s=900))
        self.assertEqual(pr.cooldown_remaining("groq", now=1000.0), 900)
        pr.record_attempt(
            "groq", ok=False, latency_s=0, now=1010.0,
            err=pr.ProviderError("groq", "rate_limit", retry_after_s=30))
        self.assertEqual(pr.cooldown_remaining("groq", now=1010.0), 890)
        # A longer later backoff still extends.
        pr.record_attempt(
            "groq", ok=False, latency_s=0, now=1020.0,
            err=pr.ProviderError("groq", "quota", retry_after_s=900))
        self.assertEqual(pr.cooldown_remaining("groq", now=1020.0), 900)
        # Success clears.
        pr.record_attempt("groq", ok=True, latency_s=0, now=1030.0)
        self.assertEqual(pr.cooldown_remaining("groq", now=1030.0), 0)

    def test_fallback_chain_timeout_then_success_and_auth_stops(self):
        from backend.content_engine.providers.fallback_provider import (
            FallbackProvider)

        pr = self.pr
        calls: list[str] = []

        def provider(name, behaviour):
            def generate_json(*, system_prompt, user_prompt):
                calls.append(name)
                if isinstance(behaviour, BaseException):
                    raise behaviour
                return behaviour
            return SimpleNamespace(name=name, generate_json=generate_json)

        chain = FallbackProvider([
            provider("groq", pr.ProviderError("groq", "timeout")),
            provider("gemini", {"ok": True}),
        ], budget_s=60)
        self.assertEqual(
            chain.generate_json(system_prompt="s", user_prompt="u"),
            {"ok": True})
        self.assertEqual(calls, ["groq", "gemini"])
        # Cooling groq now sorts after gemini for the next chain.
        self.assertGreater(pr.cooldown_remaining("groq"), 0)
        calls.clear()
        self.assertEqual(
            chain.generate_json(system_prompt="s", user_prompt="u"),
            {"ok": True})
        self.assertEqual(calls, ["gemini"])

        # Auth failure must NOT fall through to another account.
        pr.reset_metrics()
        calls.clear()
        chain = FallbackProvider([
            provider("groq", pr.ProviderError("groq", "auth")),
            provider("gemini", {"ok": True}),
        ], budget_s=60)
        with self.assertRaises(pr.ProviderError):
            chain.generate_json(system_prompt="s", user_prompt="u")
        self.assertEqual(calls, ["groq"])

    def test_chain_budget_stops_starting_attempts(self):
        from backend.content_engine.providers.fallback_provider import (
            FallbackProvider)

        pr = self.pr
        clock = {"now": 0.0}
        calls: list[str] = []

        def slow_fail(name):
            def generate_json(*, system_prompt, user_prompt):
                calls.append(name)
                clock["now"] += 100  # gateway timeout ate the budget
                raise pr.ProviderError(name, "timeout")
            return SimpleNamespace(name=name, generate_json=generate_json)

        chain = FallbackProvider(
            [slow_fail("groq"), slow_fail("gemini"), slow_fail("openai")],
            budget_s=50, clock=lambda: clock["now"])
        with self.assertRaises(pr.ProviderError):
            chain.generate_json(system_prompt="s", user_prompt="u")
        self.assertEqual(calls, ["groq"])  # first always runs, rest held


class CronRotationTests(unittest.TestCase):
    def test_agent_order_rotates_by_bucket(self):
        # Regression 6.
        from backend.api.routes import cron

        ids = [1, 2, 3, 4, 5]
        leads = set()
        for bucket in range(5):
            with patch.object(cron.time, "time",
                              return_value=bucket * 300 + 10):
                rotated = cron._rotate_agent_ids(ids)
            self.assertEqual(sorted(rotated), ids)
            leads.add(rotated[0])
        self.assertEqual(leads, set(ids))  # everyone leads some tick
        self.assertEqual(cron._rotate_agent_ids([7]), [7])
        self.assertEqual(cron._rotate_agent_ids([]), [])


class QuotaExhaustionEnsureTests(_DbBase):
    def test_quota_exhausted_owner_defers_without_burning_cap(self):
        # Regression 7: owner A quota-exhausted, owner B healthy,
        # per-tick cap 2. B must still get generation slots; A's
        # remaining slots defer honestly instead of retrying.
        from fastapi import HTTPException

        from backend.models.topic import Topic
        from backend.workers import tasks

        user_a, page_a, agent_a = self.make_agent("quota-a")
        user_b, page_b, agent_b = self.make_agent("quota-b")
        for agent in (agent_a, agent_b):
            self.db.add_all([
                Topic(agent_id=agent.id, title=f"T{agent.id}-{i}",
                      status="new") for i in range(6)])
        self.db.commit()

        slots = [datetime.now(UTC) + timedelta(hours=h)
                 for h in (1, 2, 3, 4, 5, 6)]
        topic_counter: Counter = Counter()

        def fake_bundle(db, agent_id, batch_limit=20, max_selected=4):
            topic_counter[agent_id] += 1
            topic = SimpleNamespace(
                id=agent_id * 1000 + topic_counter[agent_id],
                title=f"topic {agent_id}")
            return SimpleNamespace(selected=[topic],
                                   bundle_text=topic.title,
                                   claimed_selected_ids=[topic.id])

        gen_calls: Counter = Counter()

        def generate(agent, req):
            gen_calls[agent.id] += 1
            if agent.id == agent_a.id:
                raise HTTPException(
                    429, "Daily text generation quota exhausted "
                         "(5/5 used). It resets at midnight UTC.")
            return SimpleNamespace(output={
                "hook": "Hook", "body": "Body text here",
                "hashtags": []})

        gen = MagicMock()
        gen.generate.side_effect = generate
        with patch.object(tasks, "SessionLocal", self.factory), \
                patch.object(tasks, "ContentGenerationEngine",
                             return_value=gen), \
                patch.object(tasks, "MediaGenerationEngine"), \
                patch.object(tasks, "compute_next_slots",
                             return_value=slots), \
                patch("backend.topics.service.claim_and_bundle_latest",
                      side_effect=fake_bundle), \
                patch("backend.topics.service.mark_topics_used",
                      return_value=1), \
                patch("backend.topics.service.release_topics",
                      return_value=0):
            result = tasks.ensure_scheduled_queue(
                buffer_posts=4, max_generation_slots=2)
        # A tried once, B used the remaining cap; A's other slots
        # deferred without extra doomed attempts.
        self.assertEqual(gen_calls[agent_a.id], 1, result)
        self.assertGreaterEqual(gen_calls[agent_b.id], 1, result)
        self.assertLessEqual(result["generation_slots_used"], 2)
        self.assertGreaterEqual(result["created"], 1)
        self.assertGreaterEqual(result["deferred_slots"], 1)
        # A's failed reservation is an honest failed row, not lost.
        a_posts = self.db.query(Post).filter(
            Post.agent_id == agent_a.id).all()
        self.assertTrue(a_posts)
        self.assertTrue(all(p.post_status == "failed" for p in a_posts))


class MultiDaySoakTests(_DbBase):
    """14 simulated days, 6 agents / 3 owners / 6 timezones.

    Each simulated day the agents' custom slots are computed with
    the real policy code (fake clock); ticks then advance the
    simulated clock in 6h steps, dispatching due posts through the
    real dispatch+publish path with scripted provider outcomes:
    deterministic API failures, a gateway timeout (uncertain), a
    page token dying on day 5 (reconnect day 6), a restart
    mid-publish on day 7. Every post must end accounted for.
    """

    def test_fourteen_day_soak(self):
        zones = ["America/New_York", "America/Port-au-Prince",
                 "Europe/London", "Asia/Kathmandu",
                 "Australia/Sydney", "Pacific/Auckland"]
        owners = []
        agents = []
        for i, zone in enumerate(zones):
            if i % 2 == 0:
                user = None
            user, page, agent = self.make_agent(
                f"soak{i}", tz=zone, user=user)
            if i % 2 == 0:
                owners.append(user)
            agents.append((user, page, agent, zone))

        sim_start = datetime(2026, 3, 1, tzinfo=UTC)  # spans US DST
        sim_now = sim_start
        # (sim_time, post_id) for everything scheduled.
        scheduled: list[tuple[datetime, int]] = []
        for day in range(14):
            day_start = sim_start + timedelta(days=day)
            for _user, page, agent, zone in agents:
                cfg = ScheduleConfig(type="custom", timezone=zone,
                                     times=["09:00", "17:00"])
                for slot in compute_next_slots(
                        cfg, now_utc=day_start, horizon_hours=24):
                    if slot >= day_start + timedelta(days=1):
                        continue
                    post = Post(
                        agent_id=agent.id, page_id=page.id,
                        content=f"soak day{day} {agent.name} {slot:%H%M}",
                        approved=True, post_status="scheduled",
                        scheduled_time=datetime.now(UTC)
                        + timedelta(days=30))  # not due until sim says
                    self.db.add(post)
                    self.db.flush()
                    scheduled.append((slot, post.id))
            self.db.commit()
        self.assertGreater(len(scheduled), 140)

        # Scripted outcomes keyed by content marker.
        sends: Counter = Counter()
        token_dead_page = agents[1][1].id
        state = {"token_dead": False, "restart_done": False}

        async def fake_send(content):
            sends[content] += 1
            if "soak day3" in content and "soak0" in content:
                raise FacebookAPIError("rejected")
            if "soak day4" in content and "soak2" in content:
                raise TimeoutError("gateway timeout")
            return {"id": f"fb-{abs(hash(content)) % 10**8}"}

        # Per-page client: token-dead page raises credential error.
        def client_for(page):
            client = MagicMock()
            if page.id == token_dead_page and state["token_dead"]:
                client.post_to_facebook = AsyncMock(
                    side_effect=FacebookCredentialError("expired"))
            else:
                client.post_to_facebook = fake_send
            return client

        def eager(pid):
            publishing.publish_prepared_post(pid)
            return True

        ticks = 0
        with patch.object(publishing, "SessionLocal", self.factory), \
                patch.object(publishing, "build_facebook_mcp_client",
                             side_effect=client_for), \
                patch.object(publishing, "dispatch_post", eager):
            while sim_now < sim_start + timedelta(days=15):
                ticks += 1
                day = (sim_now - sim_start).days
                if day == 5:
                    state["token_dead"] = True
                    row = self.db.get(Page, token_dead_page)
                    if row.credential_issue_at is None:
                        row.credential_issue_at = datetime.now(UTC)
                        self.db.commit()
                if day == 6 and state["token_dead"]:
                    state["token_dead"] = False
                    row = self.db.get(Page, token_dead_page)
                    row.credential_issue_at = None
                    self.db.commit()
                # Posts whose simulated slot arrived become due.
                due_ids = [pid for when, pid in scheduled
                           if when <= sim_now]
                if due_ids:
                    self.db.query(Post).filter(
                        Post.id.in_(due_ids),
                        Post.post_status == "scheduled",
                    ).update(
                        {Post.scheduled_time:
                         datetime.now(UTC) - timedelta(minutes=1)},
                        synchronize_session=False)
                    self.db.commit()
                if day == 7 and not state["restart_done"]:
                    # Restart mid-publish: claim a due post, kill the
                    # "worker", age the claim past the stale window.
                    victim = (self.db.query(Post)
                              .filter(Post.post_status == "scheduled",
                                      Post.scheduled_time
                                      <= datetime.now(UTC))
                              .first())
                    if victim is not None:
                        victim.post_status = "publishing"
                        victim.publish_started_at = (
                            datetime.now(UTC) - timedelta(hours=1))
                        self.db.commit()
                        state["restart_done"] = True
                        state["restart_post"] = victim.id
                publishing.dispatch_due_posts()
                sim_now += timedelta(hours=6)

        self.assertTrue(state["restart_done"])
        self.db.expire_all()
        posts = self.db.query(Post).all()
        by_status = Counter(p.post_status for p in posts)
        # Nothing lost, nothing stuck mid-flight.
        self.assertNotIn("publishing", by_status)
        self.assertNotIn("generating", by_status)
        self.assertTrue(
            set(by_status) <= {"published", "failed", "uncertain",
                               "queued", "scheduled"}, by_status)
        # No double-post: every content sent at most once, except
        # token-dead deferrals which never reached fake_send.
        self.assertTrue(all(v == 1 for v in sends.values()),
                        [c for c, v in sends.items() if v > 1])
        published = [p for p in posts if p.post_status == "published"]
        self.assertTrue(all(p.platform_post_id for p in published))
        # Sends = published + scripted failures; the restart victim
        # is the one uncertain post that was never (re)sent.
        self.assertEqual(
            len(sends),
            len(published) + by_status["failed"]
            + by_status["uncertain"] - 1)
        # Honest failures exist and carry reasons.
        for post in posts:
            if post.post_status in {"failed", "uncertain", "queued"}:
                self.assertTrue(post.error_message, post.id)
        self.assertGreaterEqual(by_status["failed"], 1)
        self.assertGreaterEqual(by_status["uncertain"], 2)
        # Audit completeness: every terminal/deferred outcome logged.
        logged = defaultdict(list)
        for row in self.db.query(AgentActionLog).all():
            logged[row.target_id].append(row.action_type)
        for post in posts:
            if post.post_status == "published":
                self.assertIn("publish_post", logged[str(post.id)],
                              post.id)
            elif post.post_status in {"failed", "uncertain"}:
                self.assertIn("publish_failed", logged[str(post.id)],
                              post.id)
        # Fairness: every agent published a comparable share (the
        # scripted failures/token outage hit at most a few posts).
        per_agent = Counter(p.agent_id for p in published)
        counts = [per_agent.get(agent.id, 0)
                  for _u, _p, agent, _z in agents]
        self.assertGreater(min(counts), 15, counts)
        self.assertLessEqual(max(counts) - min(counts), 8, counts)
        print(f"\n[wave83 soak] ticks={ticks} posts={len(posts)} "
              f"statuses={dict(by_status)} per-agent={counts} "
              f"sends={sum(sends.values())}")


if __name__ == "__main__":
    unittest.main()
