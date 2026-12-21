"""AI caching layer: spend tokens once, reuse the answer.

Four caches, cheapest first:

1. **Skill/prompt cache (in-process)** — composed skill/template
   prompt blocks keyed by ``hash(template_key + skill_hash)`` where
   ``skill_hash`` is the sha256 of the skill text itself. Editing a
   skill changes its hash, so stale blocks are unreachable (natural
   invalidation, no flush needed). ``load_skill_text`` additionally
   caches file reads keyed by (path, mtime, size).
2. **Generation result cache (DB, ``ai_cache_entries``)** — provider-
   agnostic: ``hash(scope + purpose + template + skill_hash +
   system_prompt + user_prompt + params)`` -> cached JSON result.
   Opt-in only, for deterministic/cacheable purposes (script,
   scene-spec, visual prompt, hashtag suggestions, ...). Personalized
   work (DM replies, comment replies, rewrites) is NEVER cached:
   unknown purposes default to no-cache, and deny-listed purposes /
   ``personalized`` params are refused even if asked.
3. **Visual asset cache (DB, same table)** — beat visual prompt hash
   -> existing media URL/blob reuse instead of regenerating art.
4. **Gateway dedupe** lives in ``backend.gateway.service.enqueue``
   (identical pending request, or recent done image/video/cacheable
   text, returns the existing row) and uses ``gateway_dedupe_hash``
   from here.

Provider prompt-cache hints (Anthropic ``cache_control``, OpenAI
``prompt_cache_key``) are built by the helpers at the bottom; Gemini
2.5+ does implicit caching automatically, so no payload change is
needed there (an explicit cached-content resource would cost an
extra API call to create and only pays off for very large, very
frequent system prompts).

Keys are scoped by owner (``user_id``) whenever known: identical
prompts from two accounts never share a result or a media asset.
The prompt text itself is never stored — only its hash and length.

Kill switch / tuning via env (no settings.py change needed):
``AI_CACHE_ENABLED=0``, ``AI_CACHE_GENERATION_TTL_S`` (default 7d),
``AI_CACHE_VISUAL_TTL_S`` (default 30d),
``AI_CACHE_GATEWAY_RECENT_S`` (default 7d for media/cacheable text),
``AI_CACHE_PROVIDER_HINTS=0``.

Every operation is best-effort: a cache failure logs and behaves as
a miss, never breaking generation.
"""
from __future__ import annotations

import copy
import hashlib
import json
import logging
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

# Purposes whose output is a deterministic function of the prompt:
# same prompt in -> same answer out is correct (or at least wanted).
CACHEABLE_PURPOSES = frozenset({
    "script", "reel_script", "scene_spec", "scene-spec",
    "visual_prompt", "visual-prompt", "beat_visual",
    "hashtag_suggestions", "seo_keywords", "classification",
    "topic_classification", "summary", "translation",
})
# Personalized / per-person work: never cache, even if a caller asks.
NEVER_CACHE_PURPOSES = frozenset({
    "dm_reply", "dm", "direct_message", "comment_reply",
    "engagement_reply", "personalized", "rewrite", "caption_variation",
})
# Params keys that control caching itself, not the generation; they
# must not change the dedupe/cache identity of a request.
_CONTROL_KEYS = frozenset({"dedupe", "cacheable", "no_cache", "cache",
                           "_quota_token", "_quota_kind"})


def enabled() -> bool:
    return os.getenv("AI_CACHE_ENABLED", "1").strip().lower() not in {
        "0", "false", "no", "off"}


def _env_int(name: str, default: int) -> int:
    try:
        return max(0, int(os.getenv(name, "") or default))
    except ValueError:
        return default


def generation_ttl_s() -> int:
    return _env_int("AI_CACHE_GENERATION_TTL_S", 7 * 24 * 3600)


def visual_ttl_s() -> int:
    return _env_int("AI_CACHE_VISUAL_TTL_S", 30 * 24 * 3600)


def gateway_recent_s() -> int:
    return _env_int("AI_CACHE_GATEWAY_RECENT_S", 7 * 24 * 3600)


def provider_hints_enabled() -> bool:
    return enabled() and os.getenv(
        "AI_CACHE_PROVIDER_HINTS", "1").strip().lower() not in {
        "0", "false", "no", "off"}


# ---------------------------------------------------------------------------
# Metrics (in-process counters; durable totals live on the DB rows)
# ---------------------------------------------------------------------------
_metrics_lock = threading.Lock()
_metrics: dict[str, int] = {
    "skill_prompt_hits": 0, "skill_prompt_misses": 0,
    "generation_hits": 0, "generation_misses": 0, "generation_stores": 0,
    "visual_hits": 0, "visual_misses": 0, "visual_stores": 0,
    "gateway_dedupe_hits": 0, "gateway_dedupe_misses": 0,
    "calls_saved": 0, "est_tokens_saved": 0,
}


def _count(name: str, n: int = 1) -> None:
    with _metrics_lock:
        _metrics[name] = _metrics.get(name, 0) + n


def record_saving(*, prompt_chars: int, kind: str) -> None:
    """One avoided provider/gateway call. Tokens are estimated at the
    usual ~4 chars/token — labelled an estimate everywhere it shows."""
    est = max(0, int(prompt_chars or 0)) // 4
    _count("calls_saved")
    _count("est_tokens_saved", est)
    logger.info("ai_cache hit kind=%s calls_saved=1 est_tokens_saved=%d",
                kind, est)


def _hit_rate(hits: int, misses: int) -> dict[str, Any]:
    lookups = hits + misses
    return {
        "hits": hits, "misses": misses, "lookups": lookups,
        # None, not 0.0, with no lookups: "no data yet" must not
        # render as a 0% hit rate in the UI.
        "hit_rate": round(hits / lookups, 4) if lookups else None,
    }


def metrics_snapshot(db=None) -> dict[str, Any]:
    """Counters for this process + durable DB totals when a session
    is given. Never raises (health endpoints call this).

    Wave 36: ``hit_rates`` per cache (this process; a lookup is only
    counted when the cache was enabled and the purpose cacheable, so
    the rate is over real lookups, not all generations) and DB
    entries_with_hits / expired_entries so the UI can show whether
    stored entries ever pay off and how much is dead weight.
    """
    with _metrics_lock:
        snap: dict[str, Any] = dict(_metrics)
    snap["enabled"] = enabled()
    snap["hit_rates"] = {
        "skill_prompt": _hit_rate(snap.get("skill_prompt_hits", 0),
                                  snap.get("skill_prompt_misses", 0)),
        "generation": _hit_rate(snap.get("generation_hits", 0),
                                snap.get("generation_misses", 0)),
        "visual": _hit_rate(snap.get("visual_hits", 0),
                            snap.get("visual_misses", 0)),
        "gateway_dedupe": _hit_rate(snap.get("gateway_dedupe_hits", 0),
                                    snap.get("gateway_dedupe_misses", 0)),
    }
    _total_hits = sum(v["hits"] for v in snap["hit_rates"].values())
    _total_misses = sum(v["misses"] for v in snap["hit_rates"].values())
    snap["hit_rates"]["overall"] = _hit_rate(_total_hits, _total_misses)
    if db is not None:
        try:
            from sqlalchemy import case, func

            from backend.models.ai_cache import AiCacheEntry

            rows = (
                db.query(
                    AiCacheEntry.namespace,
                    func.count(AiCacheEntry.id),
                    func.coalesce(func.sum(AiCacheEntry.hit_count), 0),
                    func.coalesce(func.sum(
                        AiCacheEntry.hit_count * AiCacheEntry.prompt_chars), 0),
                    func.coalesce(func.sum(case(
                        (AiCacheEntry.hit_count > 0, 1), else_=0)), 0),
                    func.coalesce(func.sum(case(
                        ((AiCacheEntry.expires_at.isnot(None))
                         & (AiCacheEntry.expires_at <= _now()), 1),
                        else_=0)), 0),
                )
                .group_by(AiCacheEntry.namespace)
                .all()
            )
            snap["db"] = {
                str(ns): {
                    "entries": int(entries or 0),
                    "hits": int(hits or 0),
                    "est_tokens_saved": int(chars or 0) // 4,
                    "entries_with_hits": int(with_hits or 0),
                    "expired_entries": int(expired or 0),
                    # Share of stored entries that ever paid off;
                    # None when nothing is stored.
                    "entry_hit_share": (
                        round(int(with_hits or 0) / int(entries), 4)
                        if entries else None),
                }
                for ns, entries, hits, chars, with_hits, expired in rows
            }
        except Exception:  # noqa: BLE001 - metrics must never break health
            logger.debug("ai_cache metrics db read failed", exc_info=True)
            snap["db"] = {}
    return snap


def reset_metrics() -> None:  # tests
    with _metrics_lock:
        for key in _metrics:
            _metrics[key] = 0


# ---------------------------------------------------------------------------
# Hashing / keys
# ---------------------------------------------------------------------------
def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, default=str)


def sha256_text(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def skill_hash(skill_text: str | None) -> str:
    """Version identity of a skill/template prompt block."""
    return sha256_text(skill_text or "")


def is_cacheable(purpose: str | None,
                 params: dict[str, Any] | None = None) -> bool:
    """Opt-in allowlist; personalized work is refused outright."""
    params = params or {}
    if params.get("no_cache") or params.get("cacheable") is False:
        return False
    if params.get("personalized"):
        return False
    key = str(purpose or "").strip().lower()
    if not key or key in NEVER_CACHE_PURPOSES:
        return False
    return key in CACHEABLE_PURPOSES


def generation_key(*, system_prompt: str, user_prompt: str,
                   purpose: str, template_key: str | None = None,
                   skill_text: str | None = None,
                   skill_hash_value: str | None = None,
                   params: dict[str, Any] | None = None,
                   user_id: int | None = None) -> str:
    """Provider-agnostic identity of one deterministic generation.

    The skill hash is part of the key: editing a skill/template
    prompt invalidates every result produced under the old text.
    """
    # purpose/template/skill are already key fields; response_format
    # is a transport detail. Stripping them lets the engine-side and
    # gateway-side stores of the same call land on the same key.
    strip = _CONTROL_KEYS | {"purpose", "template_key", "skill_hash",
                             "skill_id", "skill_version",
                             "response_format"}
    clean_params = {k: v for k, v in (params or {}).items()
                    if k not in strip}
    return sha256_text(_canonical({
        "v": 1, "namespace": "generation",
        "scope": f"user:{user_id}" if user_id is not None else "system",
        "purpose": str(purpose).strip().lower(),
        "template": template_key or "",
        "skill_hash": skill_hash_value or (
            skill_hash(skill_text) if skill_text is not None else ""),
        "system_prompt": system_prompt or "",
        "user_prompt": user_prompt or "",
        "params": clean_params,
    }))


def visual_key(*, prompt: str, params: dict[str, Any] | None = None,
               user_id: int | None = None) -> str:
    # Skill stamps added by gateway injection are not part of the
    # caller's visual identity: the lookup side (visuals hook) keys
    # on the raw beat prompt + caller params, and the respond side
    # must land on the same key. (Gateway dedupe itself IS
    # skill-aware; visual reuse is bounded by its TTL.)
    strip = _CONTROL_KEYS | {"skill_id", "skill_hash", "skill_version",
                             "template_key"}
    clean_params = {k: v for k, v in (params or {}).items()
                    if k not in strip}
    return sha256_text(_canonical({
        "v": 1, "namespace": "visual",
        "scope": f"user:{user_id}" if user_id is not None else "system",
        "prompt": prompt or "", "params": clean_params,
    }))


def gateway_dedupe_hash(*, kind: str, prompt: dict[str, Any],
                        params: dict[str, Any] | None = None) -> str:
    """Identity of a gateway request for enqueue dedupe. Owner is
    matched separately in the query (never share across accounts)."""
    clean_params = {k: v for k, v in (params or {}).items()
                    if k not in _CONTROL_KEYS}
    return sha256_text(_canonical({
        "v": 1, "kind": kind, "prompt": prompt or {},
        "params": clean_params,
    }))


# ---------------------------------------------------------------------------
# 1. Skill / prompt cache (in-process)
# ---------------------------------------------------------------------------
_skill_lock = threading.Lock()
_skill_prompts: dict[str, str] = {}
_SKILL_PROMPT_MAX = 128
_skill_files: dict[str, tuple[int, int, str, str]] = {}


def get_skill_prompt(*, template_key: str, skill_text: str,
                     builder: Callable[[], str]) -> str:
    """Composed prompt block for (template, skill version).

    ``builder`` runs only on a miss. A skill edit changes
    ``skill_hash(skill_text)`` and therefore the key — the old block
    is simply never looked up again.
    """
    key = sha256_text(_canonical(
        {"template": template_key, "skill_hash": skill_hash(skill_text)}))
    with _skill_lock:
        hit = _skill_prompts.get(key)
    if hit is not None:
        _count("skill_prompt_hits")
        return hit
    _count("skill_prompt_misses")
    built = builder()
    with _skill_lock:
        if len(_skill_prompts) >= _SKILL_PROMPT_MAX:
            _skill_prompts.clear()  # tiny cache; wholesale reset is fine
        _skill_prompts[key] = built
    return built


def load_skill_text(path: str | Path) -> tuple[str, str]:
    """(text, skill_hash) for a SKILL.md, cached by (mtime, size).

    Re-reads only when the file changes on disk, so a skill edit is
    picked up (with a new hash -> new cache keys) without a restart.
    """
    p = Path(path)
    stat = p.stat()
    cache_id = str(p.resolve())
    with _skill_lock:
        cached = _skill_files.get(cache_id)
    if cached and cached[0] == stat.st_mtime_ns and cached[1] == stat.st_size:
        _count("skill_prompt_hits")
        return cached[2], cached[3]
    _count("skill_prompt_misses")
    text = p.read_text(encoding="utf-8", errors="replace")
    digest = skill_hash(text)
    with _skill_lock:
        _skill_files[cache_id] = (stat.st_mtime_ns, stat.st_size, text, digest)
    return text, digest


def clear_skill_cache() -> None:  # tests / explicit invalidation
    with _skill_lock:
        _skill_prompts.clear()
        _skill_files.clear()


# ---------------------------------------------------------------------------
# 2 + 3. DB-backed generation / visual caches
# ---------------------------------------------------------------------------
def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _get_entry(db, cache_key: str):
    from backend.models.ai_cache import AiCacheEntry

    row = (db.query(AiCacheEntry)
           .filter(AiCacheEntry.cache_key == cache_key).first())
    if row is None:
        return None
    expires = _aware(row.expires_at)
    if expires is not None and expires <= _now():
        try:
            db.delete(row)
            db.commit()
        except Exception:  # noqa: BLE001
            db.rollback()
        return None
    return row


def _record_hit(db, row, *, kind: str) -> None:
    # Wave 101: atomic increment. Read-modify-write lost most
    # increments under concurrent hits (probe: 16 hits -> 6),
    # understating the durable savings accounting.
    from backend.models.ai_cache import AiCacheEntry

    try:
        db.query(AiCacheEntry).filter(
            AiCacheEntry.id == row.id).update(
            {AiCacheEntry.hit_count: AiCacheEntry.hit_count + 1,
             AiCacheEntry.last_hit_at: _now()},
            synchronize_session=False)
        db.commit()
    except Exception:  # noqa: BLE001 - accounting must not fail a hit
        db.rollback()
    record_saving(prompt_chars=int(row.prompt_chars or 0), kind=kind)


def get_generation(db, *, system_prompt: str, user_prompt: str,
                   purpose: str, template_key: str | None = None,
                   skill_text: str | None = None,
                   skill_hash_value: str | None = None,
                   params: dict[str, Any] | None = None,
                   user_id: int | None = None) -> dict[str, Any] | None:
    """Cached JSON result, or None (miss / not cacheable / disabled)."""
    if db is None or not enabled() or not is_cacheable(purpose, params):
        return None
    try:
        key = generation_key(
            system_prompt=system_prompt, user_prompt=user_prompt,
            purpose=purpose, template_key=template_key,
            skill_text=skill_text, skill_hash_value=skill_hash_value,
            params=params, user_id=user_id)
        row = _get_entry(db, key)
        if row is None or not isinstance(row.value_json, dict):
            _count("generation_misses")
            return None
        _count("generation_hits")
        _record_hit(db, row, kind=f"generation:{purpose}")
        return copy.deepcopy(row.value_json)
    except Exception:  # noqa: BLE001 - cache is best-effort
        logger.debug("ai_cache generation get failed", exc_info=True)
        try:
            db.rollback()
        except Exception:  # noqa: BLE001
            pass
        return None


def put_generation(db, *, system_prompt: str, user_prompt: str,
                   purpose: str, result: dict[str, Any],
                   template_key: str | None = None,
                   skill_text: str | None = None,
                   skill_hash_value: str | None = None,
                   params: dict[str, Any] | None = None,
                   user_id: int | None = None,
                   ttl_s: int | None = None) -> bool:
    if db is None or not enabled() or not is_cacheable(purpose, params):
        return False
    if not isinstance(result, dict) or not result:
        return False
    try:
        # Only store what round-trips as JSON (provider output should).
        value = json.loads(json.dumps(result, ensure_ascii=False))
    except (TypeError, ValueError):
        return False
    ttl = generation_ttl_s() if ttl_s is None else max(0, int(ttl_s))
    if ttl == 0:
        return False
    digest = skill_hash_value or (
        skill_hash(skill_text) if skill_text is not None else None)
    return _put(
        db,
        cache_key=generation_key(
            system_prompt=system_prompt, user_prompt=user_prompt,
            purpose=purpose, template_key=template_key,
            skill_hash_value=digest, params=params, user_id=user_id),
        namespace="generation", value_json=value, media_url=None,
        skill_hash_value=digest,
        prompt_chars=len(system_prompt or "") + len(user_prompt or ""),
        ttl_s=ttl, counter="generation_stores")


def get_visual(db, *, prompt: str, params: dict[str, Any] | None = None,
               user_id: int | None = None) -> str | None:
    """Existing media URL for an identical beat visual prompt."""
    if db is None or not enabled() or (params or {}).get("no_cache"):
        return None
    try:
        row = _get_entry(db, visual_key(prompt=prompt, params=params,
                                        user_id=user_id))
        if row is None or not (row.media_url or "").strip():
            _count("visual_misses")
            return None
        _count("visual_hits")
        _record_hit(db, row, kind="visual")
        return row.media_url
    except Exception:  # noqa: BLE001
        logger.debug("ai_cache visual get failed", exc_info=True)
        try:
            db.rollback()
        except Exception:  # noqa: BLE001
            pass
        return None


def put_visual(db, *, prompt: str, media_url: str,
               params: dict[str, Any] | None = None,
               user_id: int | None = None,
               ttl_s: int | None = None) -> bool:
    if db is None or not enabled() or not (media_url or "").strip():
        return False
    ttl = visual_ttl_s() if ttl_s is None else max(0, int(ttl_s))
    if ttl == 0:
        return False
    return _put(
        db, cache_key=visual_key(prompt=prompt, params=params,
                                 user_id=user_id),
        namespace="visual", value_json=None, media_url=media_url.strip(),
        skill_hash_value=None, prompt_chars=len(prompt or ""),
        ttl_s=ttl, counter="visual_stores")


def _put(db, *, cache_key: str, namespace: str,
         value_json: dict | None, media_url: str | None,
         skill_hash_value: str | None, prompt_chars: int,
         ttl_s: int, counter: str) -> bool:
    from backend.models.ai_cache import AiCacheEntry

    # Wave 101: two concurrent puts of one key both miss the lookup;
    # the loser's insert hits the unique key and used to drop its
    # (possibly newer) value silently. Retry once: the second pass
    # finds the winner's row and updates it.
    for attempt in (1, 2):
        if _put_once(db, cache_key=cache_key, namespace=namespace,
                     value_json=value_json, media_url=media_url,
                     skill_hash_value=skill_hash_value,
                     prompt_chars=prompt_chars, ttl_s=ttl_s,
                     counter=counter):
            return True
    return False


def _put_once(db, *, cache_key: str, namespace: str,
              value_json: dict | None, media_url: str | None,
              skill_hash_value: str | None, prompt_chars: int,
              ttl_s: int, counter: str) -> bool:
    from backend.models.ai_cache import AiCacheEntry

    try:
        prune_expired(db, commit=False)
        row = (db.query(AiCacheEntry)
               .filter(AiCacheEntry.cache_key == cache_key).first())
        expires = _now() + timedelta(seconds=ttl_s)
        if row is None:
            db.add(AiCacheEntry(
                cache_key=cache_key, namespace=namespace,
                value_json=value_json, media_url=media_url,
                skill_hash=skill_hash_value,
                prompt_chars=int(prompt_chars), hit_count=0,
                expires_at=expires))
        else:
            row.namespace = namespace
            row.value_json = value_json
            row.media_url = media_url
            row.skill_hash = skill_hash_value
            row.prompt_chars = int(prompt_chars)
            row.expires_at = expires
        db.commit()
        _count(counter)
        return True
    except Exception:  # noqa: BLE001 - e.g. concurrent insert race
        logger.debug("ai_cache put failed", exc_info=True)
        try:
            db.rollback()
        except Exception:  # noqa: BLE001
            pass
        return False


def invalidate_visual(db, *, prompt: str,
                      params: dict[str, Any] | None = None,
                      user_id: int | None = None) -> bool:
    """Drop a visual entry whose media no longer materialises, so a
    deleted blob cannot poison every future identical beat."""
    if db is None:
        return False
    try:
        from backend.models.ai_cache import AiCacheEntry

        count = (db.query(AiCacheEntry)
                 .filter(AiCacheEntry.cache_key == visual_key(
                     prompt=prompt, params=params, user_id=user_id))
                 .delete(synchronize_session=False))
        db.commit()
        return bool(count)
    except Exception:  # noqa: BLE001
        try:
            db.rollback()
        except Exception:  # noqa: BLE001
            pass
        return False


def prune_expired(db, *, commit: bool = True) -> int:
    """Delete expired rows (bounded, opportunistic — no cron)."""
    if db is None:
        return 0
    try:
        from backend.models.ai_cache import AiCacheEntry

        count = (db.query(AiCacheEntry)
                 .filter(AiCacheEntry.expires_at.isnot(None))
                 .filter(AiCacheEntry.expires_at <= _now())
                 .delete(synchronize_session=False))
        if commit:
            db.commit()
        return int(count or 0)
    except Exception:  # noqa: BLE001
        try:
            db.rollback()
        except Exception:  # noqa: BLE001
            pass
        return 0


def invalidate_skill(db, skill_hash_value: str) -> int:
    """Drop every entry produced under one skill version. (Normally
    unnecessary — the hash is in the key — but useful after a bad
    skill shipped results that must not be reused.)"""
    if db is None or not skill_hash_value:
        return 0
    try:
        from backend.models.ai_cache import AiCacheEntry

        count = (db.query(AiCacheEntry)
                 .filter(AiCacheEntry.skill_hash == skill_hash_value)
                 .delete(synchronize_session=False))
        db.commit()
        return int(count or 0)
    except Exception:  # noqa: BLE001
        db.rollback()
        return 0


# ---------------------------------------------------------------------------
# 5. Provider prompt-cache hints (safe no-ops when unsupported)
# ---------------------------------------------------------------------------
# Anthropic only caches prefixes >= ~1024 tokens (model-dependent);
# below that cache_control is ignored, but sending it on every tiny
# prompt adds payload noise for zero benefit.
_ANTHROPIC_CACHE_MIN_CHARS = 4000


def anthropic_system(system_prompt: str):
    """System prompt as cache-controlled blocks when long enough to
    be cacheable, else the plain string (unchanged behaviour)."""
    if (provider_hints_enabled()
            and len(system_prompt or "") >= _ANTHROPIC_CACHE_MIN_CHARS):
        return [{
            "type": "text", "text": system_prompt,
            "cache_control": {"type": "ephemeral"},
        }]
    return system_prompt


def openai_prompt_cache_key(system_prompt: str) -> str | None:
    """Stable routing key so identical system prompts land on the
    same prompt-cache shard. Hash only — never prompt text."""
    if not provider_hints_enabled() or not (system_prompt or "").strip():
        return None
    return "sys-" + sha256_text(system_prompt)[:32]


def gemini_cached_content() -> str | None:
    """Explicit Gemini cached-content resource name, if an operator
    created one (``GEMINI_CACHED_CONTENT=cachedContents/...``).
    Gemini 2.5+ implicit caching needs no hint, so by default None."""
    if not provider_hints_enabled():
        return None
    value = os.getenv("GEMINI_CACHED_CONTENT", "").strip()
    return value or None
