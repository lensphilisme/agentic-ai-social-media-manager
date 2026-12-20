"""Autonomous motion/video execution (god-level wave item 1).

Motion/video templates selected in the picker must execute on their
own through the scheduler: render -> self-judge -> approval gate ->
queue -> publish-due. These tests run the whole wire with a fake
renderer (no HyperFrames/TTS/LLM) plus unit tests for the default
renderer's quota/judge behaviour and the fresh-script motion build.
"""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


_FAKE_VIDEO = None


def _fake_video_file():
    global _FAKE_VIDEO
    if _FAKE_VIDEO is None:
        import tempfile, os
        fd, _FAKE_VIDEO = tempfile.mkstemp(suffix=".mp4")
        os.write(fd, b"fake-mp4-bytes")
        os.close(fd)
    return _FAKE_VIDEO


def _outcome(status="rendered", family="motion", key="mindsetvibrations", **kw):
    from backend.orchestrator.motion_video import RenderOutcome

    defaults = dict(
        status=status, family=family, template_key=key,
        video_path=_fake_video_file() if status == "rendered" else None,
        caption="Discipline beats motivation. Start today.",
        script_text="Discipline beats motivation. Start today.",
        judge={"score": 82, "passed": status == "rendered", "reasons": []},
        error=None if status == "rendered" else "held by test",
    )
    defaults.update(kw)
    return RenderOutcome(**defaults)


class _Harness:
    """In-memory DB + scheduler with faked topics/slots/approval."""

    def __init__(self, test, *, preferred, guardrails=None, approval=False):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        import backend.models  # noqa: F401
        from backend.models.agent import Agent
        from backend.models.base import Base
        from backend.models.page import Page
        from backend.models.topic import Topic
        from backend.models.user import User

        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        db = self.factory()
        user = User(email="mv@local", password="x" * 12)
        db.add(user)
        db.flush()
        page = Page(user_id=user.id, platform="facebook", page_id="fb-mv",
                    page_name="MV", access_token="tok")
        db.add(page)
        db.flush()
        agent = Agent(
            user_id=user.id, page_id=page.id, name="MV", status="active",
            content_mix={"text": 100}, preferred_templates=preferred,
            guardrails=guardrails or {},
        )
        db.add(agent)
        db.flush()
        self.topics = [Topic(agent_id=agent.id, title=f"Topic {i}",
                             status="new") for i in range(6)]
        db.add_all(self.topics)
        db.commit()
        self.agent_id = agent.id
        self.page_id = page.id
        db.close()
        test.addCleanup(self.engine.dispose)

        self.slots = [datetime.now(timezone.utc) + timedelta(hours=h)
                      for h in (1, 2, 3, 4, 5)]
        self.claim_calls = {"n": 0}
        self.marked = []
        self.released = []
        self.approval = approval
        self.stored = []

    def _bundle(self, db, agent_id, batch_limit=20, max_selected=4):
        topic = self.topics[self.claim_calls["n"]]
        self.claim_calls["n"] += 1
        return SimpleNamespace(selected=[topic], bundle_text=topic.title,
                               claimed_selected_ids=[topic.id])

    def run(self, *, renderer=None, buffer_posts=3, **kwargs):
        from backend.orchestrator import motion_video
        from backend.workers import tasks

        gen = MagicMock()
        gen.generate.return_value = SimpleNamespace(
            output={"hook": "H", "body": "B", "hashtags": []})
        with patch.object(tasks, "SessionLocal", self.factory), \
             patch.object(tasks, "ContentGenerationEngine", return_value=gen), \
             patch.object(tasks, "MediaGenerationEngine"), \
             patch.object(tasks, "compute_next_slots",
                          return_value=self.slots), \
             patch("backend.topics.service.claim_and_bundle_latest",
                   side_effect=self._bundle), \
             patch("backend.topics.service.mark_topics_used",
                   side_effect=lambda db, topic_ids: self.marked.extend(topic_ids) or 1), \
             patch("backend.topics.service.release_topics",
                   side_effect=lambda db, topic_ids, status="new": self.released.extend(topic_ids) or 0), \
             patch.object(motion_video, "approval_required",
                          return_value=self.approval), \
             patch("backend.media_engine.storage.get_media_storage",
                   return_value=SimpleNamespace(
                       put_bytes=lambda *, key, data, content_type:
                           self.stored.append((key, data, content_type))
                           or f"/media-files/{key}")):
            return tasks.ensure_scheduled_queue(
                agent_id=self.agent_id, buffer_posts=buffer_posts,
                motion_video_renderer=renderer, **kwargs)

    def posts(self):
        from backend.models.post import Post

        with self.factory() as db:
            return db.query(Post).order_by(Post.id).all()

    def action_types(self):
        from backend.models.agent_action_log import AgentActionLog

        with self.factory() as db:
            return [r.action_type for r in db.query(AgentActionLog).all()]


class AutonomousMotionVideoTests(unittest.TestCase):
    def test_motion_only_agent_renders_once_per_tick_and_queues(self):
        h = _Harness(self, preferred=["mindsetvibrations"])
        calls = []

        def fake(agent, topic, family, key, db):
            calls.append((family, key, topic))
            return _outcome()

        result = h.run(renderer=fake, buffer_posts=3)
        self.assertEqual(result["created"], 1, result)
        self.assertEqual(result["motion_video_created"], 1)
        self.assertEqual(result["renders_used"], 1)
        # Render cap: the other two motion slots defer to later ticks,
        # before any reservation/topic claim.
        self.assertEqual(result["deferred_renders"], 2)
        self.assertEqual(result["deferred_slots"], 2)
        self.assertEqual(calls, [("motion", "mindsetvibrations", "Topic 0")])
        posts = h.posts()
        self.assertEqual(len(posts), 1)
        post = posts[0]
        self.assertEqual(post.post_status, "scheduled")
        self.assertTrue(post.approved)
        self.assertEqual(post.content_type, "video")
        self.assertEqual(post.template_key, "mindsetvibrations")
        # Durable ingest: the queued post carries the stored
        # /media-files/ URL under the agent prefix, never the
        # renderer's ephemeral disk path.
        self.assertTrue(post.media_url.startswith(
            f"/media-files/agent_{h.agent_id}/motion_video/"), post.media_url)
        self.assertEqual(post.media_urls, [post.media_url])
        self.assertEqual(h.stored[0][1], b"fake-mp4-bytes")
        self.assertEqual(post.content_json["kind"], "motion_video")
        self.assertEqual(post.content_json["judge_score"], 82)
        self.assertEqual(h.marked, [h.topics[0].id])

    def test_approval_on_waits_as_draft_and_counts_toward_buffer(self):
        h = _Harness(self, preferred=["mindsetvibrations"], approval=True)
        calls = []
        result = h.run(
            renderer=lambda *a: calls.append(a) or _outcome(),
            buffer_posts=1)
        self.assertEqual(result["created"], 1, result)
        post = h.posts()[0]
        self.assertEqual(post.post_status, "draft")
        self.assertFalse(post.approved)
        self.assertIsNotNone(post.scheduled_time)
        # Next tick: the waiting draft fills the buffer — no new render
        # piles up behind the approval gate.
        result2 = h.run(
            renderer=lambda *a: calls.append(a) or _outcome(),
            buffer_posts=1)
        self.assertEqual(result2["created"], 0, result2)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(h.posts()), 1)

    def test_render_failure_leaves_no_draft_or_queue_entry(self):
        h = _Harness(self, preferred=["mindsetvibrations"])

        def boom(agent, topic, family, key, db):
            raise RuntimeError("HyperFrames exploded")

        result = h.run(renderer=boom, buffer_posts=1)
        self.assertEqual(result["created"], 0, result)
        self.assertEqual(result["render_failures"], 1)
        posts = h.posts()
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0].post_status, "failed")
        self.assertIn("HyperFrames exploded", posts[0].error_message)
        self.assertFalse(any(
            p.post_status in ("draft", "queued", "scheduled") for p in posts))
        self.assertEqual(h.released, [h.topics[0].id])
        self.assertIn("motion_video_render_failed", h.action_types())

    def test_judge_failure_is_never_queued(self):
        h = _Harness(self, preferred=["mindsetvibrations"])
        result = h.run(
            renderer=lambda *a: _outcome(
                status="judge_failed",
                error="Script failed the self-judge gate — not queued."),
            buffer_posts=1)
        self.assertEqual(result["created"], 0, result)
        self.assertEqual(result["judge_held"], 1)
        posts = h.posts()
        self.assertEqual([p.post_status for p in posts], ["failed"])
        self.assertIn("self-judge", posts[0].error_message)
        self.assertIn("motion_video_judge_held", h.action_types())
        self.assertEqual(h.released, [h.topics[0].id])

    def test_deadline_window_defers_render_without_reservation(self):
        import time

        h = _Harness(self, preferred=["mindsetvibrations"])
        calls = []
        result = h.run(
            renderer=lambda *a: calls.append(a) or _outcome(),
            buffer_posts=2,
            deadline_monotonic=time.monotonic() + 10)
        self.assertEqual(result["created"], 0, result)
        self.assertEqual(result["deferred_renders"], 2)
        self.assertEqual(calls, [])
        self.assertEqual(h.posts(), [])  # nothing reserved, nothing orphaned
        self.assertEqual(h.claim_calls["n"], 0)

    def test_video_template_executes_through_same_wire(self):
        h = _Harness(self, preferred=["zack-d-style"])
        seen = []

        def fake(agent, topic, family, key, db):
            seen.append((family, key))
            return _outcome(family="video", key=key)

        result = h.run(renderer=fake, buffer_posts=1)
        self.assertEqual(result["motion_video_created"], 1, result)
        self.assertEqual(seen, [("video", "zack-d-style")])
        post = h.posts()[0]
        self.assertEqual(post.post_status, "scheduled")
        self.assertTrue(post.approved)
        self.assertEqual(post.template_key, "zack-d-style")

    def test_no_motion_video_selection_keeps_existing_path(self):
        h = _Harness(self, preferred=["quote"])
        calls = []
        result = h.run(
            renderer=lambda *a: calls.append(a) or _outcome(),
            buffer_posts=1)
        self.assertEqual(result["created"], 1, result)
        self.assertEqual(result["renders_used"], 0)
        self.assertEqual(calls, [])
        self.assertEqual(h.posts()[0].content_type, "text_post")


class SelectionAndBudgetTests(unittest.TestCase):
    def test_rotation_share_and_determinism(self):
        from backend.orchestrator.motion_video import choose_template_for_slot

        base = dict(agent_id=1, page_id=2)
        for h in range(5):
            slot = f"2026-12-17T{h:02d}:00:00+00:00"
            self.assertEqual(
                choose_template_for_slot(["mindsetvibrations"],
                                         slot_iso=slot, **base),
                ("motion", "mindsetvibrations"))
        self.assertIsNone(choose_template_for_slot([], slot_iso="x", **base))
        self.assertIsNone(
            choose_template_for_slot(["quote", "story_9_16"],
                                     slot_iso="x", **base))
        picks = {
            choose_template_for_slot(
                ["quote", "mindsetvibrations"],
                slot_iso=f"2026-12-17T{h:02d}:00:00+00:00", **base)
            for h in range(24)
        }
        self.assertIn(("motion", "mindsetvibrations"), picks)
        self.assertIn(None, picks)

    def test_render_deferred_reason(self):
        from backend.orchestrator.motion_video import render_deferred_reason

        self.assertIsNone(render_deferred_reason(
            renders_used=0, deadline_monotonic=None))
        self.assertEqual(render_deferred_reason(
            renders_used=1, deadline_monotonic=None), "render_cap")
        self.assertEqual(render_deferred_reason(
            renders_used=0, deadline_monotonic=100.0, now_monotonic=90.0),
            "deadline_window")
        self.assertIsNone(render_deferred_reason(
            renders_used=0, deadline_monotonic=1000.0, now_monotonic=90.0))
        # The cron tick threads one render budget through its phases:
        # an exhausted budget (max_renders=0) defers every render.
        self.assertEqual(render_deferred_reason(
            renders_used=0, deadline_monotonic=None, max_renders=0),
            "render_cap")

    def test_exhausted_tick_render_budget_defers_slot(self):
        h = _Harness(self, preferred=["mindsetvibrations"])
        calls = []
        result = h.run(
            renderer=lambda *a: calls.append(a) or _outcome(),
            buffer_posts=1, max_renders=0)
        self.assertEqual(result["created"], 0, result)
        self.assertEqual(result["deferred_renders"], 1)
        self.assertEqual(calls, [])
        self.assertEqual(h.posts(), [])

    def test_template_catalog_families(self):
        from backend.template_catalog import template_family

        self.assertEqual(template_family("mindsetvibrations"), "motion")
        self.assertEqual(template_family("zack-d-style"), "video")
        self.assertIsNone(template_family("quote"))


class DefaultRendererTests(unittest.TestCase):
    def _agent(self):
        return SimpleNamespace(id=3, user_id=7, tone="bold",
                               writing_style="", guardrails={})

    def test_video_quota_charged_once_and_judge_held_not_queued(self):
        from backend.orchestrator.motion_video import default_renderer

        gen_result = {
            "video_path": "/tmp/v.mp4", "narration": "Script.",
            "script": {"caption": "Caption."},
            "judge": {"score": 90, "passed": True}, "publishable": True,
        }
        with patch("backend.security.quotas.reserve_generation") as reserve, \
             patch("backend.manual.video_service.generate_ai_video",
                   return_value=gen_result) as gen:
            outcome = default_renderer(
                self._agent(), "topic", "video", "zack-d-style", db=None)
        self.assertEqual(outcome.status, "rendered")
        reserve.assert_called_once_with(7, "image", 1)
        gen.assert_called_once()
        self.assertEqual(gen.call_args.kwargs["video_template"], "zack-d-style")
        self.assertIsNone(gen.call_args.kwargs["page_id"])

        gen_result["publishable"] = False
        gen_result["judge"] = {"score": 40, "passed": False}
        with patch("backend.security.quotas.reserve_generation") as reserve, \
             patch("backend.manual.video_service.generate_ai_video",
                   return_value=gen_result):
            outcome = default_renderer(
                self._agent(), "topic", "video", "zack-d-style", db=None)
        self.assertEqual(outcome.status, "judge_failed")
        reserve.assert_called_once_with(7, "image", 1)

    def _motion_patches(self, judge):
        engine = MagicMock()
        engine.generate.return_value = SimpleNamespace(output={
            "hook": "Nobody is coming to save you.",
            "beats": ["Discipline is the bridge."],
            "call_to_action": "Start today.",
            "caption": "Start today.",
        })
        return (
            patch("backend.content_engine.engine.ContentGenerationEngine",
                  return_value=engine),
            patch("backend.orchestrator.judge.score_draft", return_value=judge),
            patch("backend.security.quotas.reserve_generation"),
            patch("backend.video_pipeline.motion_design.render_motion_script",
                  return_value={"video_path": "/tmp/m.mp4"}),
        )

    def test_motion_judge_fail_renders_nothing_and_charges_no_quota(self):
        from backend.orchestrator.motion_video import default_renderer

        p_engine, p_judge, p_reserve, p_render = self._motion_patches(
            {"score": 30, "passed": False, "reasons": ["weak hook"]})
        with p_engine, p_judge, p_reserve as reserve, p_render as render:
            outcome = default_renderer(
                self._agent(), "discipline", "motion",
                "mindsetvibrations", db=None)
        self.assertEqual(outcome.status, "judge_failed")
        reserve.assert_not_called()
        render.assert_not_called()

    def test_motion_judge_pass_renders_fresh_script_quota_once(self):
        from backend.orchestrator.motion_video import default_renderer

        p_engine, p_judge, p_reserve, p_render = self._motion_patches(
            {"score": 85, "passed": True, "reasons": []})
        with p_engine, p_judge, p_reserve as reserve, p_render as render:
            outcome = default_renderer(
                self._agent(), "discipline", "motion",
                "mindsetvibrations", db=None)
        self.assertEqual(outcome.status, "rendered")
        self.assertEqual(outcome.video_path, "/tmp/m.mp4")
        reserve.assert_called_once_with(7, "image", 1)
        beats = render.call_args.args[1]
        self.assertEqual(beats[0], "Nobody is coming to save you.")
        self.assertEqual(beats[-1], "Start today.")

    def test_unsupported_motion_template_fails_before_quota(self):
        from backend.orchestrator.motion_video import render_slot

        with patch("backend.security.quotas.reserve_generation") as reserve:
            outcome = render_slot(
                db=MagicMock(), agent=self._agent(), topic="t",
                family="motion", template_key="raw_footage_topic_video")
        self.assertEqual(outcome.status, "render_failed")
        # Wave 4: raw footage is pool-fed; empty pool fails before
        # quota with the upload reason, never fake footage.
        self.assertIn("footage media pool", outcome.error)
        self.assertIn("never substituted", outcome.error)
        reserve.assert_not_called()


class MotionScriptBuildTests(unittest.TestCase):
    def test_plan_script_phrases_balances_lines(self):
        from backend.video_pipeline.motion_design import plan_script_phrases

        phrases = plan_script_phrases([
            "Discipline is choosing what you want most over what you want now.",
            "",
            "Start today.",
        ])
        self.assertTrue(phrases)
        for phrase in phrases:
            self.assertLessEqual(len(phrase["lines"]), 2)
            for a, b in phrase["lines"]:
                self.assertLessEqual(
                    len(" ".join(phrase["words"][a:b + 1])), 32)
        self.assertEqual(phrases[-1]["words"], ["Start", "today."])

    def test_fresh_script_build_is_not_the_example(self):
        import tempfile

        from backend.video_pipeline.motion_design import (
            MotionDesignError,
            build_motion_script_html,
        )

        with tempfile.TemporaryDirectory() as tmp:
            result = build_motion_script_html(
                "mindsetvibrations",
                ["Discipline beats motivation every single day.",
                 "Start today, not tomorrow."],
                tmp, title="Discipline")
            with open(result["index_html"], encoding="utf-8") as fh:
                html = fh.read()
        self.assertIn("Discipline", html)
        self.assertNotIn("THE HAND THAT DRAWS", html)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(MotionDesignError):
                build_motion_script_html("raw_footage_topic_video", ["Beat."], tmp)


class SchedulerApprovalGateTests(unittest.TestCase):
    """Gap 1: the text/quote scheduler path obeys the same approval
    gate as motion/video (per-agent override -> global, default OFF)."""

    def test_text_approval_on_waits_as_unapproved_draft(self):
        h = _Harness(self, preferred=["quote"], approval=True)
        result = h.run(buffer_posts=1)
        self.assertEqual(result["created"], 1, result)
        post = h.posts()[0]
        self.assertEqual(post.content_type, "text_post")
        self.assertEqual(post.post_status, "draft")
        self.assertFalse(post.approved)
        self.assertIsNotNone(post.scheduled_time)
        # Waiting draft fills the buffer: no pile-up next tick.
        result2 = h.run(buffer_posts=1)
        self.assertEqual(result2["created"], 0, result2)
        self.assertEqual(len(h.posts()), 1)

    def test_text_approval_off_schedules_approved_unchanged(self):
        h = _Harness(self, preferred=["quote"], approval=False)
        result = h.run(buffer_posts=1)
        self.assertEqual(result["created"], 1, result)
        post = h.posts()[0]
        self.assertEqual(post.post_status, "scheduled")
        self.assertTrue(post.approved)
        self.assertIsNotNone(post.approved_at)

    def test_global_toggle_holds_text_but_agent_override_wins(self):
        # Real effective_require_human_approval (not the harness
        # patch): global ON holds a no-override agent; an explicit
        # per-agent preview_mode=False stays autonomous.
        from backend.orchestrator.approval import effective_require_human_approval

        with patch("backend.orchestrator.approval.get_global_require_human_approval",
                   return_value=True):
            self.assertTrue(effective_require_human_approval({}))
            self.assertFalse(
                effective_require_human_approval({"preview_mode": False}))
            self.assertTrue(
                effective_require_human_approval({"preview_mode": True}))
        with patch("backend.orchestrator.approval.get_global_require_human_approval",
                   return_value=False):
            self.assertFalse(effective_require_human_approval({}))
            self.assertTrue(effective_require_human_approval(
                {"require_human_approval": True}))


class UnsupportedMotionSelectionTests(unittest.TestCase):
    """Gap 2: unsupported motion never enters autonomous rotation."""

    def test_only_unsupported_falls_back_to_normal_content(self):
        h = _Harness(self, preferred=["raw_footage_topic_video"])
        calls = []
        result = h.run(
            renderer=lambda *a: calls.append(a) or _outcome(),
            buffer_posts=2)
        self.assertEqual(result["created"], 2, result)
        self.assertEqual(result["renders_used"], 0)
        self.assertEqual(result["render_failures"], 0)
        self.assertEqual(result["unsupported_motion_skipped"], 1)
        self.assertEqual(calls, [])
        for post in h.posts():
            self.assertEqual(post.content_type, "text_post")
            self.assertEqual(post.post_status, "scheduled")
            self.assertTrue(post.approved)
        # Second tick: still no failure spam / failed rows.
        result2 = h.run(
            renderer=lambda *a: calls.append(a) or _outcome(),
            buffer_posts=2)
        self.assertEqual(result2["render_failures"], 0)
        self.assertFalse(any(p.post_status == "failed" for p in h.posts()))

    def test_unsupported_excluded_supported_and_video_kept(self):
        from backend.orchestrator.motion_video import (
            choose_template_for_slot, selected_motion_video,
            unsupported_motion_selected,
        )

        self.assertEqual(
            unsupported_motion_selected(["raw_footage_topic_video", "mindsetvibrations"]),
            ["raw_footage_topic_video"])
        self.assertEqual(
            selected_motion_video(["raw_footage_topic_video", "mindsetvibrations",
                                   "zack-d-style"]),
            [("motion", "mindsetvibrations"), ("video", "zack-d-style")])
        base = dict(agent_id=1, page_id=2)
        for hour in range(6):
            slot = f"2026-12-17T{hour:02d}:00:00+00:00"
            self.assertIsNone(choose_template_for_slot(
                ["raw_footage_topic_video"], slot_iso=slot, **base))
            self.assertEqual(choose_template_for_slot(
                ["raw_footage_topic_video", "mindsetvibrations"], slot_iso=slot, **base),
                ("motion", "mindsetvibrations"))

    def test_mixed_selection_renders_only_supported(self):
        h = _Harness(self, preferred=["raw_footage_topic_video", "mindsetvibrations"])
        seen = []
        result = h.run(
            renderer=lambda agent, topic, family, key, db:
                seen.append(key) or _outcome(),
            buffer_posts=1)
        self.assertEqual(result["motion_video_created"], 1, result)
        self.assertEqual(seen, ["mindsetvibrations"])
        self.assertEqual(result["unsupported_motion_skipped"], 1)


class DurableIngestTests(unittest.TestCase):
    """Gap 3: rendered files go through the storage factory."""

    def _agent(self):
        return SimpleNamespace(id=3, user_id=7, tone="bold",
                               writing_style="", guardrails={})

    def test_store_rendered_video_uses_agent_prefix(self):
        from backend.orchestrator.motion_video import store_rendered_video

        stored = {}
        fake = SimpleNamespace(put_bytes=lambda *, key, data, content_type:
                               stored.update(key=key, data=data,
                                             content_type=content_type)
                               or f"/media-files/{key}")
        with patch("backend.media_engine.storage.get_media_storage",
                   return_value=fake):
            url = store_rendered_video(
                self._agent(), "motion", "mindsetvibrations",
                _fake_video_file())
        self.assertTrue(url.startswith(
            "/media-files/agent_3/motion_video/motion-mindsetvibrations-"))
        self.assertTrue(url.endswith(".mp4"))
        self.assertEqual(stored["data"], b"fake-mp4-bytes")
        self.assertEqual(stored["content_type"], "video/mp4")

    def test_missing_render_file_fails_slot_not_queued(self):
        from backend.orchestrator.motion_video import render_slot

        outcome = render_slot(
            db=MagicMock(), agent=self._agent(), topic="t",
            family="video", template_key="zack-d-style",
            renderer=lambda *a: _outcome(
                family="video", key="zack-d-style",
                video_path="/tmp/definitely-missing-render.mp4"))
        self.assertEqual(outcome.status, "render_failed")
        self.assertIn("missing on the server", outcome.error)

    def test_storage_cap_rejection_fails_slot_clearly(self):
        from backend.media_engine.storage.base import MediaQuotaExceededError
        from backend.orchestrator.motion_video import render_slot

        def boom(*, key, data, content_type):
            raise MediaQuotaExceededError(
                "Database media storage is full (350 MiB of 350 MiB used).")

        with patch("backend.media_engine.storage.get_media_storage",
                   return_value=SimpleNamespace(put_bytes=boom)):
            outcome = render_slot(
                db=MagicMock(), agent=self._agent(), topic="t",
                family="motion", template_key="mindsetvibrations",
                renderer=lambda *a: _outcome())
        self.assertEqual(outcome.status, "render_failed")
        self.assertIn("storage is full", outcome.error)


if __name__ == "__main__":
    unittest.main()
