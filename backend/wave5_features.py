"""Wave 5 features: scheduler fairness + learning-loop completion.

Everything here is local, deterministic and free (no paid calls):

- :func:`fair_interleave` — round-robin ordering so one agent/Page
  cannot monopolise a bounded cron tick while later agents starve.
- A/B winner auto-apply — a decided experiment's winner is written to
  the agent's template/caption settings with an audit log row, but
  ONLY when the agent opted in (``guardrails["ab_auto_apply"] is
  True``; the safe default is OFF, preserving the existing
  "rank/recommend only" promise) and never when the opt-out flag
  ``guardrails["ab_auto_apply_opt_out"]`` is set. Applying is
  idempotent: a second run reports ``already_applied`` and writes no
  second audit row.
- Evergreen remix — formula variations that guarantee a recycled
  caption is never an identical duplicate of the original (or of a
  previous variant) when caption variation is on, even if the AI
  rewrite fails or returns the original text.
- RSS topic clustering / trend detection — ingested topics are
  clustered by shared significant keywords; a cluster's trend score
  combines recency decay with source diversity. Scores describe the
  ingested corpus only; nothing is fetched or invented.
- Posting-time learning per Page — measured posts (latest Analytics
  snapshot only) grouped by local hour for ONE Page, with shrinkage
  toward the Page mean so a single lucky post cannot crown an hour.
  Below the evidence thresholds the answer is an honest
  ``sufficient: False`` with the reason, mirroring
  ``backend.analytics.queries.best_time_to_post`` (which this feeds:
  ``resolve_auto_slots`` in the scheduler policy consumes the learned
  hours when they are proven).
"""
from __future__ import annotations

import logging
import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from statistics import mean
from typing import Iterable, Sequence, TypeVar
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

T = TypeVar("T")


# ---------------------------------------------------------------------------
# Scheduler fairness
# ---------------------------------------------------------------------------

def fair_interleave(groups: Sequence[Sequence[T]]) -> list[T]:
    """Round-robin merge: first item of every group, then second, ...

    The scheduler builds one work list per agent (itself interleaved
    across that agent's Pages); merging those lists round-robin means
    a tick with a small generation/render budget serves every agent's
    earliest slot before any agent's second slot, instead of filling
    agent #1's whole buffer while agent #50 gets nothing tick after
    tick. Order inside each group is preserved exactly.
    """
    out: list[T] = []
    depth = max((len(g) for g in groups), default=0)
    for index in range(depth):
        for group in groups:
            if index < len(group):
                out.append(group[index])
    return out


# ---------------------------------------------------------------------------
# A/B winner auto-apply
# ---------------------------------------------------------------------------

AB_AUTO_APPLY_KEY = "ab_auto_apply"
AB_AUTO_APPLY_OPT_OUT_KEY = "ab_auto_apply_opt_out"
AB_APPLIED_KEY = "ab_applied_winners"  # guardrails: {str(test_id): winner}


def ab_auto_apply_enabled(agent) -> bool:
    """Opt-in only (safe default OFF); explicit opt-out always wins."""
    guardrails = getattr(agent, "guardrails", None) or {}
    if not isinstance(guardrails, dict):
        return False
    if guardrails.get(AB_AUTO_APPLY_OPT_OUT_KEY) is True:
        return False
    return guardrails.get(AB_AUTO_APPLY_KEY) is True


def _known_caption_template(key: str) -> bool:
    try:
        from backend.captions.ass_templates import TEMPLATES

        return key in TEMPLATES
    except Exception:
        return False


def _known_quote_template(key: str) -> bool:
    try:
        from backend.media_engine.quote_templates import QUOTE_TEMPLATES

        return key in QUOTE_TEMPLATES
    except Exception:
        return False


def _known_hook_formula(key: str) -> bool:
    try:
        from backend.orchestrator.carousel_hooks import HOOK_FORMULAS

        return key in HOOK_FORMULAS
    except Exception:
        return False


def apply_ab_winner(db: Session, test_id: int, *, require_opt_in: bool = True,
                    actor: str | int | None = None) -> dict:
    """Apply a decided A/B winner to its agent's settings, once.

    The test is (re-)evaluated first via ``decide_ab_test`` so a
    winner is only ever applied when both variants have enough
    measured samples and the margin clears the threshold — thin data
    applies nothing. Returns a plain result dict; ``applied`` is True
    only when settings actually changed on this call.
    """
    from backend.models.ab_test import ABTest
    from backend.models.agent import Agent
    from backend.models.agent_action_log import AgentActionLog
    from backend.orchestrator.ab_select import decide_ab_test

    test = db.get(ABTest, int(test_id))
    if test is None:
        return {"ok": False, "applied": False, "reason": "test_not_found",
                "test_id": int(test_id)}
    if test.agent_id is None:
        return {"ok": False, "applied": False, "reason": "no_agent",
                "test_id": test.id}
    agent = db.get(Agent, int(test.agent_id))
    if agent is None:
        return {"ok": False, "applied": False, "reason": "agent_not_found",
                "test_id": test.id}
    if require_opt_in and not ab_auto_apply_enabled(agent):
        return {"ok": True, "applied": False, "reason": "not_opted_in",
                "test_id": test.id, "agent_id": agent.id}

    decided = decide_ab_test(db, test.id)
    db.refresh(test)
    if decided.get("status") != "decided" or not test.winner:
        return {"ok": True, "applied": False, "reason": "insufficient_data",
                "test_id": test.id, "agent_id": agent.id,
                "samples_a": test.samples_a, "samples_b": test.samples_b}

    winner = str(test.winner)
    loser = test.template_b if winner == test.template_a else test.template_a
    guardrails = dict(agent.guardrails or {})
    applied_map = dict(guardrails.get(AB_APPLIED_KEY) or {})
    if applied_map.get(str(test.id)) == winner:
        return {"ok": True, "applied": False, "reason": "already_applied",
                "test_id": test.id, "agent_id": agent.id, "winner": winner}

    changes: dict[str, object] = {}
    if test.kind == "caption_template":
        if not _known_caption_template(winner):
            return {"ok": True, "applied": False,
                    "reason": "unknown_caption_template",
                    "test_id": test.id, "agent_id": agent.id, "winner": winner}
        changes["caption_template_key"] = {
            "from": guardrails.get("caption_template_key"), "to": winner}
        guardrails["caption_template_key"] = winner
    elif test.kind == "carousel_cover":
        formula = winner.split(":", 1)[1] if ":" in winner else winner
        if not _known_hook_formula(formula):
            return {"ok": True, "applied": False,
                    "reason": "unknown_hook_formula",
                    "test_id": test.id, "agent_id": agent.id, "winner": winner}
        changes["carousel_hook_formula"] = {
            "from": guardrails.get("carousel_hook_formula"), "to": formula}
        guardrails["carousel_hook_formula"] = formula
    elif test.kind == "template":
        # Real, consumed settings: the picker selection order (the
        # scheduler rotation reads preferred_templates) and, for quote
        # templates, the weighted mix media generation picks from.
        preferred = [str(t) for t in (agent.preferred_templates or [])]
        reordered = [winner] + [t for t in preferred if t != winner]
        if reordered != preferred:
            changes["preferred_templates"] = {
                "from": preferred, "to": reordered}
            agent.preferred_templates = reordered
        if _known_quote_template(winner):
            mix = dict(agent.quote_template_mix or {})
            new_mix = {**mix, winner: 1}
            if _known_quote_template(loser):
                new_mix[loser] = 0
            if new_mix != mix:
                changes["quote_template_mix"] = {"from": mix, "to": new_mix}
                agent.quote_template_mix = new_mix
        guardrails["template_key"] = winner
        changes.setdefault("template_key", {"to": winner})
    else:
        return {"ok": True, "applied": False, "reason": "unknown_kind",
                "test_id": test.id, "agent_id": agent.id, "winner": winner}

    applied_map[str(test.id)] = winner
    guardrails[AB_APPLIED_KEY] = applied_map
    agent.guardrails = guardrails
    db.add(agent)
    db.add(AgentActionLog(
        agent_id=agent.id,
        action_type="ab_winner_applied",
        target_id=str(test.id),
        detail={
            "test_id": test.id, "kind": test.kind, "winner": winner,
            "loser": loser, "winner_margin_pct": test.winner_margin_pct,
            "samples_a": test.samples_a, "samples_b": test.samples_b,
            "changes": {k: {"to": v.get("to")} if isinstance(v, dict) else v
                        for k, v in changes.items()},
            # Who applied it: the clicking user for explicit applies,
            # the agent itself for the autonomous sweep (wave 8).
            "actor": actor if actor is not None else f"agent:{agent.id}",
        },
    ))
    db.commit()
    return {"ok": True, "applied": True, "reason": "applied",
            "test_id": test.id, "agent_id": agent.id, "winner": winner,
            "loser": loser, "changes": changes}


def apply_decided_ab_winners(db: Session, *, user_id: int | None = None,
                             limit: int = 25) -> dict:
    """Bounded sweep for the analytics/scheduler tick.

    Only tests whose agent opted in are touched; each application is
    idempotent, so re-running every tick is cheap and safe. One bad
    test never blocks the rest.
    """
    from backend.models.ab_test import ABTest
    from backend.models.agent import Agent

    query = (db.query(ABTest)
             .join(Agent, Agent.id == ABTest.agent_id)
             .filter(ABTest.status == "decided", ABTest.winner.isnot(None)))
    if user_id is not None:
        query = query.filter(Agent.user_id == user_id)
    tests = query.order_by(ABTest.id).limit(max(1, int(limit)) * 4).all()
    applied: list[int] = []
    skipped: dict[str, int] = {}
    for test in tests:
        if len(applied) >= max(1, int(limit)):
            break
        try:
            result = apply_ab_winner(db, test.id)
        except Exception:
            db.rollback()
            logger.exception("A/B winner auto-apply failed for test %s", test.id)
            skipped["error"] = skipped.get("error", 0) + 1
            continue
        if result.get("applied"):
            applied.append(int(test.id))
        else:
            reason = str(result.get("reason") or "skipped")
            skipped[reason] = skipped.get(reason, 0) + 1
    return {"ok": True, "applied_test_ids": applied, "skipped": skipped}


def agent_caption_template_key(agent) -> str | None:
    """The agent's applied caption template, if a winner set one."""
    guardrails = getattr(agent, "guardrails", None) or {}
    if isinstance(guardrails, dict):
        key = guardrails.get("caption_template_key")
        if isinstance(key, str) and key and _known_caption_template(key):
            return key
    return None


def agent_carousel_hook_formula(agent) -> str | None:
    guardrails = getattr(agent, "guardrails", None) or {}
    if isinstance(guardrails, dict):
        key = guardrails.get("carousel_hook_formula")
        if isinstance(key, str) and key and _known_hook_formula(key):
            return key
    return None


# ---------------------------------------------------------------------------
# Evergreen remix variations
# ---------------------------------------------------------------------------

# Framing-only formulas: they add no facts, claims, links or hashtags,
# so a remix can never invent content the original did not carry.
_REMIX_FORMULAS = (
    "Worth revisiting:\n\n{body}",
    "In case you missed it:\n\n{body}",
    "{body}\n\nWhat would you add?",
    "Still true:\n\n{body}",
    "{body}\n\nSave this for later.",
    "One more time, for the people in the back:\n\n{body}",
)


def _normalise(text: str) -> str:
    return " ".join((text or "").split()).strip().lower()


def remix_evergreen_content(original: str, *, recycle_number: int = 1,
                            avoid: Iterable[str] = ()) -> str:
    """A deterministic formula variation, never an identical duplicate.

    Rotates by recycle number and skips any formula whose result
    matches the original or a previous variant (``avoid``), so
    consecutive recycles differ from each other too. Empty originals
    stay empty (nothing to remix — the caller keeps its own rules).
    """
    body = (original or "").strip()
    if not body:
        return original or ""
    banned = {_normalise(original)} | {_normalise(a) for a in avoid if a}
    start = max(0, int(recycle_number) - 1) % len(_REMIX_FORMULAS)
    for offset in range(len(_REMIX_FORMULAS)):
        candidate = _REMIX_FORMULAS[(start + offset) % len(_REMIX_FORMULAS)].format(body=body)
        if _normalise(candidate) not in banned:
            return candidate
    # Every formula collided (only possible if previous variants used
    # them all verbatim): a numbered revisit line still differs.
    return f"Worth revisiting (#{max(2, int(recycle_number))}):\n\n{body}"


# ---------------------------------------------------------------------------
# RSS topic clustering / trend detection
# ---------------------------------------------------------------------------

_STOPWORDS = frozenset("""
a an and are as at be by for from has have how in into is it its new of on
or over says that the their this to under up was were what when why will
with you your after before more most than then them they we our out about
""".split())

_WORD_RE = re.compile(r"[a-z0-9][a-z0-9'’-]*", re.IGNORECASE)


def topic_keywords(title: str) -> list[str]:
    """Significant keywords of a headline (stopwords/short words out)."""
    words = [w.lower().strip("'’-") for w in _WORD_RE.findall(title or "")]
    return [w for w in words if len(w) >= 3 and w not in _STOPWORDS]


def cluster_topics(topics: Sequence, *, now: datetime | None = None,
                   window_days: int = 7, min_cluster_size: int = 2,
                   limit: int = 20) -> dict:
    """Cluster ingested topics by shared keywords; score the trends.

    ``topics`` are Topic-like rows (``id``, ``title``, ``source_id``,
    ``published_at``/``created_at``). Two topics join one cluster when
    they share at least two significant keywords (union-find, so a
    story covered with slightly different wording still clusters).
    Trend score = sum over topics of recency decay (half-life 48h
    inside the window), scaled by source diversity
    (``1 + log2(distinct sources)``) so one feed repeating itself
    cannot outrank many feeds covering the same story. Only topics
    inside the window count; older ones are reported as excluded,
    never silently scored.
    """
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    cutoff = now - timedelta(days=max(1, int(window_days)))

    def stamp(topic) -> datetime | None:
        value = getattr(topic, "published_at", None) or getattr(topic, "created_at", None)
        if value is None:
            return None
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)

    fresh, excluded_old = [], 0
    for topic in topics:
        when = stamp(topic)
        if when is not None and when < cutoff:
            excluded_old += 1
            continue
        fresh.append((topic, when))

    keyword_sets = [set(topic_keywords(getattr(t, "title", ""))) for t, _ in fresh]
    parent = list(range(len(fresh)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    # Inverted index keeps this near-linear instead of O(n^2) pairwise.
    by_keyword: dict[str, list[int]] = defaultdict(list)
    for i, keywords in enumerate(keyword_sets):
        for keyword in keywords:
            by_keyword[keyword].append(i)
    shared: Counter = Counter()
    for members in by_keyword.values():
        if len(members) > 200:  # a keyword in everything links nothing
            continue
        for a_pos in range(len(members)):
            for b_pos in range(a_pos + 1, len(members)):
                shared[(members[a_pos], members[b_pos])] += 1
    for (a, b), count in shared.items():
        if count >= 2:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(len(fresh)):
        groups[find(i)].append(i)

    clusters = []
    for members in groups.values():
        if len(members) < max(1, int(min_cluster_size)):
            continue
        rows = [fresh[i] for i in members]
        sources = {getattr(t, "source_id", None) for t, _ in rows}
        sources.discard(None)
        recency = 0.0
        newest = None
        for _topic, when in rows:
            if when is None:
                recency += 0.25  # undated: weak evidence, said via score
                continue
            age_hours = max(0.0, (now - when).total_seconds() / 3600.0)
            recency += 0.5 ** (age_hours / 48.0)
            newest = when if newest is None or when > newest else newest
        diversity = 1.0 + math.log2(max(1, len(sources)))
        keywords = Counter()
        for i in members:
            keywords.update(keyword_sets[i])
        top_keywords = [k for k, _ in keywords.most_common(5)]
        clusters.append({
            "keywords": top_keywords,
            "topic_count": len(rows),
            "source_count": len(sources),
            "trend_score": round(recency * diversity, 4),
            "recency_score": round(recency, 4),
            "newest_at": newest.isoformat() if newest else None,
            "topic_ids": sorted(int(getattr(t, "id", 0) or 0) for t, _ in rows),
            "sample_titles": [str(getattr(t, "title", "")) for t, _ in
                              sorted(rows, key=lambda r: r[1] or cutoff,
                                     reverse=True)[:3]],
        })
    clusters.sort(key=lambda c: (c["trend_score"], c["topic_count"]),
                  reverse=True)
    return {
        "ok": True,
        "window_days": max(1, int(window_days)),
        "topics_considered": len(fresh),
        "topics_excluded_old": excluded_old,
        "clusters": clusters[:max(1, int(limit))],
    }


def topic_trends(db: Session, *, agent_id: int, window_days: int = 7,
                 limit: int = 20, now: datetime | None = None) -> dict:
    """Trend clusters over one agent's ingested topics (bounded read)."""
    from backend.models.topic import Topic

    rows = (db.query(Topic)
            .filter(Topic.agent_id == int(agent_id))
            .order_by(Topic.id.desc())
            .limit(2000)
            .all())
    result = cluster_topics(rows, now=now, window_days=window_days,
                            limit=limit)
    result["agent_id"] = int(agent_id)
    return result


# ---------------------------------------------------------------------------
# Posting-time learning per Page
# ---------------------------------------------------------------------------

PAGE_TIME_MIN_POSTS = 8       # measured posts on THIS Page before learning
PAGE_TIME_MIN_PER_HOUR = 2    # measured posts in an hour before it can win
_PAGE_TIME_SHRINKAGE = 2.0    # pseudo-posts at the Page mean per hour


def _zone(name: str | None):
    try:
        return ZoneInfo(name or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return timezone.utc


def page_posting_time_learning(db: Session, *, user_id: int, page_id: int,
                               timezone_name: str = "UTC") -> dict:
    """Learned best posting hours for ONE Page from its measured posts.

    Only published posts on this Page with a real Analytics snapshot
    count (latest snapshot per post); another Page's data never leaks
    in. Hours are ranked by engagement points shrunk toward the Page
    mean (``(sum + k*mean) / (n + k)``), so an hour needs repeated
    evidence, not one viral post. Insufficient data is reported
    plainly with ``sufficient: False`` and no suggested hours — the
    scheduler then keeps its default slots.
    """
    from backend.models.agent import Agent
    from backend.models.analytics import Analytics
    from backend.models.post import Post

    zone = _zone(timezone_name)
    posts = (db.query(Post)
             .join(Agent, Agent.id == Post.agent_id)
             .filter(Agent.user_id == int(user_id),
                     Post.page_id == int(page_id),
                     Post.post_status == "published",
                     Post.published_time.isnot(None))
             .order_by(Post.published_time.desc())
             .limit(2000)
             .all())
    latest: dict[int, Analytics] = {}
    if posts:
        rows = (db.query(Analytics)
                .filter(Analytics.post_id.in_([p.id for p in posts]))
                .order_by(Analytics.timestamp.desc(), Analytics.id.desc())
                .all())
        for row in rows:
            latest.setdefault(int(row.post_id), row)
    measured = [(p, latest[p.id]) for p in posts if p.id in latest]

    base = {"page_id": int(page_id), "timezone": str(timezone_name or "UTC"),
            "posts_analyzed": len(measured),
            "min_posts_needed": PAGE_TIME_MIN_POSTS,
            "min_posts_per_hour": PAGE_TIME_MIN_PER_HOUR,
            "by_hour": [], "best_hours": []}
    if not measured:
        return {**base, "sufficient": False,
                "reason": "No measured posts on this Page yet."}
    overall = mean(int(r.engagement_points) for _p, r in measured)
    buckets: dict[int, list[int]] = defaultdict(list)
    for post, row in measured:
        when = post.published_time
        when = when if when.tzinfo else when.replace(tzinfo=timezone.utc)
        buckets[when.astimezone(zone).hour].append(int(row.engagement_points))
    by_hour = []
    for hour in sorted(buckets):
        points = buckets[hour]
        shrunk = ((sum(points) + _PAGE_TIME_SHRINKAGE * overall)
                  / (len(points) + _PAGE_TIME_SHRINKAGE))
        by_hour.append({
            "hour": hour, "posts": len(points),
            "avg_engagement_points": mean(points),
            "shrunk_avg_engagement_points": shrunk,
            "proven": len(points) >= PAGE_TIME_MIN_PER_HOUR,
        })
    base["by_hour"] = by_hour
    base["overall_avg_engagement_points"] = overall
    if len(measured) < PAGE_TIME_MIN_POSTS:
        return {**base, "sufficient": False,
                "reason": (f"Only {len(measured)} measured post(s) on this "
                           f"Page — at least {PAGE_TIME_MIN_POSTS} are needed "
                           "before a learned posting time means anything.")}
    proven = sorted((h for h in by_hour if h["proven"]),
                    key=lambda h: (h["shrunk_avg_engagement_points"],
                                   h["posts"]),
                    reverse=True)
    if not proven:
        return {**base, "sufficient": False,
                "reason": (f"No hour of day has {PAGE_TIME_MIN_PER_HOUR}+ "
                           "measured posts on this Page yet.")}
    return {**base, "sufficient": True, "reason": None,
            "best_hours": [h["hour"] for h in proven]}
