"""P2 carousel system tests (unittest, in-memory SQLite where DB is needed).

Covers: cover-hook formulas (shape + 5-10-word enforcement), the
carousel builder (slide map, slide-count rules per style, real PNG
renders at 1080x1350, exactly one keyword CTA), the carousel judge
(good passes; bad cover / repeated ideas / double-CTA end / overlong
body fail), keyword-action CRUD + engage-step lookup + the fail-loud
reply gate, adapt wiring (multi-image quote_image, never text), the
prompt pack (carousel guidance loads, scans clean), the orchestrator
graph (carousel run publishes a carousel Post), and the API
(401 unauthenticated; draft / publish / 422-hold / typed bypass).
"""
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from io import BytesIO
from unittest.mock import patch

from PIL import Image
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401  (register all models)
from backend.api.routes.manual import router as manual_router
from backend.api.routes.templates import router as templates_router
from backend.models.agent import Agent
from backend.models.auth_session import AuthSession
from backend.models.base import Base
from backend.models.channel_asset import ChannelAsset
from backend.models.page import Page
from backend.models.post import Post
from backend.models.user import User
from backend.security.auth import require_user, token_digest
from config.settings import settings

IDEAS_3 = [
    {"heading": "Rice and beans", "body": "Rice, beans, and one good sauce cost $2 per plate."},
    {"heading": "Pasta night", "body": "Pasta, garlic, and oil feed 4 people for $3."},
    {"heading": "Egg fried rice", "body": "Eggs, rice, and soy sauce make dinner in 10 minutes."},
]
IDEAS_1 = [IDEAS_3[0]]
IDEAS_5 = IDEAS_3 + [
    {"heading": "Lentil soup", "body": "Lentils, carrots, and stock feed 6 people for $4."},
    {"heading": "Bean tacos", "body": "Beans, tortillas, and salsa cost $1 per taco."},
]


def _img(png_bytes):
    return Image.open(BytesIO(png_bytes))


def good_carousel(style="educational", ideas=None):
    from backend.orchestrator.carousel import build_carousel

    return build_carousel(
        topic="budget meals", ideas=list(ideas if ideas is not None else IDEAS_3),
        keyword="GUIDE", style=style,
    )


# ---------------------------------------------------------------------------
# 1. Cover-hook formulas
# ---------------------------------------------------------------------------

class HookFormulaTests(unittest.TestCase):
    def test_each_formula_produces_5_to_10_words(self):
        from backend.orchestrator.carousel_hooks import HOOK_FORMULAS, build_cover_hook

        for key in HOOK_FORMULAS:
            hook = build_cover_hook(key, "budget meals", n=7)
            words = hook.split()
            self.assertTrue(5 <= len(words) <= 10, (key, hook))
            self.assertGreater(len(hook), 0)

    def test_formula_shapes(self):
        from backend.orchestrator.carousel_hooks import build_cover_hook

        self.assertTrue(build_cover_hook("numbered", "budget meals", n=7).startswith("7 "))
        self.assertIn("actually", build_cover_hook("contrarian", "budget meals"))
        self.assertTrue(build_cover_hook("question", "budget meals").endswith("?"))
        self.assertTrue(build_cover_hook("save_promise", "budget meals").startswith("Save this:"))
        self.assertTrue(build_cover_hook("stop_doing", "budget meals").startswith("Stop "))
        pain = build_cover_hook("numbered_pain", "budget meals", n=7)
        self.assertIn("(#4 will hurt)", pain)

    def test_validate_cover_hook_rejects_out_of_range(self):
        from backend.orchestrator.carousel_hooks import validate_cover_hook

        with self.assertRaises(ValueError):
            validate_cover_hook("Budget meals")
        with self.assertRaises(ValueError):
            validate_cover_hook("one two three four five six seven eight nine ten eleven")
        self.assertEqual(validate_cover_hook("7 budget meals that save money"), 6)

    def test_unknown_formula_raises(self):
        from backend.orchestrator.carousel_hooks import build_cover_hook

        with self.assertRaises(ValueError):
            build_cover_hook("nope", "budget meals")

    def test_normalize_keyword(self):
        from backend.orchestrator.carousel_hooks import normalize_keyword

        self.assertEqual(normalize_keyword("guide"), "GUIDE")
        for bad in ("", "two words", "GUIDE!", "a", "TOOLONGKEYWORD123"):
            with self.assertRaises(ValueError, msg=bad):
                normalize_keyword(bad)


# ---------------------------------------------------------------------------
# 2. Carousel builder + real renders
# ---------------------------------------------------------------------------

class CarouselBuilderTests(unittest.TestCase):
    def test_slide_map_and_roles(self):
        carousel = good_carousel()
        roles = [s.role for s in carousel.slides]
        self.assertEqual(roles, ["cover", "second_hook", "stake", "body", "body", "body",
                                 "proof", "summary", "end"])
        self.assertEqual(carousel.total_slides, 9)
        self.assertEqual(carousel.keyword, "GUIDE")
        self.assertTrue(5 <= len(carousel.cover_hook.split()) <= 10)
        end = carousel.slides[-1]
        self.assertEqual(end.heading, "Save this for later.")
        summary = carousel.slides[-2]
        for heading in ("Rice and beans", "Pasta night", "Egg fried rice"):
            self.assertIn(heading, summary.body)

    def test_slide_count_rules_per_style(self):
        from backend.orchestrator.carousel import build_carousel

        self.assertEqual(build_carousel(topic="budget meals", ideas=IDEAS_1).total_slides, 7)
        self.assertEqual(build_carousel(topic="budget meals", ideas=IDEAS_3,
                                        style="educational").total_slides, 9)
        self.assertEqual(build_carousel(topic="budget meals", ideas=IDEAS_5,
                                        style="tutorial").total_slides, 11)
        # General trims extra ideas to the 7-slide cap.
        self.assertEqual(build_carousel(topic="budget meals", ideas=IDEAS_5).total_slides, 7)
        # Tutorial needs at least 3 ideas (9 slides minimum with all roles).
        with self.assertRaises(ValueError):
            build_carousel(topic="budget meals", ideas=IDEAS_1, style="tutorial")
        with self.assertRaises(ValueError):
            build_carousel(topic="budget meals", ideas=IDEAS_1, style="nope")

    def test_body_truncated_to_140_chars(self):
        from backend.orchestrator.carousel import build_carousel

        long_body = "word " * 60
        carousel = build_carousel(
            topic="budget meals",
            ideas=[{"heading": "Rice and beans", "body": long_body}],
        )
        body_slide = [s for s in carousel.slides if s.role == "body"][0]
        self.assertLessEqual(len(body_slide.body), 140)

    def test_renders_real_pngs_1080x1350(self):
        from backend.orchestrator.carousel import render_carousel

        carousel = good_carousel()
        with tempfile.TemporaryDirectory() as tmp:
            render_carousel(carousel, out_dir=tmp)
            for slide in carousel.slides:
                self.assertTrue(slide.png_path.endswith(".png"))
                with open(slide.png_path, "rb") as fh:
                    data = fh.read()
                self.assertGreater(len(data), 1000)
                self.assertEqual(_img(data).size, (1080, 1350))


# ---------------------------------------------------------------------------
# 3. Carousel judge
# ---------------------------------------------------------------------------

class CarouselJudgeTests(unittest.TestCase):
    def test_good_carousel_passes(self):
        from backend.orchestrator.judge import score_carousel

        result = score_carousel(
            [s.to_dict() for s in good_carousel().slides], topic="budget meals")
        self.assertTrue(result["passed"], result)
        self.assertGreaterEqual(result["score"], 60)

    def test_bad_cover_fails(self):
        from backend.orchestrator.judge import score_carousel

        carousel = good_carousel()
        slides = [s.to_dict() for s in carousel.slides]
        slides[0]["heading"] = "Budget meals"
        result = score_carousel(slides, topic="budget meals")
        self.assertFalse(result["passed"], result)
        self.assertFalse(result["checks"]["cover_hook_length_ok"])

    def test_repeated_ideas_fail(self):
        from backend.orchestrator.judge import score_carousel

        carousel = good_carousel()
        slides = [s.to_dict() for s in carousel.slides]
        bodies = [s for s in slides if s["role"] == "body"]
        bodies[1]["heading"] = bodies[0]["heading"]
        bodies[1]["body"] = bodies[0]["body"]
        result = score_carousel(slides, topic="budget meals")
        self.assertFalse(result["passed"], result)
        self.assertFalse(result["checks"]["no_repeated_ideas"])

    def test_double_cta_end_slide_fails(self):
        from backend.orchestrator.judge import score_carousel

        carousel = good_carousel()
        slides = [s.to_dict() for s in carousel.slides]
        slides[-1]["heading"] = "Comment 'GUIDE' and follow for more, save this post"
        result = score_carousel(slides, topic="budget meals")
        self.assertFalse(result["passed"], result)
        self.assertFalse(result["checks"]["end_cta_ok"])

    def test_overlong_body_fails(self):
        from backend.orchestrator.judge import score_carousel

        carousel = good_carousel()
        slides = [s.to_dict() for s in carousel.slides]
        bodies = [s for s in slides if s["role"] == "body"]
        bodies[0]["body"] = "word " * 40
        result = score_carousel(slides, topic="budget meals")
        self.assertFalse(result["passed"], result)
        self.assertFalse(result["checks"]["body_lengths_ok"])


# ---------------------------------------------------------------------------
# 4. Keyword actions + engage lookup + fail-loud reply gate
# ---------------------------------------------------------------------------

class KeywordActionTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        with self.sessions() as db:
            db.add(User(id=1, email="one@test.local", password="x", plan="admin"))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="one",
                        access_token="x", page_name="Anna FB"))
            db.flush()
            agent = Agent(id=1, user_id=1, page_id=1, name="Anna", description="space")
            agent.pages = [db.get(Page, 1)]
            db.add(agent)
            db.commit()

    def tearDown(self):
        self.engine.dispose()

    def test_crud_and_live_lookup(self):
        from backend.engagement.keyword_actions import (
            create_keyword_action, list_keyword_actions, live_keywords,
            update_keyword_action,
        )

        with self.sessions() as db:
            row = create_keyword_action(
                db, agent_id=1, keyword="guide",
                reply_text="Sent! Check your DMs.", dm_text="Here is the guide.",
            )
            self.assertEqual(row.keyword, "GUIDE")
            self.assertTrue(row.active)
            self.assertEqual(live_keywords(1, db=db), ["GUIDE"])
            self.assertEqual(
                [r.keyword for r in list_keyword_actions(db, agent_id=1)], ["GUIDE"])
            update_keyword_action(db, row=row, active=False)
            self.assertEqual(live_keywords(1, db=db), [])
            update_keyword_action(db, row=row, active=True)
            self.assertEqual(live_keywords(1, db=db), ["GUIDE"])
            # Re-creating the same keyword reactivates instead of duplicating.
            again = create_keyword_action(db, agent_id=1, keyword="GUIDE")
            self.assertEqual(again.id, row.id)
            self.assertEqual(len(list_keyword_actions(db, agent_id=1)), 1)

    def test_attempt_reply_fails_loudly_without_live_sender(self):
        from backend.engagement.keyword_actions import (
            attempt_keyword_reply, check_keyword_reply_ready, create_keyword_action,
        )

        with self.sessions() as db:
            create_keyword_action(db, agent_id=1, keyword="GUIDE", dm_text="guide")
            agent = db.get(Agent, 1)
            ready, reason = check_keyword_reply_ready(db, agent=agent)
            self.assertFalse(ready)  # DM automation default OFF (wave 4)
            self.assertIn("DM automation is OFF", reason)
            with self.assertRaises(RuntimeError):
                attempt_keyword_reply(db, agent=agent, keyword="GUIDE")

    def test_attempt_reply_fails_when_auto_reply_off(self):
        from backend.engagement.keyword_actions import (
            attempt_keyword_reply, create_keyword_action,
        )

        with self.sessions() as db:
            create_keyword_action(db, agent_id=1, keyword="GUIDE", dm_text="guide")
            agent = db.get(Agent, 1)
            agent.auto_reply_enabled = False
            with self.assertRaises(RuntimeError) as ctx:
                attempt_keyword_reply(db, agent=agent, keyword="GUIDE")
            self.assertIn("DM automation is OFF", str(ctx.exception))


# ---------------------------------------------------------------------------
# 5. Adapt wiring + prompt pack
# ---------------------------------------------------------------------------

class AdaptCarouselTests(unittest.TestCase):
    def test_adapt_carousel_is_quote_image_only(self):
        from backend.orchestrator.adapt import adapt_carousel

        specs = adapt_carousel(
            carousel=good_carousel(),
            pages=[{"id": 1, "platform": "facebook"}, {"id": 3, "platform": "instagram"}],
        )
        self.assertEqual(len(specs), 18)  # 9 slides x 2 pages
        self.assertTrue(all(s.form == "quote_image" for s in specs))
        self.assertTrue(all(s.form != "text" for s in specs))
        self.assertEqual([s.carousel_role for s in specs[:9]],
                         ["cover", "second_hook", "stake", "body", "body", "body",
                          "proof", "summary", "end"])
        self.assertTrue(all(s.carousel_keyword == "GUIDE" for s in specs))
        self.assertEqual(specs[0].template_id, "carousel_cover")
        self.assertEqual(specs[-1].template_id, "carousel_end")

    def test_prompt_pack_carousel_guidance(self):
        from backend.prompts.loader import compose_system_prompt, find_banned, load_pack

        pack = load_pack()
        self.assertIn("carousel", pack)
        self.assertEqual(find_banned(pack["carousel"]), [])
        with_carousel = compose_system_prompt(platform="instagram", carousel=True)
        self.assertIn("5 to 10 words", with_carousel)
        self.assertIn("one idea per slide", with_carousel.lower())
        without = compose_system_prompt(platform="instagram")
        self.assertNotIn("5 to 10 words", without)


# ---------------------------------------------------------------------------
# 6. Orchestrator graph: carousel run
# ---------------------------------------------------------------------------

class GraphCarouselTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        with self.sessions() as db:
            db.add(User(id=1, email="one@test.local", password="x", plan="admin"))
            db.flush()
            db.add(Page(id=1, user_id=1, platform="facebook", page_id="one", access_token="x"))
            db.flush()
            db.add(Agent(id=1, user_id=1, page_id=1, name="Anna", description="budget meals"))
            db.commit()
        self.patches = [
            patch("backend.db.session.SessionLocal", self.sessions),
            patch.object(settings, "media_local_dir", self.tmp.name),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.engine.dispose()
        self.tmp.cleanup()

    def test_carousel_run_publishes_carousel_post(self):
        from backend.orchestrator.graph_v2 import run_cycle_v2

        carousel = good_carousel()
        result = run_cycle_v2(
            1, 1, draft_text=carousel.caption, require_approval=False,
            media_kind="carousel",
            carousel_slides=[s.to_dict() for s in carousel.slides],
            carousel_keyword="GUIDE",
        )
        self.assertEqual(result["status"], "queued", result["state"])  # queued for publishing tick, not yet live
        self.assertTrue(result["state"]["judge_passed"], result["state"])
        self.assertTrue(any("live keywords" in s for s in result["state"]["steps"]))
        with self.sessions() as db:
            posts = db.query(Post).filter(Post.agent_id == 1).all()
            carousel_posts = [p for p in posts if p.content_type == "carousel"]
            self.assertEqual(len(carousel_posts), 1)
            self.assertEqual(len(carousel_posts[0].media_urls), 9)
            assets = db.query(ChannelAsset).filter(ChannelAsset.agent_id == 1).all()
            self.assertEqual(len(assets), 9)
            self.assertTrue(all(a.form == "quote_image" for a in assets))
            self.assertTrue(all(a.source == "carousel" for a in assets))


# ---------------------------------------------------------------------------
# 7. API: manual carousel + keyword endpoints + templates set
# ---------------------------------------------------------------------------

class CarouselApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(self.engine, autoflush=False)
        with self.sessions() as db:
            db.add_all([
                User(id=1, email="one@test.local", password="x", plan="admin"),
                User(id=2, email="two@test.local", password="x"),
            ])
            db.flush()
            db.add_all([
                Page(id=1, user_id=1, platform="facebook", page_id="one",
                     access_token="x", page_name="Anna FB"),
                Page(id=3, user_id=1, platform="instagram", page_id="anna-ig",
                     access_token="x", page_name="Anna IG"),
            ])
            db.flush()
            agent = Agent(id=1, user_id=1, page_id=1, name="Anna",
                          description="Test influencer about budget meals", niche="budget meals")
            agent.pages = [db.get(Page, 1), db.get(Page, 3)]
            db.add(agent)
            db.add(AuthSession(token_hash=token_digest("one-token"), user_id=1,
                               expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
            db.commit()
        self.patches = [
            patch("backend.db.session.SessionLocal", self.sessions),
            patch.object(settings, "media_local_dir", self.tmp.name),
            # publish_now dispatches to the platform; stub it (no live
            # send in tests).
            patch("backend.manual.service.dispatch_post", lambda post_id: None),
        ]
        for p in self.patches:
            p.start()
        app = FastAPI()
        app.include_router(manual_router, prefix="/manual", dependencies=[Depends(require_user)])
        app.include_router(templates_router, prefix="/templates", dependencies=[Depends(require_user)])
        self.client = TestClient(app)
        self.client.headers["Authorization"] = "Bearer " + "one" + "-token"
        self.anon = TestClient(app)

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.engine.dispose()
        self.tmp.cleanup()

    def _payload(self, **overrides):
        payload = {
            "agent_id": 1,
            "topic": "budget meals",
            "ideas": IDEAS_3,
            "style": "educational",
            "keyword": "GUIDE",
        }
        payload.update(overrides)
        return payload

    def test_unauthenticated_is_401(self):
        self.assertEqual(self.anon.post("/manual/carousel", json=self._payload()).status_code, 401)
        self.assertEqual(self.anon.get("/templates/carousel/set").status_code, 401)
        self.assertEqual(self.anon.get("/manual/keywords", params={"agent_id": 1}).status_code, 401)
        self.assertEqual(self.anon.post("/manual/keywords", json={
            "agent_id": 1, "keyword": "GUIDE"}).status_code, 401)

    def test_carousel_draft_only_returns_slides_and_judge(self):
        resp = self.client.post("/manual/carousel", json=self._payload())
        self.assertEqual(resp.status_code, 200, resp.text)
        body = resp.json()
        self.assertTrue(body["publishable"])
        self.assertTrue(body["judge"]["passed"])
        self.assertEqual(len(body["slides"]), 9)
        self.assertEqual([s["role"] for s in body["slides"]],
                         ["cover", "second_hook", "stake", "body", "body", "body",
                          "proof", "summary", "end"])
        self.assertTrue(all(s["media_url"].startswith("/media-files/") for s in body["slides"]))
        self.assertEqual(body["posts"], [])

    def test_carousel_publish_now_creates_one_post_per_page(self):
        resp = self.client.post("/manual/carousel", json=self._payload(publish_now=True))
        self.assertEqual(resp.status_code, 200, resp.text)
        posts = resp.json()["posts"]
        self.assertEqual(len(posts), 2)
        with self.sessions() as db:
            rows = db.query(Post).filter(Post.agent_id == 1).all()
            self.assertEqual(len(rows), 2)
            for row in rows:
                self.assertEqual(row.content_type, "carousel")
                self.assertEqual(len(row.media_urls), 9)

    def test_failing_carousel_publish_is_422_and_creates_nothing(self):
        repeated = [IDEAS_3[0], IDEAS_3[0], IDEAS_3[2]]
        resp = self.client.post(
            "/manual/carousel", json=self._payload(ideas=repeated, publish_now=True))
        self.assertEqual(resp.status_code, 422, resp.text)
        with self.sessions() as db:
            self.assertEqual(db.query(Post).filter(Post.agent_id == 1).count(), 0)

    def test_typed_carousel_bypasses_judge(self):
        repeated = [IDEAS_3[0], IDEAS_3[0], IDEAS_3[2]]
        resp = self.client.post(
            "/manual/carousel", json=self._payload(ideas=repeated, typed=True, publish_now=True))
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertFalse(resp.json()["judged"])
        self.assertIsNone(resp.json()["judge"])
        self.assertEqual(len(resp.json()["posts"]), 2)

    def test_keyword_endpoints(self):
        created = self.client.post("/manual/keywords", json={
            "agent_id": 1, "keyword": "guide", "dm_text": "Here is the guide."})
        self.assertEqual(created.status_code, 200, created.text)
        self.assertEqual(created.json()["keyword"], "GUIDE")
        listed = self.client.get("/manual/keywords", params={"agent_id": 1})
        self.assertEqual(len(listed.json()["keywords"]), 1)
        live = self.client.get("/manual/keywords/live", params={"agent_id": 1})
        self.assertEqual(live.json()["live_keywords"], ["GUIDE"])
        self.assertIn("ready_to_reply", live.json())
        updated = self.client.patch(
            f"/manual/keywords/{created.json()['id']}", json={"active": False})
        self.assertEqual(updated.status_code, 200)
        self.assertFalse(updated.json()["active"])
        live2 = self.client.get("/manual/keywords/live", params={"agent_id": 1})
        self.assertEqual(live2.json()["live_keywords"], [])
        bad = self.client.post("/manual/keywords", json={"agent_id": 1, "keyword": "two words"})
        self.assertEqual(bad.status_code, 400)

    def test_templates_carousel_set_with_style(self):
        resp = self.client.get("/templates/carousel/set", params={
            "title": "budget meals", "style": "educational",
            "items": "Rice and beans: Rice, beans, and sauce cost $2.|Pasta night: Pasta feeds 4 for $3.|Egg fried rice: Eggs and rice in 10 minutes.",
            "keyword": "GUIDE",
        })
        self.assertEqual(resp.status_code, 200, resp.text)
        body = resp.json()
        self.assertEqual(body["total_slides"], 9)
        self.assertEqual([s["role"] for s in body["slides"]],
                         ["cover", "second_hook", "stake", "body", "body", "body",
                          "proof", "summary", "end"])
        self.assertEqual(body["keyword"], "GUIDE")
        self.assertTrue(all(s["bytes"] > 1000 for s in body["slides"]))
        # The legacy set (no style) is unchanged.
        legacy = self.client.get("/templates/carousel/set", params={
            "title": "7 meals", "items": "Meal 1|Meal 2", "cta": "Save this"})
        self.assertEqual([s["role"] for s in legacy.json()["slides"]],
                         ["cover", "body", "body", "end"])


if __name__ == "__main__":
    unittest.main()
