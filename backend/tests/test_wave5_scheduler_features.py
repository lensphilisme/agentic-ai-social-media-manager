"""Wave 5 child B: Render-budget scheduler simulation + features.

Local only: fake/slow renderers and generators, seeded in-memory
SQLite, no live calls. Covers:

- cron-tick budget with a motion/video render queue: deadline window
  defers renders (nothing reserved/claimed/lost), max renders per
  tick enforced, queue resumes next tick, render service rotates
  across agents instead of always serving agent #1;
- scheduler load: 50 agents x 3 Pages, bounded ticks complete fast,
  no duplicate slots/posts, fairness/no starvation across ticks;
- A/B winner auto-apply (opt-in default OFF, opt-out wins, audit log,
  idempotent, thin data applies nothing);
- evergreen remix variations (never an identical duplicate when
  variation is on, dedupe vs original + previous variants);
- RSS topic clustering/trend detection (recency + source diversity);
- posting-time learning per Page (honest insufficient-data, shrinkage
  ranking, no cross-Page leakage).
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__test_no_env__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.models.agent import Agent
from backend.models.agent_action_log import AgentActionLog  # noqa: F401
from backend.models.base import Base
from backend.models.page import Page
from backend.models.post import Post
from backend.models.topic import Topic
from backend.models.user import User

UTC = timezone.utc
NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)


class Wave5Base(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.factory = sessionmaker(self.engine, autoflush=False,
                                    expire_on_commit=False)
        self.db = self.factory()
        self.db.add(User(id=1, email="w5@local", password="x" * 12,
                         timezone="America/New_York"))
        self.db.flush()
        self.db.commit()
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.db.close)
        self._page_seq = 0
        self._agent_seq = 0

    def make_agent(self, *, pages=1, preferred=None, guardrails=None,
                   status="active", topics=0):
        self._agent_seq += 1
        page_rows = []
        for _ in range(pages):
            self._page_seq += 1
            page = Page(user_id=1, platform="facebook",
                        page_id=f"fb-{self._page_seq}",
                        page_name=f"Page {self._page_seq}",
                        access_token="tok")
            self.db.add(page)
            page_rows.append(page)
        self.db.flush()
        agent = Agent(
            user_id=1, page_id=page_rows[0].id,
            name=f"Agent {self._agent_seq}", status=status,
            content_mix={"text": 100},
            preferred_templates=list(preferred or []),
            guardrails=dict(guardrails or {}),
            posting_schedule={"type": "frequency", "posts_per_day": 3,
                              "timezone": "UTC"})
        agent.pages = page_rows
        self.db.add(agent)
        self.db.flush()
        for i in range(topics):
            self.db.add(Topic(agent_id=agent.id,
                              title=f"Topic {agent.id}-{i}", status="new"))
        self.db.commit()
        return agent, page_rows

    def run_queue(self, *, renderer=None, generator=None, buffer_posts=2,
                  slots=None, **kwargs):
        """ensure_scheduled_queue with faked generation/topics/slots."""
        from backend.orchestrator import motion_video
        from backend.workers import tasks

        slots = slots or [datetime.now(UTC) + timedelta(hours=h)
                          for h in (1, 2, 3, 4, 5, 6)]
        gen = MagicMock()
        if generator is not None:
            gen.generate.side_effect = generator
        else:
            gen.generate.return_value = SimpleNamespace(
                output={"hook": "H", "body": "B", "hashtags": []})
        counters: dict[int, int] = {}

        def bundle(db, agent_id, batch_limit=20, max_selected=4):
            n = counters.get(agent_id, 0)
            counters[agent_id] = n + 1
            topic = SimpleNamespace(id=10_000_000 + agent_id * 1000 + n,
                                    title=f"T{agent_id}-{n}")
            return SimpleNamespace(selected=[topic],
                                   bundle_text=topic.title,
                                   claimed_selected_ids=[topic.id])

        with patch.object(tasks, "SessionLocal", self.factory), \
             patch.object(tasks, "ContentGenerationEngine", return_value=gen), \
             patch.object(tasks, "MediaGenerationEngine"), \
             patch.object(tasks, "compute_next_slots", return_value=slots), \
             patch("backend.topics.service.claim_and_bundle_latest",
                   side_effect=bundle), \
             patch("backend.topics.service.mark_topics_used",
                   return_value=1), \
             patch("backend.topics.service.release_topics",
                   return_value=0), \
             patch.object(motion_video, "approval_required",
                          return_value=False), \
             patch("backend.media_engine.storage.get_media_storage",
                   return_value=SimpleNamespace(
                       put_bytes=lambda *, key, data, content_type:
                           f"/media-files/{key}")):
            return tasks.ensure_scheduled_queue(
                buffer_posts=buffer_posts,
                motion_video_renderer=renderer, **kwargs)

    def posts(self):
        with self.factory() as db:
            return db.query(Post).order_by(Post.id).all()


class FairInterleaveTests(unittest.TestCase):
    def test_round_robin_preserves_group_order(self):
        from backend.wave5_features import fair_interleave

        self.assertEqual(
            fair_interleave([[1, 2, 3], [4], [5, 6]]),
            [1, 4, 5, 2, 6, 3])
        self.assertEqual(fair_interleave([]), [])
        self.assertEqual(fair_interleave([[], []]), [])


class SchedulerLoadTests(Wave5Base):
    """50 agents x 3 Pages under a bounded cron-style tick."""

    def _seed_50x3(self):
        for _ in range(50):
            self.make_agent(pages=3, topics=2)

    def test_bounded_tick_serves_distinct_agents_and_defers_rest(self):
        self._seed_50x3()
        started = time.monotonic()
        result = self.run_queue(buffer_posts=2, max_generation_slots=10)
        elapsed = time.monotonic() - started
        print(f"[wave5 load] 50x3 cap=10 tick: {elapsed:.2f}s "
              f"created={result['created']} deferred={result['deferred_slots']}")
        self.assertLess(elapsed, 20)
        self.assertEqual(result["created"], 10, result)
        self.assertEqual(result["generation_slots_used"], 10)
        # 50 agents x 3 pages x buffer 2 = 300 planned slots.
        self.assertEqual(result["deferred_slots"], 290)
        posts = self.posts()
        self.assertEqual(len(posts), 10)
        # Fairness within the tick: 10 different agents, not agent #1 x10.
        self.assertEqual(len({p.agent_id for p in posts}), 10)
        self.assertEqual(len({p.generation_key for p in posts}), 10)

    def test_no_starvation_across_ticks_and_no_duplicates(self):
        self._seed_50x3()
        started = time.monotonic()
        for _tick in range(5):
            result = self.run_queue(buffer_posts=2,
                                    max_generation_slots=10)
            self.assertEqual(result["created"], 10, result)
        elapsed = time.monotonic() - started
        posts = self.posts()
        print(f"[wave5 load] 5 ticks cap=10: {elapsed:.2f}s "
              f"posts={len(posts)} agents_served="
              f"{len({p.agent_id for p in posts})}")
        self.assertLess(elapsed, 30)
        self.assertEqual(len(posts), 50)
        # Every one of the 50 agents was served exactly once in 5
        # ticks — later agents do not starve behind early buffers.
        counts = {}
        for post in posts:
            counts[post.agent_id] = counts.get(post.agent_id, 0) + 1
        self.assertEqual(len(counts), 50)
        self.assertTrue(all(n == 1 for n in counts.values()))
        # No duplicate (agent, page, slot) or generation keys.
        slot_keys = {(p.agent_id, p.page_id,
                      p.scheduled_time.replace(second=0, microsecond=0))
                     for p in posts}
        self.assertEqual(len(slot_keys), 50)
        self.assertEqual(len({p.generation_key for p in posts}), 50)

    def test_deadline_stops_starting_work_and_next_tick_resumes(self):
        self._seed_50x3()

        def slow(agent, req):
            time.sleep(0.05)
            return SimpleNamespace(
                output={"hook": "H", "body": "B", "hashtags": []})

        started = time.monotonic()
        result = self.run_queue(
            generator=slow, buffer_posts=2, max_generation_slots=100,
            deadline_monotonic=time.monotonic() + 0.12)
        elapsed = time.monotonic() - started
        print(f"[wave5 load] deadline tick: {elapsed:.2f}s "
              f"created={result['created']} deferred={result['deferred_slots']}")
        # One in-flight generation may finish past the deadline, but
        # no new slot starts after it: far fewer than the 100 cap.
        self.assertGreaterEqual(result["created"], 1)
        self.assertLessEqual(result["created"], 6)
        self.assertEqual(result["generation_slots_used"], result["created"])
        self.assertEqual(result["deferred_slots"], 300 - result["created"])
        self.assertLess(elapsed, 5)
        # Deferred work is not lost: the next tick picks it up.
        result2 = self.run_queue(buffer_posts=2, max_generation_slots=10)
        self.assertEqual(result2["created"], 10, result2)
        self.assertEqual(len(self.posts()), result["created"] + 10)


class RenderQueueTests(Wave5Base):
    """Motion/video render queue under the tick budget."""

    def _fake_renderer(self, calls, delay=0.0):
        from backend.orchestrator.motion_video import RenderOutcome

        fd, path = tempfile.mkstemp(suffix=".mp4")
        os.write(fd, b"fake-mp4")
        os.close(fd)
        self.addCleanup(os.unlink, path)

        def render(agent, topic, family, key, db):
            calls.append(agent.id)
            if delay:
                time.sleep(delay)
            return RenderOutcome(
                status="rendered", family=family, template_key=key,
                video_path=path, caption="Caption.",
                script_text="Caption.",
                judge={"score": 82, "passed": True, "reasons": []})

        return render

    def test_max_renders_per_tick_and_rotation_across_agents(self):
        agents = [self.make_agent(preferred=["mindsetvibrations"])[0]
                  for _ in range(3)]
        calls: list[int] = []
        renderer = self._fake_renderer(calls, delay=0.05)
        started = time.monotonic()
        result = self.run_queue(renderer=renderer, buffer_posts=2,
                                max_generation_slots=10, max_renders=1)
        elapsed = time.monotonic() - started
        print(f"[wave5 render] tick1: {elapsed:.2f}s renders="
              f"{result['renders_used']} deferred_renders="
              f"{result['deferred_renders']}")
        self.assertEqual(result["renders_used"], 1)
        self.assertEqual(result["created"], 1)
        self.assertEqual(result["motion_video_created"], 1)
        # The other 5 motion slots deferred before any reservation.
        self.assertEqual(result["deferred_renders"], 5)
        self.assertEqual(len(self.posts()), 1)
        self.assertFalse(any(p.post_status == "failed"
                             for p in self.posts()))
        # Next tick renders again — for a different agent (the first
        # now has a buffered post, the others are still empty).
        result2 = self.run_queue(renderer=renderer, buffer_posts=2,
                                 max_generation_slots=10, max_renders=1)
        self.assertEqual(result2["renders_used"], 1)
        self.assertEqual(len(calls), 2)
        self.assertNotEqual(calls[0], calls[1])
        self.assertEqual({p.agent_id for p in self.posts()},
                         {calls[0], calls[1]})
        self.assertEqual(len(agents), 3)

    def test_deadline_window_defers_renders_then_resumes(self):
        self.make_agent(preferred=["mindsetvibrations"])
        calls: list[int] = []
        renderer = self._fake_renderer(calls)
        # 10s of budget left < MIN_RENDER_WINDOW_S (45s): no render
        # starts, nothing is reserved or claimed, nothing crashes.
        result = self.run_queue(
            renderer=renderer, buffer_posts=2, max_generation_slots=10,
            deadline_monotonic=time.monotonic() + 10)
        self.assertEqual(result["renders_used"], 0)
        self.assertEqual(result["created"], 0)
        self.assertEqual(result["deferred_renders"], 2)
        self.assertEqual(calls, [])
        self.assertEqual(self.posts(), [])
        # Next tick with a real budget: the same queue resumes.
        result2 = self.run_queue(renderer=renderer, buffer_posts=2,
                                 max_generation_slots=10)
        self.assertEqual(result2["renders_used"], 1)
        self.assertEqual(result2["created"], 1)
        self.assertEqual(len(self.posts()), 1)


    def test_cron_tick_motion_and_video_share_one_render_budget(self):
        """Full cron tick: publish first, one render across families."""
        from backend.api.routes import cron
        from config.settings import settings

        self.make_agent(preferred=["mindsetvibrations"])   # motion
        self.make_agent(preferred=["zack-d-style"])        # video
        calls: list[int] = []
        renderer = self._fake_renderer(calls, delay=0.05)
        order: list[str] = []

        def publish():
            order.append("publish")
            return {"published": {"enqueued": 0}}

        def scheduler(**kwargs):
            order.append("scheduler")
            self.assertEqual(kwargs["max_renders"], 1)
            self.assertFalse(kwargs["publish_first"])
            ensured = self.run_queue(
                renderer=renderer, buffer_posts=2,
                max_generation_slots=kwargs["max_generation_slots"],
                deadline_monotonic=kwargs["deadline_monotonic"],
                max_renders=kwargs["max_renders"])
            return {"ok": True, "ensured": ensured}

        with patch.object(cron, "_publish_due_phase", side_effect=publish), \
             patch("backend.workers.tasks.scheduler_tick",
                   side_effect=scheduler), \
             patch("backend.workers.jobs.recover",
                   return_value={"ok": True}), \
             patch("backend.manual.carousel_cleanup."
                   "cleanup_orphan_carousel_drafts_tick",
                   return_value={"ok": True}), \
             patch.object(settings, "cron_tick_budget_s", 240), \
             patch.object(settings, "cron_tick_max_generation_slots", 2), \
             patch.object(settings, "orchestrator_enabled", False):
            results = cron._run_tick_work()
        print(f"[wave5 cron] order={order} renders_used="
              f"{results['renders_used']} slots_used="
              f"{results['generation_slots_used']}")
        self.assertEqual(order[0], "publish")       # due posts first
        self.assertIn("scheduler", order)
        self.assertEqual(results["renders_used"], 1)  # motion+video cap
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(self.posts()), 1)
        ensured = results["scheduler"]["ensured"]
        self.assertGreaterEqual(ensured["deferred_renders"], 1)


class ABAutoApplyTests(Wave5Base):
    def _test_with_results(self, agent, *, kind="caption_template",
                           a="bold_pop", b="karaoke_fill",
                           samples=3, rate_a=0.10, rate_b=0.05):
        from backend.models.ab_test import ABTest, ABTestResult

        test = ABTest(agent_id=agent.id, niche="fitness", kind=kind,
                      template_a=a, template_b=b)
        self.db.add(test)
        self.db.flush()
        for _ in range(samples):
            self.db.add(ABTestResult(
                ab_test_id=test.id, template_key=a, impressions=1000,
                engagement_rate=rate_a, engagement_points=50))
            self.db.add(ABTestResult(
                ab_test_id=test.id, template_key=b, impressions=1000,
                engagement_rate=rate_b, engagement_points=25))
        self.db.commit()
        return test

    def _audit_rows(self, agent_id):
        from backend.models.agent_action_log import AgentActionLog

        return (self.db.query(AgentActionLog)
                .filter(AgentActionLog.agent_id == agent_id,
                        AgentActionLog.action_type == "ab_winner_applied")
                .all())

    def test_opted_in_winner_applies_with_audit_and_is_idempotent(self):
        from backend.wave5_features import apply_ab_winner

        agent, _ = self.make_agent(guardrails={"ab_auto_apply": True})
        test = self._test_with_results(agent)
        result = apply_ab_winner(self.db, test.id)
        self.assertTrue(result["applied"], result)
        self.assertEqual(result["winner"], "bold_pop")
        self.db.refresh(agent)
        self.assertEqual(agent.guardrails["caption_template_key"],
                         "bold_pop")
        rows = self._audit_rows(agent.id)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].detail["winner"], "bold_pop")
        self.assertEqual(rows[0].detail["loser"], "karaoke_fill")
        # The applied caption setting is actually consumed.
        from backend.captions.models import CaptionStyle

        self.assertEqual(
            CaptionStyle.for_agent(self.db, agent).template_key, "bold_pop")
        # Second run: no-op, no second audit row.
        again = apply_ab_winner(self.db, test.id)
        self.assertFalse(again["applied"])
        self.assertEqual(again["reason"], "already_applied")
        self.assertEqual(len(self._audit_rows(agent.id)), 1)

    def test_default_off_and_opt_out_wins(self):
        from backend.wave5_features import (apply_ab_winner,
                                            apply_decided_ab_winners)
        from backend.orchestrator.ab_select import decide_ab_test

        agent, _ = self.make_agent()  # no opt-in: safe default
        test = self._test_with_results(agent)
        decide_ab_test(self.db, test.id)
        sweep = apply_decided_ab_winners(self.db, user_id=1)
        self.assertEqual(sweep["applied_test_ids"], [])
        self.assertEqual(sweep["skipped"].get("not_opted_in"), 1)
        self.db.refresh(agent)
        self.assertNotIn("caption_template_key", agent.guardrails or {})
        # Explicit user action applies without the opt-in.
        explicit = apply_ab_winner(self.db, test.id, require_opt_in=False)
        self.assertTrue(explicit["applied"], explicit)

        agent2, _ = self.make_agent(guardrails={
            "ab_auto_apply": True, "ab_auto_apply_opt_out": True})
        test2 = self._test_with_results(agent2)
        blocked = apply_ab_winner(self.db, test2.id)
        self.assertFalse(blocked["applied"])
        self.assertEqual(blocked["reason"], "not_opted_in")

    def test_thin_data_applies_nothing(self):
        from backend.wave5_features import apply_ab_winner

        agent, _ = self.make_agent(guardrails={"ab_auto_apply": True})
        test = self._test_with_results(agent, samples=2)
        result = apply_ab_winner(self.db, test.id)
        self.assertFalse(result["applied"])
        self.assertEqual(result["reason"], "insufficient_data")
        self.db.refresh(agent)
        self.assertNotIn("caption_template_key", agent.guardrails or {})
        self.assertEqual(self._audit_rows(agent.id), [])

    def test_template_and_carousel_winners_apply_to_settings(self):
        from backend.wave5_features import (agent_carousel_hook_formula,
                                            apply_ab_winner)

        agent, _ = self.make_agent(guardrails={"ab_auto_apply": True})
        agent.preferred_templates = ["quote_2_white_minimal_left",
                                     "quote_1_black_serif_big"]
        self.db.commit()
        test = self._test_with_results(
            agent, kind="template", a="quote_1_black_serif_big",
            b="quote_2_white_minimal_left")
        result = apply_ab_winner(self.db, test.id)
        self.assertTrue(result["applied"], result)
        self.db.refresh(agent)
        self.assertEqual(agent.preferred_templates[0],
                         "quote_1_black_serif_big")
        self.assertEqual(
            agent.quote_template_mix["quote_1_black_serif_big"], 1)
        self.assertEqual(
            agent.quote_template_mix["quote_2_white_minimal_left"], 0)

        agent2, _ = self.make_agent(guardrails={"ab_auto_apply": True})
        test2 = self._test_with_results(
            agent2, kind="carousel_cover", a="carousel_cover:contrarian",
            b="carousel_cover:numbered")
        result2 = apply_ab_winner(self.db, test2.id)
        self.assertTrue(result2["applied"], result2)
        self.db.refresh(agent2)
        self.assertEqual(agent_carousel_hook_formula(agent2), "contrarian")


class EvergreenRemixTests(Wave5Base):
    def _evergreen_post(self, agent, page, *, vary):
        post = Post(agent_id=agent.id, page_id=page.id,
                    content="Sunrise sourdough guide for beginners",
                    post_status="published",
                    published_time=NOW - timedelta(days=40),
                    evergreen=True, evergreen_cooldown_days=30,
                    evergreen_max_recycles=6, evergreen_vary_caption=vary)
        self.db.add(post)
        self.db.commit()
        return post

    def test_remix_formula_never_duplicates_and_rotates(self):
        from backend.wave5_features import remix_evergreen_content

        original = "Hello world, this is the post."
        seen = {original}
        for n in range(1, 5):
            remix = remix_evergreen_content(original, recycle_number=n,
                                            avoid=seen)
            self.assertNotIn(remix, seen)
            self.assertIn(original, remix)
            seen.add(remix)
        self.assertEqual(remix_evergreen_content("", recycle_number=1), "")

    def test_vary_on_ai_returning_original_still_remixes(self):
        from backend.evergreen import recycle_due_evergreen

        agent, pages = self.make_agent()
        source = self._evergreen_post(agent, pages[0], vary=True)
        with patch("backend.evergreen._varied_caption",
                   return_value=source.content):
            result = recycle_due_evergreen(self.db, user_id=1, now=NOW)
        self.assertEqual(len(result["created_post_ids"]), 1, result)
        variant = self.db.get(Post, result["created_post_ids"][0])
        self.assertNotEqual(variant.content, source.content)
        self.assertIn(source.content, variant.content)
        # Second recycle (variant published, cooldown passed) differs
        # from both the original and the first variant.
        variant.post_status = "published"
        self.db.commit()
        with patch("backend.evergreen._varied_caption",
                   return_value=source.content):
            result2 = recycle_due_evergreen(
                self.db, user_id=1, now=NOW + timedelta(days=31))
        self.assertEqual(len(result2["created_post_ids"]), 1, result2)
        variant2 = self.db.get(Post, result2["created_post_ids"][0])
        self.assertNotEqual(variant2.content, source.content)
        self.assertNotEqual(variant2.content, variant.content)

    def test_vary_off_reuses_original_verbatim(self):
        from backend.evergreen import recycle_due_evergreen

        agent, pages = self.make_agent()
        source = self._evergreen_post(agent, pages[0], vary=False)
        result = recycle_due_evergreen(self.db, user_id=1, now=NOW)
        variant = self.db.get(Post, result["created_post_ids"][0])
        self.assertEqual(variant.content, source.content)


class TopicTrendTests(Wave5Base):
    def _topic(self, agent, title, *, source_id, age_hours):
        topic = Topic(agent_id=agent.id, source_id=source_id, title=title,
                      status="new",
                      published_at=NOW - timedelta(hours=age_hours),
                      created_at=NOW - timedelta(hours=age_hours))
        self.db.add(topic)
        return topic

    def test_clusters_recency_and_source_diversity(self):
        from backend.wave5_features import topic_trends

        agent, _ = self.make_agent()
        # Multi-source story (3 feeds, same age).
        self._topic(agent, "Solar eclipse viewing party announced",
                    source_id=1, age_hours=2)
        self._topic(agent, "Solar eclipse viewing guide for families",
                    source_id=2, age_hours=2)
        self._topic(agent, "Solar eclipse viewing party tickets open",
                    source_id=3, age_hours=2)
        # Single-source repetition (1 feed, same age/count).
        self._topic(agent, "Harbor ferry schedule changes Monday",
                    source_id=9, age_hours=2)
        self._topic(agent, "Harbor ferry schedule changes Tuesday",
                    source_id=9, age_hours=2)
        self._topic(agent, "Harbor ferry schedule changes Wednesday",
                    source_id=9, age_hours=2)
        # Old topic outside the window: excluded, counted.
        self._topic(agent, "Solar eclipse viewing party archive",
                    source_id=1, age_hours=24 * 30)
        self.db.commit()

        result = topic_trends(self.db, agent_id=agent.id, now=NOW)
        self.assertEqual(result["topics_excluded_old"], 1)
        self.assertEqual(len(result["clusters"]), 2, result)
        top, second = result["clusters"]
        # Source diversity wins: the 3-feed story outranks 1 feed x3.
        self.assertIn("solar", top["keywords"])
        self.assertEqual(top["source_count"], 3)
        self.assertEqual(top["topic_count"], 3)
        self.assertEqual(second["source_count"], 1)
        self.assertGreater(top["trend_score"], second["trend_score"])
        print(f"[wave5 trends] multi-source score={top['trend_score']} "
              f"single-source score={second['trend_score']}")

    def test_trends_endpoint_and_unknown_agent(self):
        from fastapi import HTTPException

        from backend.api.routes.topics import topic_trends_endpoint

        agent, _ = self.make_agent()
        self._topic(agent, "Solar eclipse viewing party announced",
                    source_id=1, age_hours=1)
        self._topic(agent, "Solar eclipse viewing guide published",
                    source_id=2, age_hours=1)
        self.db.commit()
        result = topic_trends_endpoint(agent.id, db=self.db)
        self.assertEqual(len(result["clusters"]), 1)
        with self.assertRaises(HTTPException):
            topic_trends_endpoint(999999, db=self.db)


class PagePostingTimeTests(Wave5Base):
    def _measured(self, agent, page, *, when, points):
        from backend.models.analytics import Analytics

        post = Post(agent_id=agent.id, page_id=page.id, content="hello",
                    post_status="published", published_time=when,
                    engagement_points=points)
        self.db.add(post)
        self.db.flush()
        self.db.add(Analytics(post_id=post.id, likes=points, comments=0,
                              shares=0, impressions=1000,
                              engagement_rate=0.05,
                              engagement_points=points,
                              timestamp=NOW))
        self.db.commit()
        return post

    def test_learned_hours_per_page_and_no_leakage(self):
        from backend.wave5_features import page_posting_time_learning

        agent, pages = self.make_agent(pages=2)
        # 14:00 UTC = 09:00 New York strong x3; 20:00 UTC weak x6.
        for week in range(3):
            self._measured(agent, pages[0],
                           when=datetime(2026, 11, 3, 14, tzinfo=UTC)
                           + timedelta(weeks=week), points=100)
        for i in range(6):
            self._measured(agent, pages[0],
                           when=datetime(2026, 11, 4 + i, 20, tzinfo=UTC),
                           points=5)
        result = page_posting_time_learning(
            self.db, user_id=1, page_id=pages[0].id,
            timezone_name="America/New_York")
        self.assertTrue(result["sufficient"], result)
        self.assertEqual(result["best_hours"][0], 9)
        self.assertEqual(result["posts_analyzed"], 9)
        # The other Page has no measured posts: honest insufficiency,
        # no leakage from its sibling Page.
        other = page_posting_time_learning(
            self.db, user_id=1, page_id=pages[1].id,
            timezone_name="America/New_York")
        self.assertFalse(other["sufficient"])
        self.assertEqual(other["posts_analyzed"], 0)
        self.assertEqual(other["best_hours"], [])

    def test_insufficient_data_is_honest(self):
        from backend.wave5_features import page_posting_time_learning

        agent, pages = self.make_agent()
        for i in range(3):
            self._measured(agent, pages[0],
                           when=datetime(2026, 11, 3 + i, 14, tzinfo=UTC),
                           points=100)
        result = page_posting_time_learning(
            self.db, user_id=1, page_id=pages[0].id, timezone_name="UTC")
        self.assertFalse(result["sufficient"])
        self.assertIn("at least 8", result["reason"])
        self.assertEqual(result["best_hours"], [])

    def test_shrinkage_beats_one_lucky_hour(self):
        from backend.wave5_features import page_posting_time_learning

        agent, pages = self.make_agent()
        # Hour 10: 2 posts averaging 54 (raw winner).
        for i in range(2):
            self._measured(agent, pages[0],
                           when=datetime(2026, 11, 3 + i, 10, tzinfo=UTC),
                           points=54)
        # Hour 18: 6 posts averaging 50 (repeatedly proven).
        for i in range(6):
            self._measured(agent, pages[0],
                           when=datetime(2026, 11, 3 + i, 18, tzinfo=UTC),
                           points=50)
        # Filler weak hour so the Page mean is realistic.
        for i in range(4):
            self._measured(agent, pages[0],
                           when=datetime(2026, 11, 3 + i, 3, tzinfo=UTC),
                           points=10)
        result = page_posting_time_learning(
            self.db, user_id=1, page_id=pages[0].id, timezone_name="UTC")
        self.assertTrue(result["sufficient"], result)
        by_hour = {row["hour"]: row for row in result["by_hour"]}
        self.assertGreater(by_hour[10]["avg_engagement_points"],
                           by_hour[18]["avg_engagement_points"])
        # ...but the shrunk ranking crowns the proven hour.
        self.assertEqual(result["best_hours"][0], 18)

    def test_endpoint_owner_scoped(self):
        from fastapi import HTTPException

        from backend.api.routes.scheduler import page_posting_time

        agent, pages = self.make_agent()
        request = SimpleNamespace(headers={})
        with patch("backend.api.routes.scheduler.require_user",
                   return_value=SimpleNamespace(id=1)):
            result = page_posting_time(request, page_id=pages[0].id,
                                       timezone_name="UTC", db=self.db)
            self.assertFalse(result["sufficient"])
            with self.assertRaises(HTTPException):
                page_posting_time(request, page_id=999999,
                                  timezone_name="UTC", db=self.db)


if __name__ == "__main__":
    unittest.main()
