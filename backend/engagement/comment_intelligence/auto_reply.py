"""Per-agent auto-reply rules, reply self-judge, and audit logging.

Safety contract (Wave 3B):
- Rules are OFF by default (``agent.auto_reply_rules == {}``). Auto-send
  requires BOTH the legacy ``agent.auto_reply_enabled`` flag AND
  ``rules.enabled`` — turning one on alone never sends anything.
- Spam and criticism are never auto-replied, whatever the rules say.
- Every auto decision (sent / blocked / drafted-for-review) writes an
  AgentActionLog audit row with the reason, category, confidence and
  judge verdict in ``detail``.
- The self-judge always applies to auto-sent text: guardrails,
  placeholders, AI-tell hard fail and spam/link checks from the
  deterministic judge, adapted for short replies (the post judge's
  hook/swap-noun checks would fail every legitimate short reply).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from backend.engagement.comment_intelligence.sentiment import (
    CATEGORIES, classify_comment_full, stored_category, stored_confidence,
)

NEVER_AUTO = {"spam", "criticism", "complaint"}
DEFAULT_RULES: dict = {
    "enabled": False,
    "categories": ["positive", "question"],
    "keywords": [],            # if non-empty, comment must contain one
    "exclude_keywords": [],    # any match blocks auto-reply
    "min_confidence": 0.7,
    "quiet_hours": None,       # {"start": "22:00", "end": "07:00", "timezone": "America/New_York"}
    "max_per_hour": None,      # optional tighter cap than agent.max_replies_per_hour
}

_HHMM = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def fold_text(text: str) -> str:
    """NFKC + casefold + accent-strip for keyword matching (Wave 93).

    Commenters type GUIDE with accents, fullwidth letters or emoji
    attached; plain .lower()/upper() substring matching missed those
    and also fired inside unrelated words ("priceless", "freedom")."""
    decomposed = unicodedata.normalize(
        "NFKD", unicodedata.normalize("NFKC", text or ""))
    return "".join(ch for ch in decomposed
                   if not unicodedata.combining(ch)).casefold()


def keyword_in_text(keyword: str, text: str) -> bool:
    """Whole-word/phrase keyword match on folded text. Emoji and
    punctuation count as boundaries; letters/digits do not."""
    needle = fold_text(keyword).strip()
    if not needle:
        return False
    return re.search(rf"(?<!\w){re.escape(needle)}(?!\w)",
                     fold_text(text)) is not None


def normalize_rules(raw) -> dict:
    """Validate/coerce a stored or submitted rules dict. Unknown keys are
    dropped; invalid values raise ValueError with a user-facing message."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError("Auto-reply rules must be an object")
    rules = dict(DEFAULT_RULES)
    rules["enabled"] = bool(raw.get("enabled", False))

    cats = raw.get("categories", DEFAULT_RULES["categories"])
    if not isinstance(cats, list) or any(c not in CATEGORIES for c in cats):
        raise ValueError(f"categories must be a list drawn from {list(CATEGORIES)}")
    # Spam/criticism can be listed (for display) but never take effect.
    rules["categories"] = list(dict.fromkeys(cats))

    for key in ("keywords", "exclude_keywords"):
        words = raw.get(key, [])
        if not isinstance(words, list) or len(words) > 50:
            raise ValueError(f"{key} must be a list of at most 50 keywords")
        cleaned = []
        for word in words:
            word = str(word).strip().lower()
            if word:
                if len(word) > 80:
                    raise ValueError(f"{key} entries must be 80 characters or fewer")
                cleaned.append(word)
        rules[key] = list(dict.fromkeys(cleaned))

    conf = raw.get("min_confidence", DEFAULT_RULES["min_confidence"])
    try:
        conf = float(conf)
    except (TypeError, ValueError):
        raise ValueError("min_confidence must be a number between 0 and 1") from None
    if not 0.0 <= conf <= 1.0:
        raise ValueError("min_confidence must be between 0 and 1")
    rules["min_confidence"] = conf

    quiet = raw.get("quiet_hours")
    if quiet is not None:
        if not isinstance(quiet, dict):
            raise ValueError("quiet_hours must be an object or null")
        start, end = str(quiet.get("start", "")), str(quiet.get("end", ""))
        if not _HHMM.match(start) or not _HHMM.match(end):
            raise ValueError("quiet_hours start/end must be HH:MM (24-hour)")
        tz = str(quiet.get("timezone") or "UTC")
        try:
            ZoneInfo(tz)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(f"Unknown quiet_hours timezone: {tz}") from None
        rules["quiet_hours"] = {"start": start, "end": end, "timezone": tz}
    else:
        rules["quiet_hours"] = None

    cap = raw.get("max_per_hour")
    if cap is not None:
        try:
            cap = int(cap)
        except (TypeError, ValueError):
            raise ValueError("max_per_hour must be a positive whole number or null") from None
        if not 1 <= cap <= 500:
            raise ValueError("max_per_hour must be between 1 and 500")
    rules["max_per_hour"] = cap
    return rules


def rules_for_agent(agent) -> dict:
    try:
        return normalize_rules(getattr(agent, "auto_reply_rules", None) or {})
    except ValueError:
        # Corrupt stored rules fail closed: auto-reply off.
        return dict(DEFAULT_RULES)


def rules_warnings(agent, rules: dict) -> list[str]:
    """Plain-language dead-rule / won't-send warnings for the rules editor.

    Pure and display-only: every condition named here is already enforced
    by evaluate_auto_reply; surfacing it at save time stops the classic
    "I turned it on and nothing happened" (and its opposite, believing
    spam/criticism can be auto-replied because the checkbox exists).
    """
    warnings: list[str] = []
    if rules.get("enabled") and not getattr(agent, "auto_reply_enabled", False):
        warnings.append(
            "Rules are on but this agent's auto-reply switch is off — "
            "nothing will auto-send until both are on.")
    if rules.get("enabled") and getattr(agent, "status", "active") != "active":
        warnings.append("This agent is not active — auto-replies will not send.")
    never = [c for c in rules.get("categories", []) if c in NEVER_AUTO]
    if never:
        warnings.append(
            ", ".join(sorted(never)) + " comments are never auto-replied, "
            "even when ticked — they always wait for your review.")
    if not rules.get("categories"):
        warnings.append("No categories are ticked — no comment can auto-reply.")
    overlap = sorted(set(rules.get("keywords", []))
                     & set(rules.get("exclude_keywords", [])))
    if overlap:
        warnings.append(
            "Keyword(s) " + ", ".join(overlap) + " are in both lists — "
            "the exclude list wins, so they can never auto-reply.")
    quiet = rules.get("quiet_hours")
    if quiet and quiet.get("start") == quiet.get("end"):
        warnings.append(
            "Quiet hours start and end at the same time, which means "
            "never quiet — pick different times to pause auto-replies.")
    cap = rules.get("max_per_hour")
    agent_cap = getattr(agent, "max_replies_per_hour", None)
    if cap is not None and isinstance(agent_cap, int) and cap > agent_cap:
        warnings.append(
            f"Rule cap {cap}/hour is above this agent's {agent_cap}/hour "
            "limit — the agent limit is the one that applies.")
    if float(rules.get("min_confidence", 0)) >= 0.99:
        warnings.append(
            "Minimum confidence is 99% or higher — almost no comment "
            "will qualify; 70% is the usual starting point.")
    return warnings


def in_quiet_hours(rules: dict, now: datetime | None = None) -> bool:
    quiet = rules.get("quiet_hours")
    if not quiet:
        return False
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    local = now.astimezone(ZoneInfo(quiet["timezone"]))
    cur = local.hour * 60 + local.minute
    sh, sm = map(int, quiet["start"].split(":"))
    eh, em = map(int, quiet["end"].split(":"))
    start, end = sh * 60 + sm, eh * 60 + em
    if start == end:
        return False
    if start < end:
        return start <= cur < end
    return cur >= start or cur < end  # wraps midnight


@dataclass
class AutoReplyDecision:
    allowed: bool
    reason: str
    category: str = ""
    confidence: float = 0.0
    judge: dict = field(default_factory=dict)


def judge_reply(text: str, *, guardrails: dict | None = None,
                language: str | None = None, agent=None, page=None) -> dict:
    """Self-judge for a reply draft. Returns {passed, score, reasons}.

    Uses the deterministic post judge's hard-fail checks that make sense
    for replies (guardrails, placeholders, >=2 AI tells, hashtag spam)
    plus reply-specific safety (links, spam markers, length)."""
    from backend.orchestrator.judge import score_draft
    from backend.security.guardrails import validate_post

    body = (text or "").strip()
    reasons: list[str] = []
    if not body:
        return {"passed": False, "score": 0, "reasons": ["Reply is empty"]}
    if len(body) > 1000:
        reasons.append("Reply is over 1000 characters")
    if re.search(r"https?://|www\.", body, re.IGNORECASE):
        reasons.append("Reply contains a link")
    if classify_comment_full(body).category == "spam":
        reasons.append("Reply looks like spam")
    guardrail_error = validate_post(text=body, guardrails=guardrails or {})
    if guardrail_error:
        reasons.append(str(guardrail_error))
    from backend.content_engine.language import resolve_expected_language

    judged = score_draft(
        body, guardrails=guardrails or {},
        language=resolve_expected_language(language, agent, page))
    checks = judged.get("checks") or {}
    if not checks.get("no_placeholders", True):
        reasons.append("Reply contains a placeholder")
    if not checks.get("ai_tells_ok", True):
        reasons.append("Reply has multiple AI-tell phrases: " + ", ".join(checks.get("ai_tells") or []))
    if not checks.get("hashtag_count_ok", True):
        reasons.append("Reply has too many hashtags")
    lang_check = checks.get("language_match") or {}
    if lang_check and not lang_check.get("passed", True):
        reasons.extend(lang_check.get("reasons") or
                       ["Reply is in the wrong language"])
    score = max(0, 100 - 34 * len(reasons))
    return {"passed": not reasons, "score": score, "reasons": reasons}


def evaluate_auto_reply(agent, comment, reply_text: str, *,
                        now: datetime | None = None) -> AutoReplyDecision:
    """Decide whether `reply_text` may be auto-sent for `comment`.
    Pure: no DB, no sending. Caller audits + sends via publish_comment_reply."""
    rules = rules_for_agent(agent)
    category = stored_category(comment)
    confidence = stored_confidence(comment)

    def block(reason: str, judge: dict | None = None) -> AutoReplyDecision:
        return AutoReplyDecision(False, reason, category, confidence, judge or {})

    if not getattr(agent, "auto_reply_enabled", False):
        return block("auto_reply_enabled is off for this agent")
    if getattr(agent, "status", None) != "active":
        return block("agent is not active")
    if not rules["enabled"]:
        return block("auto-reply rules are off (default)")
    if category in NEVER_AUTO:
        return block(f"{category} comments are never auto-replied")
    if category not in rules["categories"]:
        return block(f"category '{category}' is not enabled in auto-reply rules")
    if confidence < rules["min_confidence"]:
        return block(f"classification confidence {confidence:.2f} is below the "
                     f"{rules['min_confidence']:.2f} threshold")
    content = getattr(comment, "content", "") or ""
    if rules["keywords"] and not any(
            keyword_in_text(k, content) for k in rules["keywords"]):
        return block("comment matches none of the rule keywords")
    hit = next((k for k in rules["exclude_keywords"]
                if keyword_in_text(k, content)), None)
    if hit:
        return block(f"comment contains excluded keyword '{hit}'")
    if in_quiet_hours(rules, now):
        return block("quiet hours are in effect")
    judge = judge_reply(reply_text,
                        guardrails=getattr(agent, "guardrails", None) or {},
                        agent=agent)
    if not judge["passed"]:
        return block("self-judge blocked the reply: " + "; ".join(judge["reasons"]), judge)
    return AutoReplyDecision(True, "auto-reply rules, confidence and self-judge passed",
                             category, confidence, judge)


def audit(db, *, agent_id: int, action_type: str, comment=None,
          detail: dict | None = None) -> None:
    """Append an audit row (caller commits). Never raises into the send path
    for detail-shape reasons: detail is coerced to JSON-safe primitives."""
    from backend.models.agent_action_log import AgentActionLog

    safe: dict = {}
    # Every audit row names its actor (wave 8 sweep): these are
    # autonomous agent actions unless a caller says otherwise.
    safe["actor"] = f"agent:{agent_id}"
    for key, value in (detail or {}).items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            safe[str(key)] = value
        elif isinstance(value, (list, tuple)):
            safe[str(key)] = [str(v)[:200] for v in value][:20]
        else:
            safe[str(key)] = str(value)[:500]
    db.add(AgentActionLog(
        agent_id=agent_id,
        action_type=action_type[:50],
        target_id=str(getattr(comment, "comment_id", "") or "") or None,
        comment_id=getattr(comment, "id", None),
        detail=safe,
    ))
