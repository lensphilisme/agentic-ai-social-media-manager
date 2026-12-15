"""Phase B (2026-12-14 audit item 2): registry template picker backend.

Covers the unified catalog, agent create/update with preferred_templates
across all families, legacy compat derivation, story-template registry
ids, and the analytics deadlock retry (first live cron tick).
"""
from __future__ import annotations

import unittest

from backend.template_catalog import (
    derive_compat,
    picker_families,
    unknown_template_ids,
)


class CatalogTests(unittest.TestCase):
    def test_families_cover_all_registries(self):
        families = {f["id"]: f["templates"] for f in picker_families()}
        self.assertEqual(
            set(families), {"quote", "carousel", "video", "motion", "story"}
        )
        self.assertGreaterEqual(len(families["quote"]), 22)
        self.assertEqual(len(families["carousel"]), 3)
        self.assertEqual(len(families["video"]), 6)
        self.assertEqual(len(families["motion"]), 12)
        story_ids = {t["id"] for t in families["story"]}
        self.assertTrue(
            {"story_9_16", "story_headline", "twitter_dark", "twitter_light", "text_only"}
            <= story_ids
        )
        for templates in families.values():
            for t in templates:
                self.assertTrue(t["name"])
                self.assertTrue(t["preview_path"].startswith("/templates/"))

    def test_unknown_ids(self):
        self.assertEqual(unknown_template_ids(["big-number", "zack-d-style", "bold_type"]), [])
        self.assertEqual(unknown_template_ids(["nope"]), ["nope"])

    def test_derive_compat(self):
        mix, story = derive_compat(["quote_3_photo_bold_center", "story_headline", "big-number"])
        self.assertEqual(mix["quote_3_photo_bold_center"], 1)
        self.assertEqual(mix["quote_8_black_center"], 0)
        self.assertEqual(story, "story_headline")
        mix, story = derive_compat([])
        self.assertTrue(all(v == 0 for v in mix.values()))
        self.assertIsNone(story)


class AgentPreferredTemplatesTests(unittest.TestCase):
    """Create/update agents with picker selections (direct route calls,
    same pattern as test_multi_page_agents)."""

    def setUp(self):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        import backend.models  # noqa: F401
        from backend.models.base import Base
        from backend.models.page import Page
        from backend.models.user import User

        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine, expire_on_commit=False)()
        self.user = User(email="owner@local", password="x")
        self.db.add(self.user)
        self.db.flush()
        self.page = Page(
            user_id=self.user.id, platform="facebook", page_id="fb-1",
            page_name="Sofia Barca", access_token="x",
        )
        self.db.add(self.page)
        self.db.commit()
        self.db.refresh(self.page)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def _create(self, **extra):
        from backend.api.routes.agents import create_agent
        from backend.api.schemas.agent import AgentCreateRequest

        payload = AgentCreateRequest(
            user_id=self.user.id, page_ids=[self.page.id], name="Picker Agent",
            personality="bold", tone="short", writing_style="punchy",
            posting_frequency=2, content_mix={"meme": 100}, **extra,
        )
        return create_agent(payload, db=self.db)

    def test_create_with_all_family_selection_derives_compat(self):
        resp = self._create(
            preferred_templates=[
                "bold_type", "carousel_cover", "zack-d-style",
                "big-number", "quote_5_paper_angle", "story_headline",
            ]
        )
        self.assertIn("big-number", resp.preferred_templates)
        self.assertEqual(resp.quote_template_mix["quote_5_paper_angle"], 1)
        self.assertEqual(resp.quote_template_mix["quote_8_black_center"], 0)
        self.assertEqual(resp.story_template, "story_headline")

    def test_create_rejects_unknown_template(self):
        from fastapi import HTTPException

        with self.assertRaises(HTTPException) as ctx:
            self._create(preferred_templates=["not-a-template"])
        self.assertEqual(ctx.exception.status_code, 400)

    def test_update_preferred_templates(self):
        from backend.api.routes.agents import update_agent
        from backend.api.schemas.agent import AgentUpdateRequest

        created = self._create()
        resp = update_agent(
            created.id,
            AgentUpdateRequest(preferred_templates=["mindsetvibrations", "twitter_light"]),
            db=self.db,
        )
        self.assertEqual(resp.preferred_templates, ["mindsetvibrations", "twitter_light"])
        self.assertEqual(resp.quote_template_mix["twitter_light"], 1)
        self.assertEqual(resp.story_template, "twitter_light")


class DeadlockRetryTests(unittest.TestCase):
    def test_retry_recovers_from_deadlock(self):
        from backend.analytics.collector import _commit_with_deadlock_retry

        class Deadlock(Exception):
            pgcode = "40P01"

        class FakeSession:
            def __init__(self):
                self.commits = 0
                self.rollbacks = 0

            def commit(self):
                self.commits += 1
                if self.commits == 1:
                    raise Deadlock("deadlock detected")

            def rollback(self):
                self.rollbacks += 1

        db = FakeSession()
        staged = []
        _commit_with_deadlock_retry(db, lambda: staged.append(1))
        self.assertEqual(db.commits, 2)
        self.assertEqual(db.rollbacks, 1)
        self.assertEqual(len(staged), 2)  # re-staged after rollback

    def test_non_deadlock_raises_immediately(self):
        from backend.analytics.collector import _commit_with_deadlock_retry

        class FakeSession:
            def commit(self):
                raise ValueError("boom")

            def rollback(self):
                pass

        with self.assertRaises(ValueError):
            _commit_with_deadlock_retry(FakeSession(), lambda: None)


if __name__ == "__main__":
    unittest.main()
