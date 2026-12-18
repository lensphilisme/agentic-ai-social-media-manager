"""Per-user AI settings: encryption, masking, precedence, isolation, test.

No network: provider checks are mocked at backend.user_ai.requests.
"""
from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import requests
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend import user_ai
from backend.api.main import create_app
from backend.content_engine.engine import ContentGenerationEngine
from backend.content_engine.providers.fallback_provider import FallbackProvider
from backend.content_engine.providers.gemini_provider import GeminiProvider
from backend.content_engine.providers.groq_provider import GroqProvider
from backend.content_engine.providers.openai_provider import OpenAIProvider
from backend.models.agent import Agent
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.page import Page
from backend.models.user import User
from backend.models.user_ai_setting import UserAiSetting
from backend.security.auth import hash_password, token_digest
from backend.security.crypto import decrypt_token
from config.settings import settings

USER_KEY = "gsk-user-fixture-key-1234"
GEMINI_KEY = "AIza-user-fixture-key-9876"


class UserAiSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.encoded = hash_password("fixture-password-123")

    def setUp(self):
        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.sessions = sessionmaker(engine, autoflush=False)
        with self.sessions() as db:
            now = datetime.now(timezone.utc)
            for uid in (1, 2):
                db.add(User(id=uid, email=f"owner{uid}@example.test", password=self.encoded))
                db.flush()
                db.add(Page(id=uid, user_id=uid, page_id=str(uid), platform="facebook",
                            access_token="fixture-page-token"))
                db.flush()
                db.add(Agent(id=uid, user_id=uid, page_id=uid, name=f"Agent {uid}", tone="warm"))
                db.add(AuthSession(token_hash=token_digest(f"fixture-token-{uid}"),
                                   user_id=uid, expires_at=now + timedelta(hours=1)))
            db.commit()
        patcher = patch("backend.db.session.SessionLocal", self.sessions)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = patch.multiple(
            settings,
            auto_migrate=False,
            token_encryption_key=Fernet.generate_key().decode(),
            ai_provider="openai",
            openai_api_key=None,
            anthropic_api_key=None,
            gemini_api_key=None,
            groq_api_key=None,
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)
        self.h1 = {"Authorization": "Bearer fixture-token-1"}
        self.h2 = {"Authorization": "Bearer fixture-token-2"}

    # -- helpers ---------------------------------------------------------
    def put(self, headers, payload):
        return self.client.put("/account/ai-settings", json=payload, headers=headers)

    def stored(self, user_id):
        with self.sessions() as db:
            return db.query(UserAiSetting).filter_by(user_id=user_id).first()

    # -- auth / defaults -------------------------------------------------
    def test_requires_auth_and_defaults_to_env(self):
        self.assertEqual(self.client.get("/account/ai-settings").status_code, 401)
        self.assertEqual(self.put({}, {"provider": "groq"}).status_code, 401)
        body = self.client.get("/account/ai-settings", headers=self.h1).json()
        self.assertEqual(body["provider"], "env")
        self.assertFalse(body["has_saved_key"])
        self.assertIsNone(body["saved_key_masked"])
        self.assertEqual(body["env_provider"], "openai")
        self.assertFalse(any(body["env_keys_configured"].values()))

    # -- encryption at rest + masking ------------------------------------
    def test_key_encrypted_at_rest_and_only_masked_in_response(self):
        resp = self.put(self.h1, {"provider": "groq", "api_key": USER_KEY})
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertNotIn(USER_KEY, resp.text)
        body = resp.json()
        self.assertEqual(body["provider"], "groq")
        self.assertTrue(body["has_saved_key"])
        self.assertTrue(body["saved_key_active"])
        self.assertEqual(body["saved_key_provider"], "groq")
        self.assertTrue(body["saved_key_masked"].endswith("1234"))
        self.assertNotIn(USER_KEY[:-4], body["saved_key_masked"])

        row = self.stored(1)
        self.assertNotEqual(row.api_key_encrypted, USER_KEY)
        self.assertNotIn(USER_KEY, row.api_key_encrypted)
        self.assertEqual(decrypt_token(row.api_key_encrypted), USER_KEY)
        self.assertEqual(row.api_key_last4, "1234")

        got = self.client.get("/account/ai-settings", headers=self.h1)
        self.assertNotIn(USER_KEY, got.text)
        self.assertNotIn(row.api_key_encrypted, got.text)

    def test_invalid_key_rejected_without_echoing_it(self):
        bad = "not a real key with spaces"
        resp = self.put(self.h1, {"provider": "groq", "api_key": bad})
        self.assertEqual(resp.status_code, 422)
        self.assertNotIn(bad, resp.text)
        self.assertIsNone(self.stored(1))
        resp = self.put(self.h1, {"provider": "muse", "api_key": USER_KEY})
        self.assertEqual(resp.status_code, 422)
        self.assertNotIn(USER_KEY, resp.text)
        self.assertEqual(self.put(self.h1, {"provider": "nope"}).status_code, 422)

    def test_save_fails_closed_without_encryption_key(self):
        with patch.object(settings, "token_encryption_key", None):
            resp = self.put(self.h1, {"provider": "groq", "api_key": USER_KEY})
        self.assertEqual(resp.status_code, 503)
        self.assertNotIn(USER_KEY, resp.text)
        row = self.stored(1)
        self.assertTrue(row is None or not row.api_key_encrypted)

    # -- ownership isolation ---------------------------------------------
    def test_ownership_isolation(self):
        self.put(self.h1, {"provider": "groq", "api_key": USER_KEY})
        other = self.client.get("/account/ai-settings", headers=self.h2).json()
        self.assertEqual(other["provider"], "env")
        self.assertFalse(other["has_saved_key"])

        self.put(self.h2, {"provider": "gemini", "api_key": GEMINI_KEY})
        mine = self.client.get("/account/ai-settings", headers=self.h1).json()
        self.assertEqual(mine["provider"], "groq")
        self.assertTrue(mine["saved_key_masked"].endswith("1234"))

        self.client.delete("/account/ai-settings/key", headers=self.h1)
        self.assertFalse(self.stored(1).api_key_encrypted)
        self.assertEqual(decrypt_token(self.stored(2).api_key_encrypted), GEMINI_KEY)

    # -- precedence / fallback -------------------------------------------
    def test_user_override_beats_env_and_unset_uses_env(self):
        with patch.object(settings, "openai_api_key", "sk-env-fixture"):
            self.put(self.h1, {"provider": "groq", "api_key": USER_KEY})
            provider = user_ai.build_provider_for_user(1)
            self.assertIsInstance(provider, GroqProvider)
            self.assertEqual(provider._api_key, USER_KEY)
            # User 2 never saved anything: env default chain.
            env_provider = user_ai.build_provider_for_user(2)
            self.assertIsInstance(env_provider, OpenAIProvider)
            self.assertEqual(env_provider._api_key, "sk-env-fixture")
            # Engine resolves by agent owner (content + carousel paths).
            engine = ContentGenerationEngine()
            self.assertIsInstance(
                engine._provider_for(SimpleNamespace(user_id=1)), GroqProvider)

    def test_key_not_reused_for_a_different_provider(self):
        self.put(self.h1, {"provider": "gemini", "api_key": GEMINI_KEY})
        body = self.put(self.h1, {"provider": "groq"}).json()
        self.assertFalse(body["saved_key_active"])
        self.assertEqual(body["saved_key_provider"], "gemini")
        with self.assertRaises(RuntimeError) as ctx:
            user_ai.build_provider_for_user(1)
        self.assertIn("No API key saved for Groq", str(ctx.exception))
        self.assertNotIn(GEMINI_KEY, str(ctx.exception))
        self.put(self.h1, {"provider": "gemini"})
        provider = user_ai.build_provider_for_user(1)
        self.assertIsInstance(provider, GeminiProvider)
        self.assertEqual(provider._api_key, GEMINI_KEY)

    def test_clear_key_then_env_fallback_and_reset(self):
        self.put(self.h1, {"provider": "groq", "api_key": USER_KEY})
        body = self.client.delete("/account/ai-settings/key", headers=self.h1).json()
        self.assertFalse(body["has_saved_key"])
        self.assertEqual(body["provider"], "groq")
        with patch.object(settings, "groq_api_key", "gsk-env-fixture"), \
                patch.object(settings, "openai_api_key", "sk-env-fixture"):
            provider = user_ai.build_provider_for_user(1)
            self.assertIsInstance(provider, GroqProvider)
            self.assertEqual(provider._api_key, "gsk-env-fixture")
            body = self.client.delete("/account/ai-settings", headers=self.h1).json()
            self.assertEqual(body["provider"], "env")
            env_chain = user_ai.build_provider_for_user(1)
            self.assertIsInstance(env_chain, FallbackProvider)
            self.assertIsInstance(env_chain._providers[0], OpenAIProvider)

    def test_carousel_ai_path_uses_saved_provider(self):
        self.put(self.h1, {"provider": "groq", "api_key": USER_KEY})
        slides = {"slides": [
            {"role": "cover", "heading": "Hook",
             "body": "Here is the full method explained in three short slides."},
            {"role": "body", "heading": "Point",
             "body": "This point matters because it changes the final result."},
            {"role": "end", "heading": "Follow",
             "body": "Keep this checklist handy for the next time you try it."},
        ]}
        with self.sessions() as db:
            agent = db.get(Agent, 1)
            db.expunge(agent)
        with patch.object(GroqProvider, "generate_json", return_value=slides) as gen:
            from backend.manual.service import ai_write_carousel_slides
            out = ai_write_carousel_slides(agent=agent, topic="testing", count=3)
        self.assertEqual(len(out), 3)
        gen.assert_called_once()

    def test_provider_configured_for_agent_activation(self):
        with self.sessions() as db:
            self.assertFalse(user_ai.provider_configured(db, 1))
        self.put(self.h1, {"provider": "groq", "api_key": USER_KEY})
        with self.sessions() as db:
            self.assertTrue(user_ai.provider_configured(db, 1))
            self.assertFalse(user_ai.provider_configured(db, 2))
        self.put(self.h2, {"provider": "muse"})
        with self.sessions() as db:
            self.assertTrue(user_ai.provider_configured(db, 2))

    # -- test connection contract ----------------------------------------
    def test_connection_failure_is_graceful_and_key_free(self):
        resp_mock = MagicMock(status_code=401)
        with patch.object(user_ai.requests, "get", return_value=resp_mock) as get:
            resp = self.client.post(
                "/account/ai-settings/test",
                json={"provider": "groq", "api_key": USER_KEY}, headers=self.h1)
        self.assertEqual(resp.status_code, 200, resp.text)
        body = resp.json()
        self.assertFalse(body["ok"])
        self.assertEqual(body["provider"], "groq")
        self.assertIn("rejected", body["detail"])
        self.assertNotIn(USER_KEY, resp.text)
        # The key goes to the provider header only.
        self.assertEqual(get.call_args.kwargs["headers"]["Authorization"],
                         f"Bearer {USER_KEY}")
        self.assertIn("api.groq.com", get.call_args.args[0])

    def test_connection_timeout_and_success(self):
        with patch.object(user_ai.requests, "get", side_effect=requests.Timeout()):
            body = self.client.post(
                "/account/ai-settings/test",
                json={"provider": "gemini", "api_key": GEMINI_KEY}, headers=self.h1).json()
        self.assertFalse(body["ok"])
        self.assertIn("did not answer", body["detail"])

        with patch.object(user_ai.requests, "get", return_value=MagicMock(status_code=200)):
            body = self.client.post(
                "/account/ai-settings/test",
                json={"provider": "gemini", "api_key": GEMINI_KEY}, headers=self.h1).json()
        self.assertTrue(body["ok"])
        self.assertIn("accepted", body["detail"])

    def test_connection_uses_saved_key_then_env(self):
        self.put(self.h1, {"provider": "groq", "api_key": USER_KEY})
        with patch.object(user_ai.requests, "get",
                          return_value=MagicMock(status_code=200)) as get:
            body = self.client.post("/account/ai-settings/test", json={},
                                    headers=self.h1).json()
        self.assertTrue(body["ok"])
        self.assertEqual(get.call_args.kwargs["headers"]["Authorization"],
                         f"Bearer {USER_KEY}")
        # Nothing saved/configured for user 2: graceful ok=false, no HTTP.
        with patch.object(user_ai.requests, "get") as get:
            body = self.client.post("/account/ai-settings/test", json={},
                                    headers=self.h2).json()
        self.assertFalse(body["ok"])
        get.assert_not_called()
        # Muse needs no key and makes no HTTP call.
        with patch.object(user_ai.requests, "get") as get:
            body = self.client.post("/account/ai-settings/test",
                                    json={"provider": "muse"}, headers=self.h1).json()
        self.assertTrue(body["ok"])
        get.assert_not_called()

    # -- Groq provider ----------------------------------------------------
    def test_groq_provider_json_and_error_without_key_leak(self):
        from backend.content_engine.providers import groq_provider
        ok = MagicMock(status_code=200)
        ok.json.return_value = {"choices": [{"message": {"content": '{"body": "hi"}'}}]}
        with patch.object(groq_provider.requests, "post", return_value=ok):
            out = GroqProvider(api_key=USER_KEY, model="m").generate_json(
                system_prompt="s", user_prompt="u")
        self.assertEqual(out, {"body": "hi"})
        bad = MagicMock(status_code=401)
        bad.json.return_value = {"error": {"message": f"bad key {USER_KEY}"}}
        with patch.object(groq_provider.requests, "post", return_value=bad):
            with self.assertRaises(RuntimeError) as ctx:
                GroqProvider(api_key=USER_KEY, model="m").generate_json(
                    system_prompt="s", user_prompt="u")
        self.assertNotIn(USER_KEY, str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
