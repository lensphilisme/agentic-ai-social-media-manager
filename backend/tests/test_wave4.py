"""Wave 4: template style editor (duplicate/preview-own-text/save user
style, favourites/recent in picker), content ideas board, weekly report."""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/wave4-test.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend import wave4
from backend.models.agent import Agent
from backend.models.analytics import Analytics
from backend.models.base import Base
from backend.models.page import Page
from backend.models.page_metric import PageMetric
from backend.models.post import Post
from backend.models.topic import Topic
from backend.models.user import User

REPO = Path(__file__).resolve().parents[2]


def req(user):
    return SimpleNamespace(state=SimpleNamespace(user=user), headers={}, method="POST")


class Wave4Base(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False, expire_on_commit=False)
        self.db = self.sessions()
        self.user = User(id=2, email="u@test", password="x", plan="free",
                         timezone="America/New_York",
                         daily_text_limit=5, daily_image_limit=5)
        self.other = User(id=3, email="o@test", password="x", plan="free")
        self.db.add_all([self.user, self.other])
        self.db.flush()
        self.page = Page(id=10, user_id=2, platform="facebook", page_id="111",
                         access_token="tok", page_name="Mine")
        self.other_page = Page(id=11, user_id=3, platform="facebook", page_id="222",
                               access_token="tok", page_name="Theirs")
        self.db.add_all([self.page, self.other_page])
        self.db.flush()
        self.agent = Agent(id=20, user_id=2, page_id=10, name="Mine", status="paused",
                           niche="hvac", preferred_templates=[])
        self.other_agent = Agent(id=21, user_id=3, page_id=11, name="Theirs", status="active")
        self.db.add_all([self.agent, self.other_agent])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()


class TemplateStyleTests(Wave4Base):
    def test_save_duplicate_preview_and_ownership(self):
        from backend.api.routes.templates import (
            DuplicateStyleRequest, StyleRequest, create_user_style,
            delete_user_style, duplicate_user_style, list_user_styles,
            template_picker, user_style_preview)

        created = create_user_style(StyleRequest(
            name="Brand pop", base_template_id="minimal",
            style={"background": "#101010", "text_color": "#ffffff",
                   "accent": "#ff5500", "preview_text": "My own words"}),
            req(self.user), self.db)["style"]
        self.assertEqual(created["style"]["background"], "#101010")
        self.assertEqual(created["picker_id"], f"user_style:{created['id']}:minimal")

        # Duplicate a built-in and duplicate my own style.
        dup_builtin = duplicate_user_style(
            DuplicateStyleRequest(base_template_id="minimal"), req(self.user), self.db)["style"]
        self.assertIn("copy", dup_builtin["name"].lower())
        self.assertTrue(dup_builtin["style"]["background"])
        dup_own = duplicate_user_style(
            DuplicateStyleRequest(style_id=created["id"]), req(self.user), self.db)["style"]
        self.assertEqual(dup_own["style"]["accent"], "#FF5500")

        # Preview with own text renders a PNG; other user gets 404.
        png = user_style_preview(created["id"], req(self.user),
                                 text="Hello from my text", db=self.db)
        self.assertEqual(png.media_type, "image/png")
        self.assertGreater(len(png.body), 1000)
        with self.assertRaises(HTTPException) as ctx:
            user_style_preview(created["id"], req(self.other), db=self.db)
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertEqual(list_user_styles(req(self.other), self.db)["styles"], [])

        # Picker surfaces My styles + preferences for the owner only.
        picker = template_picker(req(self.user), self.db)
        self.assertEqual(picker["families"][0]["id"], "my-styles")
        self.assertEqual(len(picker["user_styles"]), 3)
        other_picker = template_picker(req(self.other), self.db)
        self.assertNotIn("my-styles", [f["id"] for f in other_picker["families"]])

        with self.assertRaises(HTTPException) as ctx:
            delete_user_style(created["id"], req(self.other), self.db)
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertTrue(delete_user_style(created["id"], req(self.user), self.db)["ok"])

    def test_registry_limits_and_validation(self):
        with self.assertRaises(ValueError):  # video/motion/legacy: no colour registry
            wave4.create_style(self.db, user_id=2, name="Nope",
                               base_template_id="quote_1_black_serif_big", style={})
        with self.assertRaises(ValueError):
            wave4.create_style(self.db, user_id=2, name="Bad hex",
                               base_template_id="minimal", style={"background": "red"})
        with self.assertRaises(ValueError):
            wave4.validate_style({"font": "Comic Sans"})

    def test_favorites_recent_and_picker_validation(self):
        from backend.api.routes.templates import (
            PreferenceRequest, get_template_preferences, set_template_preference)
        from backend.orchestrator.adapt import pick_template
        from backend.template_catalog import unknown_template_ids

        set_template_preference(PreferenceRequest(template_key="minimal", favorite=True),
                                req(self.user), self.db)
        set_template_preference(PreferenceRequest(template_key="quote", used=True),
                                req(self.user), self.db)
        set_template_preference(PreferenceRequest(template_key="quote", used=True),
                                req(self.user), self.db)
        prefs = get_template_preferences(req(self.user), self.db)
        self.assertEqual(prefs["favorites"], ["minimal"])
        self.assertEqual(prefs["recent"][0]["template_key"], "quote")
        self.assertEqual(prefs["recent"][0]["use_count"], 2)
        self.assertEqual(get_template_preferences(req(self.other), self.db)["favorites"], [])

        style = wave4.create_style(self.db, user_id=2, name="Pick me",
                                   base_template_id="story_9_16",
                                   style={"accent": "#123456"})
        picker_id = wave4.style_picker_id(style)
        self.assertEqual(unknown_template_ids([picker_id, "minimal"]), [])
        self.assertEqual(unknown_template_ids(["user_style:9:nope", "bogus"]),
                         ["user_style:9:nope", "bogus"])
        self.assertEqual(pick_template(form="story", preferred_templates=[picker_id]), picker_id)
        # Foreign style resolves to plain base, never the owner's colours.
        base, kwargs = wave4.resolve_render_style(self.db, user_id=3, template_id=picker_id)
        self.assertEqual((base, kwargs), ("story_9_16", {}))
        base, kwargs = wave4.resolve_render_style(self.db, user_id=2, template_id=picker_id)
        self.assertEqual(kwargs["accent"], "#123456")
        with self.assertRaises(LookupError):  # can't favourite someone else's style
            wave4.set_preference(self.db, user_id=3, template_key=picker_id, favorite=True)


class IdeaTests(Wave4Base):
    def test_capture_filter_archive_and_ownership(self):
        from backend.api.routes.ideas import (
            IdeaPatch, IdeaRequest, archive_idea, create_idea, list_ideas, patch_idea)

        idea = create_idea(IdeaRequest(
            title="Boiler mistakes", body="Point one\n\nPoint two", source_type="text",
            tags=["Boiler", "tips"], niche="HVAC", agent_id=20),
            req(self.user), self.db)["idea"]
        voice = create_idea(IdeaRequest(
            title="", source_type="voice_note",
            transcript="Film the before and after", tags=["video"]),
            req(self.user), self.db)["idea"]
        self.assertEqual(voice["title"], "Film the before and after")
        link = create_idea(IdeaRequest(
            title="RSS find", source_type="rss", source_url="https://example.com/a"),
            req(self.user), self.db)["idea"]
        self.assertEqual(link["source_type"], "rss")
        with self.assertRaises(HTTPException):  # bad URL
            create_idea(IdeaRequest(title="x", source_type="link", source_url="notaurl"),
                        req(self.user), self.db)
        with self.assertRaises(HTTPException) as ctx:  # foreign agent
            create_idea(IdeaRequest(title="x", agent_id=21), req(self.user), self.db)
        self.assertEqual(ctx.exception.status_code, 404)

        listed = list_ideas(req(self.user), status="active", tag="boiler",
                            niche="", q="", limit=100, db=self.db)
        self.assertEqual([i["id"] for i in listed["ideas"]], [idea["id"]])
        self.assertEqual(list_ideas(req(self.other), status="all", tag="", niche="",
                                    q="", limit=100, db=self.db)["ideas"], [])

        patched = patch_idea(idea["id"], IdeaPatch(tags=["winter"], niche="Heating"),
                             req(self.user), self.db)["idea"]
        self.assertEqual(patched["tags"], ["winter"])
        archived = archive_idea(voice["id"], req(self.user), self.db)["idea"]
        self.assertEqual(archived["status"], "archived")
        self.assertIsNotNone(archived["archived_at"])
        with self.assertRaises(HTTPException) as ctx:
            archive_idea(idea["id"], req(self.other), self.db)
        self.assertEqual(ctx.exception.status_code, 404)

    def test_convert_to_draft_carousel_and_topic(self):
        from backend.api.routes.ideas import ConvertRequest, IdeaRequest, convert_idea, create_idea

        def make(title, body):
            return create_idea(IdeaRequest(title=title, body=body, tags=["tips"],
                                           niche="HVAC", agent_id=20),
                               req(self.user), self.db)["idea"]

        draft_idea = make("Draft me", "The full draft text.")
        out = convert_idea(draft_idea["id"], ConvertRequest(kind="draft_post"),
                           req(self.user), self.db)
        post = self.db.get(Post, out["converted_id"])
        self.assertEqual(post.post_status, "draft")
        self.assertIn("The full draft text.", post.content)
        self.assertEqual(out["idea"]["status"], "converted")

        carousel_idea = make("Carousel me", "First point: details here\n\nSecond point: more")
        out = convert_idea(carousel_idea["id"], ConvertRequest(kind="carousel"),
                           req(self.user), self.db)
        post = self.db.get(Post, out["converted_id"])
        self.assertEqual(post.content_type, "carousel")
        self.assertEqual(post.post_status, "draft")
        roles = [s["role"] for s in post.content_json["slides"]]
        self.assertEqual(roles[0], "cover")
        self.assertEqual(roles[-1], "end")
        self.assertGreaterEqual(roles.count("body"), 2)

        topic_idea = make("Topic me", "Angle for the agent to write.")
        out = convert_idea(topic_idea["id"], ConvertRequest(kind="topic"),
                           req(self.user), self.db)
        topic = self.db.get(Topic, out["converted_id"])
        self.assertEqual(topic.agent_id, 20)
        self.assertEqual(topic.status, "new")

        with self.assertRaises(HTTPException) as ctx:  # foreign idea
            convert_idea(topic_idea["id"], ConvertRequest(kind="topic"),
                         req(self.other), self.db)
        self.assertEqual(ctx.exception.status_code, 404)


class WeeklyReportTests(Wave4Base):
    def _seed(self):
        # Week of Mon 2026-12-14 (America/New_York).
        top = Post(id=100, agent_id=20, page_id=10, content="Top post of the week",
                   content_type="quote_image", post_status="published",
                   published_time=datetime(2026, 12, 15, 15, 0, tzinfo=timezone.utc),
                   engagement_points=50)
        small = Post(id=101, agent_id=20, page_id=10, content="Small post",
                     content_type="text_post", post_status="published",
                     published_time=datetime(2026, 12, 16, 15, 0, tzinfo=timezone.utc),
                     engagement_points=5)
        theirs = Post(id=102, agent_id=21, page_id=11, content="Their post",
                      content_type="text_post", post_status="published",
                      published_time=datetime(2026, 12, 15, 15, 0, tzinfo=timezone.utc),
                      engagement_points=999)
        queued = Post(id=103, agent_id=20, page_id=10, content="Next week post",
                      content_type="text_post", post_status="scheduled",
                      scheduled_time=datetime(2026, 12, 22, 15, 0, tzinfo=timezone.utc))
        draft = Post(id=104, agent_id=20, page_id=10, content="Waiting draft",
                     content_type="text_post", post_status="draft")
        self.db.add_all([top, small, theirs, queued, draft])
        self.db.flush()
        self.db.add_all([
            Analytics(post_id=100, likes=40, comments=5, shares=2, impressions=1000,
                      engagement_rate=0.047, engagement_points=50,
                      timestamp=datetime(2026, 12, 16, tzinfo=timezone.utc)),
            Analytics(post_id=101, likes=3, comments=1, shares=0, impressions=100,
                      engagement_rate=0.04, engagement_points=5,
                      timestamp=datetime(2026, 12, 16, tzinfo=timezone.utc)),
            PageMetric(page_id=10, fan_count=100, followers_count=100,
                       timestamp=datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)),
            PageMetric(page_id=10, fan_count=130, followers_count=130,
                       timestamp=datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)),
        ])
        self.db.commit()

    def test_weekly_report_numbers_and_copy_text(self):
        from backend.api.routes.analytics import weekly_report_endpoint

        self._seed()
        report = weekly_report_endpoint(req(self.user), week_start="2026-12-16",
                                        agent_id=None, page_id=None, db=self.db)
        self.assertEqual(report["week_start"], "2026-12-14")
        self.assertEqual(report["week_end"], "2026-12-20")
        self.assertEqual(report["posts_published"], 2)  # theirs excluded
        self.assertEqual(report["engagement"]["likes"], 43)
        self.assertEqual(report["engagement"]["impressions"], 1100)
        self.assertEqual(report["top_post"]["post_id"], 100)
        self.assertEqual(report["followers"]["total_delta"], 30)
        self.assertEqual(report["next_week_scheduled"], 1)
        self.assertEqual(report["next_week_queue"][0]["post_id"], 103)
        self.assertEqual(report["drafts_waiting"], 1)
        self.assertIn("Weekly report — 2026-12-14 to 2026-12-20", report["copy_text"])
        self.assertIn("Top post: Top post of the week", report["copy_text"])
        self.assertIn("+30", report["copy_text"])

    def test_weekly_report_honest_empty_and_foreign_filter(self):
        report = wave4.weekly_report(self.db, user_id=2, timezone_name="America/New_York",
                                     week_start="2026-12-14")
        self.assertEqual(report["posts_published"], 0)
        self.assertIsNone(report["top_post"])
        self.assertIsNone(report["followers"]["total_delta"])  # no baseline, not 0
        self.assertIn("no delta", report["copy_text"])
        with self.assertRaises(LookupError):
            wave4.weekly_report(self.db, user_id=2, agent_id=21)
        with self.assertRaises(ValueError):
            wave4.weekly_report(self.db, user_id=2, week_start="not-a-date")


class FrontendWiringTests(unittest.TestCase):
    def test_wave4_surfaces_exist(self):
        web = REPO / "frontend" / "web" / "src"
        checks = {
            "components/TemplateStyleEditor.tsx": ["Save as my style", "Duplicate this template", "Your preview text"],
            "components/TemplatePicker.tsx": ["Favourites", "Recently used", "toggleFavorite"],
            "components/WeeklyReport.tsx": ["Copy report text", "no email sent", "Next week"],
            "app/(panel)/ideas/page.tsx": ["Capture an idea", "Voice-note transcript", "Draft post", "Carousel", "Archive"],
            "app/(panel)/templates/page.tsx": ["Style editor", "TemplateStyleEditor"],
            "app/(panel)/analytics/page.tsx": ["Weekly report", "WeeklyReport"],
            "app/(panel)/inspiration/page.tsx": ["Save to Ideas"],
            "components/navigation.ts": ["/ideas"],
        }
        for rel, needles in checks.items():
            text = (web / rel).read_text()
            for needle in needles:
                self.assertIn(needle, text, f"{rel} missing {needle!r}")


if __name__ == "__main__":
    unittest.main()
