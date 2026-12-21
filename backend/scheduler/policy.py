from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Wave 18 bounds: stored/legacy configs must never make slot maths
# unbounded (posts_per_day=100000 looped, horizon=10**9 overflowed,
# a bad timezone name crashed the scheduler tick).
MAX_POSTS_PER_DAY = 48  # matches backend.validation schedule policy
MAX_HORIZON_HOURS = 24 * 31


def _clamp_posts_per_day(value) -> int:
    if isinstance(value, bool):
        return 1
    try:
        return max(1, min(int(value or 1), MAX_POSTS_PER_DAY))
    except (TypeError, ValueError, OverflowError):
        return 1


def _zone(name: str | None):
    try:
        return ZoneInfo(name or "UTC")
    except (ZoneInfoNotFoundError, ValueError, KeyError):
        return timezone.utc


@dataclass(frozen=True)
class ScheduleConfig:
    type: str  # "frequency" | "custom" | "auto" (best-time, see resolve_auto_slots)
    timezone: str = "UTC"
    posts_per_day: int | None = None
    times: list[str] | None = None  # ["09:00","13:00",...]


def _parse_hhmm(s: str) -> time | None:
    try:
        hh, mm = s.strip().split(":", 1)
        return time(hour=int(hh), minute=int(mm), tzinfo=None)
    except Exception:
        return None


def _default_times(posts_per_day: int) -> list[time]:
    # Reasonable defaults:
    # 1/day  -> 15:00
    # 3/day  -> 09:00, 13:00, 17:00
    # 6/day  -> 08:00, 12:00, 16:00, 20:00, 00:00, 04:00
    if posts_per_day <= 1:
        return [time(15, 0)]
    if posts_per_day == 3:
        return [time(9, 0), time(13, 0), time(17, 0)]
    if posts_per_day == 6:
        return [time(8, 0), time(12, 0), time(16, 0), time(20, 0), time(0, 0), time(4, 0)]

    # Evenly spaced fallback.
    step = int(24 * 60 / posts_per_day)
    out: list[time] = []
    minutes = 9 * 60
    for _ in range(posts_per_day):
        hh = (minutes // 60) % 24
        mm = minutes % 60
        out.append(time(hh, mm))
        minutes += step
    return out


def compute_next_slots(
    cfg: ScheduleConfig,
    *,
    now_utc: datetime,
    horizon_hours: int = 36,
) -> list[datetime]:
    """
    Compute the next scheduled publish times (UTC) within the horizon.
    """
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    try:
        horizon_hours = max(0, min(int(horizon_hours), MAX_HORIZON_HOURS))
    except (TypeError, ValueError, OverflowError):
        horizon_hours = 36

    tz = _zone(cfg.timezone)
    now_local = now_utc.astimezone(tz)

    # Determine local times-of-day.
    local_times: list[time] = []
    if cfg.type == "custom" and cfg.times:
        for s in list(cfg.times)[:MAX_POSTS_PER_DAY]:
            t = _parse_hhmm(s) if isinstance(s, str) else None
            if t and t not in local_times:
                local_times.append(t)
    if not local_times:
        local_times = _default_times(_clamp_posts_per_day(cfg.posts_per_day))

    # Sort local times for day iteration.
    local_times = sorted(local_times, key=lambda x: (x.hour, x.minute))

    slots: list[datetime] = []
    start_date = now_local.date()
    deadline = now_utc + timedelta(hours=horizon_hours)
    end_date = deadline.astimezone(tz).date()

    # Iterate day by day and emit times.
    d = start_date
    while d <= end_date:
        for t in local_times:
            wall_time = datetime.combine(d, t)
            candidate = wall_time.replace(tzinfo=tz, fold=0).astimezone(timezone.utc)
            # A time that disappears when the clock advances is skipped. When
            # the clock repeats an hour, use its first occurrence once.
            if candidate.astimezone(tz).replace(tzinfo=None) != wall_time:
                continue
            if now_utc < candidate <= deadline:
                slots.append(candidate)
        d += timedelta(days=1)

    return sorted(set(slots))



def resolve_auto_slots(cfg: ScheduleConfig, *, db, user_id: int, page_id: int,
                       now_utc: datetime, horizon_hours: int = 36) -> tuple[list[datetime], dict]:
    """Slots for an "auto" schedule: the Page's own best hours when the
    analytics sample is sufficient, else the existing default slots.

    Honest by construction — the basis always says which source chose
    the times, and insufficient data falls back to defaults with the
    analytics reason attached (no generic "best time" advice, no fake
    precision: slots are whole hours, the granularity of the evidence).

    Best hours come from ``best_time_to_post``'s by-hour buckets for
    this Page (hours holding at least the per-slot minimum of measured
    posts), applied daily in the schedule timezone. Wave 5 posting-time
    learning ranks those proven hours by engagement points shrunk
    toward the Page mean (two pseudo-posts at the mean), so one lucky
    post cannot crown an hour over repeatedly-proven ones — the same
    ranking ``backend.wave5_features.page_posting_time_learning``
    reports per Page. If fewer proven hours exist than posts/day, the
    remaining daily slots are filled from the default times and the
    basis says so.
    """
    from backend.analytics.queries import BEST_TIME_MIN_PER_SLOT, best_time_to_post

    posts_per_day = _clamp_posts_per_day(cfg.posts_per_day)
    default_cfg = ScheduleConfig(type="frequency", timezone=cfg.timezone,
                                 posts_per_day=posts_per_day)
    defaults = compute_next_slots(default_cfg, now_utc=now_utc,
                                  horizon_hours=horizon_hours)
    try:
        result = best_time_to_post(db=db, user_id=user_id, page_id=page_id,
                                   timezone_name=cfg.timezone or "UTC")
    except Exception:
        result = {"sufficient": False, "reason": "Best-time analytics could not be read.",
                  "posts_analyzed": 0, "by_hour": [], "suggestions": []}
    if not result.get("sufficient"):
        return defaults, {
            "source": "default",
            "reason": result.get("reason") or "Not enough measured posts yet.",
            "posts_analyzed": result.get("posts_analyzed", 0),
            "timezone": cfg.timezone or "UTC",
            "hours": [t.hour for t in _default_times(posts_per_day)],
        }
    overall = result.get("overall_avg_engagement_points") or 0

    def _shrunk(row) -> float:
        posts = int(row.get("posts") or 0)
        avg = row.get("avg_engagement_points") or 0
        return (posts * avg + 2.0 * overall) / (posts + 2.0)

    proven = sorted(
        (row for row in result.get("by_hour", [])
         if int(row.get("posts") or 0) >= BEST_TIME_MIN_PER_SLOT),
        key=lambda row: (_shrunk(row), row.get("posts") or 0),
        reverse=True)
    best_hours = [int(row["hour"]) for row in proven[:posts_per_day]]
    if not best_hours:
        # Sufficient overall but no single hour is proven (evidence is
        # spread across weekday+hour slots) — defaults, said plainly.
        return defaults, {
            "source": "default",
            "reason": ("Your measured posts prove specific weekday-and-hour "
                       "slots, but no single hour of day yet, so default "
                       "times are used."),
            "posts_analyzed": result.get("posts_analyzed", 0),
            "timezone": cfg.timezone or "UTC",
            "hours": [t.hour for t in _default_times(posts_per_day)],
        }
    fill_hours = [t.hour for t in _default_times(posts_per_day)
                  if t.hour not in best_hours]
    chosen = best_hours + fill_hours[:posts_per_day - len(best_hours)]
    auto_cfg = ScheduleConfig(
        type="custom", timezone=cfg.timezone,
        times=[f"{hour:02d}:00" for hour in chosen])
    slots = compute_next_slots(auto_cfg, now_utc=now_utc,
                               horizon_hours=horizon_hours)
    top = result.get("suggestions", [{}])[0]
    return slots, {
        "source": "best-time",
        "reason": None,
        "posts_analyzed": result.get("posts_analyzed", 0),
        "timezone": cfg.timezone or "UTC",
        "hours": sorted(chosen),
        "best_hours": sorted(best_hours),
        "ranking": "shrunk_avg_engagement_points",
        "filled_from_default": len(chosen) - len(best_hours),
        "strongest_slot": (
            {"weekday_label": top.get("weekday_label"), "hour": top.get("hour"),
             "posts": top.get("posts")} if top else None),
    }
