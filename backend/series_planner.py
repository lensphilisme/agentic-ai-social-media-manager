"""Content series planner service (Wave 6).

Plan an N-part series once, schedule the parts staggered by a cadence.
Scheduling creates ordinary approved ``scheduled`` posts (the user
authored the text and explicitly scheduled it — same contract as the
Manual Studio), so the existing scheduler/publisher/calendar handle
delivery with no new publishing path. A part with an empty body can
never be scheduled: placeholder text must not reach a Page.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session, selectinload

from backend.models.agent import Agent
from backend.models.content_series import ContentSeries, ContentSeriesPart
from backend.models.page import Page
from backend.models.post import Post
from backend.page_selection import selected_page_ids

MIN_PARTS, MAX_PARTS = 2, 30
MIN_CADENCE_HOURS, MAX_CADENCE_HOURS = 1, 24 * 30

# Wave 7 series templates: preset part structures. A template sets
# part titles + a writing prompt per part (kept in the series brief)
# and a sensible cadence. It deliberately does NOT fill part bodies:
# prompt text in a body would satisfy the non-empty check and could
# schedule placeholder words to a Page. Bodies stay empty until the
# author writes them, so empty parts still never schedule.
SERIES_TEMPLATES: list[dict] = [
    {
        "id": "before_after_3", "label": "Before / after (3 parts)",
        "description": "Show the starting point, the change, then the result and lesson.",
        "cadence_hours": 24,
        "parts": [
            {"title": "Before", "prompt": "The starting point, honestly — what it looked/felt like and why it mattered."},
            {"title": "The change", "prompt": "What you actually did differently, step by step."},
            {"title": "After + lesson", "prompt": "The result, what surprised you, and the one lesson worth copying."},
        ],
    },
    {
        "id": "story_arc_4", "label": "Story arc (4 parts)",
        "description": "Hook, struggle, turning point, payoff — one story told across posts.",
        "cadence_hours": 24,
        "parts": [
            {"title": "The hook", "prompt": "Open mid-problem: the moment everything went wrong or got interesting."},
            {"title": "The struggle", "prompt": "What you tried that did not work, and what it cost."},
            {"title": "The turning point", "prompt": "The decision or discovery that changed the direction."},
            {"title": "The payoff", "prompt": "Where it landed, plus the takeaway for the reader."},
        ],
    },
    {
        "id": "myth_busting_5", "label": "Myth-busting (5 parts)",
        "description": "State a common myth, dismantle it, and give the better way.",
        "cadence_hours": 24,
        "parts": [
            {"title": "The myth", "prompt": "The belief, stated the way people actually say it."},
            {"title": "Why people believe it", "prompt": "Where the myth comes from and why it sounds right."},
            {"title": "What the evidence says", "prompt": "The facts, with a concrete example."},
            {"title": "What to do instead", "prompt": "The practical alternative, in steps."},
            {"title": "Recap + question", "prompt": "One-line recap, then ask readers which side they were on."},
        ],
    },
    {
        "id": "mistakes_5", "label": "Common mistakes (5 parts)",
        "description": "One mistake per part, each with its fix.",
        "cadence_hours": 24,
        "parts": [
            {"title": f"Mistake {i}", "prompt": "Name the mistake, show how it happens, then the fix."}
            for i in range(1, 6)
        ],
    },
    {
        "id": "faq_5", "label": "Questions answered (5 parts)",
        "description": "Answer the five questions your audience asks most, one per part.",
        "cadence_hours": 48,
        "parts": [
            {"title": f"Question {i}", "prompt": "The question in the asker's words, then a direct answer with an example."}
            for i in range(1, 6)
        ],
    },
    {
        "id": "countdown_5", "label": "Top 5 countdown (5 parts)",
        "description": "Count down from #5 to #1 so each part pulls readers to the next.",
        "cadence_hours": 24,
        "parts": [
            {"title": f"#{i}", "prompt": "The pick, why it earns this rank, and a tease of the next one."}
            for i in range(5, 0, -1)
        ],
    },
    {
        "id": "beginner_guide_7", "label": "Beginner guide (7 parts)",
        "description": "A week of foundations: overview, five steps, and a first-week plan.",
        "cadence_hours": 24,
        "parts": [
            {"title": "Start here", "prompt": "Who this is for, what they will be able to do by part 7, and what they need."},
            *[{"title": f"Step {i}", "prompt": "One foundation skill: explain it, show it, give a tiny practice task."}
              for i in range(1, 6)],
            {"title": "Your first week", "prompt": "A simple day-by-day plan that uses all five steps."},
        ],
    },
    {
        "id": "challenge_7", "label": "7-day challenge (7 parts)",
        "description": "One day of the challenge per part, ending with honest results.",
        "cadence_hours": 24,
        "parts": [
            {"title": "Day 1 — setup", "prompt": "The challenge, the rules, and your starting point. Invite readers to join."},
            *[{"title": f"Day {i}", "prompt": "What you did today, what was hard, one number or photo-worthy detail."}
              for i in range(2, 7)],
            {"title": "Day 7 — results", "prompt": "Honest results, what you would change, and whether it was worth it."},
        ],
    },
]

_TEMPLATES_BY_ID = {t["id"]: t for t in SERIES_TEMPLATES}


def series_templates_public() -> list[dict]:
    """Preset structures for the planner UI/API (prompts included,
    bodies intentionally absent — authors write those)."""
    return [{
        "id": t["id"], "label": t["label"], "description": t["description"],
        "part_count": len(t["parts"]), "cadence_hours": t["cadence_hours"],
        "parts": [{"part_number": i + 1, "title": p["title"], "prompt": p["prompt"]}
                  for i, p in enumerate(t["parts"])],
    } for t in SERIES_TEMPLATES]


def get_series_template(template_id: str) -> dict:
    template = _TEMPLATES_BY_ID.get(str(template_id or "").strip())
    if template is None:
        raise ValueError("Unknown series template")
    return template


def _template_brief(template: dict) -> str:
    lines = [f"Template: {template['label']} — write each part in your own words; "
             "prompts below are guidance, not post text."]
    lines += [f"Part {i + 1} ({p['title']}): {p['prompt']}"
              for i, p in enumerate(template["parts"])]
    return "\n".join(lines)


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _iso(value: datetime | None) -> str | None:
    aware = _aware(value)
    return aware.isoformat() if aware else None


def part_status(part: ContentSeriesPart, post: Post | None) -> str:
    if post is None:
        return "planned"
    return {
        "published": "published",
        "scheduled": "scheduled",
        "queued": "scheduled",
        "publishing": "scheduled",
        "failed": "failed",
        "uncertain": "failed",
        "canceled": "canceled",
        "cancelled": "canceled",
    }.get(post.post_status, "planned")


def series_public(db: Session, series: ContentSeries) -> dict:
    parts = sorted(series.parts or [], key=lambda p: p.part_number)
    post_ids = [p.post_id for p in parts if p.post_id]
    posts = ({int(p.id): p for p in db.query(Post).filter(Post.id.in_(post_ids)).all()}
             if post_ids else {})
    part_rows = []
    for part in parts:
        post = posts.get(int(part.post_id)) if part.post_id else None
        part_rows.append({
            "part_number": part.part_number,
            "title": part.title,
            "body": part.body,
            "status": part_status(part, post),
            "post_id": part.post_id,
            "post_status": post.post_status if post else None,
            "scheduled_time": _iso(post.scheduled_time if post else part.scheduled_time),
            "published_time": _iso(post.published_time) if post else None,
        })
    statuses = [r["status"] for r in part_rows]
    if series.status == "canceled":
        status = "canceled"
    elif part_rows and all(s == "published" for s in statuses):
        status = "completed"
    elif any(s == "published" for s in statuses):
        status = "in_progress"
    elif any(s == "scheduled" for s in statuses):
        status = "scheduled"
    else:
        status = "planned"
    return {
        "id": series.id,
        "agent_id": series.agent_id,
        "page_id": series.page_id,
        "title": series.title,
        "brief": series.brief,
        "status": status,
        "part_count": series.part_count,
        "cadence_hours": series.cadence_hours,
        "start_at": _iso(series.start_at),
        "parts": part_rows,
        "published_count": statuses.count("published"),
        "scheduled_count": statuses.count("scheduled"),
        "created_at": _iso(series.created_at),
        "updated_at": _iso(series.updated_at),
    }


def list_series(db: Session, *, user_id: int, limit: int = 100) -> list[dict]:
    rows = (db.query(ContentSeries).options(selectinload(ContentSeries.parts))
            .filter(ContentSeries.user_id == user_id)
            .order_by(ContentSeries.id.desc()).limit(limit).all())
    return [series_public(db, r) for r in rows]


def owned_series(db: Session, *, user_id: int, series_id: int) -> ContentSeries | None:
    return (db.query(ContentSeries).options(selectinload(ContentSeries.parts))
            .filter(ContentSeries.id == series_id, ContentSeries.user_id == user_id)
            .first())


def _resolve_agent_page(db: Session, *, user_id: int, agent_id, page_id):
    """Owned agent + a Page it may post to (primary when unspecified)."""
    if not agent_id:
        return None, None
    agent = db.query(Agent).filter(Agent.id == int(agent_id), Agent.user_id == user_id).first()
    if agent is None:
        raise LookupError("Agent not found")
    wanted = int(page_id) if page_id else int(agent.page_id)
    page = db.query(Page).filter(Page.id == wanted, Page.user_id == user_id).first()
    if page is None:
        raise LookupError("Page not found")
    if wanted not in selected_page_ids(db, agent):
        raise ValueError("That Page is not selected for this agent")
    return agent, page


def create_series(db: Session, *, user_id: int, title: str, brief: str = "",
                  agent_id=None, page_id=None, part_count: int = 3,
                  cadence_hours: int | None = None, start_at: datetime | None = None,
                  parts: list[dict] | None = None, schedule: bool = False,
                  template_id: str | None = None) -> ContentSeries:
    title = (title or "").strip()
    if not title:
        raise ValueError("Give the series a title")
    template = get_series_template(template_id) if template_id else None
    if template is not None:
        # The preset defines the structure (part count/titles); an
        # explicitly supplied cadence still wins over the preset's.
        part_count = len(template["parts"])
        if cadence_hours is None:
            cadence_hours = template["cadence_hours"]
        guidance = _template_brief(template)
        brief = f"{brief.strip()}\n\n{guidance}" if (brief or "").strip() else guidance
    part_count = int(part_count)
    if not MIN_PARTS <= part_count <= MAX_PARTS:
        raise ValueError(f"A series needs {MIN_PARTS}–{MAX_PARTS} parts")
    cadence_hours = int(cadence_hours) if cadence_hours is not None else 24
    if not MIN_CADENCE_HOURS <= cadence_hours <= MAX_CADENCE_HOURS:
        raise ValueError("Cadence must be between 1 hour and 30 days")
    supplied = list(parts or [])
    if len(supplied) > part_count:
        raise ValueError("More part texts than the part count")
    if schedule:
        # Validate before persisting anything: a template's prompts
        # are guidance in the brief, never bodies, so a templated
        # series with unwritten parts must fail here — empty parts
        # never schedule, and no orphan plan is left behind.
        empty = [i + 1 for i in range(part_count)
                 if not str((supplied[i] if i < len(supplied) else {}).get("body") or "").strip()]
        if empty:
            raise ValueError(
                "Write the text for part(s) " + ", ".join(str(n) for n in empty)
                + " before scheduling — empty parts are never posted")
    agent, page = _resolve_agent_page(db, user_id=user_id, agent_id=agent_id, page_id=page_id)
    if schedule and agent is None:
        raise ValueError("Pick an agent before scheduling the series")
    series = ContentSeries(
        user_id=user_id, agent_id=agent.id if agent else None,
        page_id=page.id if page else None, title=title[:300],
        brief=(brief or "")[:10000], status="planned",
        part_count=part_count, cadence_hours=cadence_hours,
        start_at=_aware(start_at))
    for i in range(1, part_count + 1):
        spec = supplied[i - 1] if i - 1 < len(supplied) else {}
        preset_title = template["parts"][i - 1]["title"] if template else f"Part {i}"
        series.parts.append(ContentSeriesPart(
            part_number=i,
            title=str(spec.get("title") or preset_title)[:300],
            body=str(spec.get("body") or "")[:20000]))
    db.add(series)
    db.flush()
    if schedule:
        schedule_series(db, user_id=user_id, series=series,
                        start_at=_aware(start_at), cadence_hours=cadence_hours)
    db.commit()
    db.refresh(series)
    return series


def apply_series_template(db: Session, *, series: ContentSeries,
                          template_id: str) -> dict:
    """Apply a preset structure to an existing, unscheduled series.

    Part titles/cadence/part-count become the preset's; bodies the
    author already wrote are preserved by part number, new parts
    start empty (and therefore cannot schedule until written).
    Refused once any part has a post — restructuring a series that
    is already scheduled/published would rewrite history.
    """
    template = get_series_template(template_id)
    if series.status == "canceled":
        raise ValueError("This series is canceled")
    if any(p.post_id for p in series.parts or []):
        raise ValueError(
            "This series already has scheduled or published parts — "
            "templates can only be applied before scheduling")
    bodies = {p.part_number: p.body for p in series.parts or []}
    for part in list(series.parts or []):
        db.delete(part)
    db.flush()
    series.parts = [
        ContentSeriesPart(part_number=i + 1, title=preset["title"][:300],
                          body=bodies.get(i + 1, ""))
        for i, preset in enumerate(template["parts"])]
    series.part_count = len(template["parts"])
    series.cadence_hours = template["cadence_hours"]
    guidance = _template_brief(template)
    brief = (series.brief or "").strip()
    # Replace a previous template's guidance instead of stacking it.
    brief = brief.split("\n\nTemplate: ")[0].strip() if "\n\nTemplate: " in brief else (
        "" if brief.startswith("Template: ") else brief)
    series.brief = (f"{brief}\n\n{guidance}" if brief else guidance)[:10000]
    db.commit()
    db.refresh(series)
    return {"template_id": template["id"], "series": series_public(db, series)}


def _part_content(series: ContentSeries, part: ContentSeriesPart) -> str:
    header = f"{series.title} — Part {part.part_number}/{series.part_count}"
    if part.title and part.title.strip().lower() not in (
            f"part {part.part_number}", series.title.strip().lower()):
        header += f": {part.title.strip()}"
    return f"{header}\n\n{part.body.strip()}"


def _plan_schedule(db: Session, *, user_id: int, series: ContentSeries,
                   start_at: datetime | None = None,
                   cadence_hours: int | None = None) -> dict:
    """The exact plan schedule_series will apply (wave 32).

    Shared by the preview endpoint so preview == apply by
    construction: same agent/Page resolution, cadence, empty-part
    and past-start guards, same cursor math.
    """
    if series.status == "canceled":
        raise ValueError("This series is canceled")
    agent, page = _resolve_agent_page(
        db, user_id=user_id, agent_id=series.agent_id, page_id=series.page_id)
    if agent is None or page is None:
        raise ValueError("Pick an agent before scheduling the series")
    cadence = timedelta(hours=int(cadence_hours or series.cadence_hours))
    if not MIN_CADENCE_HOURS <= cadence.total_seconds() / 3600 <= MAX_CADENCE_HOURS:
        raise ValueError("Cadence must be between 1 hour and 30 days")
    parts = sorted(series.parts or [], key=lambda p: p.part_number)
    post_ids = [p.post_id for p in parts if p.post_id]
    posts = ({int(p.id): p for p in db.query(Post).filter(Post.id.in_(post_ids)).all()}
             if post_ids else {})
    todo = [p for p in parts
            if part_status(p, posts.get(int(p.post_id)) if p.post_id else None)
            in ("planned", "canceled", "failed")]
    empty = [p.part_number for p in todo if not (p.body or "").strip()]
    if empty:
        raise ValueError(
            "Write the text for part(s) " + ", ".join(str(n) for n in empty)
            + " before scheduling — empty parts are never posted")
    # Wave 82: confidently wrong-language parts never schedule (the
    # preview shares this plan, so it surfaces before scheduling too).
    # Inconclusive/short parts pass — detection is confident-only.
    from backend.content_engine.language import resolve_expected_language
    from backend.content_qa import check_language_match

    expected = resolve_expected_language(None, agent, page)
    wrong = [p.part_number for p in todo
             if not check_language_match(
                 _part_content(series, p), expected)["passed"]]
    if wrong:
        raise ValueError(
            "Part(s) " + ", ".join(str(n) for n in wrong)
            + f" read as a different language than this agent/Page "
              f"({expected}) — fix the copy or the language setting "
              "before scheduling")
    now = datetime.now(timezone.utc)
    cursor = _aware(start_at) or _aware(series.start_at) or (now + timedelta(hours=1))
    last_scheduled = max(
        (_aware(posts[int(p.post_id)].scheduled_time) for p in parts
         if p.post_id and int(p.post_id) in posts
         and posts[int(p.post_id)].scheduled_time),
        default=None)
    if last_scheduled is not None and todo and len(todo) < len(parts):
        cursor = max(cursor, last_scheduled + cadence)
    if todo and cursor < now - timedelta(minutes=5):
        raise ValueError("The first part would be in the past — pick a future start time")
    planned = []
    for part in todo:
        planned.append((part, cursor))
        cursor += cadence
    return {"agent": agent, "page": page, "cadence": cadence,
            "planned": planned, "now": now}


def _planned_conflicts(db: Session, *, user_id: int, page_id: int,
                       planned: list) -> dict[int, list[int]]:
    """Queue posts on the same Page within 30 minutes of a planned part."""
    if not planned:
        return {}
    window = timedelta(minutes=30)
    lo = min(when for _, when in planned) - window
    hi = max(when for _, when in planned) + window
    rows = (
        db.query(Post.id, Post.scheduled_time)
        .join(Page, Page.id == Post.page_id)
        .filter(Page.user_id == user_id, Post.page_id == page_id,
                Post.post_status.in_(
                    ("scheduled", "queued", "publishing", "draft")),
                Post.scheduled_time >= lo, Post.scheduled_time <= hi)
        .all()
    )
    neighbours = [(int(r[0]), _aware(r[1])) for r in rows]
    found: dict[int, list[int]] = {}
    for part, when in planned:
        hits = sorted(post_id for post_id, other in neighbours
                      if abs(other - when) <= window)
        if hits:
            found[int(part.part_number)] = hits
    return found


def preview_schedule_series(db: Session, *, user_id: int,
                            series: ContentSeries,
                            start_at: datetime | None = None,
                            cadence_hours: int | None = None) -> dict:
    """Dry-run schedule_series: planned times + conflicts, no writes."""
    plan = _plan_schedule(db, user_id=user_id, series=series,
                          start_at=start_at, cadence_hours=cadence_hours)
    conflicts = _planned_conflicts(
        db, user_id=user_id, page_id=int(plan["page"].id),
        planned=plan["planned"])
    return {
        "planned": [
            {"part_number": part.part_number,
             "scheduled_time": when.isoformat(),
             "conflicts_with": conflicts.get(int(part.part_number), [])}
            for part, when in plan["planned"]
        ],
        "conflict_count": len(conflicts),
        "cadence_hours": int(plan["cadence"].total_seconds() // 3600),
    }


def schedule_series(db: Session, *, user_id: int, series: ContentSeries,
                    start_at: datetime | None = None,
                    cadence_hours: int | None = None) -> dict:
    """Schedule every not-yet-scheduled part, staggered by the cadence.

    Already scheduled/published parts keep their posts; new parts start
    at ``start_at`` (or one cadence after the last scheduled part when
    that is later), so re-scheduling after an edit never double-posts.
    The response carries per-part ``conflicts_with`` (same computation
    as the preview) so a conflict created since the preview is still
    reported, never silent.
    """
    plan = _plan_schedule(db, user_id=user_id, series=series,
                          start_at=start_at, cadence_hours=cadence_hours)
    agent, page, cadence, now = plan["agent"], plan["page"], plan["cadence"], plan["now"]
    conflicts = _planned_conflicts(
        db, user_id=user_id, page_id=int(page.id), planned=plan["planned"])
    created = []
    for part, cursor in plan["planned"]:
        post = Post(agent_id=agent.id, page_id=page.id,
                    content=_part_content(series, part),
                    content_type="text", post_status="scheduled",
                    approved=True, approved_at=now, scheduled_time=cursor,
                    content_json={"series_id": series.id, "series_part": part.part_number,
                                  "series_total": series.part_count,
                                  "series_title": series.title})
        db.add(post)
        db.flush()
        part.post_id = post.id
        part.scheduled_time = cursor
        created.append({"part_number": part.part_number, "post_id": post.id,
                        "scheduled_time": cursor.isoformat(),
                        "conflicts_with": conflicts.get(int(part.part_number), [])})
    series.agent_id, series.page_id = agent.id, page.id
    series.cadence_hours = int(cadence.total_seconds() // 3600)
    if start_at is not None:
        series.start_at = _aware(start_at)
    db.commit()
    return {"scheduled": created,
            "conflict_count": len(conflicts),
            "series": series_public(db, series)}


def update_part(db: Session, *, user_id: int, series: ContentSeries,
                part_number: int, title: str | None = None,
                body: str | None = None) -> dict:
    part = next((p for p in series.parts if p.part_number == int(part_number)), None)
    if part is None:
        raise LookupError("Part not found")
    post = db.get(Post, part.post_id) if part.post_id else None
    if post is not None and post.post_status == "published":
        raise ValueError("That part already published and cannot be edited")
    if title is not None:
        part.title = title.strip()[:300] or part.title
    if body is not None:
        part.body = body[:20000]
    # Keep a still-scheduled post in sync so what publishes is what shows.
    if post is not None and post.post_status in ("scheduled", "queued", "draft"):
        if not (part.body or "").strip():
            raise ValueError("A scheduled part cannot be emptied — cancel the series instead")
        post.content = _part_content(series, part)
    db.commit()
    return series_public(db, series)


def cancel_series(db: Session, *, series: ContentSeries) -> dict:
    """Cancel not-yet-published part posts; published parts stay live."""
    canceled = 0
    for part in series.parts or []:
        if not part.post_id:
            continue
        post = db.get(Post, part.post_id)
        if post is not None and post.post_status in ("scheduled", "queued", "draft"):
            post.post_status = "canceled"
            post.approved = False
            canceled += 1
    series.status = "canceled"
    db.commit()
    return {"canceled_posts": canceled, "series": series_public(db, series)}


def delete_series(db: Session, *, series: ContentSeries) -> dict:
    result = cancel_series(db, series=series)
    db.delete(series)
    db.commit()
    return {"ok": True, "canceled_posts": result["canceled_posts"]}
