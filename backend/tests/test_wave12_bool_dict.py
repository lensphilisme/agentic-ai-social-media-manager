"""Wave 12 residual B (local only): bool-in-dict validation.

Wave 11 rejected JSON true/false for numeric *fields*; the same hole
lived inside dict payloads: mix weights ({"memes": true} = weight 1),
posting_schedule posts_per_day, typed dict[str, int]/dict[str, bool]
values, and int 0/1 for known boolean dict keys (guardrails, template
style watermark, caption gradient). All are plain 422s now; legit
payloads (real numbers, real booleans, unknown free-form keys) pass.
"""
from __future__ import annotations

import os
import unittest
from typing import Annotated, Literal

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

from pydantic import ValidationError

from backend.api.schemas.agent import AgentCreateRequest, AgentUpdateRequest
from backend.api.schemas.influencer import (
    InfluencerCreateRequest,
    InfluencerUpdateRequest,
    ScheduleRequest,
)
from backend.captions.style_override import CaptionStyleOverride
from backend.validation import StrictBaseModel
from backend.wave4 import validate_style


class TypedDictModel(StrictBaseModel):
    counts: dict[str, int] = {}
    weights: dict[str, float] = {}
    flags: dict[str, bool] = {}
    nested: dict[str, dict[str, int]] = {}
    maybe_counts: dict[str, int] | None = None
    ratio: float | None = None
    capped: Annotated[int, "x"] = 1
    level: Literal[1, 2] = 1
    either: int | bool = 1
    on: bool = True
    free: dict = {}


class TestTypedDicts(unittest.TestCase):
    def test_bool_rejected_for_numeric_dict_values(self):
        for payload in ({"counts": {"a": True}}, {"weights": {"a": False}},
                        {"nested": {"a": {"b": True}}},
                        {"maybe_counts": {"a": True}}):
            with self.assertRaises(ValidationError, msg=str(payload)):
                TypedDictModel(**payload)

    def test_int_rejected_for_bool_dict_values(self):
        for payload in ({"flags": {"a": 1}}, {"flags": {"a": 0}}):
            with self.assertRaises(ValidationError, msg=str(payload)):
                TypedDictModel(**payload)

    def test_wave11_field_rules_still_hold(self):
        for payload in ({"ratio": False}, {"capped": True}, {"level": True}):
            with self.assertRaises(ValidationError, msg=str(payload)):
                TypedDictModel(**payload)

    def test_legit_values_pass(self):
        m = TypedDictModel(counts={"a": 1}, weights={"a": 0.5},
                           flags={"a": True, "b": False},
                           nested={"a": {"b": 2}}, ratio=1.5,
                           either=True, on=1,  # plain bool field stays lax
                           free={"anything": True, "n": 1})
        self.assertEqual(m.counts, {"a": 1})
        self.assertEqual(m.flags, {"a": True, "b": False})


class TestAgentDicts(unittest.TestCase):
    def test_bool_mix_weights_rejected(self):
        for field in ("content_mix", "content_types",
                      "template_mix", "quote_template_mix"):
            with self.assertRaises(ValidationError, msg=field):
                AgentUpdateRequest(**{field: {"memes": True}})
            with self.assertRaises(ValidationError, msg=field):
                AgentCreateRequest(user_id=1, page_ids=[1], name="A",
                                   **{field: {"memes": False}})

    def test_bool_posts_per_day_rejected(self):
        with self.assertRaises(ValidationError):
            AgentUpdateRequest(posting_schedule={
                "type": "frequency", "posts_per_day": True})

    def test_int_guardrail_booleans_rejected(self):
        for key in ("instagram_crosspost", "preview_mode",
                    "caption_ab_auto_apply", "require_human_approval",
                    "ab_auto_apply", "ab_auto_apply_opt_out"):
            with self.assertRaises(ValidationError, msg=key):
                AgentUpdateRequest(guardrails={key: 1})

    def test_legit_agent_dicts_pass(self):
        req = AgentUpdateRequest(
            content_mix={"memes": 40, "news": 0.5},
            template_mix={"quote": 1},
            posting_schedule={"type": "custom", "timezone": "UTC",
                              "times": ["09:00", "13:00"]},
            guardrails={"preview_mode": True, "caption_template_key": "x",
                        "ab_applied_winners": {"3": "b"}})
        self.assertEqual(req.content_mix["memes"], 40)
        req = AgentUpdateRequest(posting_schedule={
            "type": "auto", "posts_per_day": 3, "timezone_mode": "account"})
        self.assertEqual(req.posting_schedule["posts_per_day"], 3)


class TestInfluencerSchedule(unittest.TestCase):
    def test_bool_posts_per_day_rejected_everywhere(self):
        bad = {"type": "frequency", "posts_per_day": True}
        with self.assertRaises(ValidationError):
            ScheduleRequest(posting_schedule=bad)
        with self.assertRaises(ValidationError):
            InfluencerUpdateRequest(posting_schedule=bad)
        with self.assertRaises(ValidationError):
            InfluencerCreateRequest(user_id=1, name="A", page_ids=[1],
                                    posting_schedule=bad)

    def test_legit_schedules_pass(self):
        self.assertIsNone(ScheduleRequest().posting_schedule)
        req = ScheduleRequest(posting_schedule={
            "type": "custom", "timezone": "America/New_York",
            "times": ["09:00"]})
        self.assertEqual(req.posting_schedule["times"], ["09:00"])
        req = InfluencerCreateRequest(
            user_id=1, name="A", page_ids=[1],
            posting_schedule={"type": "frequency", "posts_per_day": 4})
        self.assertEqual(req.posting_schedule["posts_per_day"], 4)


class TestStyleDicts(unittest.TestCase):
    def test_template_style_watermark_must_be_bool(self):
        for bad in (1, 0, "false"):
            with self.assertRaises(ValueError, msg=repr(bad)):
                validate_style({"watermark_enabled": bad})
        self.assertEqual(validate_style({"watermark_enabled": False}),
                         {"watermark_enabled": False})

    def test_caption_gradient_enabled_must_be_bool(self):
        with self.assertRaises(ValidationError):
            CaptionStyleOverride.model_validate(
                {"fill_gradient": {"enabled": 1}})
        ok = CaptionStyleOverride.model_validate(
            {"fill_gradient": {"enabled": True}, "size_scale": 1.2})
        self.assertTrue(ok.fill_gradient.enabled)


class TestPlain422(unittest.TestCase):
    def test_bool_in_dict_is_422_not_500(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        app = FastAPI()

        @app.patch("/agent")
        def patch_agent(payload: AgentUpdateRequest):
            return {"ok": True}

        client = TestClient(app, raise_server_exceptions=False)
        resp = client.patch("/agent", json={"content_mix": {"memes": True}})
        self.assertEqual(resp.status_code, 422)
        resp = client.patch("/agent", json={"content_mix": {"memes": 40}})
        self.assertEqual(resp.status_code, 200)


if __name__ == "__main__":
    unittest.main()
