"""Wave 85: motion/render quota exhaustion joins owner deferral.

Wave 83 residual: a daily-quota 429 from the text-generation path
marked the owner exhausted for the tick, so their remaining slots
deferred without burning the shared generation cap. The same 429
raised inside ``render_slot`` (motion script text quota, render
image quota, gateway art) was swallowed into a plain
``render_failed`` outcome: the owner's other slots kept retrying
the doomed reserve, and the refused render still consumed the
per-tick render cap, deferring other owners' renders too.

Semantics pinned here:
- Detection is strict: only the authored daily-quota 429 (text or
  image) counts. Provider-key quota and the generation-concurrency
  "busy" 429 never mark an owner exhausted.
- Text quota exhausted -> every remaining slot of that owner
  defers (every slot needs text first). Image quota exhausted ->
  motion/render slots defer, text slots still proceed.
- A quota-refused render does not consume the render cap, so
  another owner can still render in the same tick; deferred slots
  consume no generation cap. Other owners are unaffected.
- The attempted slot fails honestly with the quota/reset reason,
  its topic is released, and the next tick (next quota day)
  retries normally -- the exhausted set is per-tick only.
"""
from __future__ import annotations

import os
import tempfile
import unittest
from collections import Counter
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import backend.models  # noqa: F401
from backend.models.agent import Agent
from backend.models.agent_action_log import AgentActionLog
from backend.models.base import Base
from backend.models.page import Page
from backend.models.post import Post
from backend.models.topic import Topic
from backend.models.user import User

UTC = timezone.utc
TEXT_QUOTA = ("Daily text generation quota exhausted (5/5 used). "
              "It resets at midnight UTC — try again after that, or "
              "ask an admin to raise the limit.")
IMAGE_QUOTA = ("Daily image generation quota exhausted (25/25 used). "
               "It resets at midnight UTC — try again after that, or "
               "ask an admin to raise the limit.")


def _fake_video_file():
    fd, path = tempfile.mkstemp(suffix=".mp4")
    os.write(fd, b"fake-mp4-bytes")
    os.close(fd)
    return path


class QuotaKindDetectionTests(unittest.TestCase):
    def test_daily_quota_kinds_detected(self):
        from backend.security.quotas import daily_quota_exhausted_kind

        self.assertEqual(
            daily_quota_exhausted_kind(HTTPException(429, TEXT_QUOTA)),
            "text")
        self.assertEqual(
            daily_quota_exhausted_kind(HTTPException(429, IMAGE_QUOTA)),
            "image")

    def test_wrapped_quota_detected_through_chain(self):
        from backend.security.quotas import daily_quota_exhausted_kind

        try:
            try:
                raise HTTPException(429, IMAGE_QUOTA)
            except HTTPException as exc:
                raise RuntimeError(
                    "image request failed (429: Daily image generation "
                    "quota exhausted)") from exc
        except RuntimeError as wrapped:
            self.assertEqual(daily_quota_exhausted_kind(wrapped), "image")

    def test_non_daily_429s_never_mark_owner(self):
        from backend.security.quotas import daily_quota_exhausted_kind

        busy = HTTPException(
            429, "Generation is busy; wait for your current operations "
                 "to finish, then try again.")
        provider = HTTPException(
            429, "Groq has no quota left for this key. Check its "
                 "billing/limits.")
        self.assertIsNone(daily_quota_exhausted_kind(busy))
        self.assertIsNone(daily_quota_exhausted_kind(provider))
        self.assertIsNone(daily_quota_exhausted_kind(
            HTTPException(403, TEXT_QUOTA)))
        self.assertIsNone(daily_quota_exhausted_kind(
            RuntimeError("Daily image generation quota exhausted")))
        self.assertIsNone(daily_quota_exhausted_kind(None))


class _Harness(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.factory = sessionmaker(bind=self.engine,
                                    expire_on_commit=False)
        self.db = self.factory()
        self._n = 0
        self.slots = [datetime.now(UTC) + timedelta(hours=h)
                      for h in (1, 2, 3, 4, 5)]
        self.topic_calls: Counter = Counter()
        self.released: list[int] = []
        self.gen_calls: Counter = Counter()
        self.media_calls: Counter = Counter()
        self.media_side_effect = None

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def make_agent(self, name, *, user=None, preferred=None, mix=None,
                   daily_image_limit=25):
        self._n += 1
        if user is None:
            user = User(email=f"{name}@w85.local", password="x" * 12,
                        timezone="UTC",
                        daily_image_limit=daily_image_limit)
            self.db.add(user)
            self.db.flush()
        page = Page(user_id=user.id, platform="facebook",
                    page_id=f"fb-{name}-{self._n}", page_name=name,
                    access_token="tok")
        self.db.add(page)
        self.db.flush()
        agent = Agent(user_id=user.id, page_id=page.id, name=name,
                      status="active", guardrails={},
                      content_mix=mix or {"text": 100},
                      preferred_templates=preferred or [],
                      posting_schedule={"type": "custom",
                                        "timezone": "UTC",
                                        "times": ["09:00"]})
        self.db.add(agent)
        self.db.flush()
        self.db.add_all([Topic(agent_id=agent.id,
                               title=f"T{agent.id}-{i}", status="new")
                         for i in range(8)])
        self.db.commit()
        return user, page, agent

    def _bundle(self, db, agent_id, batch_limit=20, max_selected=4):
        self.topic_calls[agent_id] += 1
        topic = SimpleNamespace(
            id=agent_id * 1000 + self.topic_calls[agent_id],
            title=f"topic {agent_id}")
        return SimpleNamespace(selected=[topic],
                               bundle_text=topic.title,
                               claimed_selected_ids=[topic.id])

    def run_ensure(self, *, renderer=None, buffer_posts=3, **kwargs):
        from backend.orchestrator import motion_video
        from backend.workers import tasks

        def generate(agent, req):
            self.gen_calls[agent.id] += 1
            return SimpleNamespace(output={
                "hook": "Hook", "body": "Body text here",
                "story_text": "Story words here", "hashtags": []})

        gen = MagicMock()
        gen.generate.side_effect = generate
        media = MagicMock()

        def media_generate(req):
            self.media_calls[req.agent_id] += 1
            if self.media_side_effect is not None:
                return self.media_side_effect(req)
            return SimpleNamespace(url="/media-files/story.png")

        media.generate.side_effect = media_generate
        with patch.object(tasks, "SessionLocal", self.factory), \
                patch.object(tasks, "ContentGenerationEngine",
                             return_value=gen), \
                patch.object(tasks, "MediaGenerationEngine",
                             return_value=media), \
                patch.object(tasks, "compute_next_slots",
                             return_value=self.slots), \
                patch("backend.topics.service.claim_and_bundle_latest",
                      side_effect=self._bundle), \
                patch("backend.topics.service.mark_topics_used",
                      return_value=1), \
                patch("backend.topics.service.release_topics",
                      side_effect=lambda db, topic_ids, status="new":
                      self.released.extend(topic_ids) or 0), \
                patch.object(motion_video, "approval_required",
                             return_value=False), \
                patch("backend.media_engine.storage.get_media_storage",
                       return_value=SimpleNamespace(
                           put_bytes=lambda *, key, data, content_type:
                           f"/media-files/{key}")):
            return tasks.ensure_scheduled_queue(
                buffer_posts=buffer_posts,
                motion_video_renderer=renderer, **kwargs)

    def posts(self, agent_id=None):
        self.db.expire_all()
        q = self.db.query(Post)
        if agent_id is not None:
            q = q.filter(Post.agent_id == agent_id)
        return q.order_by(Post.id).all()

    def rendered(self, family, key):
        from backend.orchestrator.motion_video import RenderOutcome

        return RenderOutcome(
            status="rendered", family=family, template_key=key,
            video_path=_fake_video_file(),
            caption="Discipline beats motivation. Start today.",
            script_text="Discipline beats motivation. Start today.",
            judge={"score": 82, "passed": True, "reasons": []})


class RenderSlotQuotaOutcomeTests(_Harness):
    def test_render_slot_surfaces_quota_kind_and_reason(self):
        from backend.orchestrator.motion_video import render_slot

        _user, _page, agent = self.make_agent("slot-a")

        def boom(agent_, topic, family, key, db):
            raise HTTPException(429, IMAGE_QUOTA)

        outcome = render_slot(db=self.db, agent=agent, topic="T",
                              family="motion", template_key="x",
                              renderer=boom)
        self.assertEqual(outcome.status, "render_failed")
        self.assertEqual(outcome.quota_kind, "image")
        self.assertIn("Daily image generation quota exhausted",
                      outcome.error)
        self.assertIn("resets at midnight", outcome.error)
        logs = self.db.query(AgentActionLog).all()
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0].detail.get("quota_kind"), "image")

    def test_render_slot_non_quota_failure_has_no_quota_kind(self):
        from backend.orchestrator.motion_video import render_slot

        _user, _page, agent = self.make_agent("slot-b")

        def busy(agent_, topic, family, key, db):
            raise HTTPException(429, "Generation is busy; wait.")

        outcome = render_slot(db=self.db, agent=agent, topic="T",
                              family="motion", template_key="x",
                              renderer=busy)
        self.assertEqual(outcome.status, "render_failed")
        self.assertIsNone(outcome.quota_kind)


class EnsureMotionQuotaTests(_Harness):
    def test_image_quota_defers_motion_not_text_and_frees_render_cap(self):
        user_a, _p, a_motion = self.make_agent(
            "img-a-motion", preferred=["mindsetvibrations"])
        _u, _p, b_motion = self.make_agent(
            "img-b-motion", preferred=["mindsetvibrations"])
        _u, _p, a_text = self.make_agent("img-a-text", user=user_a)
        render_calls: Counter = Counter()

        def renderer(agent, topic, family, key, db):
            render_calls[agent.id] += 1
            if agent.id == a_motion.id:
                raise HTTPException(429, IMAGE_QUOTA)
            return self.rendered(family, key)

        result = self.run_ensure(renderer=renderer, buffer_posts=3)
        # A attempted once; its other motion slots deferred on quota
        # without another doomed reserve. The refused render did not
        # consume the render cap, so B rendered in the same tick.
        self.assertEqual(render_calls[a_motion.id], 1, result)
        self.assertEqual(render_calls[b_motion.id], 1, result)
        self.assertEqual(result["motion_video_created"], 1, result)
        self.assertEqual(result["quota_deferred_slots"], 2, result)
        # Image exhaustion does not block A's text slots.
        a_text_posts = [p for p in self.posts(a_text.id)
                        if p.post_status == "scheduled"]
        self.assertEqual(len(a_text_posts), 3, result)
        # Attempted A slot: honest failed row with the reset reason,
        # topic released; no reservation rows for deferred slots.
        a_posts = self.posts(a_motion.id)
        self.assertEqual(len(a_posts), 1)
        self.assertEqual(a_posts[0].post_status, "failed")
        self.assertIn("Daily image generation quota exhausted",
                      a_posts[0].error_message)
        self.assertIn(a_motion.id * 1000 + 1, self.released)
        # Deferred slots burned no generation cap: only attempted /
        # created slots count (A-motion 1 + B-motion 1 + A-text 3).
        self.assertEqual(result["generation_slots_used"], 5, result)
        self.assertEqual(result["renders_used"], 1, result)

    def test_text_quota_in_motion_defers_all_owner_slots(self):
        user_a, _p, a_motion = self.make_agent(
            "txt-a-motion", preferred=["mindsetvibrations"])
        _u, _p, b_motion = self.make_agent(
            "txt-b-motion", preferred=["mindsetvibrations"])
        _u, _p, a_text = self.make_agent("txt-a-text", user=user_a)
        render_calls: Counter = Counter()

        def renderer(agent, topic, family, key, db):
            render_calls[agent.id] += 1
            if agent.id == a_motion.id:
                # Motion script generation hits the text quota.
                raise HTTPException(429, TEXT_QUOTA)
            return self.rendered(family, key)

        result = self.run_ensure(renderer=renderer, buffer_posts=3,
                                 max_generation_slots=2)
        # Cap 2: A-motion attempt + B-motion create. A's text slots
        # defer on quota (never attempted, no cap burn) instead of
        # each retrying the doomed text reserve.
        self.assertEqual(render_calls[a_motion.id], 1, result)
        self.assertEqual(render_calls[b_motion.id], 1, result)
        self.assertEqual(self.gen_calls[a_text.id], 0, result)
        self.assertEqual(self.posts(a_text.id), [])
        self.assertGreaterEqual(result["quota_deferred_slots"], 1,
                                result)
        self.assertEqual(result["created"], 1, result)
        self.assertLessEqual(result["generation_slots_used"], 2)

    def test_non_quota_render_failure_marks_nothing(self):
        user_a, _p, a_motion = self.make_agent(
            "fail-a-motion", preferred=["mindsetvibrations"])
        _u, _p, b_motion = self.make_agent(
            "fail-b-motion", preferred=["mindsetvibrations"])
        _u, _p, a_text = self.make_agent("fail-a-text", user=user_a)
        render_calls: Counter = Counter()

        def renderer(agent, topic, family, key, db):
            render_calls[agent.id] += 1
            if agent.id == a_motion.id:
                raise HTTPException(
                    429, "Groq has no quota left for this key.")
            return self.rendered(family, key)

        result = self.run_ensure(renderer=renderer, buffer_posts=2)
        # Provider-key quota is not the owner's daily quota: no
        # owner deferral, the failed render keeps the render cap
        # (B's render defers to a later tick, as before), and A's
        # text slots proceed.
        self.assertEqual(result["quota_deferred_slots"], 0, result)
        self.assertEqual(render_calls[b_motion.id], 0, result)
        self.assertEqual(result["renders_used"], 1, result)
        self.assertEqual(
            len([p for p in self.posts(a_text.id)
                 if p.post_status == "scheduled"]), 2, result)

    def test_story_render_quota_defers_owner_motion_slots(self):
        # Media-render quota (story image) marks image exhaustion
        # too: the owner's motion slots then defer on quota instead
        # of retrying, while another owner still renders.
        user_a, _p, a_story = self.make_agent(
            "story-a", mix={"story": 100})
        _u, _p, a_motion = self.make_agent(
            "story-a-motion", user=user_a,
            preferred=["mindsetvibrations"])
        _u, _p, b_motion = self.make_agent(
            "story-b-motion", preferred=["mindsetvibrations"])

        def media(req):
            raise HTTPException(429, IMAGE_QUOTA)

        self.media_side_effect = media
        render_calls: Counter = Counter()

        def renderer(agent, topic, family, key, db):
            render_calls[agent.id] += 1
            return self.rendered(family, key)

        result = self.run_ensure(renderer=renderer, buffer_posts=2)
        self.assertEqual(render_calls[a_motion.id], 0, result)
        self.assertEqual(render_calls[b_motion.id], 1, result)
        self.assertGreaterEqual(result["quota_deferred_slots"], 1,
                                result)
        story_posts = self.posts(a_story.id)
        self.assertTrue(story_posts)
        self.assertIn("Daily image generation quota exhausted",
                      story_posts[0].error_message or "")

    def test_real_reserve_quota_then_resumes_when_quota_available(self):
        # End-to-end through the real reserve: image limit 0 makes
        # _reserve_render_quota raise the real daily-quota 429;
        # once quota is available again (next quota day / raised
        # limit) the very next tick renders -- nothing is latched.
        user_a, _p, a_motion = self.make_agent(
            "real-a-motion", preferred=["mindsetvibrations"],
            daily_image_limit=0)
        from backend.orchestrator import motion_video

        def renderer(agent, topic, family, key, db):
            motion_video._reserve_render_quota(agent)
            return self.rendered(family, key)

        with patch("backend.db.session.SessionLocal", self.factory):
            first = self.run_ensure(renderer=renderer, buffer_posts=2)
            self.assertEqual(first["created"], 0, first)
            self.assertEqual(first["quota_deferred_slots"], 1, first)
            self.assertEqual(first["render_failures"], 1, first)

            user = self.db.get(User, user_a.id)
            user.daily_image_limit = 25
            self.db.commit()
            second = self.run_ensure(renderer=renderer, buffer_posts=1)
        self.assertEqual(second["created"], 1, second)
        self.assertEqual(second["quota_deferred_slots"], 0, second)
        from backend.models.operations import GenerationUsage

        usage = self.db.query(GenerationUsage).filter_by(
            user_id=user_a.id, kind="image").all()
        self.assertEqual([u.count for u in usage], [1])


if __name__ == "__main__":
    unittest.main()
