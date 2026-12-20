"""A/B template-selection API (P3 learning loop).

Registered by the coordinator as ``/ab`` (this module carries no prefix
of its own — do not add one here). Auth required on every endpoint, same
``require_user(request)`` pattern as the other route modules.

Rank/recommend only: nothing here publishes anything or changes the
approval gate. Every number returned comes from recorded ABTestResult
rows; with no rows the lists are empty — metrics are never invented.
"""
from __future__ import annotations

from statistics import mean

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from backend.validation import StrictBaseModel
from sqlalchemy.orm import Session

from backend.db.session import get_db
from backend.models.ab_test import AB_KINDS, ABTest, ABTestResult
from backend.models.agent import Agent
from backend.orchestrator.ab_select import (
    DEFAULT_MIN_MARGIN_PCT,
    DEFAULT_MIN_SAMPLES_PER_VARIANT,
    choose_template,
    decide_ab_test,
    sync_ab_results_from_analytics,
)
from backend.security.auth import require_user

router = APIRouter()


class ABTestCreate(StrictBaseModel):
    agent_id: int | None = None
    niche: str
    topic: str | None = None
    kind: str
    template_a: str
    template_b: str


def ab_test_to_dict(test: ABTest) -> dict:
    return {
        "id": test.id,
        "agent_id": test.agent_id,
        "niche": test.niche,
        "topic": test.topic,
        "kind": test.kind,
        "template_a": test.template_a,
        "template_b": test.template_b,
        "status": test.status,
        "winner": test.winner,
        "winner_margin_pct": test.winner_margin_pct,
        "samples_a": test.samples_a,
        "samples_b": test.samples_b,
        "decided_at": test.decided_at.isoformat() if test.decided_at else None,
        "created_at": test.created_at.isoformat() if test.created_at else None,
    }


def ab_result_to_dict(row: ABTestResult) -> dict:
    return {
        "id": row.id,
        "ab_test_id": row.ab_test_id,
        "template_key": row.template_key,
        "post_id": row.post_id,
        "impressions": row.impressions,
        "engagement_rate": row.engagement_rate,
        "engagement_points": row.engagement_points,
        "recorded_at": row.recorded_at.isoformat() if row.recorded_at else None,
    }


KIND_LABELS = {
    "caption_template": "Caption style",
    "carousel_cover": "Carousel cover",
    "template": "Design template",
}


def _variant_summary(db: Session, test: ABTest) -> dict:
    """Measured stats per variant from recorded rows only."""
    rows = db.query(ABTestResult).filter(ABTestResult.ab_test_id == test.id).all()
    out = {}
    for label, key in (("a", test.template_a), ("b", test.template_b)):
        mine = [r for r in rows if r.template_key == key]
        rated = [float(r.engagement_rate) for r in mine if int(r.impressions) > 0]
        out[label] = {
            "template_key": key,
            "samples": len(mine),
            "samples_needed": max(0, DEFAULT_MIN_SAMPLES_PER_VARIANT - len(mine)),
            "mean_engagement_rate": mean(rated) if rated else None,
            "mean_engagement_points": mean(int(r.engagement_points) for r in mine) if mine else None,
            "total_impressions": sum(int(r.impressions) for r in mine),
        }
    return out


def _explain(test: ABTest, variants: dict) -> str:
    if test.status == "decided" and test.winner:
        margin = (f" by {float(test.winner_margin_pct):.1f}%"
                  if test.winner_margin_pct is not None else "")
        return f"“{test.winner}” won{margin} on measured posts. Nothing was published automatically."
    short = [v for v in variants.values() if v["samples_needed"] > 0]
    if short:
        needs = ", ".join(f"“{v['template_key']}” needs {v['samples_needed']} more measured post(s)"
                          for v in short)
        return (f"Still collecting results: {needs}. A winner needs at least "
                f"{DEFAULT_MIN_SAMPLES_PER_VARIANT} measured posts each and a "
                f"{DEFAULT_MIN_MARGIN_PCT:.0f}% lead.")
    return (f"Both options have enough measured posts, but neither leads by "
            f"{DEFAULT_MIN_MARGIN_PCT:.0f}% yet — no winner for now.")


def ab_test_detail(db: Session, test: ABTest) -> dict:
    variants = _variant_summary(db, test)
    return {**ab_test_to_dict(test), "kind_label": KIND_LABELS.get(test.kind, test.kind),
            "variants": variants, "explanation": _explain(test, variants),
            "can_decide": test.status != "decided"
            and all(v["samples_needed"] == 0 for v in variants.values())}


@router.post("/tests")
def create_test(payload: ABTestCreate, request: Request, db: Session = Depends(get_db)) -> dict:
    require_user(request)
    kind = (payload.kind or "").strip()
    if kind not in AB_KINDS:
        raise HTTPException(status_code=400, detail=f"kind must be one of {list(AB_KINDS)}")
    template_a = (payload.template_a or "").strip()
    template_b = (payload.template_b or "").strip()
    if not template_a or not template_b:
        raise HTTPException(status_code=400, detail="template_a and template_b are required")
    if template_a == template_b:
        raise HTTPException(status_code=400, detail="template_a and template_b must differ")
    niche = (payload.niche or "").strip()
    if not niche:
        raise HTTPException(status_code=400, detail="Give the test a topic area (for example, budget meals).")
    if len(niche) > 255 or len(template_a) > 128 or len(template_b) > 128:
        raise HTTPException(status_code=400, detail="One of those names is too long — shorten it and try again.")
    if payload.topic and len(payload.topic.strip()) > 500:
        raise HTTPException(status_code=400, detail="That topic note is too long — shorten it and try again.")
    # Ownership: tests are agent-owned, never global. The scoped session
    # hides other users' agents, so a foreign agent_id 404s here.
    if payload.agent_id is None:
        raise HTTPException(status_code=400, detail="agent_id is required")
    if db.get(Agent, payload.agent_id) is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    test = ABTest(
        agent_id=payload.agent_id,
        niche=niche,
        topic=(payload.topic or "").strip() or None,
        kind=kind,
        template_a=template_a,
        template_b=template_b,
    )
    db.add(test)
    db.commit()
    db.refresh(test)
    return {"ok": True, "test": ab_test_detail(db, test)}


@router.get("/tests")
def list_tests(
    request: Request,
    status: str | None = None,
    niche: str | None = None,
    kind: str | None = None,
    agent_id: int | None = None,
    db: Session = Depends(get_db),
) -> dict:
    require_user(request)
    if status and status not in ("awaiting_metrics", "decided"):
        raise HTTPException(status_code=400, detail="status must be awaiting_metrics or decided")
    if kind and kind not in AB_KINDS:
        raise HTTPException(status_code=400, detail=f"kind must be one of {list(AB_KINDS)}")
    if agent_id is not None and db.get(Agent, agent_id) is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    q = db.query(ABTest)
    if status:
        q = q.filter(ABTest.status == status)
    if niche:
        q = q.filter(ABTest.niche == niche)
    if kind:
        q = q.filter(ABTest.kind == kind)
    if agent_id is not None:
        q = q.filter(ABTest.agent_id == agent_id)
    tests = q.order_by(ABTest.created_at.desc(), ABTest.id.desc()).all()
    return {"tests": [ab_test_detail(db, t) for t in tests]}


@router.get("/tests/{test_id}")
def get_test(test_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    require_user(request)
    test = db.get(ABTest, test_id)
    if test is None:
        raise HTTPException(status_code=404, detail="AB test not found")
    results = (
        db.query(ABTestResult)
        .filter(ABTestResult.ab_test_id == test.id)
        .order_by(ABTestResult.recorded_at.desc(), ABTestResult.id.desc())
        .all()
    )
    return {"test": ab_test_detail(db, test), "results": [ab_result_to_dict(r) for r in results]}


def _audit_actor(db: Session, request: Request, user, event_type: str,
                 detail: str) -> None:
    """SecurityEvent naming the actor (Wave 7 audit completeness).

    ``apply_ab_winner`` already writes an AgentActionLog row atomically
    with the settings change, but that row cannot say WHO clicked —
    in a team workspace an editor's apply was indistinguishable from
    the owner's. This row belongs to the workspace owner (tenant
    scope) with the actor in ``detail``. Caller commits.
    """
    from backend.models.operations import SecurityEvent
    from backend.security.roles import effective_owner_id

    db.add(SecurityEvent(
        user_id=effective_owner_id(request, user.id),
        event_type=event_type,
        detail=f"{detail} actor={user.id}"[:255]))


@router.post("/tests/{test_id}/decide")
def decide_test(test_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    user = require_user(request)
    test = db.get(ABTest, test_id)
    if test is None:
        raise HTTPException(status_code=404, detail="AB test not found")
    was_decided = test.status == "decided"
    # Pull the latest recorded metrics in first so one click is enough;
    # sync only creates rows from real Analytics snapshots (scoped session).
    synced = sync_ab_results_from_analytics(db)
    decide_ab_test(db, test_id)
    test = db.get(ABTest, test_id)
    if not was_decided and test.status == "decided":
        _audit_actor(db, request, user, "ab_test_decided",
                     f"test={test.id} kind={test.kind} winner={test.winner}")
        db.commit()
    return {"ok": True, "test": ab_test_detail(db, test), "synced": synced}


@router.post("/tests/{test_id}/apply-winner")
def apply_winner(test_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    """Explicitly apply a decided winner to the agent's settings.

    This click is the user's consent for this one test, so the
    per-agent auto-apply opt-in is not required here (the automatic
    sweep in the analytics tick still requires it; default OFF).
    Thin data applies nothing; applying twice is a no-op. Every real
    application writes an ``ab_winner_applied`` audit log row.
    """
    user = require_user(request)
    if db.get(ABTest, test_id) is None:
        raise HTTPException(status_code=404, detail="AB test not found")
    synced = sync_ab_results_from_analytics(db)
    from backend.wave5_features import apply_ab_winner

    result = apply_ab_winner(db, test_id, require_opt_in=False,
                             actor=user.id)
    test = db.get(ABTest, test_id)
    if result.get("applied"):
        # Only a real settings change is audited here (thin data /
        # already-applied / unknown template change nothing and write
        # no row, matching the AgentActionLog contract).
        _audit_actor(db, request, user, "ab_winner_applied",
                     f"test={test.id} kind={test.kind} winner={test.winner}")
        db.commit()
    return {"ok": True, **result, "synced": synced,
            "test": ab_test_detail(db, test)}


@router.post("/sync")
def sync_from_analytics(request: Request, db: Session = Depends(get_db)) -> dict:
    """API-triggered sync: pull recorded Analytics rows into ABTestResult.

    The analytics collector tick also calls this after each collection
    run; this endpoint is the manual equivalent. Only posts with a
    template_key + ab_test_id AND a real Analytics row produce rows.
    """
    require_user(request)
    return {"ok": True, **sync_ab_results_from_analytics(db)}


@router.get("/decision")
def decision(
    request: Request,
    niche: str,
    kind: str = Query("caption_template"),
    candidates: str = Query(""),
    default: str = Query(""),
    min_samples_per_variant: int = Query(3, ge=1),
    min_margin_pct: float = Query(10.0, ge=0.0),
    db: Session = Depends(get_db),
) -> dict:
    require_user(request)
    candidate_list = [c.strip() for c in (candidates or "").split(",") if c.strip()]
    if not candidate_list:
        raise HTTPException(status_code=400, detail="candidates is required (comma-separated)")
    if not default:
        raise HTTPException(status_code=400, detail="default is required")
    return choose_template(
        db,
        niche=niche,
        kind=kind,
        candidates=candidate_list,
        default=default,
        min_samples_per_variant=min_samples_per_variant,
        min_margin_pct=min_margin_pct,
    )


@router.get("/performance")
def performance(
    request: Request,
    agent_id: int | None = None,
    db: Session = Depends(get_db),
) -> dict:
    """Per-template + per-niche aggregated performance from recorded rows.

    Empty lists when there are no rows — never invented numbers.
    """
    require_user(request)
    if agent_id is not None and db.get(Agent, agent_id) is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    q = db.query(ABTestResult, ABTest).join(ABTest, ABTest.id == ABTestResult.ab_test_id)
    if agent_id is not None:
        q = q.filter(ABTest.agent_id == agent_id)
    pairs = q.all()

    by_template: dict[tuple[str, str], list[float]] = {}
    template_posts: dict[tuple[str, str], set] = {}
    by_niche: dict[str, dict] = {}
    for row, test in pairs:
        key = (row.template_key, test.kind)
        by_template.setdefault(key, []).append(float(row.engagement_rate))
        template_posts.setdefault(key, set()).add(row.post_id)
        niche_bucket = by_niche.setdefault(
            test.niche, {"niche": test.niche, "posts": 0, "tests": set(), "templates": set()}
        )
        niche_bucket["posts"] += 1
        niche_bucket["tests"].add(test.id)
        niche_bucket["templates"].add(row.template_key)

    templates = [
        {
            "template_key": template_key,
            "kind": kind,
            "posts": len(rates),
            "unique_posts": len([p for p in template_posts[(template_key, kind)] if p is not None]),
            "mean_engagement_rate": mean(rates),
            "status": "measured",
        }
        for (template_key, kind), rates in sorted(by_template.items())
    ]
    niches = [
        {
            "niche": bucket["niche"],
            "posts": bucket["posts"],
            "tests": len(bucket["tests"]),
            "templates": sorted(bucket["templates"]),
        }
        for bucket in sorted(by_niche.values(), key=lambda b: b["niche"])
    ]
    return {"templates": templates, "niches": niches}
