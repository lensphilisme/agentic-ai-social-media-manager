"""Wave 4 integration: team-workspace effective-owner scoping + gateway-art quota.

Regression: routes using ``require_user(request).id`` with unscoped
sessions (gateway media, manual upload/keywords, captions, orchestrator
run-v2, ...) acted as the *actor*, so an editor in the owner's workspace
got 404s on the owner's agents and quota was charged to the editor.
Handlers now resolve ``effective_owner_id`` consistently.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import asyncio
import io
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi import HTTPException, UploadFile
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.models.agent import Agent
from backend.models.base import Base
from backend.models.feature_stack import TeamMember
from backend.models.operations import GenerationUsage
from backend.models.page import Page
from backend.models.user import User
from backend.security.crypto import encrypt_token

OWNER, EDITOR, OUTSIDER = 2, 3, 4


class WorkspaceBase(unittest.TestCase):
    def setUp(self):
        from cryptography.fernet import Fernet

        from config.settings import settings

        self._key = patch.object(
            settings, "token_encryption_key", Fernet.generate_key().decode())
        self._key.start()
        self.addCleanup(self._key.stop)
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(
            self.engine, autoflush=False, expire_on_commit=False)
        self.db = self.sessions()
        self.db.add_all([
            User(id=OWNER, email="owner@test", password="x" * 12, plan="free",
                 daily_image_limit=50, daily_text_limit=50),
            User(id=EDITOR, email="editor@test", password="x" * 12, plan="free",
                 daily_image_limit=50, daily_text_limit=50),
            User(id=OUTSIDER, email="out@test", password="x" * 12, plan="free"),
        ])
        self.db.flush()
        self.db.add(Page(id=10, user_id=OWNER, platform="facebook",
                         page_id="111", page_name="Mine",
                         access_token=encrypt_token("page-token")))
        self.db.flush()
        self.db.add(Agent(id=20, user_id=OWNER, page_id=10, name="Mine",
                          status="active", guardrails={}))
        self.db.add(TeamMember(owner_id=OWNER, member_id=EDITOR, role="editor"))
        self.db.commit()
        self.patches = [
            patch("backend.db.session.SessionLocal", self.sessions),
            patch("backend.api.routes.gateway.SessionLocal", self.sessions),
            patch("backend.api.routes.captions.SessionLocal", self.sessions),
            patch("backend.api.routes.orchestrator.SessionLocal", self.sessions),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.engine.dispose)  # LIFO: db closes first
        self.addCleanup(self.db.close)

    def req(self, actor_id=EDITOR, workspace=OWNER, method="POST",
            path="/api/manual/keywords"):
        actor = self.db.get(User, actor_id)
        headers = ({"x-workspace-owner-id": str(workspace)}
                   if workspace else {})
        return SimpleNamespace(
            state=SimpleNamespace(user=actor), headers=headers,
            method=method, url=SimpleNamespace(path=path))

    def usage(self, user_id, kind="image"):
        row = (self.db.query(GenerationUsage)
               .filter_by(user_id=user_id, kind=kind).first())
        return row.count if row else 0


class EffectiveOwnerTests(WorkspaceBase):
    def test_solo_and_editor_and_nonmember(self):
        from backend.security.roles import effective_owner_id

        self.assertEqual(
            effective_owner_id(self.req(OWNER, workspace=None), OWNER), OWNER)
        self.assertEqual(
            effective_owner_id(self.req(EDITOR), EDITOR), OWNER)
        with self.assertRaises(HTTPException) as ctx:
            effective_owner_id(self.req(OUTSIDER), OUTSIDER)
        self.assertEqual(ctx.exception.status_code, 403)


class EditorActsOnOwnerTests(WorkspaceBase):
    def test_gateway_media_charges_and_owns_as_owner(self):
        from backend.api.routes.gateway import MediaBody, request_media, request_status
        from backend.models.gateway_request import GatewayRequest

        out = request_media(MediaBody(kind="image", prompt="cat"), self.req())
        row = self.db.query(GatewayRequest).one()
        self.assertEqual(row.user_id, OWNER)
        self.assertEqual(self.usage(OWNER), 1)
        self.assertEqual(self.usage(EDITOR), 0)
        # Editor can poll it; an outsider in no workspace cannot.
        status = request_status(row.id, self.req(method="GET"))
        self.assertEqual(status["request"]["id"], row.id)
        with self.assertRaises(HTTPException):
            request_status(row.id, self.req(OUTSIDER, workspace=None,
                                            method="GET"))
        self.assertTrue(out["request"]["id"])

    def test_manual_keyword_create_on_owner_agent(self):
        from backend.api.routes.manual import (
            KeywordActionRequest, manual_keyword_create, manual_keyword_list,
        )

        out = manual_keyword_create(
            KeywordActionRequest(agent_id=20, keyword="GUIDE"),
            self.req(), db=self.db)
        self.assertTrue(out["ok"])
        listed = manual_keyword_list(20, self.req(method="GET"), db=self.db)
        self.assertEqual(len(listed["keywords"]), 1)

    def test_manual_upload_key_under_owner(self):
        from backend.api.routes import manual as manual_routes

        png = b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x02\x00\x00\x00\x02\x08\x02\x00\x00\x00\xfd\xd4\x9as\x00\x00\x00\x16IDATx\x9cc\xfc\xcf\xc0\xc0\xc0\xc0\xc0\xc4\xc0\xc0\xc0\xc0\xc0\x00\x00\r\x1d\x01\x03j\xc2\x9b\xe9\x00\x00\x00\x00IEND\xaeB`\x82'  # real 2x2 PNG (wave 19 decode check)
        upload = UploadFile(filename="pic.png", file=io.BytesIO(png))
        storage = MagicMock()
        storage.put_bytes.return_value = "/media-files/x"
        with patch.object(manual_routes, "get_media_storage",
                          return_value=storage):
            out = asyncio.run(manual_routes.manual_upload(self.req(), upload))
        self.assertTrue(out["ok"])
        key = storage.put_bytes.call_args.kwargs["key"]
        self.assertTrue(key.startswith(f"manual_uploads/user_{OWNER}/"), key)

    def test_caption_preset_saved_under_owner(self):
        from backend.api.routes.captions import (
            CaptionPresetRequest, create_caption_preset, list_caption_presets,
        )
        from backend.models.user_workspace import CaptionStylePreset

        create_caption_preset(
            CaptionPresetRequest(name="Bold", override={"size_scale": 1.25}),
            self.req())
        row = self.db.query(CaptionStylePreset).one()
        self.assertEqual(row.user_id, OWNER)
        listed = list_caption_presets(self.req(method="GET"))
        self.assertEqual([p["name"] for p in listed["presets"]], ["Bold"])

    def test_orchestrator_run_v2_editor_runs_owner_agent(self):
        from backend.api.routes import orchestrator as orch

        fake = {"thread_id": "t1", "run_id": 1, "status": "done", "state": {}}
        with patch.object(orch, "run_cycle_v2", return_value=fake) as run:
            out = orch.run_v2(orch.RunRequest(agent_id=20), self.req())
        self.assertEqual(out["status"], "done")
        # run_cycle_v2(agent_id, user_id=owner, ...)
        self.assertEqual(run.call_args.args[:2], (20, OWNER))


class GatewayArtQuotaTests(WorkspaceBase):
    def test_image_count_policy(self):
        from backend.video_pipeline.motion_design import gateway_art_image_count

        beats = [f"beat {i}" for i in range(9)]
        self.assertEqual(gateway_art_image_count("colored-pencil", beats), 6)
        self.assertEqual(gateway_art_image_count("storyboard-film", beats[:3]), 3)
        self.assertEqual(gateway_art_image_count("colored-pencil", []), 1)
        self.assertEqual(gateway_art_image_count("vox-explainer", beats), 0)

    def test_reserve_charges_actual_amount(self):
        from backend.orchestrator.motion_video import _reserve_render_quota

        agent = SimpleNamespace(user_id=OWNER)
        _reserve_render_quota(agent, amount=6)
        self.assertEqual(self.usage(OWNER), 6)
        _reserve_render_quota(agent)  # flat render still 1
        self.assertEqual(self.usage(OWNER), 7)


if __name__ == "__main__":
    unittest.main()
