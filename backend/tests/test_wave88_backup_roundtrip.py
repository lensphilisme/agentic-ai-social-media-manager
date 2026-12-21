"""Wave 88: backup export/import roundtrip fidelity.

Seed a full workspace (agent with every config field, page ref, posts
in every status, comments, keyword/DM rules incl. post-scoped, topic
sources + topics, series+parts, ideas, caption preset, template
preferences + user styles, media bytes + pool/asset metadata,
settings/onboarding), export, import into a fresh user, and diff
field-by-field. Pins: nothing silently dropped/mangled, secrets never
exported, ids remapped consistently, second import idempotent, and
partial/corrupt sections produce honest warnings (Wave 68 guards).
Local only; no Meta, no network.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:////tmp/wave88-test.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import copy
import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import backend.models  # noqa: F401
from backend import workspace_features as features
from backend.models.agent import Agent
from backend.models.base import Base
from backend.models.comment import Comment
from backend.models.content_series import ContentSeries, ContentSeriesPart
from backend.models.keyword_action import KeywordAction
from backend.models.media_asset import MediaAsset
from backend.models.media_blob import MediaBlob
from backend.models.media_pool import MediaPoolItem
from backend.models.page import Page
from backend.models.post import Post
from backend.models.topic import Topic
from backend.models.topic_source import TopicSource
from backend.models.user import User
from backend.models.user_ai_setting import UserAiSetting
from backend.models.user_workspace import CaptionStylePreset, OnboardingState
from backend.models.wave4 import ContentIdea, TemplatePreference, UserTemplateStyle

UTC = timezone.utc
NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
SECRETS = ["PAGE-TOKEN-SECRET", "AI-KEY-SECRET", "TOTP-SECRET",
           "PASSWORD-HASH-SECRET"]


def _blob(key, owner, data):
    return MediaBlob(key=key, owner_user_id=owner,
                     content_type="image/png", size_bytes=len(data),
                     sha256=hashlib.sha256(data).hexdigest(), data=data)


class RoundtripTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _factory(self, name):
        engine = create_engine(f"sqlite:///{Path(self.tmp.name) / name}")
        Base.metadata.create_all(engine)
        self.addCleanup(engine.dispose)
        return sessionmaker(engine, expire_on_commit=False)

    def _seed_source(self, factory):
        with factory() as db:
            db.add(User(id=2, email="src@test", password="PASSWORD-HASH-SECRET",
                        plan="free", timezone="America/Chicago",
                        daily_text_limit=42, daily_image_limit=7,
                        totp_secret="TOTP-SECRET"))
            db.add(UserAiSetting(user_id=2, provider="openai",
                                 api_key_encrypted="AI-KEY-SECRET",
                                 api_key_provider="openai"))
            db.add(Page(id=10, user_id=2, platform="facebook", page_id="111",
                        access_token="PAGE-TOKEN-SECRET", page_name="Mine",
                        instagram_id="ig9", instagram_username="mine.ig",
                        caption_language="es"))
            db.flush()
            db.add(Agent(
                id=20, user_id=2, page_id=10, name="Alpha",
                description="desc", niche="fitness",
                persona={"voice": "warm", "age": 30},
                preferred_templates=["quote"],
                template_colors={"quote": {"background": "#112233"}},
                caption_styles={}, watermark_enabled=False,
                watermark_text="wm", watermark_position="top-left",
                watermark_logo="manual_uploads/user_2/logo.png", personality="bold", tone="fun",
                writing_style="short", instructions="be kind",
                posting_frequency=3, content_mix={"quote": 60},
                content_types={"quote": 60},
                posting_schedule={"times": ["09:00"],
                                  "timezone": "America/Chicago"},
                hashtags_strategy="mix", permanent_hashtags=["#a"],
                hashtag_bank=["#b", "#c"], hashtags_per_post=5,
                engagement_style="chatty", auto_reply_enabled=False,
                caption_language="ht", dm_automation_enabled=True,
                auto_reply_rules={"greeting": "hi"}, max_replies_per_hour=9,
                autolike_enabled=False, like_comments_enabled=False,
                max_likes_per_hour=11, pin_enabled=True, pin_min_like_count=7,
                pin_top_n=2, guardrails={"preview_mode": True, "x": 1},
                template_mix={"quote": 1}, quote_template_mix={"quote": 2},
                story_enabled=True, story_share_all_posts=True,
                story_delay_seconds=45, story_template="story_9_16",
                instagram_crosspost_enabled=None,
                recent_headlines=["h1", "h2"], recent_headlines_days=4,
                status="active"))
            db.flush()
            # Column default replaces explicit None on INSERT; legacy
            # rows carry NULL (= not yet chosen) via UPDATE.
            db.query(Agent).filter(Agent.id == 20).update(
                {"instagram_crosspost_enabled": None})
            db.commit()
            posts = [
                Post(id=100, agent_id=20, page_id=10, content="live post",
                     post_status="published", approved=True,
                     approved_at=NOW - timedelta(days=2),
                     platform_post_id="fb_100", instagram_media_id="ig_100",
                     instagram_status="published",
                     published_time=NOW - timedelta(days=1),
                     scheduled_time=NOW - timedelta(days=1, hours=1),
                     content_type="quote_image",
                     content_json={"title": "T", "slides": [1, 2]},
                     media_url="/media-files/agent_20/a.png",
                     media_urls=["/media-files/agent_20/a.png"],
                     template_key="quote", generation_key="gen-100",
                     story_share=True, instagram_caption_truncated=True,
                     evergreen=True, evergreen_cooldown_days=9,
                     evergreen_max_recycles=3, evergreen_recycle_count=1,
                     evergreen_vary_caption=True,
                     evergreen_last_recycled_at=NOW - timedelta(hours=5),
                     engagement_score=12.5, engagement_points=99, revision=4,
                     created_at=NOW - timedelta(days=3)),
                Post(id=101, agent_id=20, page_id=10, content="approved draft",
                     post_status="draft", approved=True,
                     approved_at=NOW - timedelta(hours=2),
                     created_at=NOW - timedelta(days=2)),
                Post(id=102, agent_id=20, page_id=10, content="failed one",
                     post_status="failed", approved=False,
                     error_message="boom", created_at=NOW - timedelta(days=2)),
                Post(id=103, agent_id=20, page_id=10, content="queued one",
                     post_status="scheduled", approved=True,
                     scheduled_time=NOW + timedelta(days=1),
                     created_at=NOW - timedelta(days=1)),
                Post(id=104, agent_id=20, page_id=10, content="recycle",
                     post_status="draft", approved=False,
                     evergreen_source_id=100,
                     created_at=NOW - timedelta(hours=3)),
            ]
            db.add_all(posts)
            db.flush()
            db.add(Comment(id=200, post_id=100, comment_id="c-1",
                           parent_comment_id="c-0", author="Fan",
                           content="great", sentiment="positive",
                           category="praise", sentiment_label="pos",
                           classification_confidence=0.9,
                           reply_status="replied", like_count=5, pinned=True,
                           suggested_reply="thanks", approved_reply="thanks!",
                           platform_reply_id="r-1",
                           replied_at=NOW - timedelta(hours=1),
                           created_at=NOW - timedelta(hours=2)))
            db.add(Comment(id=201, post_id=100, comment_id="c-2",
                           author="New", content="hi?",
                           reply_status="pending",
                           created_at=NOW - timedelta(minutes=30)))
            db.add_all([
                KeywordAction(id=300, agent_id=20, keyword="price",
                              action="dm_guide", reply_text="see DM",
                              dm_text="guide link", post_id=None, active=True),
                KeywordAction(id=301, agent_id=20, keyword="join",
                              action="reply", reply_text="welcome",
                              dm_text="", post_id=100, active=False),
                TopicSource(id=400, agent_id=20, kind="rss",
                            config={"url": "https://example.com/feed.xml"},
                            enabled=True, consecutive_failures=3,
                            last_error="old"),
                TopicSource(id=401, agent_id=20, kind="seed",
                            config={"topics": ["alpha"]}, enabled=False),
            ])
            db.flush()
            db.add_all([
                Topic(id=500, agent_id=20, source_id=400, title="Topic A",
                      url="https://example.com/a",
                      published_at=NOW - timedelta(days=1),
                      claimed_at=NOW - timedelta(hours=4), status="claimed",
                      created_at=NOW - timedelta(days=1)),
                Topic(id=501, agent_id=20, source_id=None, title="Topic B",
                      url=None, status="new",
                      created_at=NOW - timedelta(hours=6)),
                ContentSeries(id=600, user_id=2, agent_id=20, page_id=10,
                              title="Series One", brief="the brief",
                              status="planned", part_count=2, cadence_hours=12,
                              start_at=NOW + timedelta(days=2),
                              created_at=NOW - timedelta(days=1)),
                ContentIdea(id=700, user_id=2, agent_id=20, title="Idea One",
                            body="idea body", source_type="link",
                            source_url="https://example.com/idea",
                            transcript="words", tags=["x", "y"], niche="fit",
                            status="converted", converted_kind="draft_post",
                            converted_id=101, created_at=NOW - timedelta(days=1)),
                TemplatePreference(user_id=2, template_key="quote",
                                   is_favorite=True, use_count=17,
                                   last_used_at=NOW - timedelta(hours=1)),
                UserTemplateStyle(user_id=2, name="My Style",
                                  base_template_id="quote",
                                  style={"background": "#112233",
                                         "watermark_text": "wm"}),
                CaptionStylePreset(user_id=2, name="Preset One",
                                   override={"size_scale": 1.5}),
                OnboardingState(user_id=2, dismissed=True,
                                completed_steps=["connect", "agent"],
                                dismissed_at=NOW - timedelta(days=5)),
                MediaPoolItem(
                    user_id=2, pool_kind="image", label="pool pic",
                    filename="pic.png", content_type="image/png",
                    size_bytes=4,
                    storage_key="manual_uploads/user_2/media-pools/image/abc-pic.png",
                    media_url="/media-files/manual_uploads/user_2/media-pools/image/abc-pic.png",
                    width=10, height=20, duration_seconds=None,
                    use_count=3, last_used_at=NOW - timedelta(hours=2),
                    created_at=NOW - timedelta(days=1)),
                MediaAsset(agent_id=20, kind="image", provider="gateway",
                           prompt="a cat",
                           storage_url="/media-files/agent_20/a.png",
                           created_at=NOW - timedelta(days=1)),
                _blob("agent_20/a.png", 2, b"PNGDATA"),
                _blob("manual_uploads/user_2/media-pools/image/abc-pic.png",
                      2, b"POOL"),
            ])
            db.flush()
            db.add_all([
                ContentSeriesPart(series_id=600, part_number=1, title="P1",
                                  body="body one",
                                  scheduled_time=NOW + timedelta(days=2),
                                  post_id=100),
                ContentSeriesPart(series_id=600, part_number=2, title="P2",
                                  body="body two",
                                  scheduled_time=NOW + timedelta(days=3),
                                  post_id=None),
            ])
            db.commit()

    def _fresh_target(self, factory, user_id=7, page_id=70):
        with factory() as db:
            db.add(User(id=user_id, email=f"dst{user_id}@test", password="x",
                        plan="free"))
            db.add(Page(id=page_id, user_id=user_id, platform="facebook",
                        page_id="111", access_token="dst-token",
                        page_name="Mine"))
            db.commit()

    def _export(self, factory):
        with factory() as db:
            return json.loads(json.dumps(
                features.export_workspace(db, db.get(User, 2))))

    def test_full_roundtrip_field_by_field(self):
        source = self._factory("src.db")
        self._seed_source(source)
        export = self._export(source)

        blob = json.dumps(export)
        for secret in SECRETS:
            self.assertNotIn(secret, blob)
        for section in ("content_series", "content_ideas",
                        "template_preferences", "user_template_styles",
                        "topics", "media_pool_items", "media_assets"):
            self.assertEqual(len(export[section]), 1 if section != "topics"
                             else 2, section)
            self.assertEqual(export["manifest"][section],
                             len(export[section]), section)

        target = self._factory("dst.db")
        self._fresh_target(target)
        with target() as db:
            result = features.import_workspace(
                db, db.get(User, 7), copy.deepcopy(export),
                restore_posts=True)
            self.assertEqual(result["agents_created"], 1, result)
            self.assertEqual(result["posts_created"], 5, result)
            self.assertEqual(result["comments_created"], 2, result)
            self.assertEqual(result["keyword_actions_created"], 2, result)
            self.assertEqual(result["topic_sources_created"], 2, result)
            self.assertEqual(result["content_series_created"], 1, result)
            self.assertEqual(result["content_ideas_created"], 1, result)
            self.assertEqual(result["template_preferences_created"], 1, result)
            self.assertEqual(result["user_template_styles_created"], 1, result)
            self.assertEqual(result["topics_created"], 2, result)
            self.assertEqual(result["media_pool_items_created"], 1, result)
            self.assertEqual(result["media_assets_created"], 1, result)
            self.assertEqual(result["caption_presets_created"], 1, result)
            self.assertTrue(any("DM automation was ON" in w
                                for w in result["warnings"]), result)
            self.assertTrue(any("unapproved drafts" in w
                                for w in result["warnings"]), result)

            agent = db.query(Agent).one()
            self.assertNotEqual(agent.id, 20)  # ids remapped, not reused
            self.assertEqual(agent.status, "paused")
            self.assertFalse(agent.dm_automation_enabled)  # safety contract
            self.assertIsNone(agent.instagram_crosspost_enabled)
            for field, expected in [
                    ("description", "desc"), ("niche", "fitness"),
                    ("persona", {"voice": "warm", "age": 30}),
                    ("preferred_templates", ["quote"]),
                    ("template_colors", {"quote": {"background": "#112233"}}),
                    ("watermark_enabled", False), ("watermark_text", "wm"),
                    ("watermark_position", "top-left"),
                    ("watermark_logo", ""),  # wave114: source account media key drops on cross-account import
                    ("personality", "bold"), ("tone", "fun"),
                    ("writing_style", "short"), ("instructions", "be kind"),
                    ("posting_frequency", 3), ("content_mix", {"quote": 60}),
                    ("permanent_hashtags", ["#a"]),
                    ("hashtag_bank", ["#b", "#c"]), ("hashtags_per_post", 5),
                    ("engagement_style", "chatty"),
                    ("auto_reply_enabled", False), ("caption_language", "ht"),
                    ("auto_reply_rules", {"greeting": "hi"}),
                    ("max_replies_per_hour", 9), ("autolike_enabled", False),
                    ("like_comments_enabled", False),
                    ("max_likes_per_hour", 11), ("pin_enabled", True),
                    ("pin_min_like_count", 7), ("pin_top_n", 2),
                    ("template_mix", {"quote": 1}),
                    ("quote_template_mix", {"quote": 2}),
                    ("story_enabled", True), ("story_share_all_posts", True),
                    ("story_delay_seconds", 45), ("story_template", "story_9_16"),
                    ("recent_headlines", ["h1", "h2"]),
                    ("recent_headlines_days", 4),
                    ("hashtags_strategy", "mix")]:
                self.assertEqual(getattr(agent, field), expected, field)
            self.assertEqual(agent.guardrails.get("preview_mode"), True)
            self.assertEqual(agent.posting_schedule.get("times"), ["09:00"])

            page = db.get(Page, 70)
            self.assertEqual(page.caption_language, "es")

            posts = {p.content: p for p in db.query(Post).all()}
            live = posts["live post"]
            self.assertEqual((live.post_status, live.approved),
                             ("published", True))
            self.assertEqual(live.agent_id, agent.id)
            self.assertEqual(live.page_id, 70)
            self.assertEqual(live.platform_post_id, "fb_100")
            self.assertEqual(live.content_json,
                             {"title": "T", "slides": [1, 2]})
            self.assertEqual(live.media_url,
                             f"/media-files/agent_{agent.id}/a.png")
            self.assertEqual(live.engagement_score, 12.5)
            self.assertEqual(live.engagement_points, 99)
            self.assertEqual(live.revision, 4)
            self.assertIsNotNone(live.approved_at)
            self.assertIsNotNone(live.evergreen_last_recycled_at)
            self.assertEqual(posts["approved draft"].approved, True)
            self.assertIsNotNone(posts["approved draft"].approved_at)
            self.assertEqual(posts["failed one"].error_message, "boom")
            queued = posts["queued one"]
            self.assertEqual((queued.post_status, queued.approved),
                             ("draft", False))  # never re-queued
            self.assertEqual(posts["recycle"].evergreen_source_id, live.id)

            comments = {c.comment_id: c for c in db.query(Comment).all()}
            self.assertEqual(comments["c-1"].post_id, live.id)
            self.assertEqual(comments["c-1"].reply_status, "replied")
            self.assertEqual(comments["c-1"].like_count, 5)
            self.assertTrue(comments["c-1"].pinned)
            self.assertEqual(comments["c-2"].reply_status, "review")

            keywords = {k.keyword: k
                        for k in db.query(KeywordAction).all()}
            self.assertEqual(keywords["price"].dm_text, "guide link")
            self.assertIsNone(keywords["price"].post_id)
            # Post-scoped DM rule remapped, not widened or dropped.
            self.assertEqual(keywords["join"].post_id, live.id)
            self.assertFalse(keywords["join"].active)

            sources = db.query(TopicSource).all()
            rss = next(s for s in sources if s.kind == "rss")
            self.assertEqual(rss.config["url"],
                             "https://example.com/feed.xml")
            self.assertEqual(rss.consecutive_failures, 0)  # health resets
            topics = {t.title: t for t in db.query(Topic).all()}
            self.assertEqual(topics["Topic A"].source_id, rss.id)
            self.assertEqual(topics["Topic A"].status, "claimed")
            self.assertIsNone(topics["Topic B"].source_id)

            series = db.query(ContentSeries).one()
            self.assertEqual((series.agent_id, series.page_id),
                             (agent.id, 70))
            self.assertEqual(series.brief, "the brief")
            parts = sorted(series.parts, key=lambda p: p.part_number)
            self.assertEqual([p.body for p in parts],
                             ["body one", "body two"])
            self.assertEqual(parts[0].post_id, live.id)
            self.assertIsNone(parts[1].post_id)

            idea = db.query(ContentIdea).one()
            self.assertEqual((idea.agent_id, idea.tags, idea.status),
                             (agent.id, ["x", "y"], "converted"))
            self.assertEqual(idea.converted_kind, "draft_post")
            self.assertIsNone(idea.converted_id)  # old-account id dropped

            pref = db.query(TemplatePreference).one()
            self.assertEqual((pref.is_favorite, pref.use_count), (True, 17))
            style = db.query(UserTemplateStyle).one()
            self.assertEqual(style.style.get("background"), "#112233")
            pool = db.query(MediaPoolItem).one()
            self.assertEqual(
                pool.storage_key,
                "manual_uploads/user_7/media-pools/image/abc-pic.png")
            self.assertEqual(pool.media_url,
                             f"/media-files/{pool.storage_key}")
            self.assertEqual((pool.width, pool.height, pool.use_count),
                             (10, 20, 3))
            asset = db.query(MediaAsset).one()
            self.assertEqual(asset.storage_url,
                             f"/media-files/agent_{agent.id}/a.png")
            blob_keys = {b.key for b in db.query(MediaBlob).all()}
            self.assertIn(f"agent_{agent.id}/a.png", blob_keys)

            user = db.get(User, 7)
            self.assertEqual(user.timezone, "America/Chicago")
            self.assertEqual(user.daily_text_limit, 42)
            self.assertEqual(user.daily_image_limit, 7)
            onboarding = db.query(OnboardingState).one()
            self.assertTrue(onboarding.dismissed)
            # Export carries derived progress; import restores it
            # verbatim (payload recomputes on next read regardless).
            self.assertEqual(
                onboarding.completed_steps,
                export["settings"]["onboarding"]["completed_steps"])

            # Second import: fully idempotent, no duplicates anywhere.
            counts_before = {
                model.__tablename__: db.query(model).count()
                for model in (Agent, Post, Comment, KeywordAction,
                              TopicSource, Topic, ContentSeries,
                              ContentSeriesPart, ContentIdea,
                              TemplatePreference, UserTemplateStyle,
                              CaptionStylePreset, MediaPoolItem, MediaAsset,
                              MediaBlob)}
            again = features.import_workspace(
                db, db.get(User, 7), copy.deepcopy(export),
                restore_posts=True)
            for key in ("agents_created", "posts_created",
                        "comments_created", "keyword_actions_created",
                        "topic_sources_created", "content_series_created",
                        "content_ideas_created",
                        "template_preferences_created",
                        "user_template_styles_created", "topics_created",
                        "media_pool_items_created", "media_assets_created",
                        "caption_presets_created"):
                self.assertEqual(again[key], 0, (key, again))
            counts_after = {
                model.__tablename__: db.query(model).count()
                for model in (Agent, Post, Comment, KeywordAction,
                              TopicSource, Topic, ContentSeries,
                              ContentSeriesPart, ContentIdea,
                              TemplatePreference, UserTemplateStyle,
                              CaptionStylePreset, MediaPoolItem, MediaAsset,
                              MediaBlob)}
            self.assertEqual(counts_before, counts_after)

    def test_corrupt_sections_warn_never_crash(self):
        source = self._factory("src2.db")
        self._seed_source(source)
        export = self._export(source)
        for section in ("content_series", "content_ideas",
                        "template_preferences", "user_template_styles",
                        "topics", "media_pool_items", "media_assets",
                        "keyword_actions", "topic_sources", "pages"):
            export[section] = {"not": "a list"}
        export["settings"]["onboarding"]["completed_steps"] = "nope"
        target = self._factory("dst2.db")
        self._fresh_target(target)
        with target() as db:
            result = features.import_workspace(
                db, db.get(User, 7), export, restore_posts=True)
            self.assertEqual(result["agents_created"], 1, result)
            joined = " ".join(result["warnings"])
            for section in ("content_series", "content_ideas", "topics",
                            "media_assets", "completed_steps"):
                self.assertIn(section, joined)

    def test_partial_corrupt_entries_skip_with_warnings(self):
        source = self._factory("src3.db")
        self._seed_source(source)
        export = self._export(source)
        export["content_series"][0]["parts"] = 5
        export["user_template_styles"][0]["style"] = {"background": "red!"}
        export["topics"].append({"agent_id": 20, "title": "", "url": None})
        export["content_ideas"].append("garbage")
        target = self._factory("dst3.db")
        self._fresh_target(target)
        with target() as db:
            result = features.import_workspace(
                db, db.get(User, 7), export, restore_posts=True)
            self.assertEqual(result["content_series_created"], 1, result)
            self.assertEqual(result["user_template_styles_created"], 0, result)
            joined = " ".join(result["warnings"])
            self.assertIn("parts were not a list", joined)
            self.assertIn("My Style", joined)
            series = db.query(ContentSeries).one()
            self.assertEqual(series.parts, [])


    def test_import_request_model_preserves_new_sections(self):
        # Backup panel spreads the whole export into the body; any
        # section missing from ImportRequest is silently dropped
        # (Wave 9 / Wave 68 bug class).
        from backend.api.routes.workspace import ImportRequest

        sections = ("content_series", "content_ideas",
                    "template_preferences", "user_template_styles",
                    "topics", "media_pool_items", "media_assets")
        payload = ImportRequest(**{name: [{"x": 1}] for name in sections})
        dumped = payload.model_dump(exclude_none=True)
        for name in sections:
            self.assertEqual(dumped.get(name), [{"x": 1}], name)


if __name__ == "__main__":
    unittest.main()
