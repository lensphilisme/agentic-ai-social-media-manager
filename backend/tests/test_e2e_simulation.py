"""End-to-end local simulation of one full autonomous day.

No network, no real Meta/LLM/RSS calls, deterministic and fast. The only
fakes sit at the transport/provider seams production already exposes:

* ``FakeGraph`` -- an in-process fake Meta Graph server. Facebook feed /
  comment / analytics calls arrive through the real
  ``FacebookHybridClient`` with only ``FacebookMCPClient._call_tool``
  (the MCP stdio transport) rerouted into the fake; Instagram, Page
  Stories and IG-insights calls arrive through the real
  ``requests.post/get/request`` calls in ``service.py`` /
  ``instagram.py`` / ``instagram_insights.py``, monkeypatched to the
  same fake. Unknown endpoints raise, so a new outbound call fails the
  test instead of silently reaching the network (a socket guard backs
  this up).
* RSS: ``backend.topics.rss.safe_get`` returns canned feed XML; the
  real feedparser ingest + dedupe runs.
* LLM: a deterministic fake provider behind the real
  ``ContentGenerationEngine`` (so prompt building and the daily text
  quota reservation are the production code paths).
* Motion render: the sanctioned ``motion_video_renderer`` injection
  seam of ``ensure_scheduled_queue``; the fake renderer still runs the
  real deterministic self-judge (``score_draft``) and reserves image
  quota like the default renderer, it just writes a tiny file instead
  of running ffmpeg/TTS.
* Worker dispatch: ``publishing.dispatch_post`` runs
  ``publish_prepared_post`` inline (eager worker) instead of Celery.

Everything else -- scheduler queueing, approval gate, judge, publish
claim, FB+IG cross-post + Stories, IG retry, comment pipeline +
auto-reply rules, analytics collector, quotas -- is production code
against an in-memory SQLite DB and a temp media dir.

Day timeline (one test, in order):
  morning   scheduler tick: RSS ingest (dedupe) -> generate for an
            autonomous agent (approval OFF) and an approval-held agent
            (approval ON) -> judge every draft -> queue; the due
            autonomous post publishes FB + IG cross-post (injected IG
            failure) + FB/IG Stories; the held draft does not move.
  midday    motion agent (paused in the morning) wakes: RSS ingest ->
            render slots through the self-judge (pass queues, a
            judge-failed script is held and never queued), render cap
            defers the rest of the buffer.
  afternoon human approves the held draft -> it publishes; IG retry
            publishes only the Instagram half (Facebook not re-sent);
            a repeat scheduler tick creates no duplicates.
  evening   comments arrive on both published posts -> fetch/classify/
            reply under auto-reply rules (quota, spam, criticism,
            rules-off agent); analytics collect (Page fans, post
            metrics, IG insights); quotas audited and exhaustion
            refused without minting usage.
"""
from __future__ import annotations

import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__test_no_env__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")

import random
import re
import socket
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import requests
from cryptography.fernet import Fernet
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401  (register every table)
from backend import publishing
from backend.api.routes import posts as posts_routes
from backend.engagement.comment_intelligence import pipeline
from backend.integrations.facebook.mcp_client import FacebookMCPClient
from backend.models.agent import Agent
from backend.models.agent_action_log import AgentActionLog
from backend.models.analytics import Analytics
from backend.models.base import Base
from backend.models.comment import Comment
from backend.models.instagram_metric import InstagramMetric
from backend.models.operations import GenerationUsage
from backend.models.page import Page
from backend.models.page_metric import PageMetric
from backend.models.post import Post
from backend.models.topic import Topic
from backend.models.topic_source import TopicSource
from backend.models.user import User
from backend.orchestrator.judge import score_draft
from backend.security.crypto import encrypt_token
from backend.workers import tasks
from config.settings import settings

UTC = timezone.utc

FEEDS = {
    "https://feeds.fake/sky.xml": [
        ("Solar storms light up northern skies", "https://news.fake/solar"),
        # Same story, tracking params only: must dedupe to one topic.
        ("Solar storms light up northern skies",
         "https://news.fake/solar?utm_source=rss&utm_medium=feed"),
        ("Ocean robots map deep coral gardens", "https://news.fake/ocean"),
        ("City libraries lend tools and seeds", "https://news.fake/library"),
    ],
    "https://feeds.fake/town.xml": [
        ("Mountain trails reopen after winter repairs",
         "https://news.fake/trails"),
        ("Bakery ovens bake sourdough at dawn", "https://news.fake/bakery"),
        ("River ferries carry commuters across town",
         "https://news.fake/ferries"),
    ],
    "https://feeds.fake/motion.xml": [
        ("Desert telescopes photograph distant nebulae",
         "https://news.fake/telescopes"),
        ("Coral nurseries shelter young reef fish",
         "https://news.fake/nurseries"),
        ("Metro gardens grow herbs above platforms",
         "https://news.fake/gardens"),
    ],
}


def _feed_xml(items: list[tuple[str, str]]) -> bytes:
    entries = "".join(
        f"<item><title>{title}</title><link>{link}</link>"
        f"<pubDate>Sat, 19 Dec 2026 08:00:00 GMT</pubDate></item>"
        for title, link in items
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<rss version="2.0"><channel><title>Fake Feed</title>'
        f"<link>https://feeds.fake/</link>{entries}</channel></rss>"
    ).encode()


class _FakeResponse:
    def __init__(self, payload: dict, status_code: int = 200,
                 content: bytes = b""):
        self._payload = payload
        self.status_code = status_code
        self.content = content or b"{}"
        self.headers = {"content-type": "application/json"}

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


class FakeGraph:
    """Stateful in-process Meta Graph stand-in (see module docstring)."""

    def __init__(self):
        self.counters: dict[str, int] = {}
        self.posts: dict[str, dict] = {}        # fb post id -> record
        self.containers: dict[str, dict] = {}   # ig container id -> data
        self.ig_media: dict[str, dict] = {}     # ig media id -> container
        self.stories: list[dict] = []           # {platform, id, page_id}
        self.replies: list[dict] = []
        self.calls: list[tuple[str, str]] = []  # (transport, endpoint)
        self.fail_next_ig_publish = False

    def _id(self, kind: str) -> str:
        self.counters[kind] = self.counters.get(kind, 0) + 1
        return f"{kind}-{self.counters[kind]}"

    def count(self, kind: str) -> int:
        return self.counters.get(kind, 0)

    # -- seeding / inspection -------------------------------------------
    def seed_comment(self, post_id: str, comment_id: str, message: str,
                     author_id: str = "fan-1", author: str = "Fan"):
        self.posts[post_id]["comments"].append({
            "id": comment_id, "message": message, "like_count": 3,
            "from": {"id": author_id, "name": author},
        })

    def _new_post(self, page_id: str, message: str) -> str:
        post_id = self._id("fb-post")
        self.posts[post_id] = {
            "id": post_id, "page_id": str(page_id), "message": message,
            "created_time": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S+0000"),
            "comments": [],
        }
        return post_id

    # -- MCP transport (Facebook feed/comments/analytics) ----------------
    async def mcp_call(self, page_id: str, tool: str, args: dict):
        self.calls.append(("mcp", tool))
        args = args or {}
        if tool == "post_to_facebook":
            return {"id": self._new_post(page_id, args.get("message", ""))}
        if tool == "post_image_to_facebook":
            return {"id": self._new_post(page_id, args.get("caption", ""))}
        if tool == "get_page_posts":
            return {"data": [
                {"id": p["id"], "message": p["message"],
                 "created_time": p["created_time"]}
                for p in self.posts.values() if p["page_id"] == str(page_id)
            ]}
        if tool == "get_post_comments":
            post = self.posts.get(str(args.get("post_id")), {})
            return {"data": list(post.get("comments", []))}
        if tool == "reply_to_comment":
            reply_id = self._id("fb-reply")
            self.replies.append({"id": reply_id, "page_id": str(page_id),
                                 **args})
            post = self.posts.get(str(args.get("post_id")))
            if post is not None:  # our reply is visible on the next fetch
                post["comments"].append({
                    "id": reply_id, "message": args.get("message", ""),
                    "from": {"id": str(page_id), "name": "Page"},
                })
            return {"id": reply_id}
        if tool == "get_page_audience_counts":
            base = 1000 + int(str(page_id)[-1]) * 100
            return {"fan_count": base, "followers_count": base + 25}
        if tool == "get_post_share_count":
            return 7
        if tool == "get_post_reactions_breakdown":
            return {"post_reactions_like_total": 42}
        if tool == "get_number_of_comments":
            return 5
        if tool == "get_post_impressions":
            return {"data": [{"name": "post_impressions",
                              "values": [{"value": 1000}]}]}
        raise AssertionError(f"FakeGraph: unhandled MCP tool {tool!r}")

    # -- requests transport (Stories, Instagram, IG insights) -----------
    def http(self, method: str, url: str, **kwargs) -> _FakeResponse:
        parts = [p for p in urlsplit(url).path.split("/") if p]
        # Drop the Graph version segment (v23.0).
        if parts and re.fullmatch(r"v\d+\.\d+", parts[0]):
            parts = parts[1:]
        data = kwargs.get("data") or {}
        self.calls.append((method.lower(), "/".join(parts)))

        if method == "GET" and parts == ["me", "permissions"]:
            return _FakeResponse({"data": [
                {"permission": "instagram_manage_insights",
                 "status": "granted"},
                {"permission": "instagram_content_publish",
                 "status": "granted"},
            ]})
        if method == "GET" and len(parts) == 2 and parts[1] == "insights":
            return _FakeResponse({"data": [
                {"name": name, "values": [{"value": value}]}
                for name, value in (("reach", 500), ("likes", 40),
                                    ("comments", 4), ("shares", 3),
                                    ("saved", 2))
            ]})
        if method == "GET" and len(parts) == 1:
            obj = parts[0]
            if obj in self.containers:
                return _FakeResponse({"status_code": "FINISHED",
                                      "status": "FINISHED"})
            if obj.startswith("fb-photo"):
                return _FakeResponse({"images": [
                    {"source": f"https://cdn.fake/{obj}.jpg"}]})
            if obj.startswith("fb-video"):
                return _FakeResponse({
                    "source": f"https://cdn.fake/{obj}.mp4",
                    "status": {"video_status": "ready"}})
            raise AssertionError(f"FakeGraph: unhandled GET {url}")
        if method != "POST" or len(parts) != 2:
            raise AssertionError(f"FakeGraph: unhandled {method} {url}")
        owner, edge = parts
        if edge == "photos":
            photo_id = self._id("fb-photo")
            if str(data.get("published", "true")).lower() == "true":
                post_id = self._new_post(owner, data.get("caption", ""))
                return _FakeResponse({"id": post_id, "post_id": post_id})
            return _FakeResponse({"id": photo_id})
        if edge == "photo_stories":
            story_id = self._id("fb-story")
            self.stories.append({"platform": "facebook", "id": story_id,
                                 "page_id": owner})
            return _FakeResponse({"id": story_id})
        if edge == "videos":
            return _FakeResponse({"id": self._id("fb-video")})
        if edge == "feed":
            return _FakeResponse(
                {"id": self._new_post(owner, data.get("message", ""))})
        if edge == "media":  # Instagram container create
            container_id = self._id("ig-container")
            self.containers[container_id] = dict(data)
            return _FakeResponse({"id": container_id})
        if edge == "media_publish":
            if self.fail_next_ig_publish:
                self.fail_next_ig_publish = False
                return _FakeResponse(
                    {"error": {"code": 2207076,
                               "message": "Media download failed"}},
                    status_code=400)
            container = self.containers.get(str(data.get("creation_id")), {})
            media_id = self._id("ig-media")
            self.ig_media[media_id] = container
            if container.get("media_type") == "STORIES":
                self.stories.append({"platform": "instagram",
                                     "id": media_id, "page_id": owner})
            return _FakeResponse({"id": media_id})
        raise AssertionError(f"FakeGraph: unhandled {method} {url}")


class FakeProvider:
    """Deterministic LLM provider behind the real content engine."""

    name = "fake-provider"

    def __init__(self):
        self.calls: list[str] = []

    def generate_json(self, *, system_prompt: str, user_prompt: str,
                      user_id: int | None = None) -> dict:
        if "Write a reply to a Facebook comment" in user_prompt:
            self.calls.append("comment_reply")
            return {"reply": "Thanks for asking, the 42 measurements "
                             "cover 18 sites, and the next check lands "
                             "on Tuesday."}
        self.calls.append("text_post")
        match = re.search(r"^- (.+?)(?: \(https?://\S+\))?$", user_prompt,
                          flags=re.MULTILINE)
        headline = (match.group(1) if match else "Local update").strip()
        n = len(self.calls)
        return {
            "hook": f"Did you know {headline[0].lower() + headline[1:]} "
                    f"this week?",
            # Wave 105: body must deliver the hook's topic (the
            # hook-bait judge check flags a body that never mentions
            # the headline) — repeat the headline in the body.
            "body": (
                f"The update on {headline[0].lower() + headline[1:]} "
                f"landed Tuesday with {40 + n} new "
                f"measurements from 3 field teams, and the first results "
                f"cover 18 sites over 6 days of checks. That pace matters "
                f"because each site gets compared again next month."
            ),
            "call_to_action": "What would you check first?",
            "hashtags": ["#daily", "#update"],
        }


class SimulationBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        rng_state = random.getstate()
        random.seed(20261219)
        self.addCleanup(random.setstate, rng_state)

        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.factory = sessionmaker(bind=self.engine,
                                    expire_on_commit=False)
        self.addCleanup(self.engine.dispose)
        self.graph = FakeGraph()
        self.provider = FakeProvider()
        self.now = datetime.now(UTC).replace(second=0, microsecond=0)
        # Mutable slot plan read by the patched compute_next_slots.
        self.slots = [self.now - timedelta(hours=2),
                      self.now + timedelta(hours=3),
                      self.now + timedelta(hours=5)]
        self.dispatched: list[int] = []
        self._seed()
        self._install_fakes()

    # -- fixtures --------------------------------------------------------
    def _seed(self):
        with self.factory() as db:
            db.add(User(id=1, email="sim@local", password="x" * 12,
                        timezone="UTC", daily_text_limit=10,
                        daily_image_limit=10))
            db.flush()
            for page_id, fb_id, ig_id, name in (
                    (1, "1001", "9001", "Sky Page"),
                    (2, "1002", "9002", "Town Page"),
                    (3, "1003", None, "Motion Page")):
                db.add(Page(id=page_id, user_id=1, platform="facebook",
                            page_id=fb_id, page_name=name,
                            access_token="placeholder",
                            instagram_id=ig_id))
            db.flush()
            # A: autonomous (approval OFF by default), IG + Stories on,
            # auto-reply rules on with a 1/hour cap.
            db.add(Agent(
                id=1, user_id=1, page_id=1, name="Sky", status="active",
                content_mix={"text": 100}, guardrails={},
                hashtags_per_post=2, story_enabled=True,
                story_share_all_posts=True, story_delay_seconds=0,
                instagram_crosspost_enabled=True,
                auto_reply_enabled=True, max_replies_per_hour=1,
                auto_reply_rules={"enabled": True,
                                  "categories": ["positive", "question"],
                                  "min_confidence": 0.5},
            ))
            # B: approval gate ON per-agent, no IG cross-post, auto-reply
            # rules OFF (drafts park in review, never auto-send).
            db.add(Agent(
                id=2, user_id=1, page_id=2, name="Town", status="active",
                content_mix={"text": 100},
                guardrails={"require_human_approval": True},
                hashtags_per_post=2, instagram_crosspost_enabled=False,
                auto_reply_enabled=True, auto_reply_rules={},
            ))
            # C: motion-template agent, paused for the morning tick.
            db.add(Agent(
                id=3, user_id=1, page_id=3, name="Motion", status="paused",
                content_mix={"text": 100}, guardrails={},
                preferred_templates=["mindsetvibrations"],
                instagram_crosspost_enabled=False,
            ))
            db.flush()
            for agent_id, url in ((1, "https://feeds.fake/sky.xml"),
                                  (2, "https://feeds.fake/town.xml"),
                                  (3, "https://feeds.fake/motion.xml")):
                db.add(TopicSource(agent_id=agent_id, kind="rss",
                                   config={"url": url}, enabled=True))
            db.commit()
        # Real encrypted tokens, set after the key patch below would be
        # cleaner; do it in _install_fakes via encrypt_token.

    def _install_fakes(self):
        graph, factory = self.graph, self.factory

        def fake_safe_get(url, **kwargs):
            if url not in FEEDS:
                raise AssertionError(f"unexpected RSS fetch {url}")
            return _FakeResponse({}, content=_feed_xml(FEEDS[url]))

        def fake_dispatch(post_id: int) -> bool:
            self.dispatched.append(post_id)
            publishing.publish_prepared_post(post_id)
            return True

        async def fake_mcp(self_client, tool, arguments=None):
            return await graph.mcp_call(
                self_client._cfg.page_id, tool, arguments or {})

        def no_socket(*args, **kwargs):
            raise AssertionError("network access attempted in simulation")

        patchers = [
            # Settings: temp media, local storage, eager, autonomous
            # global default, fresh token key.
            patch.object(settings, "media_local_dir", self.tmp.name),
            patch.object(settings, "media_storage", "local"),
            patch.object(settings, "celery_always_eager", True),
            patch.object(settings, "require_human_approval", False),
            patch.object(settings, "token_encryption_key",
                         Fernet.generate_key().decode()),
            patch("backend.orchestrator.approval._settings_file",
                  lambda: Path(self.tmp.name) / "no-settings.json"),
            # One in-memory DB behind every SessionLocal import site.
            patch("backend.db.session.SessionLocal", factory),
            patch.object(tasks, "SessionLocal", factory),
            patch.object(publishing, "SessionLocal", factory),
            patch.object(pipeline, "SessionLocal", factory),
            patch("backend.analytics.collector.SessionLocal", factory),
            patch("backend.content_engine.engine.SessionLocal", factory),
            patch("backend.media_engine.engine.SessionLocal", factory),
            # Deterministic slot plan (the simulated clock).
            patch.object(tasks, "compute_next_slots",
                         lambda cfg, now_utc, horizon_hours: list(self.slots)),
            # Eager worker dispatch.
            patch.object(publishing, "dispatch_post", fake_dispatch),
            # Transports: MCP stdio + requests + RSS fetch.
            patch.object(FacebookMCPClient, "_call_tool", fake_mcp),
            patch.object(requests, "post",
                         lambda url, **kw: graph.http("POST", url, **kw)),
            patch.object(requests, "get",
                         lambda url, **kw: graph.http("GET", url, **kw)),
            patch.object(requests, "request",
                         lambda method, url, **kw: graph.http(method, url,
                                                              **kw)),
            patch("backend.topics.rss.safe_get", fake_safe_get),
            # LLM provider behind the real content engine.
            patch("backend.user_ai.build_provider_for_user",
                  return_value=self.provider),
            # No-network backstop.
            patch.object(socket, "create_connection", no_socket),
        ]
        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)
        with factory() as db:
            for page in db.query(Page).all():
                page.access_token = encrypt_token(f"fake-token-{page.id}")
            db.commit()

    # -- helpers ---------------------------------------------------------
    def posts(self, agent_id: int) -> list[Post]:
        with self.factory() as db:
            return (db.query(Post).filter(Post.agent_id == agent_id)
                    .order_by(Post.scheduled_time, Post.id).all())

    def usage(self, kind: str) -> int:
        with self.factory() as db:
            row = (db.query(GenerationUsage)
                   .filter_by(user_id=1, kind=kind).first())
            return int(row.count) if row else 0


class AutonomousDaySimulationTests(SimulationBase):
    def test_full_autonomous_day(self):
        graph = self.graph

        # ---- Morning: RSS -> generate -> judge -> queue -> publish ----
        # The autonomous agent's first IG publish fails at Meta; the
        # Facebook post and Stories must still land.
        graph.fail_next_ig_publish = True
        morning = tasks.scheduler_tick(user_id=1)
        self.assertTrue(morning["ok"], morning)
        self.assertEqual(morning["ensured"]["created"], 6, morning)
        self.assertEqual(morning["ensured"]["generation_errors"], 0)

        with self.factory() as db:
            topics = db.query(Topic).all()
            # 3 unique per feed; the utm-duplicate and the paused motion
            # agent's feed contribute nothing yet.
            self.assertEqual(len(topics), 6)
            self.assertEqual(
                len({(t.agent_id, t.url) for t in topics}), 6)

        sky = self.posts(1)
        town = self.posts(2)
        self.assertEqual(len(sky), 3)
        self.assertEqual(len(town), 3)
        # Self-judge: every generated draft passes the real judge.
        for post in sky + town:
            verdict = score_draft(post.content, guardrails={})
            self.assertTrue(verdict["passed"], (post.content, verdict))
        # Approval modes: Sky queued/published autonomously, Town held.
        self.assertEqual([p.post_status for p in sky],
                         ["published", "scheduled", "scheduled"])
        self.assertTrue(all(p.approved for p in sky))
        self.assertEqual([p.post_status for p in town], ["draft"] * 3)
        self.assertFalse(any(p.approved for p in town))
        self.assertIsNone(town[0].platform_post_id)

        sky_live = sky[0]
        self.assertTrue(sky_live.platform_post_id.startswith("fb-post"))
        # IG cross-post failed honestly; FB + both Stories landed.
        self.assertEqual(sky_live.instagram_status, "failed")
        self.assertIn("Instagram cross-post failed",
                      sky_live.error_message or "")
        self.assertEqual(
            sorted(s["platform"] for s in graph.stories),
            ["facebook", "instagram"])
        self.assertEqual(graph.count("fb-post"), 1)

        # ---- Midday: motion agent, self-judge gate, render cap -------
        with self.factory() as db:
            motion_agent = db.get(Agent, 3)
            motion_agent.status = "active"
            db.commit()
            source = (db.query(TopicSource)
                      .filter_by(agent_id=3).one())
            from backend.topics.rss import ingest_rss_for_source
            self.assertEqual(
                ingest_rss_for_source(db=db, source=source), 3)
        self.slots = [self.now + timedelta(hours=2),
                      self.now + timedelta(hours=4),
                      self.now + timedelta(hours=6)]
        render_calls: list[str] = []

        def fake_renderer(agent, topic, family, template_key, db):
            """Injected renderer: real judge + quota, tiny file out."""
            from backend.orchestrator.motion_video import RenderOutcome
            from backend.security.quotas import reserve_generation

            render_calls.append(topic)
            headline = re.search(r"^- (.+?)(?: \(https?://\S+\))?$", topic,
                                 flags=re.MULTILINE)
            title = headline.group(1) if headline else topic
            if len(render_calls) == 2:  # second slot: judge must hold it
                script = ("Check this out! #a #b #c #d #e #f #g #h #i "
                          "#j #k amazing stuff trust me")
            else:
                script = (
                    f"Did you know {title[0].lower() + title[1:]} this "
                    f"week? The update on {title[0].lower() + title[1:]} "
                    f"landed Tuesday with 42 new "
                    f"measurements from 3 field teams across 18 sites "
                    f"over 6 days. What would you check first?")
            judge = score_draft(script, guardrails={}, topic=title)
            if not judge["passed"]:
                return RenderOutcome(
                    status="judge_failed", family=family,
                    template_key=template_key, caption=script,
                    script_text=script, judge=judge,
                    error="Script failed the self-judge gate — "
                          "not rendered or queued.")
            reserve_generation(agent.user_id, "image", 1)
            clip = Path(self.tmp.name) / f"clip-{len(render_calls)}.mp4"
            clip.write_bytes(b"fake-mp4-bytes")
            return RenderOutcome(
                status="rendered", family=family,
                template_key=template_key, video_path=str(clip),
                caption=script, script_text=script, judge=judge)

        # Render cap is 1/tick: each ensure renders one slot, defers rest.
        first = tasks.ensure_scheduled_queue(
            agent_id=3, motion_video_renderer=fake_renderer)
        self.assertEqual((first["created"], first["renders_used"],
                          first["deferred_renders"]), (1, 1, 2), first)
        second = tasks.ensure_scheduled_queue(
            agent_id=3, motion_video_renderer=fake_renderer)
        self.assertEqual((second["created"], second["judge_held"]),
                         (0, 1), second)
        third = tasks.ensure_scheduled_queue(
            agent_id=3, motion_video_renderer=fake_renderer)
        self.assertEqual(third["created"], 1, third)

        motion = self.posts(3)
        queued = [p for p in motion if p.post_status == "scheduled"]
        held = [p for p in motion if p.post_status == "failed"]
        self.assertEqual(len(queued), 2)
        self.assertTrue(all(p.approved for p in queued))
        self.assertTrue(all(
            (p.content_json or {}).get("judge_passed") for p in queued))
        self.assertTrue(all(
            str(p.media_url).startswith("/media-files/agent_3/")
            for p in queued))
        # Judge-held slot: reservation failed with the reason, no queue
        # entry, audit log written, topic released for a later retry.
        self.assertEqual(len(held), 1)
        self.assertIn("self-judge", held[0].error_message or "")
        with self.factory() as db:
            actions = [r.action_type for r in db.query(AgentActionLog)
                       .filter_by(agent_id=3).all()]
            self.assertIn("motion_video_judge_held", actions)
            released = (db.query(Topic).filter_by(agent_id=3)
                        .filter(Topic.status == "new").count())
            self.assertGreaterEqual(released, 1)

        # ---- Afternoon: approval release + IG retry, no duplicates ---
        with self.factory() as db:
            result = posts_routes.approve_post(town[0].id, db=db)
        self.assertEqual(result["post_status"], "scheduled")
        dispatched = publishing.dispatch_due_posts(user_id=1)
        self.assertEqual(dispatched["enqueued"], 1)
        town = self.posts(2)
        self.assertEqual(town[0].post_status, "published")
        self.assertEqual(town[0].instagram_status, "skipped")  # IG off
        self.assertEqual(graph.count("fb-post"), 2)

        # IG retry publishes only the Instagram half.
        fb_before = graph.count("fb-post")
        with self.factory() as db:
            retry = publishing.retry_instagram_crosspost(
                db, post_id=sky_live.id, user_id=1)
        self.assertTrue(retry["ok"], retry)
        self.assertEqual(graph.count("fb-post"), fb_before)
        sky_live = self.posts(1)[0]
        self.assertEqual(sky_live.instagram_status, "published")
        self.assertTrue(sky_live.instagram_media_id.startswith("ig-media"))
        self.assertIsNone(sky_live.error_message)
        # A second retry is a conflict, not a duplicate IG post.
        ig_before = graph.count("ig-media")
        with self.factory() as db:
            with self.assertRaises(publishing.InstagramRetryConflict):
                publishing.retry_instagram_crosspost(
                    db, post_id=sky_live.id, user_id=1)
        self.assertEqual(graph.count("ig-media"), ig_before)

        # Repeat morning tick (same slots/feeds): nothing duplicates --
        # RSS dedupes, slot generation_keys collide harmlessly, due
        # posts are already published, held drafts stay held.
        self.slots = [self.now - timedelta(hours=2),
                      self.now + timedelta(hours=3),
                      self.now + timedelta(hours=5)]
        with self.factory() as db:
            motion_agent = db.get(Agent, 3)
            motion_agent.status = "paused"  # motion buffer already set
            db.commit()
        again = tasks.scheduler_tick(user_id=1)
        self.assertEqual(again["ensured"]["created"], 0, again)
        self.assertEqual(graph.count("fb-post"), 2)
        # Exactly two worker dispatches all day (Sky morning, Town
        # after approval); the repeat tick dispatched nothing.
        self.assertEqual(len(self.dispatched), 2)
        self.assertEqual(len(self.posts(1)), 3)
        self.assertEqual(len(self.posts(2)), 3)
        with self.factory() as db:
            self.assertEqual(db.query(Topic).count(), 9)
            keys = [p.generation_key for p in db.query(Post).all()
                    if p.generation_key]
            self.assertEqual(len(keys), len(set(keys)))

        # ---- Evening: comments under auto-reply rules ----------------
        sky_fb = sky_live.platform_post_id
        graph.seed_comment(sky_fb, "c-q1",
                           "Love this, amazing work! How did you measure "
                           "the 42 sites?")
        graph.seed_comment(sky_fb, "c-q2",
                           "Great update, thank you! When is the next "
                           "check?")
        graph.seed_comment(sky_fb, "c-spam",
                           "Click here for a free crypto giveaway!!!")
        graph.seed_comment(sky_fb, "c-crit",
                           "This is terrible and disappointing, worst "
                           "update ever")
        graph.seed_comment(sky_fb, "c-own", "Our own page comment",
                           author_id="1001", author="Sky Page")
        graph.seed_comment(sky_fb, "c-q1", "duplicate delivery of c-q1")
        town_fb = town[0].platform_post_id
        graph.seed_comment(town_fb, "c-town",
                           "Great update, thank you! When is the next "
                           "check?")

        sky_comments = pipeline.run_comment_pipeline_for_agent(agent_id=1)
        # 4 audience comments stored (own + duplicate excluded); the
        # 1/hour cap lets exactly one auto-reply out.
        self.assertEqual(sky_comments.fetched, 4, sky_comments)
        self.assertEqual(sky_comments.skipped_spam, 1)
        self.assertEqual(sky_comments.replied, 1)
        self.assertEqual(len(graph.replies), 1)
        with self.factory() as db:
            by_id = {c.comment_id: c for c in db.query(Comment).all()}
            self.assertEqual(by_id["c-q1"].reply_status, "replied")
            self.assertTrue(by_id["c-q1"].platform_reply_id)
            # Quota-exhausted eligible comment parks in review with a
            # draft -- not sent, not dropped.
            self.assertEqual(by_id["c-q2"].reply_status, "review")
            self.assertTrue(by_id["c-q2"].suggested_reply)
            self.assertEqual(by_id["c-spam"].reply_status, "skipped")
            self.assertEqual(by_id["c-crit"].reply_status, "review")
            self.assertNotIn("c-own", by_id)
            audits = [r.action_type for r in db.query(AgentActionLog)
                      .filter_by(agent_id=1).all()]
            self.assertIn("auto_reply_sent", audits)
            self.assertIn("auto_reply_blocked", audits)

        # Rules-off agent: draft for review, nothing auto-sent.
        town_comments = pipeline.run_comment_pipeline_for_agent(agent_id=2)
        self.assertEqual(town_comments.fetched, 1)
        self.assertEqual(town_comments.replied, 0)
        self.assertEqual(len(graph.replies), 1)
        with self.factory() as db:
            town_comment = (db.query(Comment)
                            .filter_by(comment_id="c-town").one())
            self.assertEqual(town_comment.reply_status, "review")
            self.assertTrue(town_comment.suggested_reply)

        # Re-running the pipeline fetches/replies to nothing twice
        # (our own reply coming back from Graph is excluded too).
        rerun = pipeline.run_comment_pipeline_for_agent(agent_id=1)
        self.assertEqual((rerun.fetched, rerun.replied), (0, 0))
        self.assertEqual(len(graph.replies), 1)

        # ---- Analytics collect ---------------------------------------
        analytics = tasks.analytics_tick(user_id=1)
        self.assertEqual(analytics["pages_sampled"], 3, analytics)
        self.assertEqual(analytics["posts_sampled"], 2, analytics)
        self.assertEqual(analytics["instagram_rows_written"], 1, analytics)
        with self.factory() as db:
            rows = db.query(Analytics).order_by(Analytics.post_id).all()
            self.assertEqual(len(rows), 2)
            for row in rows:
                self.assertEqual(
                    (row.likes, row.comments, row.shares,
                     row.impressions), (42, 5, 7, 1000))
                self.assertAlmostEqual(row.engagement_rate, 54 / 1000)
            fans = {r.page_id: r.fan_count
                    for r in db.query(PageMetric).all()}
            self.assertEqual(fans, {1: 1100, 2: 1200, 3: 1300})
            ig_row = db.query(InstagramMetric).one()
            self.assertEqual(ig_row.instagram_media_id,
                             sky_live.instagram_media_id)
            self.assertEqual(
                (ig_row.reach, ig_row.likes, ig_row.comments,
                 ig_row.shares, ig_row.saved), (500, 40, 4, 3, 2))

        # ---- Quotas: respected all day, exhaustion refused -----------
        # Text: 6 morning drafts + 3 reply drafts = 9 of 10.
        self.assertEqual(self.provider.calls.count("text_post"), 6)
        self.assertEqual(self.provider.calls.count("comment_reply"), 3)
        self.assertEqual(self.usage("text"), 9)
        # Image: Sky publish render + IG-retry render + 2 motion renders.
        self.assertEqual(self.usage("image"), 4)
        from fastapi import HTTPException

        from backend.security.quotas import reserve_generation
        reserve_generation(1, "text", 1)  # last unit of the day
        self.assertEqual(self.usage("text"), 10)
        with self.assertRaises(HTTPException) as ctx:
            reserve_generation(1, "text", 1)
        self.assertEqual(ctx.exception.status_code, 429)
        self.assertEqual(self.usage("text"), 10)  # refusal mints nothing


class SimulationGuardTests(SimulationBase):
    """The fakes themselves must fail closed (no silent network)."""

    def test_unknown_graph_endpoint_and_socket_raise(self):
        with self.assertRaises(AssertionError):
            requests.post("https://graph.facebook.com/v23.0/1/unknown_edge",
                          data={})
        with self.assertRaises(AssertionError):
            socket.create_connection(("graph.facebook.com", 443))

    def test_judge_holds_spam_draft(self):
        verdict = score_draft(
            "Check this out! #a #b #c #d #e #f #g #h #i #j #k\n\n"
            "Amazing stuff you will love, trust me.",
            guardrails={})
        self.assertFalse(verdict["passed"])


if __name__ == "__main__":
    unittest.main()
