"""AI cache layer: skill/prompt, generation, visual, gateway dedupe.

Token-saving contract under test:
- identical deterministic work is answered from cache (no provider /
  gateway call, no quota), scoped per owner;
- a skill edit (new skill hash) invalidates prior results;
- personalized work (DM/comment replies, rewrites, unknown purposes)
  is never cached and creative gateway text is never replayed after
  completion, while concurrent duplicates always dedupe;
- metrics count calls / estimated tokens saved.
"""
from __future__ import annotations

import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


class AiCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        from backend import ai_cache
        from backend.models.ai_cache import AiCacheEntry  # noqa: F401
        from backend.models.base import Base
        from backend.models.gateway_request import GatewayRequest  # noqa: F401

        env = patch.dict(os.environ, {}, clear=False)
        env.start()
        self.addCleanup(env.stop)
        for key in list(os.environ):
            if key.startswith("AI_CACHE") or key == "GEMINI_CACHED_CONTENT":
                os.environ.pop(key, None)
        ai_cache.reset_metrics()
        ai_cache.clear_skill_cache()
        self.ai_cache = ai_cache
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(
            bind=self.engine, autoflush=False, expire_on_commit=False)
        self.db = self.Session()
        # Cleanups run LIFO: dispose must be registered first so the
        # session closes before its engine.
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.db.close)

    # -- 1. skill / prompt cache --------------------------------------
    def test_skill_prompt_hit_and_skill_change_invalidates(self):
        builds = []

        def build():
            builds.append(1)
            return f"block-{len(builds)}"

        first = self.ai_cache.get_skill_prompt(
            template_key="what-if", skill_text="skill v1", builder=build)
        again = self.ai_cache.get_skill_prompt(
            template_key="what-if", skill_text="skill v1", builder=build)
        self.assertEqual(first, again)
        self.assertEqual(len(builds), 1)  # second call was a hit
        # Editing the skill changes its hash -> rebuild, never stale.
        changed = self.ai_cache.get_skill_prompt(
            template_key="what-if", skill_text="skill v2", builder=build)
        self.assertNotEqual(changed, first)
        snap = self.ai_cache.metrics_snapshot()
        self.assertEqual(snap["skill_prompt_hits"], 1)
        self.assertEqual(snap["skill_prompt_misses"], 2)

    def test_load_skill_text_rereads_only_on_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "SKILL.md"
            path.write_text("version one", encoding="utf-8")
            text1, hash1 = self.ai_cache.load_skill_text(path)
            text2, hash2 = self.ai_cache.load_skill_text(path)
            self.assertEqual((text1, hash1), (text2, hash2))
            path.write_text("version two, longer", encoding="utf-8")
            text3, hash3 = self.ai_cache.load_skill_text(path)
            self.assertEqual(text3, "version two, longer")
            self.assertNotEqual(hash3, hash1)

    # -- 2. generation cache -------------------------------------------
    def _gen(self, **kw):
        base = dict(system_prompt="sys " * 100, user_prompt="topic: moon",
                    purpose="script", user_id=7)
        base.update(kw)
        return base

    def test_generation_hit_miss_scope_and_metrics(self):
        self.assertIsNone(self.ai_cache.get_generation(self.db, **self._gen()))
        self.assertTrue(self.ai_cache.put_generation(
            self.db, result={"beats": ["a"]}, **self._gen()))
        hit = self.ai_cache.get_generation(self.db, **self._gen())
        self.assertEqual(hit, {"beats": ["a"]})
        # Mutating the returned copy must not poison the cache.
        hit["beats"].append("x")
        self.assertEqual(
            self.ai_cache.get_generation(self.db, **self._gen()),
            {"beats": ["a"]})
        # Another owner never shares the result.
        self.assertIsNone(self.ai_cache.get_generation(
            self.db, **self._gen(user_id=8)))
        # Different prompt = miss.
        self.assertIsNone(self.ai_cache.get_generation(
            self.db, **self._gen(user_prompt="topic: mars")))
        snap = self.ai_cache.metrics_snapshot(self.db)
        self.assertEqual(snap["generation_hits"], 2)
        self.assertGreaterEqual(snap["calls_saved"], 2)
        self.assertGreater(snap["est_tokens_saved"], 0)
        self.assertEqual(snap["db"]["generation"]["hits"], 2)
        self.assertGreater(snap["db"]["generation"]["est_tokens_saved"], 0)

    def test_generation_skill_hash_invalidation_and_ttl(self):
        self.ai_cache.put_generation(
            self.db, result={"v": 1}, skill_text="skill v1", **self._gen())
        self.assertEqual(self.ai_cache.get_generation(
            self.db, skill_text="skill v1", **self._gen()), {"v": 1})
        # Skill edited -> different key -> miss (invalidation).
        self.assertIsNone(self.ai_cache.get_generation(
            self.db, skill_text="skill v2", **self._gen()))
        # Explicit bulk invalidation by skill hash.
        removed = self.ai_cache.invalidate_skill(
            self.db, self.ai_cache.skill_hash("skill v1"))
        self.assertEqual(removed, 1)
        self.assertIsNone(self.ai_cache.get_generation(
            self.db, skill_text="skill v1", **self._gen()))
        # TTL expiry is enforced on read.
        self.ai_cache.put_generation(
            self.db, result={"v": 2}, ttl_s=60, **self._gen())
        from backend.models.ai_cache import AiCacheEntry

        self.db.query(AiCacheEntry).update(
            {AiCacheEntry.expires_at:
             datetime.now(timezone.utc) - timedelta(seconds=1)},
            synchronize_session=False)
        self.db.commit()
        self.assertIsNone(self.ai_cache.get_generation(self.db, **self._gen()))

    def test_generation_never_caches_personalized_or_unknown(self):
        for purpose in ("dm_reply", "comment_reply", "rewrite", "",
                        "caption", None):
            self.assertFalse(self.ai_cache.is_cacheable(purpose), purpose)
            self.assertFalse(self.ai_cache.put_generation(
                self.db, result={"x": 1}, **self._gen(purpose=purpose)))
            self.assertIsNone(self.ai_cache.get_generation(
                self.db, **self._gen(purpose=purpose)))
        # Even a cacheable purpose is refused when personalized/no_cache.
        self.assertFalse(self.ai_cache.is_cacheable(
            "script", {"personalized": True}))
        self.assertFalse(self.ai_cache.put_generation(
            self.db, result={"x": 1},
            **self._gen(params={"no_cache": True})))
        for purpose in ("script", "scene_spec", "visual_prompt",
                        "hashtag_suggestions"):
            self.assertTrue(self.ai_cache.is_cacheable(purpose), purpose)

    def test_generation_disabled_by_env(self):
        with patch.dict(os.environ, {"AI_CACHE_ENABLED": "0"}):
            self.assertFalse(self.ai_cache.put_generation(
                self.db, result={"x": 1}, **self._gen()))
            self.assertIsNone(self.ai_cache.get_generation(
                self.db, **self._gen()))

    # -- 3. visual cache -------------------------------------------------
    def test_visual_hit_scope_and_stale_invalidation(self):
        params = {"aspect_ratio": "9:16", "purpose": "video_scene_visual"}
        self.assertIsNone(self.ai_cache.get_visual(
            self.db, prompt="a moon", params=params, user_id=7))
        self.assertTrue(self.ai_cache.put_visual(
            self.db, prompt="a moon", media_url="/media-files/gateway/x.png",
            params=params, user_id=7))
        self.assertEqual(self.ai_cache.get_visual(
            self.db, prompt="a moon", params=params, user_id=7),
            "/media-files/gateway/x.png")
        self.assertIsNone(self.ai_cache.get_visual(
            self.db, prompt="a moon", params=params, user_id=8))
        self.assertTrue(self.ai_cache.invalidate_visual(
            self.db, prompt="a moon", params=params, user_id=7))
        self.assertIsNone(self.ai_cache.get_visual(
            self.db, prompt="a moon", params=params, user_id=7))

    # -- 4. gateway dedupe -----------------------------------------------
    def _enqueue(self, **kw):
        from backend.gateway import service

        return service.enqueue(self.db, **kw)

    def test_gateway_pending_duplicate_dedupes(self):
        from backend.models.gateway_request import GatewayRequest

        first = self._enqueue(
            kind="text", prompt={"system_prompt": "s", "user_prompt": "u"},
            user_id=7)
        second = self._enqueue(
            kind="text", prompt={"system_prompt": "s", "user_prompt": "u"},
            user_id=7)
        self.assertEqual(first.id, second.id)
        self.assertTrue(getattr(second, "_ai_cache_deduped", False))
        self.assertEqual(self.db.query(GatewayRequest).count(), 1)
        # Different owner = different work, never shared.
        other = self._enqueue(
            kind="text", prompt={"system_prompt": "s", "user_prompt": "u"},
            user_id=8)
        self.assertNotEqual(other.id, first.id)
        # Opt-out always enqueues fresh.
        fresh = self._enqueue(
            kind="text", prompt={"system_prompt": "s", "user_prompt": "u"},
            params={"dedupe": False}, user_id=7)
        self.assertNotEqual(fresh.id, first.id)
        snap = self.ai_cache.metrics_snapshot()
        self.assertEqual(snap["gateway_dedupe_hits"], 1)

    def test_gateway_recent_done_rules(self):
        from backend.gateway import service

        # Image: recent done is reused (visual asset reuse).
        img = self._enqueue(kind="image", prompt={"prompt": "cat"},
                            user_id=7)
        # Wave 116/120: stored-media answers must be media owned by
        # the requester — the real gateway upload key shape is
        # gateway/<kind>/<request_id>.<ext> (routes/gateway.py).
        media_url = f"/media-files/gateway/image/{img.id}.png"
        service.respond(self.db, request_id=img.id, media_url=media_url)
        again = self._enqueue(kind="image", prompt={"prompt": "cat"},
                              user_id=7)
        self.assertEqual(again.id, img.id)
        self.assertEqual(again.status, "done")
        # Respond seeded the visual cache for the longer TTL window.
        self.assertEqual(self.ai_cache.get_visual(
            self.db, prompt="cat", params={}, user_id=7),
            media_url)

        # Creative text (no purpose): never replayed after completion.
        txt = self._enqueue(
            kind="text", prompt={"system_prompt": "s", "user_prompt": "u"},
            user_id=7)
        service.respond(self.db, request_id=txt.id,
                        response_text='{"caption": "hi"}')
        regen = self._enqueue(
            kind="text", prompt={"system_prompt": "s", "user_prompt": "u"},
            user_id=7)
        self.assertNotEqual(regen.id, txt.id)
        self.assertEqual(regen.status, "pending")

        # Cacheable text (script): recent done reused + cache seeded.
        script = self._enqueue(
            kind="text",
            prompt={"system_prompt": "sys", "user_prompt": "moon"},
            params={"purpose": "script"}, user_id=7)
        service.respond(self.db, request_id=script.id,
                        response_text='{"beats": ["a"]}')
        reused = self._enqueue(
            kind="text",
            prompt={"system_prompt": "sys", "user_prompt": "moon"},
            params={"purpose": "script"}, user_id=7)
        self.assertEqual(reused.id, script.id)
        # Seeded under the governed (skill-injected) prompt + skill
        # hash — exactly the key the engine lookup computes.
        stored = self.db.get(type(script), script.id)
        self.assertEqual(self.ai_cache.get_generation(
            self.db,
            system_prompt=stored.prompt_json["system_prompt"],
            user_prompt="moon", purpose="script",
            skill_hash_value=stored.params_json.get("skill_hash"),
            user_id=7), {"beats": ["a"]})

        # Failed work is never reused.
        bad = self._enqueue(kind="image", prompt={"prompt": "dog"},
                            user_id=7)
        service.fail(self.db, request_id=bad.id, error="nope")
        retry = self._enqueue(kind="image", prompt={"prompt": "dog"},
                              user_id=7)
        self.assertNotEqual(retry.id, bad.id)

    def test_gateway_health_detail_carries_cache_metrics(self):
        from backend.gateway import service

        self._enqueue(kind="image", prompt={"prompt": "cat"}, user_id=7)
        self._enqueue(kind="image", prompt={"prompt": "cat"}, user_id=7)
        detail = service.hook_health(self.db, include_detail=True)
        self.assertIn("ai_cache", detail)
        self.assertEqual(detail["ai_cache"]["gateway_dedupe_hits"], 1)
        aggregate = service.hook_health(self.db, include_detail=False)
        self.assertNotIn("ai_cache", aggregate)

    # -- 5. provider prompt-cache hints -----------------------------------
    def test_provider_hints(self):
        short = "be brief"
        self.assertEqual(self.ai_cache.anthropic_system(short), short)
        long_prompt = "skill block " * 500
        blocks = self.ai_cache.anthropic_system(long_prompt)
        self.assertEqual(blocks[0]["cache_control"], {"type": "ephemeral"})
        self.assertEqual(blocks[0]["text"], long_prompt)

        key = self.ai_cache.openai_prompt_cache_key(long_prompt)
        self.assertTrue(key.startswith("sys-"))
        self.assertNotIn("skill", key)  # hash only, never prompt text
        self.assertEqual(
            key, self.ai_cache.openai_prompt_cache_key(long_prompt))
        self.assertIsNone(self.ai_cache.openai_prompt_cache_key(""))

        self.assertIsNone(self.ai_cache.gemini_cached_content())
        with patch.dict(os.environ,
                        {"GEMINI_CACHED_CONTENT": "cachedContents/abc"}):
            self.assertEqual(self.ai_cache.gemini_cached_content(),
                             "cachedContents/abc")
        with patch.dict(os.environ, {"AI_CACHE_PROVIDER_HINTS": "0"}):
            self.assertEqual(
                self.ai_cache.anthropic_system(long_prompt), long_prompt)
            self.assertIsNone(
                self.ai_cache.openai_prompt_cache_key(long_prompt))

    def test_provider_payloads_carry_hints(self):
        from backend.content_engine.providers.anthropic_provider import (
            AnthropicProvider)
        from backend.content_engine.providers.openai_provider import (
            OpenAIProvider)

        long_prompt = "skill block " * 500

        class Resp:
            status_code = 200

            def __init__(self, data):
                self._data = data

            def json(self):
                return self._data

        with patch("backend.content_engine.providers.anthropic_provider"
                   ".requests.post") as post:
            post.return_value = Resp(
                {"content": [{"type": "text", "text": '{"ok": true}'}]})
            out = AnthropicProvider(api_key="k", model="m").generate_json(
                system_prompt=long_prompt, user_prompt="u")
            self.assertEqual(out, {"ok": True})
            payload = post.call_args.kwargs["json"]
            self.assertEqual(payload["system"][0]["cache_control"],
                             {"type": "ephemeral"})

        with patch("backend.content_engine.providers.openai_provider"
                   ".requests.post") as post:
            post.return_value = Resp({"output": [{"content": [
                {"type": "output_text", "text": '{"ok": true}'}]}]})
            out = OpenAIProvider(api_key="k", model="m").generate_json(
                system_prompt=long_prompt, user_prompt="u")
            self.assertEqual(out, {"ok": True})
            payload = post.call_args.kwargs["json"]
            self.assertTrue(payload["prompt_cache_key"].startswith("sys-"))

    # -- engine wiring ------------------------------------------------------
    def test_engine_generate_json_cache_hit_skips_provider_and_quota(self):
        from contextlib import contextmanager

        from backend.content_engine.engine import ContentGenerationEngine

        calls = []

        class FakeProvider:
            name = "fake"

            def generate_json(self, *, system_prompt, user_prompt,
                              user_id=None):
                calls.append(1)
                return {"hashtags": ["#moon"]}

        engine = ContentGenerationEngine(user_id=7)
        engine._provider = FakeProvider()
        agent = SimpleNamespace(user_id=7)
        reserves = []

        @contextmanager
        def fake_slot(user_id):
            yield

        with patch("backend.content_engine.engine.SessionLocal",
                   self.Session), \
                patch("backend.security.quotas.reserve_generation",
                      lambda uid, kind: reserves.append((uid, kind))), \
                patch("backend.security.quotas.generation_slot", fake_slot):
            first = engine.generate_json(
                agent=agent, system_prompt="sys", user_prompt="caption",
                cache_purpose="hashtag_suggestions")
            second = engine.generate_json(
                agent=agent, system_prompt="sys", user_prompt="caption",
                cache_purpose="hashtag_suggestions")
            # No purpose = creative call, always fresh.
            engine.generate_json(
                agent=agent, system_prompt="sys", user_prompt="caption")
        self.assertEqual(first, second)
        self.assertEqual(len(calls), 2)     # 1 cached pair + 1 uncached
        self.assertEqual(len(reserves), 2)  # hit spent no quota


if __name__ == "__main__":
    unittest.main()
