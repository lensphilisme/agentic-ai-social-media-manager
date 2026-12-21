"""Caption A/B: deterministic variant generation + judge comparison.

Wave 6. Given a draft caption, produce a small set of *structural*
variants (original / question-led / tight / engagement-close) that
reuse only the author's own words — no AI call, no invented claims,
no new facts — then score every variant with the same self-judge
that gates publishing (``backend.orchestrator.judge.score_draft``)
plus the wave-5 hook-strength signal, and rank them.

Honesty rules:
- Variants are labelled by the transformation applied, with what
  changed, so the user can see why B differs from A.
- A variant identical to another (e.g. the caption already ends with
  a question CTA) is dropped, never shown as a fake choice.
- ``recommended_id`` is set only when the top variant passes the
  judge; if every variant fails, nothing is recommended and the
  reasons say why.
- The judge score is a pre-publish quality signal, NOT a performance
  prediction — the response says so; real A/B winners still come
  from measured analytics (``backend/orchestrator/ab_select.py``).
"""
from __future__ import annotations

import re

MAX_CAPTION_CHARS = 10000
_HASHTAG_RE = re.compile(r"#\w+")
_SENTENCE_RE = re.compile(r"[^.!?…]+[.!?…]+|[^.!?…]+$")


def _split_hashtags(caption: str) -> tuple[str, list[str]]:
    """Body + trailing hashtag block (tags anywhere are collected,
    order preserved, de-duplicated)."""
    tags: list[str] = []
    for tag in _HASHTAG_RE.findall(caption):
        if tag.lower() not in {t.lower() for t in tags}:
            tags.append(tag)
    body = _HASHTAG_RE.sub("", caption)
    body = re.sub(r"[ \t]{2,}", " ", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    return body, tags


def _sentences(body: str) -> list[str]:
    parts = []
    for chunk in body.split("\n"):
        for match in _SENTENCE_RE.findall(chunk):
            text = match.strip()
            if text:
                parts.append(text)
    return parts


def _join(body: str, tags: list[str]) -> str:
    return (body.strip() + (("\n\n" + " ".join(tags)) if tags else "")).strip()


# Wave 82: the only words variants ADD (question hook / engagement
# close) must be in the caption's language — injecting English framing
# into a Spanish/Creole caption is itself wrong-language copy.
_VARIANT_FRAMING = {
    "en": {"question_topic": "What do you think about {topic}?",
           "question": "What would you do here?",
           "close": "Save this for later — and tell me your take below.",
           "ask_markers": ("save this", "comment", "share", "follow")},
    "es": {"question_topic": "¿Qué piensas de {topic}?",
           "question": "¿Qué harías tú aquí?",
           "close": "Guarda esto para después — y cuéntame tu opinión abajo.",
           "ask_markers": ("guarda", "comenta", "comparte", "sigue")},
    "ht": {"question_topic": "Kisa ou panse sou {topic}?",
           "question": "Kisa ou ta fè la a?",
           "close": "Sere sa pou pita — epi di m sa ou panse anba a.",
           "ask_markers": ("sere sa", "kòmante", "pataje", "swiv")},
    "fr": {"question_topic": "Que penses-tu de {topic} ?",
           "question": "Que ferais-tu ici ?",
           "close": "Garde ceci pour plus tard — et dis-moi ton avis ci-dessous.",
           "ask_markers": ("garde ceci", "commente", "partage", "suis")},
    "pt": {"question_topic": "O que você acha de {topic}?",
           "question": "O que você faria aqui?",
           "close": "Guarde isto para depois — e me conte sua opinião abaixo.",
           "ask_markers": ("guarde", "comente", "compartilhe", "siga")},
}


def generate_caption_variants(caption: str, *, topic: str | None = None,
                              language: str | None = None) -> list[dict]:
    """Structural variants of ``caption`` (author's words only).

    Returns ``[{id, label, strategy, change, text}]`` with ids
    ``a``/``b``/``c``/``d`` in generation order; duplicates dropped.
    Raises ValueError on an empty caption.
    """
    caption = (caption or "").strip()
    if len(caption) < 20:
        raise ValueError(
            "Write a caption of at least 20 characters first — shorter "
            "text has nothing to vary or judge.")
    if len(caption) > MAX_CAPTION_CHARS:
        raise ValueError(f"Caption is too long (maximum {MAX_CAPTION_CHARS} chars).")
    body, tags = _split_hashtags(caption)
    sentences = _sentences(body)
    topic = (topic or "").strip()
    framing_lang = str(language or "").strip().lower().split("-")[0]
    if framing_lang not in _VARIANT_FRAMING:
        # No explicit language: frame in the caption's own confidently
        # detected language; inconclusive keeps the English default.
        from backend.content_qa import detect_language

        detected = detect_language(caption)
        framing_lang = (detected["language"]
                        if detected["confident"]
                        and detected["language"] in _VARIANT_FRAMING
                        else "en")
    framing = _VARIANT_FRAMING[framing_lang]

    variants: list[dict] = []

    def add(variant_id: str, label: str, strategy: str, change: str, text: str) -> None:
        text = text.strip()
        if not text:
            return
        if any(v["text"].lower() == text.lower() for v in variants):
            return  # identical to an earlier variant — not a real choice
        variants.append({"id": variant_id, "label": label,
                         "strategy": strategy, "change": change,
                         "text": text})

    add("a", "A — Original", "original",
        "Your caption exactly as written.", caption)

    # B: question-led hook. The question is generic engagement framing
    # (topic when given), never a claim about the content.
    if sentences and not sentences[0].rstrip().endswith("?"):
        question = (framing["question_topic"].format(topic=topic)
                    if topic else framing["question"])
        add("b", "B — Question hook", "question_hook",
            "Opens with a question before your first line; your words "
            "are unchanged after it.",
            _join(f"{question}\n\n{body}", tags))

    # C: tight — first line + closing line, hashtags trimmed to three.
    if len(sentences) >= 3:
        tight_body = f"{sentences[0]}\n\n{sentences[-1]}"
        add("c", "C — Tight", "tight",
            "Keeps only your opening and closing lines and at most "
            "three hashtags.",
            _join(tight_body, tags[:3]))

    # D: engagement close — append a save/comment ask when the
    # caption does not already end with one.
    lowered = body.lower()
    has_ask = ("?" in body or any(
        marker in lowered for marker in framing["ask_markers"]))
    if not has_ask:
        add("d", "D — Engagement close", "engagement_close",
            "Adds a save-and-comment ask at the end; your words are "
            "unchanged before it.",
            _join(f"{body}\n\n{framing['close']}", tags))
    return variants


def _token_jaccard(a: str, b: str) -> float:
    """Token-set overlap for display (containment metrics read 1.0
    for any superset variant, which would mislead here)."""
    from backend.content_qa import normalize_for_duplicate

    ta = set(normalize_for_duplicate(a).split())
    tb = set(normalize_for_duplicate(b).split())
    if not ta or not tb:
        return 0.0
    return round(len(ta & tb) / len(ta | tb), 4)


def compare_caption_variants(caption: str, *, topic: str | None = None,
                             guardrails: dict | None = None,
                             language: str | None = None,
                             agent=None, page=None) -> dict:
    """Generate variants, judge-score each, and rank them.

    Returns ``{variants: [{..., judge_score, judge_passed,
    judge_reasons, hook_score, hook_grade, chars, hashtags,
    similarity_to_original, rank}], recommended_id, margin, note}``.
    Ranking: judge score, then hook score, then shorter caption.
    """
    from backend.content_qa import hook_strength
    from backend.orchestrator.judge import score_draft

    from backend.content_engine.language import resolve_expected_language

    expected_language = resolve_expected_language(language, agent, page)
    variants = generate_caption_variants(
        caption, topic=topic, language=expected_language)
    # A confidently wrong-language ORIGINAL taints every variant:
    # structural truncation (tight) must not launder English copy
    # into an inconclusive short text that escapes the gate.
    original_language = None
    if expected_language:
        from backend.content_qa import check_language_match

        original_language = check_language_match(
            caption, expected_language)
    scored: list[dict] = []
    for variant in variants:
        judge = score_draft(variant["text"],
                            guardrails=guardrails or {}, topic=topic,
                            language=expected_language)
        hook = hook_strength(variant["text"])
        judge_passed = bool(judge["passed"])
        judge_reasons = list(judge["reasons"])
        if original_language is not None \
                and not original_language["passed"]:
            judge_passed = False
            for reason in original_language["reasons"]:
                if reason not in judge_reasons:
                    judge_reasons.insert(0, reason)
        scored.append({
            **variant,
            "judge_score": judge["score"],
            "judge_passed": judge_passed,
            "judge_reasons": judge_reasons,
            "language_match": (judge.get("checks") or {}).get(
                "language_match"),
            "hook_score": hook["score"],
            "hook_grade": hook["grade"],
            "chars": len(variant["text"]),
            "hashtags": len(_HASHTAG_RE.findall(variant["text"])),
            "similarity_to_original": _token_jaccard(
                variant["text"], caption),
        })
    ranked = sorted(
        scored,
        key=lambda v: (-v["judge_score"], -v["hook_score"], v["chars"]))
    for rank, variant in enumerate(ranked, start=1):
        variant["rank"] = rank
    top = ranked[0] if ranked else None
    recommended_id = top["id"] if top and top["judge_passed"] else None
    margin = (top["judge_score"] - ranked[1]["judge_score"]
              if top and len(ranked) > 1 else None)
    if recommended_id is None:
        note = ("No variant passed the self-judge, so nothing is "
                "recommended — fix the reasons shown, then compare "
                "again.")
    elif margin == 0:
        note = ("Top variants tie on judge score; the recommendation "
                "breaks the tie on hook strength, then length. The "
                "judge is a quality signal, not a performance "
                "prediction — measured analytics decide real winners.")
    else:
        note = ("Recommended on judge score + hook strength. The "
                "judge is a quality signal, not a performance "
                "prediction — measured analytics decide real winners.")
    return {"variants": ranked, "recommended_id": recommended_id,
            "margin": margin, "note": note}


# ---------------------------------------------------------------------------
# Wave 7: caption A/B auto-apply (opt-in, default OFF)
# ---------------------------------------------------------------------------

AUTO_APPLY_GUARDRAIL = "caption_ab_auto_apply"
AUTO_APPLY_ACTION = "caption_ab_auto_apply"
# Only not-yet-published posts may be rewritten; published/publishing
# content is history and is never touched.
_AUTO_APPLY_STATUSES = ("draft", "scheduled", "queued")


def caption_ab_auto_apply_enabled(guardrails: dict | None) -> bool:
    """Opt-in check. Default OFF: only an explicit ``True`` in the
    agent's guardrails enables auto-apply — absent, ``False``, or any
    other value means captions are never rewritten automatically."""
    return isinstance(guardrails, dict) and guardrails.get(AUTO_APPLY_GUARDRAIL) is True


def _fingerprint(*parts: object) -> str:
    import hashlib

    return hashlib.sha256(
        "\x1f".join(str(p) for p in parts).encode("utf-8")).hexdigest()


def _prior_auto_apply(db, *, agent_id: int, fingerprint: str):
    """Existing audit row for this exact decision, if any (idempotency)."""
    from backend.models.agent_action_log import AgentActionLog

    rows = (db.query(AgentActionLog)
            .filter(AgentActionLog.agent_id == agent_id,
                    AgentActionLog.action_type == AUTO_APPLY_ACTION)
            .order_by(AgentActionLog.id.desc()).limit(200).all())
    for row in rows:
        if (row.detail or {}).get("fingerprint") == fingerprint:
            return row
    return None


def auto_apply_caption_ab(db, *, agent, caption: str | None = None,
                          post=None, topic: str | None = None,
                          actor: str | int | None = None,
                          source: str | None = None,
                          validate=None) -> dict:
    """Apply the judge+hook caption winner — only when opted in.

    Exactly one of ``caption`` (Studio draft text; returns the text to
    use) or ``post`` (a draft/scheduled Post whose content is
    rewritten in place) is given. Guardrails, in order:

    - opt-in OFF (the default) → nothing changes, no audit row;
    - published/publishing posts are refused;
    - no variant passes the judge → nothing changes;
    - the original already wins (or ties the winner on judge+hook)
      → nothing changes; auto-apply never churns text for no gain;
    - idempotent: the same agent+original (or post+original) decision
      is audited once in ``agent_action_logs`` and repeat calls
      return ``already_applied`` without re-applying or re-auditing.
    - ``actor``/``source`` name who/what triggered the apply in the
      audit detail (a user id for Studio clicks, ``agent:<id>`` for
      the autonomous pipeline); ``validate`` (optional callable
      returning a list of issues) can veto the winner before anything
      is written — a vetoed winner changes and audits nothing.
    """
    if (caption is None) == (post is None):
        raise ValueError("Give exactly one of caption or post.")
    guardrails = dict(agent.guardrails or {})
    original = (post.content if post is not None else caption) or ""
    result = {
        "applied": False, "already_applied": False,
        "opt_in": caption_ab_auto_apply_enabled(guardrails),
        "caption": original, "winner_id": None, "winner_strategy": None,
        "judge_score": None, "hook_score": None,
        "original_judge_score": None, "original_hook_score": None,
        "post_id": post.id if post is not None else None,
        "reason": "",
    }
    if not result["opt_in"]:
        result["reason"] = (
            "Caption A/B auto-apply is off for this agent (default). "
            "Turn it on in the agent guardrails to let the judge+hook "
            "winner replace the caption automatically.")
        return result
    if post is not None:
        if post.agent_id != agent.id:
            raise ValueError("That post does not belong to this agent.")
        if post.post_status not in _AUTO_APPLY_STATUSES:
            result["reason"] = (
                f"Post is {post.post_status}; auto-apply only rewrites "
                "draft/scheduled posts, never published content.")
            return result
        record = (post.content_json or {}).get(AUTO_APPLY_ACTION) or {}
        if record.get("winner_hash") == _fingerprint(original):
            result.update(applied=True, already_applied=True,
                          winner_id=record.get("winner_id"),
                          winner_strategy=record.get("winner_strategy"),
                          reason="This post already carries the auto-applied winner.")
            return result

    fingerprint = _fingerprint(agent.id, post.id if post is not None else "caption",
                               original)
    page = None
    if post is not None and getattr(post, "page_id", None):
        try:
            from backend.models.page import Page

            page = db.get(Page, post.page_id)
        except Exception:
            page = None
    comparison = compare_caption_variants(
        original, topic=topic, guardrails=guardrails,
        agent=agent, page=page)
    variants = comparison["variants"]
    original_variant = next((v for v in variants if v["strategy"] == "original"), None)
    if original_variant is not None:
        result["original_judge_score"] = original_variant["judge_score"]
        result["original_hook_score"] = original_variant["hook_score"]
    recommended_id = comparison["recommended_id"]
    if recommended_id is None:
        result["reason"] = ("No variant passed the self-judge, so the "
                            "caption was left unchanged.")
        return result
    winner = next(v for v in variants if v["id"] == recommended_id)
    result.update(winner_id=winner["id"], winner_strategy=winner["strategy"],
                  judge_score=winner["judge_score"], hook_score=winner["hook_score"])
    strictly_better = (
        winner["strategy"] != "original"
        and (winner["judge_score"], winner["hook_score"])
        > ((original_variant or {}).get("judge_score", -1),
           (original_variant or {}).get("hook_score", -1)))
    if not strictly_better:
        result["reason"] = ("The original caption already wins on judge + "
                            "hook score, so nothing was changed.")
        return result
    if validate is not None:
        issues = validate(winner["text"])
        if issues:
            result["reason"] = ("The winning variant failed the "
                                "post-generation guardrails, so the "
                                "original caption was kept.")
            return result

    prior = _prior_auto_apply(db, agent_id=agent.id, fingerprint=fingerprint)
    if prior is not None:
        # Same decision already audited (e.g. Studio retry): return the
        # same winner text without a second audit row or rewrite.
        result.update(applied=True, already_applied=True,
                      caption=winner["text"],
                      reason="Already auto-applied for this caption; no change repeated.")
        if post is not None and post.content != winner["text"]:
            post.content = winner["text"]
            db.commit()
        return result

    from backend.models.agent_action_log import AgentActionLog

    detail = {
        "fingerprint": fingerprint,
        "winner_id": winner["id"], "winner_strategy": winner["strategy"],
        "judge_score": winner["judge_score"], "hook_score": winner["hook_score"],
        "original_judge_score": result["original_judge_score"],
        "original_hook_score": result["original_hook_score"],
        "original_hash": _fingerprint(original),
        "winner_hash": _fingerprint(winner["text"]),
        "post_id": post.id if post is not None else None,
        "source": source or ("post" if post is not None
                             else "studio_caption"),
        "actor": actor if actor is not None else f"agent:{agent.id}",
    }
    if post is not None:
        post.content = winner["text"]
        content_json = dict(post.content_json or {})
        content_json[AUTO_APPLY_ACTION] = {
            "winner_id": winner["id"], "winner_strategy": winner["strategy"],
            "winner_hash": detail["winner_hash"],
            "original_hash": detail["original_hash"],
            "judge_score": winner["judge_score"],
            "hook_score": winner["hook_score"],
            "actor": detail["actor"], "source": detail["source"],
        }
        post.content_json = content_json
    db.add(AgentActionLog(
        agent_id=agent.id, action_type=AUTO_APPLY_ACTION,
        target_id=str(post.id) if post is not None else None, detail=detail))
    db.commit()
    result.update(applied=True, caption=winner["text"],
                  reason=("Auto-applied the judge+hook winner "
                          f"({winner['label']}); decision recorded in the "
                          "agent action log."))
    return result


def set_caption_ab_auto_apply(db, *, agent, enabled: bool,
                              actor: str | int | None = None) -> dict:
    """Flip the opt-in guardrail, preserving every other guardrail,
    and audit the change. Turning it off never rewrites past posts."""
    from backend.models.agent_action_log import AgentActionLog

    guardrails = dict(agent.guardrails or {})
    previous = caption_ab_auto_apply_enabled(guardrails)
    guardrails[AUTO_APPLY_GUARDRAIL] = bool(enabled)
    agent.guardrails = guardrails
    if previous != bool(enabled):
        db.add(AgentActionLog(
            agent_id=agent.id, action_type="caption_ab_opt_in",
            target_id=None,
            detail={"enabled": bool(enabled), "previous": previous,
                    "actor": actor if actor is not None
                    else f"agent:{agent.id}"}))
    db.commit()
    return {"agent_id": agent.id, AUTO_APPLY_GUARDRAIL: bool(enabled),
            "changed": previous != bool(enabled)}


def maybe_auto_apply_autonomous_caption(db, *, agent, caption: str | None = None,
                                        post=None, topic: str | None = None,
                                        source: str = "autonomous",
                                        validate=None) -> dict:
    """Autonomous-pipeline wiring for caption A/B auto-apply (wave 8).

    The scheduler (``ensure_scheduled_queue``) and the orchestrator
    graph call this where an autonomous caption has just been
    generated. Contract, in order:

    - Opt-in OFF (the default, per-agent ``caption_ab_auto_apply``
      guardrail): return the original caption untouched and touch
      NOTHING — no comparison, no DB read/write, no audit row — so
      the autonomous pipeline behaves byte-identically to before
      this wiring existed.
    - Opt-in ON: delegate to :func:`auto_apply_caption_ab` (judge +
      hook winner, strictly-better only, audited once in
      ``agent_action_logs`` with ``actor="agent:<id>"`` and the
      pipeline ``source``, idempotent on repeat calls for the same
      post/caption).
    - Any failure (too-short caption, judge error, DB error, …)
      falls back to the ORIGINAL caption: the post (if any) is
      restored in memory, the session is rolled back, and the
      result says ``failed=True``. This helper never raises into
      the autonomous pipeline — a caption experiment must never
      lose or block a generated post.
    """
    original = (post.content if post is not None else caption) or ""
    if not caption_ab_auto_apply_enabled(dict(agent.guardrails or {})):
        return {"applied": False, "already_applied": False,
                "opt_in": False, "failed": False, "caption": original,
                "winner_id": None, "winner_strategy": None,
                "post_id": post.id if post is not None else None,
                "reason": "Caption A/B auto-apply is off for this "
                          "agent (default); caption unchanged."}
    original_content_json = dict(post.content_json or {}) \
        if post is not None else None
    # A long topic (e.g. an RSS bundle) would make the question-hook
    # variant absurd; only short topics may frame the question.
    clean_topic = (topic or "").strip()
    if len(clean_topic) > 80:
        clean_topic = ""
    try:
        result = auto_apply_caption_ab(
            db, agent=agent, caption=caption, post=post,
            topic=clean_topic or None,
            actor=f"agent:{agent.id}", source=source,
            validate=validate)
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass
        if post is not None:
            post.content = original
            post.content_json = original_content_json
        return {"applied": False, "already_applied": False,
                "opt_in": True, "failed": True, "caption": original,
                "winner_id": None, "winner_strategy": None,
                "post_id": post.id if post is not None else None,
                "reason": "Caption A/B auto-apply failed; the "
                          "original caption was kept."}
    result = dict(result)
    result["failed"] = False
    return result
