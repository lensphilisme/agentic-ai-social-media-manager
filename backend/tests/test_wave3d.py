"""Wave 3D: caption presets, hashtag/SEO suggestions, viral-bank
surfacing, onboarding checklist, keyboard/PWA shell, export/import."""
from __future__ import annotations

import json
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend import workspace_features as features
from backend.models.agent import Agent
from backend.models.base import Base
from backend.models.page import Page
from backend.models.post import Post
from backend.models.topic import Topic
from backend.models.user import User
from backend.models.user_workspace import CaptionStylePreset, OnboardingState

REPO = Path(__file__).resolve().parents[2]
SECRET_TOKEN = "EAAB-secret-page-token-value"


def req(user):
    return SimpleNamespace(state=SimpleNamespace(user=user), headers={},
                           method="POST")


class Wave3DBase(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False,
                                     expire_on_commit=False)
        self.db = self.sessions()
        self.user = User(id=2, email="u@test", password="x", plan="free",
                         timezone="America/New_York",
                         daily_text_limit=5, daily_image_limit=5)
        self.other = User(id=3, email="o@test", password="x", plan="free")
        self.db.add_all([self.user, self.other])
        self.db.flush()
        self.page = Page(id=10, user_id=2, platform="facebook", page_id="111",
                         access_token=SECRET_TOKEN, page_name="Mine",
                         instagram_id="9001", instagram_username="mine.ig")
        self.other_page = Page(id=11, user_id=3, platform="facebook",
                               page_id="222", access_token="other-token",
                               page_name="Theirs")
        self.db.add_all([self.page, self.other_page])
        self.db.flush()
        self.agent = Agent(
            id=20, user_id=2, page_id=10, name="Mine", status="paused",
            niche="money", tone="bold",
            permanent_hashtags=["#MoneyMindset"],
            hashtag_bank=["#personal-finance", "#budgeting"],
            preferred_templates=[], posting_schedule={"type": "frequency"})
        self.other_agent = Agent(id=21, user_id=3, page_id=11, name="Theirs",
                                 status="active")
        self.db.add_all([self.agent, self.other_agent])
        self.db.commit()
        self.patches = [
            patch("backend.db.session.SessionLocal", self.sessions),
            patch("backend.api.routes.captions.SessionLocal", self.sessions),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.db.close()
        self.engine.dispose()


class CaptionPresetTests(Wave3DBase):
    def test_save_list_delete_and_ownership(self):
        from backend.api.routes.captions import (
            CaptionPresetRequest, create_caption_preset,
            delete_caption_preset, list_caption_presets)

        created = create_caption_preset(CaptionPresetRequest(
            name="Bold yellow pop",
            override={"font_family": "Bebas Neue", "fill": "#ffe500",
                      "size_scale": 1.2,
                      "fill_gradient": {"enabled": False,
                                        "color1": "#FFFFFF",
                                        "color2": "#000000",
                                        "direction": "vertical"}}),
            req(self.user))
        preset = created["preset"]
        self.assertEqual(preset["name"], "Bold yellow pop")
        self.assertEqual(preset["override"]["fill"], "#FFE500")
        self.assertNotIn("fill_gradient", preset["override"])  # pruned

        mine = list_caption_presets(req(self.user))["presets"]
        theirs = list_caption_presets(req(self.other))["presets"]
        self.assertEqual([p["id"] for p in mine], [preset["id"]])
        self.assertEqual(theirs, [])

        with self.assertRaises(HTTPException) as ctx:  # duplicate name
            create_caption_preset(CaptionPresetRequest(
                name="bold yellow POP", override={"fill": "#111111"}),
                req(self.user))
        self.assertEqual(ctx.exception.status_code, 409)
        with self.assertRaises(HTTPException):  # empty override
            create_caption_preset(CaptionPresetRequest(
                name="Empty", override={}), req(self.user))
        with self.assertRaises(HTTPException):  # unknown font
            create_caption_preset(CaptionPresetRequest(
                name="Bad font", override={"font_family": "Nope Font"}),
                req(self.user))
        with self.assertRaises(HTTPException) as ctx:  # other user's preset
            delete_caption_preset(preset["id"], req(self.other))
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertTrue(delete_caption_preset(preset["id"], req(self.user))["ok"])
        self.assertEqual(list_caption_presets(req(self.user))["presets"], [])


class HashtagTests(Wave3DBase):
    def test_bank_suggestions_guidance_and_existing_excluded(self):
        out = features.suggest_hashtags(
            agent=self.agent,
            caption="How compound interest quietly builds wealth #Budgeting",
            platform="instagram", use_ai=False)
        tags = [s["tag"] for s in out["suggestions"]]
        self.assertIn("#MoneyMindset", tags)          # permanent
        self.assertIn("#PersonalFinance", tags)       # agent bank, normalised
        self.assertNotIn("#Budgeting", tags)          # already in caption
        self.assertEqual(out["current_hashtag_count"], 1)
        self.assertEqual(out["guidance"]["label"], "Instagram")
        self.assertGreater(out["guidance"]["max_hashtags"],
                           out["guidance"]["min_hashtags"])
        sources = {s["source"] for s in out["suggestions"]}
        self.assertTrue(sources & {"niche-bank", "niche", "caption"})
        self.assertTrue(out["seo_keywords"])
        self.assertFalse(out["ai_used"])

    def test_platform_guidance_differs_and_unknown_rejected(self):
        fb = features.suggest_hashtags(agent=None, caption="hello world",
                                       platform="facebook", use_ai=False)
        x = features.suggest_hashtags(agent=None, caption="hello world",
                                      platform="x", use_ai=False)
        self.assertLess(x["guidance"]["max_hashtags"],
                        fb["guidance"]["max_hashtags"])
        self.assertEqual(x["guidance"]["caption_limit"], 280)
        with self.assertRaises(ValueError):
            features.suggest_hashtags(agent=None, caption="hi",
                                      platform="myspace", use_ai=False)

    def test_ai_suggestions_merged_and_failure_degrades(self):
        fake = {"hashtags": ["#CompoundInterest", "wealth building", "#viral"],
                "seo_keywords": ["compound interest explained"],
                "tip": "Lead with the number."}
        with patch.object(features, "_ai_suggestions", return_value=fake):
            out = features.suggest_hashtags(
                agent=self.agent, caption="Compound interest builds wealth",
                platform="facebook", use_ai=True)
        self.assertTrue(out["ai_used"])
        tags = [s["tag"] for s in out["suggestions"]]
        self.assertIn("#CompoundInterest", tags)
        self.assertIn("#WealthBuilding", tags)
        self.assertIn("compound interest explained", out["seo_keywords"])
        self.assertEqual(out["tip"], "Lead with the number.")

        with patch.object(features, "_ai_suggestions",
                          side_effect=RuntimeError("no provider")):
            out = features.suggest_hashtags(
                agent=self.agent, caption="Compound interest builds wealth",
                platform="facebook", use_ai=True)
        self.assertFalse(out["ai_used"])
        self.assertIn("unavailable", out["ai_note"])
        self.assertTrue(out["suggestions"])  # bank still returns

    def test_route_rejects_other_users_agent(self):
        from backend.api.routes.workspace import (
            HashtagSuggestRequest, suggest_hashtags)

        with self.assertRaises(HTTPException) as ctx:
            suggest_hashtags(HashtagSuggestRequest(
                caption="hi", agent_id=21, use_ai=False),
                req(self.user), db=self.db)
        self.assertEqual(ctx.exception.status_code, 404)


class ViralBankTests(Wave3DBase):
    ROWS = [
        {"platform": "instagram", "category": "money", "format": "carousel",
         "creator": "Creator One", "title": "Secret Original Title Words",
         "url": "https://www.instagram.com/p/abc/", "hook": "verbatim hook",
         "caption_style": None, "edit_tags": ["save-promise", "list"],
         "why_it_worked": "A save-worthy list with a clear payoff.",
         "view_count": 1000, "like_count": 50, "outcome": None},
        {"platform": "youtube", "category": "science", "format": "long-video",
         "creator": "Creator Two", "title": "Moon Facts",
         "url": "https://youtube.com/watch?v=x", "hook": None,
         "caption_style": None, "edit_tags": ["question"],
         "why_it_worked": "A big question answered with evidence.",
         "view_count": 5000, "like_count": None, "outcome": None},
    ]

    def test_search_filters_facets(self):
        out = features.search_viral_bank(q="money", rows=self.ROWS)
        self.assertEqual(out["total"], 1)
        self.assertEqual(out["items"][0]["creator"], "Creator One")
        self.assertIn("Creator One", out["items"][0]["credit"])
        out = features.search_viral_bank(platform="youtube", rows=self.ROWS)
        self.assertEqual(out["total"], 1)
        facet_values = {f["value"] for f in out["facets"]["platform"]}
        self.assertEqual(facet_values, {"instagram", "youtube"})

    def test_real_bank_loads_and_searches(self):
        out = features.search_viral_bank(q="", limit=5)
        self.assertGreater(out["bank_total"], 1000)
        self.assertEqual(len(out["items"]), 5)
        self.assertTrue(all(item["id"] for item in out["items"]))

    def test_inspire_creates_credited_draft_topic_without_copying(self):
        topic, created = features.create_inspiration_topic(
            self.db, agent=self.agent, row=self.ROWS[0])
        self.assertTrue(created)
        self.assertEqual(topic.status, "new")
        self.assertIn("Creator One", topic.title)          # credit preserved
        self.assertIn("instagram.com/p/abc", topic.title)  # source preserved
        self.assertNotIn("Secret Original Title Words", topic.title)
        self.assertNotIn("verbatim hook", topic.title)
        self.assertEqual(topic.url, "https://www.instagram.com/p/abc/")
        again, created_again = features.create_inspiration_topic(
            self.db, agent=self.agent, row=self.ROWS[0])
        self.assertFalse(created_again)
        self.assertEqual(again.id, topic.id)
        self.assertEqual(self.db.query(Topic).count(), 1)

    def test_inspire_route_ownership_and_unknown_entry(self):
        from backend.api.routes.workspace import InspireRequest, inspire_from_viral

        entry_id = features.viral_entry_id(self.ROWS[0])
        with patch.object(features, "load_viral_bank", return_value=self.ROWS):
            with self.assertRaises(HTTPException) as ctx:  # other's agent
                inspire_from_viral(InspireRequest(entry_id=entry_id, agent_id=21),
                                   req(self.user), db=self.db)
            self.assertEqual(ctx.exception.status_code, 404)
            with self.assertRaises(HTTPException) as ctx:  # unknown entry
                inspire_from_viral(InspireRequest(entry_id="deadbeefdeadbeef",
                                                  agent_id=20),
                                   req(self.user), db=self.db)
            self.assertEqual(ctx.exception.status_code, 404)
            out = inspire_from_viral(
                InspireRequest(entry_id=entry_id, agent_id=20),
                req(self.user), db=self.db)
        self.assertTrue(out["created"])
        self.assertIn("Creator One", out["credit"])


class OnboardingTests(Wave3DBase):
    def test_progress_computed_persisted_and_dismissible(self):
        out = features.onboarding_payload(self.db, self.user)
        done = {s["key"]: s["done"] for s in out["steps"]}
        self.assertEqual(done, {
            "connect_page": True, "create_agent": True,
            "pick_templates": False, "configure_ai": False,
            "first_post": False, "enable_schedule": False})
        self.assertEqual(out["completed_count"], 2)
        self.assertFalse(out["dismissed"])
        state = self.db.query(OnboardingState).filter_by(user_id=2).one()
        self.assertEqual(sorted(state.completed_steps),
                         ["connect_page", "create_agent"])

        self.agent.preferred_templates = ["quote_1_black_serif_big"]
        self.agent.status = "active"
        self.db.add(Post(agent_id=20, page_id=10, content="first",
                         post_status="draft"))
        self.db.commit()
        out = features.onboarding_payload(self.db, self.user)
        # configure_ai depends on server env keys; other five are done.
        self.assertGreaterEqual(out["completed_count"], 5)

        out = features.set_onboarding_dismissed(self.db, self.user, True)
        self.assertTrue(out["dismissed"])
        self.assertIsNotNone(out["dismissed_at"])
        out = features.set_onboarding_dismissed(self.db, self.user, False)
        self.assertFalse(out["dismissed"])
        # The other user has independent state.
        other = features.onboarding_payload(self.db, self.other)
        self.assertFalse(other["dismissed"])


class ExportImportTests(Wave3DBase):
    def test_export_has_no_tokens_or_keys(self):
        self.db.add(Post(agent_id=20, page_id=10, content="hello post",
                         post_status="published", platform_post_id="fb_1"))
        self.db.add(CaptionStylePreset(user_id=2, name="Mine",
                                       override={"fill": "#FFE500"}))
        self.db.commit()
        out = features.export_workspace(self.db, self.user)
        blob = json.dumps(out)
        self.assertNotIn(SECRET_TOKEN, blob)
        self.assertNotIn("access_token", blob)
        self.assertNotIn("api_key", blob)
        self.assertEqual(out["schema_version"], 1)
        self.assertEqual([a["name"] for a in out["agents"]], ["Mine"])
        self.assertEqual(out["pages"][0]["page_name"], "Mine")
        self.assertEqual(out["posts"][0]["content"], "hello post")
        self.assertEqual(out["settings"]["timezone"], "America/New_York")
        self.assertEqual(out["settings"]["caption_presets"][0]["name"], "Mine")
        # Other user's data is not in the export.
        self.assertNotIn("Theirs", blob)

    def test_import_creates_paused_agent_and_applies_settings(self):
        self.db.add(CaptionStylePreset(user_id=2, name="Mine",
                                       override={"fill": "#FFE500"}))
        self.agent.instagram_crosspost_enabled = None  # not yet chosen
        self.db.commit()
        export = features.export_workspace(self.db, self.user)
        # Simulate importing into the other account after connecting the
        # same platform page there.
        self.other_page.page_id = "111"
        self.db.commit()
        export["agents"][0]["name"] = "Imported Mine"
        export["settings"]["timezone"] = "Europe/London"
        result = features.import_workspace(self.db, self.other, export)
        self.assertEqual(result["agents_created"], 1, result)
        imported = (self.db.query(Agent)
                    .filter_by(user_id=3, name="Imported Mine").one())
        self.assertEqual(imported.status, "paused")  # never auto-runs
        self.assertEqual(imported.page_id, 11)       # re-linked by ref
        self.assertIsNone(imported.instagram_crosspost_enabled)
        self.assertEqual(self.other.timezone, "Europe/London")
        self.assertEqual(
            self.db.query(CaptionStylePreset).filter_by(user_id=3).count(), 1)

    def test_import_validation_skips_bad_agents(self):
        payload = {
            "schema_version": 1,
            "agents": [
                {"name": "No Page Agent",
                 "page_refs": [{"platform": "facebook", "page_id": "999"}]},
                {"name": "Mine",  # duplicate of existing
                 "page_refs": [{"platform": "facebook", "page_id": "111"}]},
                {"name": "Bad Templates",
                 "page_refs": [{"platform": "facebook", "page_id": "111"}],
                 "preferred_templates": ["no-such-template"]},
                "not-an-object",
            ],
            "settings": {"timezone": "Not/AZone", "daily_text_limit": 9999},
        }
        result = features.import_workspace(self.db, self.user, payload)
        self.assertEqual(result["agents_created"], 0)
        self.assertEqual(result["agents_skipped"], 4)
        joined = " ".join(result["errors"] + result["warnings"])
        self.assertIn("none of its pages are connected", joined)
        self.assertIn("already exists", joined)
        self.assertIn("unknown templates", joined)
        self.assertIn("not valid", joined)          # timezone warning
        self.assertIn("not raised", joined)         # non-admin limit guard
        self.assertEqual(self.user.daily_text_limit, 5)

    def test_import_rejects_wrong_version(self):
        with self.assertRaises(ValueError):
            features.import_workspace(self.db, self.user,
                                      {"schema_version": 99, "agents": []})
        with self.assertRaises(ValueError):
            features.import_workspace(self.db, self.user, "nope")


class PwaAndShortcutFileTests(unittest.TestCase):
    def test_manifest_uses_existing_icon(self):
        manifest = json.loads(
            (REPO / "frontend/web/public/manifest.webmanifest").read_text())
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual(manifest["start_url"], "/dashboard")
        # Wave 51: icons are generated from text by app route handlers
        # (src/app/app-icon-*.png/route.ts), not committed PNGs in
        # public/. Every manifest icon must resolve one way or the other.
        for entry in manifest["icons"]:
            icon = entry["src"].lstrip("/")
            public_file = REPO / "frontend/web/public" / icon
            route = REPO / "frontend/web/src/app" / icon / "route.ts"
            self.assertTrue(public_file.exists() or route.exists(), icon)

    def test_service_worker_never_caches_api(self):
        sw = (REPO / "frontend/web/public/sw.js").read_text()
        self.assertIn('url.pathname.startsWith("/api/")', sw)
        self.assertIn("/offline.html", sw)
        self.assertNotIn("cache.put(request", sw.split("/api/")[0][-200:])

    def test_shortcuts_ignore_typing(self):
        src = (REPO / "frontend/web/src/components/KeyboardShortcuts.tsx").read_text()
        self.assertIn("isContentEditable", src)
        self.assertIn('"INPUT", "TEXTAREA", "SELECT"', src)
        # SHORTCUTS table lives in lib/shortcuts.ts (extracted so the
        # help centre and handler share one source); the handler must
        # consume it, and the g d binding must still exist there.
        self.assertIn('from "@/lib/shortcuts"', src)
        table = (REPO / "frontend/web/src/lib/shortcuts.ts").read_text()
        self.assertIn('"g d"', table)
        self.assertIn("?", src)


if __name__ == "__main__":
    unittest.main()
