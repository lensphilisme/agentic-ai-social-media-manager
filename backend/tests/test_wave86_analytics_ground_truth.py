"""Wave 86 analytics + reporting correctness round 2 (local, no push).

Seeded dataset with hand-computed ground truth: multiple pages/agents
(niches)/timezones, DST fall-back + spring-forward, deleted/failed/
uncertain/draft posts, FB+IG crossposts (counted once, totals kept
separate), stories, duplicate snapshots, unmeasured posts, legacy
negative/NULL metrics, competitor snapshots. Every aggregate —
totals, by-weekday/hour, best-time, top posts, growth, follower
deltas, template/content-type breakdown, weekly report, CSV/HTML
export — must match ground truth exactly, with honest
sampled/truncated labels.

Bugs found by probe and fixed this wave:
- weekly FB totals used snapshots taken AFTER the week (a past
  week's report rewrote itself; IG/followers were already as-of).
- weekly summed raw int() metrics (legacy -4 dragged totals).
- next_week_scheduled silently capped at the 100-item display list.
- IG summarize summed negative/bool legacy values.
- competitor growth crashed on naive+aware stamp mix and claimed
  growth between same-instant snapshots; "latest" was by insertion
  id, so a backfilled older snapshot became latest.
- follower series charted future-dated samples.
- dashboard crashed on an invalid stored timezone, counted
  future-dated posts as "today", ignored queued upcoming posts.
- best-time/template/content-type 2,000-post sample caps were
  unlabelled; top-posts ranked legacy negative points below a
  measured 0 while both displayed 0.
- recommendations averaged a legacy inf engagement_rate.
"""
from __future__ import annotations

import csv
import io
import os

os.environ.setdefault("ENV_FILE", "__test_no_env__")
os.environ.setdefault("DATABASE_URL", "sqlite:///__wave86_test__.db")
os.environ.setdefault("CELERY_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTO_MIGRATE", "false")
os.environ.setdefault(
    "TOKEN_ENCRYPTION_KEY", "nQq2o8OJHmBIuj9vPbgXWgSuLnB2lKukBKd8lXeUY9A=")

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.models  # noqa: F401
from backend.analytics.competitors import _growth_summary, competitor_to_dict
from backend.analytics.instagram_insights import summarize_snapshots
from backend.analytics.queries import (
    best_performing_content_type, best_time_to_post,
    engagement_rate_per_post, follower_series_both, post_insights,
    template_performance, top_performing_posts)
from backend.api.routes.dashboard import overview
from backend.api.routes.operations import export_csv, recommendations
from backend.models.agent import Agent
from backend.models.analytics import Analytics
from backend.models.base import Base
from backend.models.feature_stack import CompetitorPage, CompetitorSnapshot
from backend.models.instagram_metric import InstagramMetric
from backend.models.page import Page
from backend.models.page_metric import PageMetric
from backend.models.post import Post
from backend.models.user import User
from backend.report_export import render_html_email, render_text_email
from backend.security.crypto import encrypt_token
from backend.wave4 import weekly_report

UTC = timezone.utc
NOW = datetime.now(UTC)


def req(user):
    return SimpleNamespace(state=SimpleNamespace(user=user), headers={},
                           method="GET", cookies={},
                           url=SimpleNamespace(path="/x"))


class Wave86Base(unittest.TestCase):
    def setUp(self):
        from config.settings import settings
        if not settings.token_encryption_key:
            settings.token_encryption_key = os.environ["TOKEN_ENCRYPTION_KEY"]
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(self.engine, autoflush=False,
                               expire_on_commit=False)()
        self.user = User(id=2, email="u@test", password="x" * 12,
                         plan="free", timezone="America/New_York")
        self.db.add_all([self.user,
                         User(id=3, email="o@test", password="x" * 12,
                              plan="free", timezone="UTC")])
        self.db.flush()
        self.db.add_all([
            Page(id=10, user_id=2, platform="facebook", page_id="111",
                 page_name="Fitness Page", access_token=encrypt_token("t")),
            Page(id=11, user_id=2, platform="facebook", page_id="222",
                 page_name="Cooking Page", access_token=encrypt_token("t")),
            Page(id=12, user_id=3, platform="facebook", page_id="333",
                 page_name="Foreign", access_token=encrypt_token("t"))])
        self.db.flush()
        self.db.add_all([
            Agent(id=20, user_id=2, page_id=10, name="Fit", niche="fitness",
                  status="active"),
            Agent(id=21, user_id=2, page_id=11, name="Cook", niche="cooking",
                  status="active"),
            Agent(id=22, user_id=3, page_id=12, name="Foreign",
                  niche="fitness", status="active")])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def post(self, pid, *, agent=20, page=10, when=None, status="published",
             content_type="text", template=None, content=None, **kw):
        p = Post(id=pid, agent_id=agent, page_id=page,
                 content=content or f"post {pid}",
                 content_type=content_type, template_key=template,
                 post_status=status,
                 published_time=when if status == "published" else kw.pop("published_time", None),
                 **kw)
        self.db.add(p)
        self.db.flush()
        return p

    def snap(self, pid, when, *, likes=0, comments=0, shares=0,
             impressions=0, rate=0.0, points=0):
        self.db.add(Analytics(post_id=pid, timestamp=when, likes=likes,
                              comments=comments, shares=shares,
                              impressions=impressions,
                              engagement_rate=rate,
                              engagement_points=points))


class WeeklyGroundTruthTests(Wave86Base):
    """Week Mon 2026-11-02 America/New_York = [Nov2 05:00Z, Nov9 05:00Z)."""

    def _seed(self):
        # p1 crossposted, in-week snapshot + post-week snapshot.
        self.post(1, when=datetime(2026, 11, 3, 14, tzinfo=UTC),
                  template="quote-a", instagram_media_id="ig1",
                  instagram_status="published")
        self.snap(1, datetime(2026, 11, 4, 14, tzinfo=UTC), likes=10,
                  comments=2, shares=1, impressions=100, rate=.13, points=20)
        self.snap(1, datetime(2026, 11, 20, 14, tzinfo=UTC), likes=999,
                  comments=99, shares=99, impressions=9999, rate=.1,
                  points=999)
        self.db.add_all([
            InstagramMetric(post_id=1, page_id=10, instagram_media_id="ig1",
                            timestamp=datetime(2026, 11, 4, 14, tzinfo=UTC),
                            reach=50, likes=5, comments=1, shares=0, saved=2),
            InstagramMetric(post_id=1, page_id=10, instagram_media_id="ig1",
                            timestamp=datetime(2026, 11, 20, 14, tzinfo=UTC),
                            reach=5000, likes=500, comments=9, shares=9,
                            saved=9)])
        # p2 story, legacy negative/NULL snapshot in week.
        self.post(2, when=datetime(2026, 11, 3, 15, tzinfo=UTC),
                  content_type="story")
        self.snap(2, datetime(2026, 11, 4, 15, tzinfo=UTC), likes=None,
                  comments=-4, shares=3, impressions=None, rate=None,
                  points=None)
        # p3 crosspost IG failed: FB counts, IG does not.
        self.post(3, agent=21, page=11,
                  when=datetime(2026, 11, 5, 14, tzinfo=UTC),
                  content_type="carousel", instagram_media_id="ig3",
                  instagram_status="failed")
        self.snap(3, datetime(2026, 11, 6, 14, tzinfo=UTC), likes=4,
                  comments=0, shares=0, impressions=40, rate=.1, points=4)
        # p4 crossposted, IG unmeasured, FB unmeasured.
        self.post(4, agent=21, page=11,
                  when=datetime(2026, 11, 6, 14, tzinfo=UTC),
                  instagram_media_id="ig4", instagram_status="published")
        # Excluded: failed/uncertain/deleted/draft in week, foreign,
        # published just before week start (Nov2 04:59Z = Nov1 23:59 EST).
        for pid, status in ((5, "failed"), (6, "uncertain"),
                            (7, "deleted"), (8, "draft")):
            self.post(pid, status=status,
                      published_time=datetime(2026, 11, 3, 14, tzinfo=UTC))
            self.snap(pid, datetime(2026, 11, 4, tzinfo=UTC), likes=777,
                      points=777)
        self.post(9, agent=22, page=12,
                  when=datetime(2026, 11, 3, 14, tzinfo=UTC))
        self.snap(9, datetime(2026, 11, 4, tzinfo=UTC), likes=555, points=555)
        self.post(10, when=datetime(2026, 11, 2, 4, 59, tzinfo=UTC))
        self.snap(10, datetime(2026, 11, 4, tzinfo=UTC), likes=444, points=444)
        # Followers: page10 baseline 1000 -> in-week 1030 (post-week
        # 2000 must not count); page11 in-week only, no baseline.
        self.db.add_all([
            PageMetric(page_id=10, fan_count=900, followers_count=1000,
                       timestamp=datetime(2026, 10, 30, tzinfo=UTC)),
            PageMetric(page_id=10, fan_count=920, followers_count=1030,
                       timestamp=datetime(2026, 11, 5, tzinfo=UTC)),
            PageMetric(page_id=10, fan_count=2000, followers_count=2000,
                       timestamp=datetime(2026, 11, 15, tzinfo=UTC)),
            PageMetric(page_id=11, fan_count=50, followers_count=60,
                       timestamp=datetime(2026, 11, 5, tzinfo=UTC))])
        # Next-week queue over the 100 display cap.
        for i in range(105):
            self.post(100 + i, status="scheduled" if i % 2 else "queued",
                      scheduled_time=datetime(2026, 11, 10, 14, tzinfo=UTC)
                      + timedelta(minutes=i))
        self.db.commit()
        return weekly_report(self.db, user_id=2,
                             timezone_name="America/New_York",
                             week_start="2026-11-04")  # any day in week

    def test_weekly_matches_ground_truth(self):
        r = self._seed()
        self.assertEqual((r["week_start"], r["week_end"]),
                         ("2026-11-02", "2026-11-08"))
        # p1,p2,p3,p4 once each — crosspost never double-counted.
        self.assertEqual(r["posts_published"], 4)
        self.assertEqual(r["posts_measured"], 3)  # p4 unmeasured
        # As-of week end, legacy clamped: likes 10+0+4, comments 2+0+0,
        # shares 1+3+0, impressions 100+0+40, points 20+0+4.
        self.assertEqual(r["engagement"], {
            "likes": 14, "comments": 2, "shares": 4,
            "impressions": 140, "engagement_points": 24})
        self.assertEqual(r["avg_engagement_points"], 8.0)
        self.assertEqual(r["top_post"]["post_id"], 1)
        self.assertEqual(r["top_post"]["engagement_points"], 20)
        # IG separate, as-of week end: p1 measured, p4 unmeasured,
        # p3 IG-failed not crossposted.
        ig = r["instagram"]
        self.assertEqual((ig["posts_crossposted"], ig["posts_measured"]),
                         (2, 1))
        self.assertEqual(ig["totals"], {"reach": 50, "likes": 5,
                                        "comments": 1, "shares": 0,
                                        "saved": 2})
        # Follower delta +30 on page10 only.
        self.assertEqual(r["followers"]["total_delta"], 30)
        self.assertEqual(r["followers"]["pages_measured"], 1)
        by_page = {p["page_id"]: p for p in r["followers"]["pages"]}
        self.assertEqual(by_page[10]["delta"], 30)
        self.assertIsNone(by_page[11]["delta"])
        # Queue: true total, truncated list labelled.
        self.assertEqual(r["next_week_scheduled"], 105)
        self.assertEqual(len(r["next_week_queue"]), 100)
        self.assertTrue(r["queue_truncated"])
        self.assertEqual(r["drafts_waiting"], 1)
        self.assertFalse(r["posts_truncated"])

    def test_weekly_exports_match_ground_truth(self):
        r = self._seed()
        html = render_html_email(r)
        text = render_text_email(r)
        for body in (html, text):
            self.assertIn("14 likes", body)
            self.assertNotIn("999", body)
            self.assertIn("105", body)
        self.assertIn("only the first 100 of 105", html)
        self.assertIn("only the first 100", text)


class AggregateGroundTruthTests(Wave86Base):
    def _seed(self):
        base = datetime(2026, 12, 1, 14, tzinfo=UTC)
        # agent20/fitness: text quote-a pts20 imp100; story pts10 imp0
        # (no view count); text quote-a unmeasured.
        self.post(1, when=base, template="quote-a")
        self.snap(1, base, likes=10, comments=2, shares=1, impressions=100,
                  rate=.13, points=20)
        # Older duplicate snapshot must not win.
        self.snap(1, base - timedelta(days=1), likes=1, points=1)
        self.post(2, when=base + timedelta(hours=1), content_type="story",
                  template="story-a")
        self.snap(2, base, likes=5, comments=0, shares=0, impressions=0,
                  rate=0.0, points=10)
        self.post(3, when=base + timedelta(hours=2), template="quote-a")
        # agent21/cooking: carousel quote-a pts30 imp300; text pts-5 legacy.
        self.post(4, agent=21, page=11, when=base + timedelta(hours=3),
                  content_type="carousel", template="quote-a")
        self.snap(4, base, likes=20, comments=5, shares=5, impressions=300,
                  rate=.1, points=30)
        self.post(5, agent=21, page=11, when=base + timedelta(hours=4))
        self.snap(5, base, likes=0, comments=0, shares=0, impressions=10,
                  rate=0.0, points=-5)
        # Excluded statuses + foreign with huge metrics.
        for pid, status in ((6, "failed"), (7, "uncertain"),
                            (8, "deleted")):
            self.post(pid, status=status, published_time=base)
            self.snap(pid, base, likes=999, impressions=999, points=999)
        self.post(9, agent=22, page=12, when=base)
        self.snap(9, base, likes=999, impressions=999, points=999)
        self.db.commit()

    def test_top_posts_and_per_post(self):
        self._seed()
        top = top_performing_posts(db=self.db, user_id=2, limit=10)
        # Measured first by clamped points: 30,20,10,0(legacy -5);
        # unmeasured last despite any stale column.
        self.assertEqual([p["post_id"] for p in top], [4, 1, 2, 5, 3])
        self.assertEqual(top[0]["likes"], 20)
        self.assertFalse(top[-1]["measured"])
        self.assertEqual(top[-1]["freshness_label"], "not measured yet")
        series = engagement_rate_per_post(db=self.db, user_id=2, limit=10)
        self.assertEqual([p["post_id"] for p in series], [5, 4, 3, 2, 1])
        # Per-agent (niche) filter: fitness only.
        fit = top_performing_posts(db=self.db, user_id=2, agent_id=20)
        self.assertEqual([p["post_id"] for p in fit], [1, 2, 3])

    def test_breakdowns(self):
        self._seed()
        meta = {}
        types = {b["content_type"]: b for b in
                 best_performing_content_type(db=self.db, user_id=2,
                                              meta=meta)}
        self.assertFalse(meta["truncated"])
        # text: posts 1,3,5 (3), measured 1,5 -> avg (20+0)/2
        self.assertEqual(types["text"]["posts"], 3)
        self.assertEqual(types["text"]["posts_measured"], 2)
        self.assertEqual(types["text"]["avg_engagement_points"], 10.0)
        self.assertEqual(types["story"]["avg_engagement_points"], 10.0)
        self.assertEqual(types["carousel"]["avg_engagement_points"], 30.0)
        templates = {t["template_key"]: t for t in
                     template_performance(db=self.db, user_id=2)}
        # quote-a measured: p1+p4 (p3 unmeasured excluded)
        self.assertEqual(templates["quote-a"]["posts"], 2)
        self.assertEqual(templates["quote-a"]["avg_engagement_points"], 25.0)
        self.assertEqual(templates["quote-a"]["total_impressions"], 400)
        self.assertEqual(templates["quote-a"]["agents"], 2)
        # story-a: impressions 0 = no view count -> avg None, not 0.
        self.assertIsNone(templates["story-a"]["avg_impressions"])
        self.assertIsNone(templates["story-a"]["avg_engagement_rate"])

    def test_post_insights_vs_average(self):
        self._seed()
        out = post_insights(db=self.db, post_id=1, user_id=2)
        self.assertEqual(len(out["history"]), 2)
        self.assertEqual(out["post"]["likes"], 10)  # latest snapshot
        # Peers of agent20 measured: p2 pts10 -> avg 10; p1 20 = +100%.
        self.assertEqual(out["agent_average"]["avg_engagement_points"], 10.0)
        self.assertEqual(
            out["vs_agent_average"]["engagement_points_delta_pct"], 100.0)
        self.assertEqual(out["template_performance"]["rank_by_points"], 2)
        self.assertIsNone(post_insights(db=self.db, post_id=9, user_id=2))


class BestTimeDSTTests(Wave86Base):
    def test_fall_back_both_folds_same_local_slot(self):
        # Sun 2026-11-01 NY fall-back: 05:30Z=01:30 EDT, 06:30Z=01:30 EST.
        # Both are Sunday hour 1 local; neither shifts to hour 0/2.
        seeds = [(datetime(2026, 11, 1, 5, 30, tzinfo=UTC), 100),
                 (datetime(2026, 11, 1, 6, 30, tzinfo=UTC), 100),
                 (datetime(2026, 11, 2, 14, tzinfo=UTC), 10),   # Mon 09 EST
                 (datetime(2026, 11, 2, 15, tzinfo=UTC), 10),   # Mon 10 EST
                 (datetime(2026, 11, 3, 14, tzinfo=UTC), 10),   # Tue 09
                 (datetime(2026, 11, 3, 15, tzinfo=UTC), 10),
                 (datetime(2026, 11, 4, 14, tzinfo=UTC), 10),   # Wed 09
                 (datetime(2026, 11, 4, 15, tzinfo=UTC), 10)]
        for i, (when, points) in enumerate(seeds):
            self.post(100 + i, when=when)
            self.snap(100 + i, when, likes=points, impressions=100,
                      rate=points / 100, points=points)
        self.db.commit()
        r = best_time_to_post(db=self.db, user_id=2,
                              timezone_name="America/New_York")
        self.assertTrue(r["sufficient"])
        self.assertEqual(r["posts_analyzed"], 8)
        self.assertFalse(r["sample_truncated"])
        sunday = next(d for d in r["by_weekday"] if d["label"] == "Sunday")
        self.assertEqual((sunday["posts"],
                          sunday["avg_engagement_points"]), (2, 100.0))
        hour1 = next(h for h in r["by_hour"] if h["hour"] == 1)
        self.assertEqual(hour1["posts"], 2)
        top = r["suggestions"][0]
        self.assertEqual((top["weekday_label"], top["hour"]),
                         ("Sunday", 1))

    def test_spring_forward_and_kathmandu_offset(self):
        # Agent21 only. Sun 2026-03-08 07:30Z = 03:30 EDT (02:xx skipped).
        self.post(200, agent=21, page=11,
                  when=datetime(2026, 3, 8, 7, 30, tzinfo=UTC))
        self.snap(200, NOW, likes=5, impressions=10, rate=.5, points=5)
        self.db.commit()
        r = best_time_to_post(db=self.db, user_id=2, agent_id=21,
                              timezone_name="America/New_York")
        self.assertEqual([(d["label"], d["posts"]) for d in r["by_weekday"]],
                         [("Sunday", 1)])
        self.assertEqual([h["hour"] for h in r["by_hour"]], [3])
        # Kathmandu UTC+05:45: Mon 00:00Z = Mon 05:45 local.
        r2 = best_time_to_post(db=self.db, user_id=2, agent_id=21,
                               timezone_name="Asia/Kathmandu")
        self.assertEqual([h["hour"] for h in r2["by_hour"]], [13])  # 07:30Z+5:45=13:15


class FollowerSeriesTests(Wave86Base):
    def test_local_day_latest_and_no_future(self):
        zone = ZoneInfo("America/New_York")
        samples = [(NOW - timedelta(days=2, hours=h), 1000 + h)
                   for h in (20, 14, 8, 2)]
        samples += [(NOW - timedelta(hours=3), 2000),
                    (NOW - timedelta(hours=1), 2010),
                    (NOW + timedelta(days=30), 99999)]  # future: excluded
        for when, fan in samples:
            self.db.add(PageMetric(page_id=10, fan_count=fan,
                                   followers_count=fan + 5, timestamp=when))
        self.db.commit()
        # Independent ground truth: latest valid sample per local day.
        expected = {}
        for when, fan in sorted(samples):
            if when <= NOW:
                expected[when.astimezone(zone).date().isoformat()] = fan
        fan_series, followers = follower_series_both(
            db=self.db, page_id=10, days=30, user_id=2,
            timezone_name="America/New_York")
        self.assertEqual({r["day"]: r["fan_count"] for r in fan_series},
                         expected)
        self.assertEqual(followers[-1]["followers_count"],
                         fan_series[-1]["fan_count"] + 5)
        self.assertTrue(all(r["fan_count"] != 99999 for r in fan_series))


class CompetitorGroundTruthTests(Wave86Base):
    def test_growth_mixed_tz_and_same_instant(self):
        def snap(ts, followers, sid=1):
            return SimpleNamespace(captured_at=ts, followers_count=followers,
                                   fan_count=followers - 10, id=sid)
        mixed = _growth_summary([
            snap(datetime(2026, 11, 11, tzinfo=UTC), 130, 2),
            snap(datetime(2026, 11, 1), 100, 1)])  # naive legacy row
        self.assertEqual(mixed["followers_delta"], 30)
        self.assertEqual(mixed["followers_delta_pct"], 30.0)
        self.assertEqual(mixed["span_days"], 10.0)
        self.assertEqual(mixed["followers_per_day"], 3.0)
        same = _growth_summary([
            snap(datetime(2026, 11, 11, tzinfo=UTC), 130, 2),
            snap(datetime(2026, 11, 11, tzinfo=UTC), 100, 1)])
        self.assertFalse(same["measured"])
        self.assertIsNone(same["followers_delta"])

    def test_latest_by_captured_at_not_insertion(self):
        comp = CompetitorPage(id=1, user_id=2, platform="facebook",
                              platform_page_id="999", label="Rival")
        self.db.add(comp)
        self.db.flush()
        # Newer snapshot inserted first, older backfilled after.
        self.db.add_all([
            CompetitorSnapshot(competitor_id=1, status="ok",
                               followers_count=130, fan_count=120,
                               captured_at=datetime(2026, 11, 11, tzinfo=UTC)),
            CompetitorSnapshot(competitor_id=1, status="ok",
                               followers_count=100, fan_count=90,
                               captured_at=datetime(2026, 11, 1, tzinfo=UTC))])
        self.db.commit()
        out = competitor_to_dict(self.db, comp)
        self.assertEqual(out["latest"]["followers_count"], 130)
        self.assertEqual(out["growth"]["followers_delta"], 30)
        self.assertEqual([h["followers_count"] for h in out["history"]],
                         [100, 130])


class DashboardCsvTests(Wave86Base):
    def test_dashboard_today_upcoming_bad_tz(self):
        self.post(1, when=NOW - timedelta(hours=1))
        self.post(2, when=NOW + timedelta(days=2))  # future: not today
        self.post(3, status="queued",
                  scheduled_time=NOW + timedelta(days=1))
        self.post(4, status="scheduled",
                  scheduled_time=NOW + timedelta(days=1))
        self.db.commit()
        out = overview(user_id=2, days=30, db=self.db)
        self.assertEqual(out["posts_published_today"], 1)
        self.assertEqual(out["scheduled_posts_upcoming"], 2)
        self.db.query(User).filter(User.id == 2).update(
            {"timezone": "Bogus/Zone"})
        self.db.commit()
        out = overview(user_id=2, days=30, db=self.db)  # no crash
        self.assertEqual(out["timezone"], "UTC")

    def test_csv_one_row_per_post_latest_metrics(self):
        base = NOW - timedelta(days=1)
        self.post(1, when=base, content="=SUM(A1:A2)",
                  instagram_media_id="ig1", instagram_status="published")
        self.snap(1, base, likes=1, points=1)
        self.snap(1, NOW, likes=10, comments=2, shares=1, impressions=100,
                  rate=.13, points=20)
        self.post(2, status="failed", published_time=base)
        self.post(9, agent=22, page=12, when=base)
        self.db.commit()
        resp = export_csv(req(self.user), status="published", db=self.db)
        rows = list(csv.DictReader(io.StringIO(resp.body.decode("utf-8-sig"))))
        # Crossposted post = one row; failed + foreign excluded.
        self.assertEqual([r["post_id"] for r in rows], ["1"])
        self.assertEqual(rows[0]["likes"], "10")  # latest snapshot
        self.assertEqual(rows[0]["content"], "'=SUM(A1:A2)")  # formula-safe

    def test_recommendations_exclude_inf_rate(self):
        base = NOW - timedelta(days=1)
        for i in range(3):
            self.post(10 + i, when=base, content_type="text")
            self.snap(10 + i, NOW, likes=1, impressions=100, rate=0.1,
                      points=1)
            self.post(20 + i, when=base, content_type="video")
            self.snap(20 + i, NOW, likes=1, impressions=100,
                      rate=float("inf"), points=1)
        self.db.commit()
        out = recommendations(req(self.user), days=30, db=self.db)
        self.assertEqual([i["content_type"] for i in out["items"]], ["text"])
        self.assertAlmostEqual(out["items"][0]["avg_engagement_rate"], 0.1)


class TruncationLabelTests(Wave86Base):
    def test_sample_caps_labelled(self):
        base = NOW - timedelta(days=10)
        posts, snaps = [], []
        for i in range(2005):
            posts.append(Post(id=1000 + i, agent_id=20, page_id=10,
                              content=f"p{i}", content_type="text",
                              template_key="quote-a",
                              post_status="published",
                              published_time=base + timedelta(minutes=i)))
            snaps.append(Analytics(post_id=1000 + i, timestamp=NOW, likes=1,
                                   comments=0, shares=0, impressions=10,
                                   engagement_rate=.1, engagement_points=1))
        self.db.add_all(posts)
        self.db.flush()
        self.db.add_all(snaps)
        self.db.commit()
        meta = {}
        template_performance(db=self.db, user_id=2, meta=meta)
        self.assertEqual(meta, {"truncated": True, "posts_sampled": 2000,
                                "sample_cap": 2000})
        meta = {}
        best_performing_content_type(db=self.db, user_id=2, meta=meta)
        self.assertTrue(meta["truncated"])
        r = best_time_to_post(db=self.db, user_id=2, timezone_name="UTC")
        self.assertTrue(r["sample_truncated"])
        self.assertIn("most recent 2,000", r["sample_note"])
        self.assertEqual(r["posts_analyzed"], 2000)


class InstagramSummarizeTests(unittest.TestCase):
    def test_negative_and_bool_excluded(self):
        rows = [SimpleNamespace(reach=-50, likes=True, comments=3,
                                shares=None, saved=2,
                                timestamp=datetime(2026, 11, 4, tzinfo=UTC)),
                SimpleNamespace(reach=100, likes=10, comments=-1, shares=4,
                                saved=None, timestamp=datetime(2026, 11, 5))]
        out = summarize_snapshots(crossposted=2, latest_rows=rows)
        self.assertEqual(out["totals"], {"reach": 100, "likes": 10,
                                         "comments": 3, "shares": 4,
                                         "saved": 2})
        self.assertEqual(out["totals_measured_posts"],
                         {"reach": 1, "likes": 1, "comments": 1,
                          "shares": 1, "saved": 1})


if __name__ == "__main__":
    unittest.main()
