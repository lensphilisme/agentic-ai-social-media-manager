"""Optional LLM judge backend — AutoRubric (MIT), behind the Phase 1 judge.

The Phase 1 deterministic judge (``backend/orchestrator/judge.py``,
``score_draft``) always runs and its hard fails always win. This module is
the optional LLM layer that its ``LLM_JUDGE_HOOK`` comment invites: it
scores the same qualities with an LLM and its verdict is *merged* into the
deterministic result, never replacing a hard fail.

Disabled by default and never required:
- No LLM key -> :func:`score_draft_with_autorubric` raises RuntimeError.
- ``autorubric`` not installed -> RuntimeError with install instructions.
  It is intentionally NOT in ``backend/requirements.txt`` (it pulls litellm
  + scikit-learn + statsmodels); install it only when you want the LLM judge:
  ``.venv/bin/pip install autorubric`` and set ``OPENAI_API_KEY`` (or any
  other key litellm supports — see https://docs.litellm.ai/).

How it plugs in (3 lines, in ``judge.py`` at the LLM_JUDGE_HOOK, once
Phase 1's owner confirms that file is settled):
    from backend.integrations.autorubric_judge import score_draft_with_autorubric
    llm = score_draft_with_autorubric(text, topic=topic)  # raises if unconfigured
    # merge llm["score"] as an adjustment; never clear a deterministic hard fail.

Criteria mirror the deterministic judge: hook strength, clarity (no
repetition), on-topic, no placeholders, hashtag discipline, length.
"""
from __future__ import annotations

from config.settings import settings

CRITERIA = [
    ("hook", "The opening line hooks the reader: it is short, asks a question, or opens with a strong word."),
    ("clarity", "The post is clear and does not repeat a paragraph or line."),
    ("on_topic", "The post stays on the requested topic and says something specific, not generic filler."),
    ("no_placeholders", "The post contains no placeholder text such as [todo], [insert], lorem ipsum, or xxx."),
    ("hashtag_discipline", "Hashtags are used sparingly (at most 8) and are relevant, not spam."),
    ("length", "The post is a reasonable length for a social post: at least 20 characters and not a wall of text."),
]


def _require_config() -> str:
    if not settings.openai_api_key:
        raise RuntimeError(
            "AutoRubric LLM judge is not configured: set OPENAI_API_KEY "
            "(or another litellm-supported key) to enable it. The deterministic "
            "judge in backend/orchestrator/judge.py still applies."
        )
    try:
        import autorubric  # noqa: F401
    except ImportError as exc:
        raise RuntimeError(
            "AutoRubric is not installed (optional judge backend). Install it with "
            "`.venv/bin/pip install autorubric` — it is intentionally not in "
            "backend/requirements.txt."
        ) from exc
    return f"openai/{settings.openai_text_model}"


def score_draft_with_autorubric(text: str, *, topic: str | None = None, model: str | None = None) -> dict:
    """Score a draft 0-100 with an AutoRubric LLM judge.

    Returns the same shape as ``judge.score_draft``: ``{"score": int,
    "passed": bool, "reasons": [...], "checks": {...}, "method":
    "autorubric"}``. ``passed`` uses the same threshold (60). Raises
    RuntimeError when the package or the LLM key is missing.
    """
    import asyncio

    model_name = model or _require_config()
    from autorubric import Criterion, LLMConfig, Rubric
    from autorubric.graders import CriterionGrader

    criteria = [Criterion(name=name, weight=10.0, requirement=req) for name, req in CRITERIA]
    # Skill injection: the judge rubric skill governs the LLM judge,
    # same registry every generation path resolves through.
    from backend.skill_injection import inject_into_prompt

    guidelines, _block = inject_into_prompt(
        "You are judging a social-media draft for an autonomous influencer. "
        f"Topic: {topic or 'general'}. Score each criterion honestly; "
        "a post that fails the hook or repeats itself must not pass.",
        purpose="judge")
    rubric = Rubric(criteria, guidelines=guidelines)
    grader = CriterionGrader(judge_model_config=LLMConfig(model=model_name))
    report = asyncio.run(rubric.grade(text, grader))
    # AutoRubric's score is float | None: None means grading FAILED (or every
    # criterion abstained) — a fabricated 0.0 would be indistinguishable from
    # a real catastrophic score, so fail loudly instead (verified against
    # the installed autorubric 1.7.0 EvaluationReport source).
    if report.score is None:
        raise RuntimeError(
            "AutoRubric LLM judge returned no score (grading failed"
            + (f": {report.error}" if getattr(report, "error", None) else "")
            + "). The deterministic judge in backend/orchestrator/judge.py still applies."
        )
    score = int(round(float(report.score) * 100))
    reasons: list[str] = []
    checks: dict[str, bool] = {}
    # Per-criterion breakdown lives in report.report: CriterionReport items
    # (each is a Criterion + verdict MET/UNMET/CANNOT_ASSESS + reason).
    for item in getattr(report, "report", []) or []:
        name = str(getattr(item, "name", None) or "?")
        met = getattr(item, "verdict", None) == "MET"
        checks[name] = bool(met)
        if not met:
            reason = getattr(item, "reason", None) or getattr(item, "error", None)
            reasons.append(
                f"LLM judge: criterion '{name}' not met"
                + (f" — {reason}" if reason else ".")
            )
    return {
        "score": score,
        "passed": score >= 60,
        "reasons": reasons,
        "checks": checks,
        "method": "autorubric",
        "model": model_name,
    }
