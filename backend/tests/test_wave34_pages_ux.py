"""Wave 34: page connection/Instagram status truth, bulk settings
(language + story/IG defaults via agents), partial-connect reporting."""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.analytics.page_health import _token_component
from backend.api.routes import pages as pages_route
from backend.api.schemas.page import (
    FacebookConnectFromUserTokenRequest, PageBulkSettingsRequest)
from backend.models.agent import Agent
from backend.models.agent_page import agent_pages
from backend.models.base import Base
from backend.models.operations import SecurityEvent
from backend.models.page import Page
from backend.models.user import User


class Wave34Base(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(self.engine, autoflush=False,
                               expire_on_commit=False)()
        self.db.add_all([
            User(id=2, email="u@test", password="x", plan="free"),
            User(id=3, email="o@test", password="x", plan="free"),
        ])
        self.db.flush()
        now = datetime.now(timezone.utc)
        self.pages = {
            # connected + IG linked
            "ok": Page(id=10, user_id=2, platform="facebook", page_id="111",
                       page_name="Bakery", access_token="enc",
                       instagram_id="ig1", instagram_username="bakery"),
            # rejected + IG linked -> paused
            "rejected": Page(id=11, user_id=2, platform="facebook",
                             page_id="222", page_name="Cafe",
                             access_token="enc", credential_issue_at=now,
                             instagram_id="ig2", instagram_username="cafe"),
            # disconnected: token deleted AND issue stamp set
            "gone": Page(id=12, user_id=2, platform="facebook", page_id="333",
                         page_name="Old", access_token="",
                         credential_issue_at=now),
            # manual connect: no IG recorded
            "manual": Page(id=13, user_id=2, platform="facebook",
                           page_id="444", page_name="Manual",
                           access_token="enc"),
            "foreign": Page(id=14, user_id=3, platform="facebook",
                            page_id="555", page_name="Theirs",
                            access_token="enc"),
            "group": Page(id=15, user_id=2, platform="facebook_group",
                          page_id="666", page_name="Group",
                          access_token="enc"),
        }
        self.db.add_all(self.pages.values())
        self.db.flush()
        self.agent = Agent(id=20, user_id=2, page_id=10, name="Mine",
                           status="paused", niche="food")
        self.shared = Agent(id=21, user_id=2, page_id=13, name="Shared",
                            status="paused", niche="food")
        self.db.add_all([self.agent, self.shared])
        self.db.flush()
        # shared agent also feeds page 10 via agent_pages
        self.db.execute(agent_pages.insert().values(agent_id=21, page_id=10))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()


class StatusTruth(Wave34Base):
    def test_connection_and_instagram_statuses(self):
        data = {k: pages_route._page_data(p) for k, p in self.pages.items()}
        self.assertEqual(data["ok"].connection_status, "connected")
        self.assertEqual(data["ok"].instagram_status, "linked")
        self.assertTrue(data["ok"].token_stored)
        self.assertEqual(data["rejected"].connection_status, "needs_reconnect")
        self.assertEqual(data["rejected"].instagram_status, "linked_paused")
        # The wave-34 bug: disconnect looked like a Facebook rejection.
        self.assertEqual(data["gone"].connection_status, "disconnected")
        self.assertEqual(data["gone"].instagram_status, "disconnected")
        self.assertFalse(data["gone"].token_stored)
        self.assertEqual(data["manual"].instagram_status, "not_recorded")

    def test_health_token_wording_for_disconnect(self):
        detail = _token_component(self.pages["gone"])["detail"]
        self.assertIn("Disconnected", detail)
        self.assertNotIn("rejected", detail)
        self.assertIn("rejected",
                      _token_component(self.pages["rejected"])["detail"])


class BulkSettings(Wave34Base):
    def test_language_bulk_and_clear(self):
        self.db.info["tenant_id"] = 2
        out = pages_route.bulk_page_settings(
            PageBulkSettingsRequest(page_ids=[10, 13, 10],
                                    caption_language="ht"),
            db=self.db)
        self.assertEqual(out.updated, 2)  # deduped
        self.assertEqual(self.pages["ok"].caption_language, "ht")
        self.assertEqual(self.pages["manual"].caption_language, "ht")
        out = pages_route.bulk_page_settings(
            PageBulkSettingsRequest(page_ids=[10], caption_language=None),
            db=self.db)
        self.assertEqual(out.updated, 1)
        self.assertIsNone(self.pages["ok"].caption_language)
        events = self.db.query(SecurityEvent).filter_by(
            event_type="page_bulk_settings").count()
        self.assertGreaterEqual(events, 3)

    def test_omitted_language_leaves_it_alone(self):
        self.pages["ok"].caption_language = "es"
        self.db.commit()
        self.db.info["tenant_id"] = 2
        pages_route.bulk_page_settings(
            PageBulkSettingsRequest(page_ids=[10], story_enabled=True),
            db=self.db)
        self.assertEqual(self.pages["ok"].caption_language, "es")

    def test_story_and_ig_defaults_via_agents(self):
        self.db.info["tenant_id"] = 2
        out = pages_route.bulk_page_settings(
            PageBulkSettingsRequest(
                page_ids=[10], story_share_all_posts=True,
                instagram_crosspost_enabled=False),
            db=self.db)
        # Both agents feeding page 10 (primary + shared via agent_pages).
        self.assertEqual(out.agents_updated, 2)
        for agent in (self.agent, self.shared):
            self.assertTrue(agent.story_share_all_posts)
            self.assertTrue(agent.story_enabled)  # auto-enabled with share
            self.assertFalse(agent.instagram_crosspost_enabled)
        # Idempotent re-apply reports no agent changes.
        out = pages_route.bulk_page_settings(
            PageBulkSettingsRequest(page_ids=[10],
                                    story_share_all_posts=True),
            db=self.db)
        self.assertEqual(out.agents_updated, 0)

    def test_foreign_missing_and_group_are_per_item_failures(self):
        self.db.info["tenant_id"] = 2
        out = pages_route.bulk_page_settings(
            PageBulkSettingsRequest(page_ids=[10, 14, 999, 15],
                                    caption_language="fr"),
            db=self.db)
        self.assertEqual(out.updated, 1)
        by_id = {r.page_id: r for r in out.results}
        self.assertTrue(by_id[10].ok)
        self.assertFalse(by_id[14].ok)   # foreign: not found, no leak
        self.assertFalse(by_id[999].ok)
        self.assertFalse(by_id[15].ok)   # retired group
        self.assertIsNone(self.pages["foreign"].caption_language)

    def test_no_setting_and_bad_language_rejected(self):
        self.db.info["tenant_id"] = 2
        with self.assertRaises(HTTPException) as ctx:
            pages_route.bulk_page_settings(
                PageBulkSettingsRequest(page_ids=[10]), db=self.db)
        self.assertEqual(ctx.exception.status_code, 422)
        with self.assertRaises(HTTPException) as ctx:
            pages_route.bulk_page_settings(
                PageBulkSettingsRequest(page_ids=[10],
                                        caption_language="xx"),
                db=self.db)
        self.assertEqual(ctx.exception.status_code, 422)


class PartialConnect(Wave34Base):
    def test_skipped_selected_pages_reported(self):
        self.db.info["tenant_id"] = 2
        discovered = [
            SimpleNamespace(page_id="111", name="Bakery",
                            page_access_token="tok1"),
            SimpleNamespace(page_id="777", name="Tokenless",
                            page_access_token=None),
        ]
        with patch.object(pages_route, "list_managed_pages",
                          return_value=discovered), \
                patch.object(pages_route, "encrypt_token",
                             side_effect=lambda v: f"enc:{v}"):
            out = pages_route.connect_facebook_pages_from_user_token(
                FacebookConnectFromUserTokenRequest(
                    user_id=2, user_access_token="user-tok",
                    page_ids=["111", "777", "888"]),
                db=self.db)
        self.assertEqual([p.page_id for p in out.pages], ["111"])
        self.assertEqual(out.skipped_page_ids, ["777", "888"])
        # Reconnect cleared any issue stamp on the existing row.
        self.assertEqual(out.pages[0].connection_status, "connected")


if __name__ == "__main__":
    unittest.main()
