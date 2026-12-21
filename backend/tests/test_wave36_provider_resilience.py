"""Wave 36: AI provider resilience.

Fallback chains (structured kinds, cooldown reorder, chain budget),
timeouts (connect/read tuples, env tuning), quota UI data +
Retry-After, cache hit rates, gateway queue metrics UI data, and
provider error copy (never upstream bodies / model output).
No network: requests.post is mocked per provider module.
"""
from __future__ import annotations

import os
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import requests
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend import ai_cache, provider_resilience as pr
from backend.content_engine.providers.fallback_provider import FallbackProvider

SECRET_BODY = "upstream-body-echoing-the-prompt-and-key"


class FakeProvider:
    def __init__(self, name, result=None, error=None):
        self.name = name
        self.result = result if result is not None else {"ok": name}
        self.error = error
        self.calls = 0

    def generate_json(self, *, system_prompt, user_prompt, user_id=None):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.result


def resp(status, data=None, headers=None, json_error=False):
    mock = MagicMock()
    mock.status_code = status
    mock.headers = headers or {}
    mock.text = SECRET_BODY
    if json_error:
        mock.json.side_effect = ValueError("no json")
    else:
        mock.json.return_value = data
    return mock


class ResilienceBase(unittest.TestCase):
    def setUp(self):
        pr.reset_metrics()
        ai_cache.reset_metrics()
        self.addCleanup(pr.reset_metrics)
        self.addCleanup(ai_cache.reset_metrics)
        env = patch.dict(os.environ, {}, clear=False)
        env.start()
        self.addCleanup(env.stop)
        for key in list(os.environ):
            if key.startswith(("AI_PROVIDER", "AI_TIMEOUT", "AI_CACHE")):
                os.environ.pop(key, None)


class ClassificationTests(ResilienceBase):
    def test_http_kinds_and_fallback_eligibility(self):
        cases = [
            (401, {"error": {"message": "bad key"}}, "auth", False),
            (403, {"error": {"message": "permission denied"}}, "auth", False),
            (403, {"error": {"message": "model not found"}}, "model_unavailable", True),
            (429, {"error": {"code": "insufficient_quota"}}, "quota", True),
            (429, {"error": {"status": "RESOURCE_EXHAUSTED"}}, "quota", True),
            (429, {"error": {"message": "slow down"}}, "rate_limit", True),
            (400, {"error": {"message": "quota exceeded for billing"}}, "quota", True),
            (404, {}, "model_unavailable", True),
            (408, {}, "timeout", True),
            (500, {}, "unavailable", True),
            (503, {"error": {"type": "overloaded_error"}}, "unavailable", True),
            (400, {"error": {"message": "invalid prompt"}}, "bad_request", False),
        ]
        for status, data, kind, retryable in cases:
            with self.subTest(status=status, kind=kind):
                err = pr.classify_http("openai", status, data)
                self.assertEqual(err.kind, kind)
                self.assertEqual(err.retryable, retryable)
                self.assertEqual(pr.should_fallback(err), retryable)
                self.assertNotIn(SECRET_BODY, str(err))

    def test_legacy_policy_expanded_but_auth_wins(self):
        for msg in ("Gemini error: 503 overloaded", "RESOURCE_EXHAUSTED",
                    "OpenAI returned invalid JSON", "temporarily unavailable",
                    "connection reset by peer", "model error"):
            self.assertTrue(pr.should_fallback(RuntimeError(msg)), msg)
        for msg in ("OpenAI auth error: 401", "API key not valid",
                    "content policy blocked"):
            self.assertFalse(pr.should_fallback(RuntimeError(msg)), msg)
        self.assertTrue(pr.should_fallback(requests.Timeout()))
        self.assertTrue(pr.should_fallback(requests.ConnectionError()))
        self.assertTrue(pr.should_fallback(requests.exceptions.ChunkedEncodingError()))

    def test_retry_after_delta_and_date_and_cap(self):
        self.assertEqual(pr.parse_retry_after({"Retry-After": "120"}), 120)
        self.assertEqual(pr.parse_retry_after({"Retry-After": "99999"}), 3600)
        self.assertIsNone(pr.parse_retry_after({}))
        self.assertIsNone(pr.parse_retry_after({"Retry-After": "soon"}))
        now = datetime(2026, 12, 20, tzinfo=timezone.utc)
        self.assertEqual(
            pr.parse_retry_after(
                {"Retry-After": "Sun, 20 Dec 2026 00:02:00 GMT"}, now=now), 120)

    def test_timeouts_env_tunable_and_clamped(self):
        self.assertEqual(pr.provider_timeout("openai"), (10.0, 60.0))
        self.assertEqual(pr.provider_timeout("gemini"), (10.0, 90.0))
        with patch.dict(os.environ, {"AI_PROVIDER_TIMEOUT_S": "20",
                                     "AI_TIMEOUT_GROQ_S": "7",
                                     "AI_PROVIDER_CONNECT_TIMEOUT_S": "999"}):
            self.assertEqual(pr.provider_timeout("openai"), (20.0, 20.0))
            self.assertEqual(pr.provider_timeout("groq"), (7.0, 7.0))
        with patch.dict(os.environ, {"AI_PROVIDER_TIMEOUT_S": "junk",
                                     "AI_PROVIDER_CHAIN_BUDGET_S": "5"}):
            self.assertEqual(pr.provider_timeout("openai"), (10.0, 60.0))
            self.assertEqual(pr.chain_budget_s(), 30.0)  # clamped floor


class FallbackChainTests(ResilienceBase):
    def run_chain(self, providers, **kwargs):
        return FallbackProvider(providers, **kwargs).generate_json(
            system_prompt="s", user_prompt="u")

    def test_transient_and_unusable_output_fall_through_auth_stops(self):
        for err in (pr.ProviderError("gemini", "unavailable", status=503),
                    pr.ProviderError("gemini", "quota", status=429),
                    pr.ProviderError("gemini", "invalid_response"),
                    RuntimeError("503 overloaded")):
            first = FakeProvider("gemini", error=err)
            second = FakeProvider("groq")
            self.assertEqual(self.run_chain([first, second]), {"ok": "groq"})
            pr.reset_metrics()
        first = FakeProvider("gemini", error=pr.ProviderError("gemini", "auth", status=401))
        second = FakeProvider("groq")
        with self.assertRaises(pr.ProviderError):
            self.run_chain([first, second])
        self.assertEqual(second.calls, 0)

    def test_all_fail_raises_last_plain_copy(self):
        chain = [FakeProvider("gemini", error=pr.ProviderError("gemini", "quota")),
                 FakeProvider("groq", error=pr.ProviderError("groq", "rate_limit"))]
        with self.assertRaises(pr.ProviderError) as ctx:
            self.run_chain(chain)
        self.assertEqual(ctx.exception.provider, "groq")
        self.assertIn("rate-limiting", str(ctx.exception))

    def test_cooldown_reorders_but_never_drops(self):
        pr.record_attempt("gemini", ok=False, latency_s=1,
                          err=pr.ProviderError("gemini", "quota"), now=1000.0)
        self.assertEqual(
            pr.order_by_cooldown(["gemini", "groq", "openai"], now=1001.0),
            ["groq", "openai", "gemini"])
        # Everything cooling: original order still runs.
        for name in ("groq", "openai"):
            pr.record_attempt(name, ok=False, latency_s=1,
                              err=pr.ProviderError(name, "unavailable"), now=1000.0)
        ordered = pr.order_by_cooldown(["gemini", "groq", "openai"], now=1001.0)
        self.assertEqual(sorted(ordered), ["gemini", "groq", "openai"])
        # Success clears cooldown.
        pr.record_attempt("gemini", ok=True, latency_s=1, now=1002.0)
        self.assertEqual(pr.cooldown_remaining("gemini", now=1002.0), 0.0)
        # Retry-After drives the window.
        pr.record_attempt("groq", ok=False, latency_s=1, now=2000.0,
                          err=pr.ProviderError("groq", "rate_limit", retry_after_s=45))
        self.assertAlmostEqual(pr.cooldown_remaining("groq", now=2000.0), 45.0)

    def test_chain_budget_stops_starting_attempts(self):
        ticks = iter([0.0, 0.0, 100.0, 100.0])
        first = FakeProvider("gemini", error=pr.ProviderError("gemini", "unavailable"))
        second = FakeProvider("groq")
        with self.assertRaises(pr.ProviderError):
            self.run_chain([first, second], budget_s=50,
                           clock=lambda: next(ticks, 100.0))
        self.assertEqual(second.calls, 0)

    def test_metrics_snapshot_rates_and_no_data(self):
        snap = pr.metrics_snapshot()
        self.assertIsNone(snap["providers"]["gemini"]["success_rate"])
        pr.record_attempt("gemini", ok=True, latency_s=2)
        pr.record_attempt("gemini", ok=False, latency_s=1,
                          err=pr.ProviderError("gemini", "quota"))
        gemini = pr.metrics_snapshot()["providers"]["gemini"]
        self.assertEqual(gemini["attempts"], 2)
        self.assertEqual(gemini["success_rate"], 0.5)
        self.assertEqual(gemini["avg_latency_ms"], 1500)
        self.assertEqual(gemini["failures_by_kind"], {"quota": 1})
        self.assertEqual(gemini["last_failure_kind"], "quota")
        self.assertTrue(gemini["cooldown_remaining_s"] > 0)
        # Unknown/mock names never pollute the registry.
        pr.record_attempt("MagicMock", ok=False, latency_s=1, err=RuntimeError("x"))
        self.assertNotIn("MagicMock", pr.metrics_snapshot()["providers"])


class ProviderHttpTests(ResilienceBase):
    def test_openai_quota_no_body_leak_and_timeout_tuple(self):
        from backend.content_engine.providers.openai_provider import OpenAIProvider
        with patch("backend.content_engine.providers.openai_provider.requests.post",
                   return_value=resp(429, {"error": {"code": "insufficient_quota",
                                                     "message": SECRET_BODY}},
                                     headers={"Retry-After": "90"})) as post:
            with self.assertRaises(pr.ProviderError) as ctx:
                OpenAIProvider(api_key="k", model="m").generate_json(
                    system_prompt="s", user_prompt="u")
        self.assertEqual(ctx.exception.kind, "quota")
        self.assertEqual(ctx.exception.retry_after_s, 90)
        self.assertNotIn(SECRET_BODY, str(ctx.exception))
        self.assertEqual(post.call_args.kwargs["timeout"], (10.0, 60.0))

    def test_openai_model_fallback_then_invalid_json(self):
        from backend.content_engine.providers.openai_provider import OpenAIProvider
        from config.settings import settings
        ok_shape = {"output": [{"content": [{"type": "output_text",
                                             "text": '["not", "a", "dict"]'}]}]}
        with patch.object(settings, "openai_text_model_fallbacks", "m2"), \
                patch("backend.content_engine.providers.openai_provider.requests.post",
                      side_effect=[resp(404, {"error": {"code": "model_not_found"}}),
                                   resp(200, ok_shape)]):
            with self.assertRaises(pr.ProviderError) as ctx:
                OpenAIProvider(api_key="k", model="m1").generate_json(
                    system_prompt="s", user_prompt="u")
        self.assertEqual(ctx.exception.kind, "invalid_response")

    def test_gemini_resource_exhausted_and_empty_candidates(self):
        from backend.content_engine.providers.gemini_provider import GeminiProvider
        provider = GeminiProvider(api_key="k", model="m")
        with patch("backend.content_engine.providers.gemini_provider.requests.post",
                   return_value=resp(429, {"error": {"status": "RESOURCE_EXHAUSTED",
                                                     "message": SECRET_BODY}})):
            with self.assertRaises(pr.ProviderError) as ctx:
                provider.generate_json(system_prompt="s", user_prompt="u")
        self.assertEqual(ctx.exception.kind, "quota")
        self.assertNotIn(SECRET_BODY, str(ctx.exception))
        with patch("backend.content_engine.providers.gemini_provider.requests.post",
                   return_value=resp(200, {"candidates": []})):
            with self.assertRaises(pr.ProviderError) as ctx:
                provider.generate_json(system_prompt="s", user_prompt="u")
        self.assertEqual(ctx.exception.kind, "invalid_response")
        self.assertTrue(ctx.exception.retryable)

    def test_anthropic_and_groq_errors_sanitized(self):
        from backend.content_engine.providers.anthropic_provider import AnthropicProvider
        from backend.content_engine.providers.groq_provider import GroqProvider
        with patch("backend.content_engine.providers.anthropic_provider.requests.post",
                   return_value=resp(529, {"error": {"type": "overloaded_error",
                                                     "message": SECRET_BODY}})):
            with self.assertRaises(pr.ProviderError) as ctx:
                AnthropicProvider(api_key="k", model="m").generate_json(
                    system_prompt="s", user_prompt="u")
        self.assertEqual(ctx.exception.kind, "unavailable")
        self.assertNotIn(SECRET_BODY, str(ctx.exception))
        with patch("backend.content_engine.providers.groq_provider.requests.post",
                   return_value=resp(401, {"error": {"message": SECRET_BODY}})):
            with self.assertRaises(pr.ProviderError) as ctx:
                GroqProvider(api_key="k", model="m").generate_json(
                    system_prompt="s", user_prompt="u")
        self.assertEqual(ctx.exception.kind, "auth")
        self.assertFalse(ctx.exception.retryable)
        # Non-JSON 502 page -> unavailable, body never echoed.
        with patch("backend.content_engine.providers.groq_provider.requests.post",
                   return_value=resp(502, json_error=True)):
            with self.assertRaises(pr.ProviderError) as ctx:
                GroqProvider(api_key="k", model="m").generate_json(
                    system_prompt="s", user_prompt="u")
        self.assertEqual(ctx.exception.kind, "unavailable")
        self.assertNotIn(SECRET_BODY, str(ctx.exception))

    def test_safe_error_message_surfaces_provider_copy(self):
        from backend.errors import safe_error_message
        err = pr.ProviderError("openai", "quota")
        self.assertEqual(safe_error_message(err, "fallback"), err.user_message)


class DbTests(ResilienceBase):
    def setUp(self):
        super().setUp()
        from backend.models.base import Base
        import backend.models  # noqa: F401 - register all tables
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False,
                                    expire_on_commit=False)
        self.db = self.Session()
        self.addCleanup(self.db.close)

    def test_cache_hit_rates_and_db_entry_stats(self):
        snap = ai_cache.metrics_snapshot(self.db)
        self.assertIsNone(snap["hit_rates"]["generation"]["hit_rate"])
        ai_cache.put_generation(
            self.db, system_prompt="s", user_prompt="u", purpose="script",
            result={"a": 1}, user_id=1)
        self.assertEqual(ai_cache.get_generation(
            self.db, system_prompt="s", user_prompt="u", purpose="script",
            user_id=1), {"a": 1})
        self.assertIsNone(ai_cache.get_generation(
            self.db, system_prompt="s", user_prompt="other", purpose="script",
            user_id=1))
        snap = ai_cache.metrics_snapshot(self.db)
        self.assertEqual(snap["hit_rates"]["generation"],
                         {"hits": 1, "misses": 1, "lookups": 2, "hit_rate": 0.5})
        generation = snap["db"]["generation"]
        self.assertEqual(generation["entries"], 1)
        self.assertEqual(generation["entries_with_hits"], 1)
        self.assertEqual(generation["entry_hit_share"], 1.0)
        self.assertEqual(generation["expired_entries"], 0)

    def test_gateway_queue_metrics_and_dedupe_miss(self):
        from backend.gateway import service
        from backend.models.gateway_request import GatewayRequest
        service.enqueue(self.db, kind="image", prompt={"prompt": "cat"}, user_id=7)
        service.enqueue(self.db, kind="image", prompt={"prompt": "cat"}, user_id=7)
        service.enqueue(self.db, kind="text", prompt={"p": "hi"}, user_id=7)
        detail = service.hook_health(self.db, include_detail=True)
        self.assertEqual(detail["queue"]["by_kind"]["image"]["pending"], 1)
        self.assertEqual(detail["queue"]["by_kind"]["text"]["pending"], 1)
        self.assertEqual(detail["queue"]["active"], 2)
        self.assertIn(detail["queue"]["capacity_state"], ("ok", "busy", "full"))
        self.assertIsNone(detail["queue"]["last_24h"]["success_rate"])
        self.assertIn("providers", detail)
        aggregate = service.hook_health(self.db, include_detail=False)
        self.assertNotIn("queue", aggregate)
        rates = ai_cache.metrics_snapshot()["hit_rates"]["gateway_dedupe"]
        self.assertEqual(rates["hits"], 1)
        self.assertGreaterEqual(rates["misses"], 2)
        # Terminal outcomes feed success rate / turnaround.
        row = self.db.query(GatewayRequest).filter_by(kind="text").first()
        row.status = "done"
        row.claimed_at = row.created_at + timedelta(seconds=30)
        row.completed_at = row.created_at + timedelta(seconds=90)
        self.db.commit()
        queue = service.hook_health(self.db, include_detail=True)["queue"]
        self.assertEqual(queue["last_24h"]["outcomes"]["done"], 1)
        self.assertEqual(queue["last_24h"]["success_rate"], 1.0)
        self.assertEqual(queue["last_24h"]["turnaround_s"]["median"], 90)
        self.assertEqual(queue["last_24h"]["wait_to_claim_s"]["median"], 30)

    def test_quota_status_snapshot_and_exhausted_copy(self):
        from backend.models.operations import GenerationUsage
        from backend.models.user import User
        from backend.security.quotas import quota_snapshot, quota_status
        user = User(id=1, email="q@example.test", password="x",
                    timezone="America/New_York",
                    daily_text_limit=10, daily_image_limit=4)
        self.db.add(user)
        now = datetime(2026, 12, 20, 23, 30, tzinfo=timezone.utc)
        status = quota_status(kind="text", used=8, limit=10, user=user, now=now)
        self.assertEqual(status["state"], "warning")
        self.assertEqual(status["remaining"], 2)
        self.assertEqual(status["day"], "2026-12-20")
        self.assertTrue(status["resets_at"].startswith("2026-12-21T00:00"))
        exhausted = quota_status(kind="text", used=10, limit=10, user=user, now=now)
        self.assertEqual(exhausted["state"], "exhausted")
        self.assertGreater(exhausted["retry_after_s"], 0)
        self.assertIn("10/10 used", exhausted["message"])
        self.assertIn("America/New_York", exhausted["message"])
        # Corrupt timezone: UTC copy, never the raw stored value.
        bad = SimpleNamespace(timezone="Not/AZone")
        self.assertEqual(quota_status(kind="image", used=0, limit=1,
                                      user=bad, now=now)["timezone"], "UTC")
        self.db.add(GenerationUsage(user_id=1, day=status["day"],
                                    kind="text", count=3))
        self.db.commit()
        snapshot = quota_snapshot(self.db, user, now=now)
        self.assertEqual(snapshot["text"]["used"], 3)
        self.assertEqual(snapshot["image"]["remaining"], 4)
        self.assertGreaterEqual(snapshot["generations_at_once"], 1)

    def test_describe_chain_env_muse_and_byok(self):
        from backend import user_ai
        from backend.models.user import User
        from config.settings import settings
        self.db.add(User(id=1, email="c@example.test", password="x"))
        self.db.commit()
        with patch.multiple(settings, ai_provider="muse",
                            gemini_api_key="gemini-secret-value", groq_api_key=None,
                            openai_api_key=None, anthropic_api_key=None):
            described = user_ai.describe_chain(self.db, 1)
        self.assertEqual([c["provider"] for c in described["chain"]],
                         ["muse", "gemini"])
        self.assertTrue(described["fallback"])
        self.assertTrue(described["configured"])
        self.assertNotIn("gemini-secret-value", repr(described))
        with patch.multiple(settings, ai_provider="openai",
                            gemini_api_key=None, groq_api_key=None,
                            openai_api_key=None, anthropic_api_key=None):
            described = user_ai.describe_chain(self.db, 1)
        self.assertFalse(described["configured"])
        self.assertIn("No AI provider is ready", described["note"])


class EndpointTests(ResilienceBase):
    def test_resilience_endpoint_own_data_admin_detail(self):
        from cryptography.fernet import Fernet
        from fastapi.testclient import TestClient

        from backend.api.main import create_app
        from backend.models.auth_session import AuthSession
        from backend.models.base import Base
        from backend.models.user import User
        from backend.security.auth import hash_password, token_digest
        from config.settings import settings

        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        sessions = sessionmaker(engine, autoflush=False)
        encoded = hash_password("fixture-password-123")
        with sessions() as db:
            for uid, plan in ((1, "free"), (2, "admin")):
                db.add(User(id=uid, email=f"u{uid}@example.test",
                            password=encoded, plan=plan))
                db.add(AuthSession(
                    token_hash=token_digest(f"w36-token-{uid}"), user_id=uid,
                    expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
            db.commit()
        for target, value in (("backend.db.session.SessionLocal", sessions),):
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.multiple(
            settings, auto_migrate=False,
            token_encryption_key=Fernet.generate_key().decode(),
            ai_provider="muse", gemini_api_key="gemini-fixture",
            groq_api_key=None, openai_api_key=None, anthropic_api_key=None)
        patcher.start()
        self.addCleanup(patcher.stop)
        client = TestClient(create_app())
        self.addCleanup(client.close)
        self.assertIn(client.get("/account/ai-settings/resilience").status_code,
                      (401, 403))
        regular = client.get("/account/ai-settings/resilience",
                             headers={"Authorization": "Bearer w36-token-1"})
        self.assertEqual(regular.status_code, 200, regular.text)
        body = regular.json()
        self.assertEqual([c["provider"] for c in body["chain"]["chain"]],
                         ["muse", "gemini"])
        self.assertIn("text", body["quota"])
        self.assertIn("health", body["gateway"])
        self.assertFalse(body["detail_available"])
        self.assertNotIn("providers", body)
        self.assertNotIn("gemini-fixture", regular.text)
        admin = client.get("/account/ai-settings/resilience",
                           headers={"Authorization": "Bearer w36-token-2"})
        self.assertEqual(admin.status_code, 200, admin.text)
        body = admin.json()
        self.assertTrue(body["detail_available"])
        self.assertIn("gemini", body["providers"]["providers"])
        self.assertIn("hit_rates", body["ai_cache"])


if __name__ == "__main__":
    unittest.main()
