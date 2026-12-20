"""Wave 7 child 4/6 — content round 5.

1. Hook library: viral-bank hooks surfaced as patterns (search/filter,
   credit/source honest, insert = editable template, never verbatim).
2. Series templates: preset part structures in the series planner;
   template prompts are guidance only, empty parts never schedule.
3. Caption A/B auto-apply: guardrail opt-in default OFF, judge+hook
   winner only, audited, idempotent.

Local only: no push, no posting, no live calls.
"""
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave7_content_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.models import agent_action_log, content_series  # noqa: F401
from backend.api.main import create_app
from backend.models.agent import Agent
from backend.models.agent_action_log import AgentActionLog
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.security.auth import token_digest

CAPTION = (
    "The Moon keeps our oceans in rhythm. Without it, tides would "
    "collapse within hours. Coastal cities would feel it first. "
    "This is why the Moon matters. #Moon #Space #Science #Facts"
)

BANK_ROWS = [
    {"platform": "tiktok", "category": "money", "format": "short-video",
     "creator": "Creator One", "title": "Budget tips",
     "url": "https://example.com/one",
     "hook": "Stop making this mistake with your budget",
     "why_it_worked": "Warning plus a concrete topic.",
     "view_count": 5000, "edit_tags": ["talking-head"]},
    {"platform": "youtube", "category": "money", "format": "short-video",
     "creator": "Creator Two", "title": "Budget tips again",
     "url": "https://example.com/two",
     "hook": "Stop making this mistake with your budget",
     "why_it_worked": "Same line, fewer views.", "view_count": 10,
     "edit_tags": []},
    {"platform": "instagram", "category": "fitness", "format": "carousel",
     "creator": "Creator Three", "title": "Morning routine",
     "url": "not-a-url",
     "hook": "What would you do if you had one free hour every morning?",
     "why_it_worked": "Direct question.", "view_count": 900,
     "edit_tags": []},
    {"platform": "youtube", "category": "music", "format": "long-video",
     "creator": "No Hook", "title": "A song", "url": "https://example.com/song",
     "hook": None, "why_it_worked": "Catchy.", "view_count": 10**9,
     "edit_tags": []},
]


class Wave7Base(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        now = datetime.now(timezone.utc)
        for target in ("backend.db.session.SessionLocal",
                       "backend.api.routes.auth.SessionLocal"):
            patcher = patch(target, self.sessions)
            patcher.start()
            self.addCleanup(patcher.stop)
        with self.sessions() as db:
            for uid in (1, 2):
                db.add(User(id=uid, email=f"w7-{uid}@example.test",
                            password="x" * 20, timezone="America/New_York"))
                db.flush()
                db.add(Page(id=uid, user_id=uid, platform="facebook",
                            page_id=f"pg-{uid}", page_name=f"Page {uid}",
                            access_token="tok"))
                db.flush()
                db.add(Agent(id=uid, user_id=uid, page_id=uid,
                             name=f"Agent {uid}", status="active"))
                db.add(AuthSession(user_id=uid,
                                   token_hash=token_digest(f"w7-{uid}"),
                                   expires_at=now + timedelta(hours=1)))
            db.commit()
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)
        self.one = {"Authorization": "Bearer w7-1"}
        self.two = {"Authorization": "Bearer w7-2"}


class HookLibraryTests(unittest.TestCase):
    def test_search_filters_dedupes_and_credits(self):
        from backend.hook_library import search_hooks

        out = search_hooks(rows=BANK_ROWS)
        # No-hook row excluded; duplicate hook collapsed to best views.
        self.assertEqual(out["library_total"], 2)
        self.assertEqual(out["bank_total"], 4)
        self.assertEqual(out["total"], 2)
        top = out["items"][0]
        self.assertEqual(top["creator"], "Creator One")
        self.assertEqual(top["pattern"], "mistake_warning")
        self.assertIn("Creator One on tiktok", top["credit"])
        self.assertIn("https://example.com/one", top["credit"])
        # Unsafe URL is dropped, never rendered as a source link.
        question = next(i for i in out["items"] if i["pattern"] == "question")
        self.assertIsNone(question["url"])
        self.assertIn("Creator Three on instagram", question["credit"])

        self.assertEqual(search_hooks(q="budget", rows=BANK_ROWS)["total"], 1)
        self.assertEqual(search_hooks(category="fitness", rows=BANK_ROWS)["total"], 1)
        self.assertEqual(search_hooks(format="carousel", rows=BANK_ROWS)["total"], 1)
        self.assertEqual(search_hooks(pattern="question", rows=BANK_ROWS)["total"], 1)
        self.assertEqual(search_hooks(platform="tiktok", rows=BANK_ROWS)["total"], 1)
        patterns = {f["value"] for f in out["facets"]["pattern"]}
        self.assertEqual(patterns, {"mistake_warning", "question"})

    def test_insert_uses_template_never_verbatim_and_is_idempotent(self):
        from backend.hook_library import insert_hook, search_hooks

        hook = search_hooks(rows=BANK_ROWS)["items"][0]
        out = insert_hook("My caption body.", hook, target="caption")
        self.assertTrue(out["inserted"])
        self.assertTrue(out["text"].startswith(hook["template"]))
        self.assertIn("[your topic]", out["text"])
        self.assertNotIn(hook["hook"], out["text"])  # never the creator's line
        again = insert_hook(out["text"], hook, target="caption")
        self.assertFalse(again["inserted"])
        self.assertEqual(again["text"], out["text"])

        script = insert_hook("Beat one.", hook, target="script")
        self.assertTrue(script["text"].startswith("HOOK: "))

        wizard = insert_hook("Be natural.", hook, target="instructions")
        self.assertIn(hook["template"], wizard["text"])
        self.assertIn("Creator One on tiktok", wizard["text"])
        self.assertIn("never copy the original line", wizard["text"])
        self.assertFalse(
            insert_hook(wizard["text"], hook, target="instructions")["inserted"])
        with self.assertRaises(ValueError):
            insert_hook("x", hook, target="everywhere")

    def test_real_bank_hooks_are_searchable(self):
        from backend.hook_library import search_hooks

        out = search_hooks(limit=5)
        self.assertGreater(out["library_total"], 100)
        self.assertLess(out["library_total"], out["bank_total"])
        for item in out["items"]:
            self.assertTrue(item["credit"])
            self.assertIn("[", item["template"])


class HookApiTests(Wave7Base):
    def test_hooks_endpoints_require_auth_and_insert(self):
        self.assertEqual(self.client.get("/workspace/hooks").status_code, 401)
        res = self.client.get("/workspace/hooks", headers=self.one,
                              params={"limit": 3})
        self.assertEqual(res.status_code, 200, res.text)
        item = res.json()["items"][0]
        inserted = self.client.post(
            "/workspace/hooks/insert", headers=self.one,
            json={"entry_id": item["id"], "current_text": "Body text.",
                  "target": "caption"})
        self.assertEqual(inserted.status_code, 200, inserted.text)
        body = inserted.json()
        self.assertTrue(body["inserted"])
        self.assertNotIn(item["hook"], body["text"])
        self.assertEqual(body["credit"], item["credit"])
        missing = self.client.post(
            "/workspace/hooks/insert", headers=self.one,
            json={"entry_id": "0" * 16, "current_text": "", "target": "caption"})
        self.assertEqual(missing.status_code, 404)


class SeriesTemplateTests(Wave7Base):
    def test_templates_listed_with_prompts_not_bodies(self):
        res = self.client.get("/series/templates", headers=self.one)
        self.assertEqual(res.status_code, 200, res.text)
        templates = res.json()["templates"]
        self.assertGreaterEqual(len(templates), 6)
        for template in templates:
            self.assertEqual(template["part_count"], len(template["parts"]))
            for part in template["parts"]:
                self.assertTrue(part["title"])
                self.assertTrue(part["prompt"])
                self.assertNotIn("body", part)

    def test_create_from_template_empty_parts_never_schedule(self):
        res = self.client.post("/series", headers=self.one, json={
            "title": "Myth series", "agent_id": 1,
            "template_id": "myth_busting_5"})
        self.assertEqual(res.status_code, 200, res.text)
        series = res.json()["series"]
        self.assertEqual(series["part_count"], 5)
        self.assertEqual(series["cadence_hours"], 24)
        self.assertEqual([p["title"] for p in series["parts"]],
                         ["The myth", "Why people believe it",
                          "What the evidence says", "What to do instead",
                          "Recap + question"])
        self.assertTrue(all(p["body"] == "" for p in series["parts"]))
        self.assertIn("Template:", series["brief"])

        # Scheduling with unwritten (empty) parts is refused...
        start = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        refused = self.client.post(
            f"/series/{series['id']}/schedule", headers=self.one,
            json={"start_at": start})
        self.assertEqual(refused.status_code, 400, refused.text)
        self.assertIn("empty parts are never posted", refused.text)

        # ...and create+schedule in one call leaves no orphan series.
        before = len(self.client.get("/series", headers=self.one).json()["series"])
        orphan = self.client.post("/series", headers=self.one, json={
            "title": "Nope", "agent_id": 1, "template_id": "before_after_3",
            "schedule": True, "start_at": start})
        self.assertEqual(orphan.status_code, 400, orphan.text)
        after = len(self.client.get("/series", headers=self.one).json()["series"])
        self.assertEqual(before, after)

    def test_template_with_written_parts_schedules_and_explicit_cadence_wins(self):
        start = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        res = self.client.post("/series", headers=self.one, json={
            "title": "Before after", "agent_id": 1,
            "template_id": "before_after_3", "cadence_hours": 48,
            "schedule": True, "start_at": start,
            "parts": [{"body": "Where I started."},
                      {"body": "What I changed."},
                      {"body": "Where it landed."}]})
        self.assertEqual(res.status_code, 200, res.text)
        series = res.json()["series"]
        self.assertEqual(series["cadence_hours"], 48)
        self.assertEqual(series["scheduled_count"], 3)
        # Template titles survive when only bodies were supplied, and
        # prompt guidance never leaks into scheduled post content.
        self.assertEqual(series["parts"][0]["title"], "Before")
        with self.sessions() as db:
            contents = [p.content for p in db.query(Post).all()]
        self.assertTrue(all("guidance" not in c for c in contents))

    def test_apply_template_preserves_bodies_and_refuses_scheduled(self):
        created = self.client.post("/series", headers=self.one, json={
            "title": "Draft", "agent_id": 1, "part_count": 2,
            "parts": [{"title": "A", "body": "Written already."},
                      {"title": "B", "body": ""}]})
        series_id = created.json()["series"]["id"]
        applied = self.client.post(
            f"/series/{series_id}/apply-template", headers=self.one,
            json={"template_id": "story_arc_4"})
        self.assertEqual(applied.status_code, 200, applied.text)
        series = applied.json()["series"]
        self.assertEqual(series["part_count"], 4)
        self.assertEqual(series["parts"][0]["body"], "Written already.")
        self.assertEqual(series["parts"][0]["title"], "The hook")
        self.assertTrue(all(p["body"] == "" for p in series["parts"][1:]))

        # Another user cannot apply a template to it.
        self.assertEqual(self.client.post(
            f"/series/{series_id}/apply-template", headers=self.two,
            json={"template_id": "faq_5"}).status_code, 404)
        # Unknown template is a clean 400.
        self.assertEqual(self.client.post(
            f"/series/{series_id}/apply-template", headers=self.one,
            json={"template_id": "nope"}).status_code, 400)

        # Once scheduled, restructuring is refused.
        start = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        scheduled = self.client.post("/series", headers=self.one, json={
            "title": "Live plan", "agent_id": 1, "part_count": 2,
            "schedule": True, "start_at": start,
            "parts": [{"body": "One."}, {"body": "Two."}]})
        live_id = scheduled.json()["series"]["id"]
        refused = self.client.post(
            f"/series/{live_id}/apply-template", headers=self.one,
            json={"template_id": "faq_5"})
        self.assertEqual(refused.status_code, 400, refused.text)


class CaptionAutoApplyTests(Wave7Base):
    def _set_guardrails(self, agent_id, guardrails):
        with self.sessions() as db:
            agent = db.get(Agent, agent_id)
            agent.guardrails = guardrails
            db.commit()

    def _audit_rows(self, action="caption_ab_auto_apply"):
        with self.sessions() as db:
            return db.query(AgentActionLog).filter(
                AgentActionLog.action_type == action).all()

    def test_default_off_changes_nothing_and_audits_nothing(self):
        from backend.caption_ab import caption_ab_auto_apply_enabled

        self.assertFalse(caption_ab_auto_apply_enabled(None))
        self.assertFalse(caption_ab_auto_apply_enabled({}))
        self.assertFalse(caption_ab_auto_apply_enabled(
            {"caption_ab_auto_apply": "yes"}))  # only explicit True opts in
        res = self.client.post("/workspace/caption-ab/auto-apply",
                               headers=self.one,
                               json={"agent_id": 1, "caption": CAPTION})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertFalse(body["opt_in"])
        self.assertFalse(body["applied"])
        self.assertEqual(body["caption"], CAPTION)
        self.assertEqual(self._audit_rows(), [])

    def test_opt_in_applies_winner_audits_and_is_idempotent(self):
        opted = self.client.patch(
            "/workspace/caption-ab/auto-apply/opt-in", headers=self.one,
            json={"agent_id": 1, "enabled": True})
        self.assertEqual(opted.status_code, 200, opted.text)
        self.assertTrue(opted.json()["caption_ab_auto_apply"])
        # Other users cannot flip (or use) this agent.
        self.assertEqual(self.client.patch(
            "/workspace/caption-ab/auto-apply/opt-in", headers=self.two,
            json={"agent_id": 1, "enabled": False}).status_code, 404)

        first = self.client.post("/workspace/caption-ab/auto-apply",
                                 headers=self.one,
                                 json={"agent_id": 1, "caption": CAPTION})
        self.assertEqual(first.status_code, 200, first.text)
        body = first.json()
        self.assertTrue(body["applied"], body)
        self.assertFalse(body["already_applied"])
        self.assertNotEqual(body["caption"], CAPTION)
        self.assertGreater(
            (body["judge_score"], body["hook_score"]),
            (body["original_judge_score"], body["original_hook_score"]))
        rows = self._audit_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].detail["winner_id"], body["winner_id"])

        # Same caption again: same winner, no second audit row.
        second = self.client.post("/workspace/caption-ab/auto-apply",
                                  headers=self.one,
                                  json={"agent_id": 1, "caption": CAPTION})
        self.assertTrue(second.json()["already_applied"])
        self.assertEqual(second.json()["caption"], body["caption"])
        self.assertEqual(len(self._audit_rows()), 1)

        # Turning it back off stops further auto-apply.
        self.client.patch("/workspace/caption-ab/auto-apply/opt-in",
                          headers=self.one,
                          json={"agent_id": 1, "enabled": False})
        off = self.client.post("/workspace/caption-ab/auto-apply",
                               headers=self.one,
                               json={"agent_id": 1, "caption": CAPTION})
        self.assertFalse(off.json()["applied"])
        self.assertEqual(off.json()["caption"], CAPTION)

    def test_post_rewrite_published_refused_and_idempotent(self):
        self._set_guardrails(1, {"caption_ab_auto_apply": True,
                                 "preview_mode": False})
        with self.sessions() as db:
            draft = Post(agent_id=1, page_id=1, content=CAPTION,
                         content_type="text", post_status="scheduled",
                         approved=True)
            published = Post(agent_id=1, page_id=1, content=CAPTION,
                             content_type="text", post_status="published",
                             approved=True)
            db.add_all([draft, published])
            db.commit()
            draft_id, published_id = draft.id, published.id

        res = self.client.post("/workspace/caption-ab/auto-apply",
                               headers=self.one,
                               json={"agent_id": 1, "post_id": draft_id})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertTrue(res.json()["applied"], res.json())
        with self.sessions() as db:
            post = db.get(Post, draft_id)
            self.assertNotEqual(post.content, CAPTION)
            self.assertIn("caption_ab_auto_apply", post.content_json)
            winner_text = post.content

        again = self.client.post("/workspace/caption-ab/auto-apply",
                                 headers=self.one,
                                 json={"agent_id": 1, "post_id": draft_id})
        self.assertTrue(again.json()["already_applied"])
        with self.sessions() as db:
            self.assertEqual(db.get(Post, draft_id).content, winner_text)
        self.assertEqual(len(self._audit_rows()), 1)

        refused = self.client.post("/workspace/caption-ab/auto-apply",
                                   headers=self.one,
                                   json={"agent_id": 1, "post_id": published_id})
        self.assertFalse(refused.json()["applied"])
        with self.sessions() as db:
            self.assertEqual(db.get(Post, published_id).content, CAPTION)

        # Tenant isolation: user two cannot touch user one's post/agent.
        self.assertEqual(self.client.post(
            "/workspace/caption-ab/auto-apply", headers=self.two,
            json={"agent_id": 1, "post_id": draft_id}).status_code, 404)

    def test_no_judge_pass_and_original_wins_leave_caption_alone(self):
        # Forbidden word in every variant -> nothing passes the judge.
        self._set_guardrails(1, {"caption_ab_auto_apply": True,
                                 "forbidden_words": ["Moon"]})
        res = self.client.post("/workspace/caption-ab/auto-apply",
                               headers=self.one,
                               json={"agent_id": 1, "caption": CAPTION})
        self.assertFalse(res.json()["applied"])
        self.assertEqual(res.json()["caption"], CAPTION)
        self.assertEqual(self._audit_rows(), [])

        # Already question-led with an ask, two sentences: only the
        # original variant exists, so there is nothing better to apply.
        self._set_guardrails(1, {"caption_ab_auto_apply": True})
        strong = ("What would you do if the Moon vanished tonight? "
                  "Save this and tell me your take below.")
        res = self.client.post("/workspace/caption-ab/auto-apply",
                               headers=self.one,
                               json={"agent_id": 1, "caption": strong})
        self.assertFalse(res.json()["applied"], res.json())
        self.assertEqual(res.json()["caption"], strong)


if __name__ == "__main__":
    unittest.main()
