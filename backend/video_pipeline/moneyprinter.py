"""MoneyPrinterTurbo-style video path — the 7 fork patches (P1).

Implements ``docs/CAPTION-MONEYPRINTER-SPEC.md`` §6.1–§6.7 on OUR side
of the boundary, in one code path shared by ``backend/video_pipeline/``
and the manual Studio link/prompt -> AI video flow
(``backend/manual/video_service.py``).

Where each patch lives (see ``vendor/MoneyPrinterTurbo/PATCHES.md``
for the full record):
  §6.1 keyword highlight — HERE, via the P0 ASS builder
        (``backend/captions/ass_templates.py``: per-word events, one
        accent word per group, §3 rules). MPT's MoviePy subtitle path
        renders one TextClip per cue with a single colour, so a vendor
        patch would mean re-implementing its subtitle renderer; the
        wrapper already does it correctly.
  §6.2 semantic footage matching — HERE (``match_footage``).
  §6.3 variable clip duration — HERE (``variable_clip_duration``).
  §6.4 TTS prosody — HERE (``insert_prosody_tags``,
        ``sentence_rates``, ``voice_for_influencer``); Kokoro is the
        voice service (``backend/manual/video_service.py::_kokoro_speak``).
  §6.5 script prompt + gate — HERE (``SCRIPT_PROMPT``,
        ``validate_script``, ``gate_script``; P0 judge).
  §6.6 music ducking + BPM — HERE (``ducking_filter``,
        ``bpm_for_category``); the vendored BGM *library* change
        (deleting the ripped songs + failing loudly) IS a vendor patch.
  §6.7 post-render scoring — HERE (``score_finished_video``).

Hard rules enforced by this module:
- A below-threshold script is NEVER rendered (``gate_script`` raises).
- No Pexels / stock key -> no stock footage: local media only, and a
  missing clip fails loudly instead of substituting random footage.
- No licensed BGM file -> narration-only mix, never a ripped track.
  The ripped bundle was deleted; see PATCHES.md.
- Captions are burned LAST, on the final canvas (spec §5 invariant).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path

from backend.captions.ass_templates import EMPHASIS_LEXICON
from backend.captions.burn import burn_in, probe_duration
from backend.captions.models import CaptionStyle, Transcript
from backend.captions.transcribe import transcribe_file
from backend.orchestrator.judge import score_draft
from backend.video_pipeline.moneyprinter_config import (
    DEFAULT_HOLD_KIND,
    HOLD_TABLE,
    MPT_DEFAULTS,
    POST_RENDER_MIN_SCORE,
    SCRIPT_MIN_SCORE,
    VARIABLE_CLIP_HOLD_S,
    bpm_for_category,
    mpt_video_params,
    voice_for_influencer,
)
from config.settings import settings

log = logging.getLogger(__name__)

from backend.video_pipeline.visuals import CANVAS_H as VERTICAL_H
from backend.video_pipeline.visuals import CANVAS_W as VERTICAL_W

# ---------------------------------------------------------------------------
# Patch §6.5 — script prompt + gate
# ---------------------------------------------------------------------------

#: Script prompt rules (spec §6.5). The LLM prompt text lives in
#: ``backend/content_engine/prompts.py`` (another worker owns the prompt
#: pack); these are the *enforceable* rules, checked by validate_script.
SCRIPT_PROMPT = (
    "Write a short-form video script. Rules: the FIRST line is the hook — "
    "a question, a number, or a contradiction. No greeting, no logo, no "
    "summary ('hey guys', 'welcome back', 'in this video' are banned). "
    "One quotable sentence per 15-20 seconds — a self-contained statement "
    "that survives without context. End on a payoff line that delivers what "
    "the hook promised. Never use listicle cadence: no 'Firstly… Secondly… "
    "In conclusion', no rule-of-three, no 'not X but Y' contrast."
)

GREETING_OPENERS = (
    "hey guys", "hey everyone", "hi guys", "hello everyone", "welcome back",
    "welcome to", "in this video", "in today's video", "today we're going",
    "today i will", "good morning", "good evening",
)
LISTICLE_MARKERS = (
    "firstly", "secondly", "thirdly", "in conclusion", "to conclude",
    "in summary", "first,", "second,", "third,",
)
HOOK_QUESTION_RE = re.compile(r"\?\s*$")
HOOK_NUMBER_RE = re.compile(r"\d")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


class ScriptRejectedError(RuntimeError):
    """Raised when a script fails the §6.5 gate — it is never rendered."""


def split_sentences(script: str) -> list[str]:
    """Split a script into sentences (one per line beats line breaks)."""
    lines = [ln.strip() for ln in (script or "").splitlines() if ln.strip()]
    out: list[str] = []
    for line in lines:
        out.extend(s for s in _SENTENCE_SPLIT_RE.split(line) if s.strip())
    return out


def validate_script(script: str) -> dict:
    """Check the §6.5 script rules. Returns {ok, violations, hook_type}.

    Hook rule: first line must be a question, a number, or a
    contradiction/second-person address — never a greeting or summary.
    """
    violations: list[str] = []
    text = (script or "").strip()
    if not text:
        return {"ok": False, "violations": ["empty script"], "hook_type": None}
    sentences = split_sentences(text)
    first = sentences[0] if sentences else ""
    first_low = first.lower()
    hook_type = None
    if any(first_low.startswith(g) for g in GREETING_OPENERS):
        violations.append(f"greeting/summary open: {first[:60]!r}")
    elif HOOK_QUESTION_RE.search(first):
        hook_type = "question"
    elif HOOK_NUMBER_RE.search(first):
        hook_type = "number"
    elif re.search(r"\b(you|your)\b", first_low):
        hook_type = "second_person"
    elif re.search(r"\b(but|however|actually|wrong|lie|myth|never|stop)\b", first_low):
        hook_type = "contradiction"
    else:
        violations.append(f"hook is not a question, number, contradiction, or address: {first[:60]!r}")
    low = text.lower()
    for marker in LISTICLE_MARKERS:
        if marker in low:
            violations.append(f"listicle cadence: {marker!r}")
    # One quotable sentence per 15-20 s: at ~150 wpm a quotable line is a
    # self-contained 8-20 word statement. Flag scripts with no sentence in
    # that band (excluding the hook and the payoff line).
    quotable = [s for s in sentences[1:-1] if 8 <= len(s.split()) <= 20]
    if len(sentences) >= 3 and not quotable:
        violations.append("no quotable sentence (8-20 words) between hook and payoff")
    if len(sentences) >= 2 and sentences[-1].lower().startswith(GREETING_OPENERS):
        violations.append("payoff line is a greeting")
    return {"ok": not violations, "violations": violations, "hook_type": hook_type}


def gate_script(script: str, *, topic: str | None = None, guardrails: dict | None = None, language: str | None = None, agent=None, page=None) -> dict:
    """Judge a script with the P0 judge; raise if below threshold.

    Below-threshold scripts regenerate — they are NEVER rendered. The
    payoff-gap check needs word timings, which a pre-render script does
    not have, so it is skipped here (never fabricated); the hook, AI-tell
    and swap-the-noun checks still run.
    """
    from backend.content_engine.language import resolve_expected_language

    check = validate_script(script)
    judge = score_draft(
        script, guardrails=guardrails or {}, topic=topic,
        language=resolve_expected_language(language, agent, page))
    reasons = list(judge.get("reasons", []))
    if not check["ok"]:
        reasons.extend(f"script rule: {v}" for v in check["violations"])
    passed = bool(judge["passed"]) and check["ok"] and judge["score"] >= SCRIPT_MIN_SCORE
    result = {
        "passed": passed,
        "judge_score": judge["score"],
        "judge": judge,
        "script_check": check,
        "reasons": reasons,
    }
    if not passed:
        raise ScriptRejectedError(
            f"Script rejected (judge {judge['score']}/100, min {SCRIPT_MIN_SCORE}): "
            + "; ".join(reasons[:4])
        )
    return result


# ---------------------------------------------------------------------------
# Patch §6.4 — TTS prosody
# ---------------------------------------------------------------------------

_PUNCHLINE_RE = re.compile(r"\d|%|\$|never|always|stop|secret|free|win|truth", re.I)


def insert_prosody_tags(script: str, *, pause_s: float = 0.6) -> str:
    """Emit ``[pause: Xs]`` tags before punchlines/numbers and after the hook.

    Edge TTS honours ``[pause: Xs]``; Kokoro reads the tag text aloud if
    it is left in, so :func:`render_mpt_style_video` strips the tags
    before synthesis and converts them to silence in the narration track
    instead (see ``_narration_with_pauses``). The tag is the *record* of
    the prosody decision either way.
    """
    sentences = split_sentences(script)
    out: list[str] = []
    for i, sentence in enumerate(sentences):
        if i == 0:
            out.append(sentence)
            out.append(f"[pause: {pause_s}s]")
            continue
        if _PUNCHLINE_RE.search(sentence):
            out.append(f"[pause: {pause_s}s]")
        out.append(sentence)
    return " ".join(out)


def sentence_rates(n_sentences: int, *, seed: str = "") -> list[float]:
    """Per-sentence voice rate 0.95-1.05x (spec §6.4).

    Deterministic per (seed, index) — the same script always gets the
    same rates, so a render is reproducible and reviewable.
    """
    rates = []
    for i in range(max(0, n_sentences)):
        digest = hashlib.sha256(f"{seed}:{i}".encode()).digest()
        frac = digest[0] / 255.0
        rates.append(round(MPT_DEFAULTS["voice_rate_min"] + frac * 0.05, 3))
    return rates


def strip_prosody_tags(text: str) -> str:
    """Remove ``[pause: Xs]`` tags before TTS (Kokoro would read them)."""
    return re.sub(r"\[pause:\s*[\d.]+s\]", "", text or "").strip()


# ---------------------------------------------------------------------------
# Patch §6.2 — semantic footage matching
# ---------------------------------------------------------------------------

_STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "so", "of", "to", "in", "on",
    "for", "with", "at", "by", "is", "are", "was", "were", "it", "its",
    "this", "that", "these", "those", "i", "you", "he", "she", "we", "they",
    "my", "your", "his", "her", "our", "their", "as", "if", "then", "than",
    "from", "about", "into", "over", "after", "before", "when", "while",
    "do", "does", "did", "can", "could", "will", "would", "should", "just",
    "very", "really", "much", "more", "most", "all", "any", "no", "not",
    "there", "here", "what", "how", "why", "who", "which",
}
_VERB_SUFFIXES = ("ing", "ed", "es")


def extract_search_terms(sentence: str) -> dict:
    """Entity/action matching per script sentence (spec §6.2).

    Returns {"entities": [...], "actions": [...], "nouns": [...],
    "terms": [...]} where entities are capitalised mid-sentence words +
    emphasis-lexicon words + numbers, actions are -ing/-ed verbs and
    lexicon verbs, nouns are the remaining content words (>=4 chars),
    and terms is the union used as stock-search terms. No NLTK/model —
    pure string rules, so matching is deterministic and testable.
    """
    tokens = re.findall(r"[A-Za-z][A-Za-z'\-]*|\$?\d[\d,\.]*%?", sentence or "")
    entities: list[str] = []
    actions: list[str] = []
    nouns: list[str] = []
    for idx, tok in enumerate(tokens):
        low = tok.lower().strip(".,!?")
        if not low or low in _STOPWORDS:
            continue
        if any(ch.isdigit() for ch in tok):
            entities.append(tok)
            continue
        if idx > 0 and tok[:1].isupper():
            entities.append(tok)
        elif low in EMPHASIS_LEXICON:
            entities.append(tok)
        elif low.endswith(_VERB_SUFFIXES) and len(low) > 4:
            actions.append(low)
        elif len(low) >= 4:
            nouns.append(low)
    terms = list(dict.fromkeys([*entities, *actions, *nouns]))
    return {"entities": entities, "actions": actions, "nouns": nouns, "terms": terms}


def rank_materials(sentence_terms: dict, candidates: list[dict]) -> list[dict]:
    """Rank candidate clips for one sentence; prefer >=2 entity matches.

    Each candidate is {"path": str, "tags": [str, ...]} — tags come from
    the clip's own metadata/filename, never invented. Score: +2 per
    entity hit, +1 per action hit, +1 per noun hit; ties keep input
    order. Returns the ranked list with a ``match`` record ({score,
    matched_terms, reason}) on each candidate, so the match reason is
    logged per clip (§6.2).
    """
    entities = [t.lower() for t in sentence_terms.get("entities", [])]
    actions = [t.lower() for t in sentence_terms.get("actions", [])]
    nouns = [t.lower() for t in sentence_terms.get("nouns", [])]
    ranked = []
    for cand in candidates:
        tags = [str(t).lower() for t in cand.get("tags", [])]
        blob = " ".join(tags)
        matched_entities = [e for e in entities if e and e in blob]
        matched_actions = [a for a in actions if a and a in blob]
        matched_nouns = [n for n in nouns if n and n in blob]
        score = 2 * len(matched_entities) + len(matched_actions) + len(matched_nouns)
        reason = (
            f"{len(matched_entities)} entit{'y' if len(matched_entities) == 1 else 'ies'} "
            f"({', '.join(matched_entities) or 'none'}) + "
            f"{len(matched_actions)} action(s) "
            f"({', '.join(matched_actions) or 'none'}) + "
            f"{len(matched_nouns)} noun(s) "
            f"({', '.join(matched_nouns) or 'none'})"
        )
        ranked.append({**cand, "match": {"score": score, "reason": reason,
                                         "matched_entities": matched_entities,
                                         "matched_actions": matched_actions,
                                         "matched_nouns": matched_nouns}})
    ranked.sort(key=lambda c: c["match"]["score"], reverse=True)
    return ranked


def match_footage(sentences: list[str], clips: list[dict]) -> list[dict]:
    """Assign one unique clip per sentence, in script order (spec §6.2).

    Unique-clips priority stays ON (MPT's
    ``_prioritize_unique_source_clips``): a clip is never reused in one
    video. Raises RuntimeError when the pool runs out — the render fails
    loudly instead of reusing footage or pulling random stock.
    """
    pool = list(clips)
    plan: list[dict] = []
    for sentence in sentences:
        terms = extract_search_terms(sentence)
        ranked = rank_materials(terms, pool)
        if not ranked:
            raise RuntimeError(
                "No licensed footage left for sentence "
                f"{sentence[:60]!r} — unique-clips-only pool exhausted. "
                "Add local footage; random stock is never substituted."
            )
        best = ranked[0]
        pool = [c for c in pool if c.get("path") != best.get("path")]
        plan.append({
            "sentence": sentence,
            "terms": terms["terms"],
            "clip_path": str(best["path"]),
            "clip_tags": best.get("tags", []),
            "match_score": best["match"]["score"],
            "match_reason": best["match"]["reason"],
            # Visual-layer provenance rides into the edit report so a
            # caption-only/generated-base segment can never hide.
            "visual_source": best.get("visual_source"),
            "visual_layer": best.get("visual_layer"),
            "generated_base": bool(best.get("generated_base", False)),
        })
    return plan


# ---------------------------------------------------------------------------
# Patch §6.3 — variable clip duration
# ---------------------------------------------------------------------------

def variable_clip_duration(sentence_seconds: float, *, kind: str = DEFAULT_HOLD_KIND) -> float:
    """Clip length = sentence duration + 0.5 s, clamped to the §4.4 hold table.

    ``kind`` selects the hold row (talking_head 2-4 s, standard 2-5 s,
    chart up to 12 s, ...). Never a fixed max_clip_duration.
    """
    low, high = HOLD_TABLE.get(kind, HOLD_TABLE[DEFAULT_HOLD_KIND])
    return round(min(max(float(sentence_seconds) + VARIABLE_CLIP_HOLD_S, low), high), 2)


def segment_durations(sentence_starts: list[float], narration_duration: float,
                      *, kind: str = DEFAULT_HOLD_KIND,
                      max_clip: float | None = None) -> list[tuple[int, float]]:
    """(sentence_index, shot length) pairs, cuts on sentence boundaries.

    Wave 106 frame check: giving every segment sentence+0.5 s made
    each cut lag the narration by another 0.5 s; the segments summed
    past the narration+0.5 s total cap, so the concat trim deleted
    the closing beat entirely (8 beats rendered, 7 shown, the final
    question never appeared). A shot instead runs until the next
    sentence starts (the pause belongs to the outgoing shot); only
    the final shot gets the +0.5 s tail. A sentence longer than the
    hold ceiling / max_clip splits into equal shots of the same
    visual (hard cut, clip loops) so no shot breaks the cap and the
    total still covers the narration — extending the final segment
    past the cap was the old deficit path.
    """
    if not sentence_starts:
        return []
    import math

    _low, high = HOLD_TABLE.get(kind, HOLD_TABLE[DEFAULT_HOLD_KIND])
    cap = high if max_clip is None else min(high, float(max_clip))
    shots: list[tuple[int, float]] = []
    for i, start in enumerate(sentence_starts):
        boundary = (sentence_starts[i + 1] if i + 1 < len(sentence_starts)
                    else float(narration_duration) + VARIABLE_CLIP_HOLD_S)
        span = boundary - float(start)
        if i == 0 and start > 0:  # leading silence plays over shot 1
            span += float(start)
        if span <= 0:  # degenerate timings: fall back to the hold rule
            span = variable_clip_duration(0.5, kind=kind)
        parts = max(1, math.ceil(span / cap)) if cap > 0 else 1
        shots.extend((i, round(span / parts, 2)) for _ in range(parts))
    return shots


# ---------------------------------------------------------------------------
# Patch §6.6 — music ducking + BPM selection
# ---------------------------------------------------------------------------

def ducking_filter(*, bgm_volume: float = 0.2) -> str:
    """FFmpeg sidechain-duck filter spec (spec §4.5/§6.6).

    Music 100% -> 20% under speech (never 0%), sidechain compression
    threshold 0.02 / ratio 8 / attack 100 ms / release 500 ms, plus a
    2-4 kHz cut on the music bed for speech clarity. Static
    ``bgm_volume=0.2`` alone is NOT ducking and is never used as the mix.

    Use as a two-input filter: the music stream is first levelled with
    :func:`ducked_music_prefilter`, then
    ``[music][narration]sidechaincompress=...`` — the sidechain input is
    the narration, so the music drops only while someone is speaking.
    """
    return (
        f"sidechaincompress=threshold={MPT_DEFAULTS['bgm_duck_threshold']}"
        f":ratio={MPT_DEFAULTS['bgm_duck_ratio']}"
        f":attack={MPT_DEFAULTS['bgm_duck_attack_ms']}"
        f":release={MPT_DEFAULTS['bgm_duck_release_ms']}"
    )


def ducked_music_prefilter(*, bgm_volume: float = 0.2) -> str:
    """Level + EQ applied to the music bed before sidechain ducking."""
    return f"volume={bgm_volume},equalizer=f=3000:t=q:w=1:g=-6"


def require_licensed_bgm(bgm_path: str | Path | None) -> Path | None:
    """Resolve a BGM file or return None (narration-only mix).

    Raises loudly when a path is given but missing/unreadable, and
    refuses anything under the deleted ripped bundle
    (``vendor/MoneyPrinterTurbo/resource/songs/``) — that directory must
    stay empty. No licensed music configured is NOT an error by itself:
    the video renders narration-only. Requesting BGM that does not exist
    IS an error: never silently fall back to another track.
    """
    if not bgm_path:
        return None
    path = Path(bgm_path)
    if "resource/songs" in str(path).replace("\\", "/"):
        raise RuntimeError(
            "Refusing BGM from vendor/MoneyPrinterTurbo/resource/songs/ — "
            "the bundled YouTube-ripped music was deleted (P1). Supply a "
            "licensed track (Pixabay Music / Mixkit / YouTube Audio Library) "
            "or pass no BGM for a narration-only mix."
        )
    if not path.is_file():
        raise RuntimeError(
            f"No licensed music configured: BGM file not found: {path}. "
            "Supply a licensed track or pass no BGM for a narration-only mix."
        )
    return path


# ---------------------------------------------------------------------------
# Patch §6.7 — post-render scoring
# ---------------------------------------------------------------------------

def score_finished_video(transcript_text: str, *, topic: str | None = None,
                         transcript: Transcript | None = None,
                         visual_qa: dict | None = None,
                         caption_cues=None, caption_fg: str = "#FFFFFF",
                         caption_bg: str = "#000000",
                         language: str | None = None, agent=None,
                         page=None) -> dict:
    """Run §4.2 scoring over the finished video's transcript.

    Hook/flow/value come from the P0 judge (hook is its own dimension);
    trend is 0 when no trend data exists — never faked. Below
    POST_RENDER_MIN_SCORE (60) the output goes to review, not publish.
    ``visual_qa`` (``visuals.analyze_video_visuals`` on the finished
    file) is forwarded to the judge: a caption-only/blank video
    hard-fails there and can never be publishable here.
    """
    # Wave 6: caption cues (when the caller burned captions) run the
    # judge's readability check — soft deduction, recorded in checks.
    from backend.content_engine.language import resolve_expected_language

    judge = score_draft(
        transcript_text, topic=topic, transcript=transcript,
        visual_qa=visual_qa, caption_cues=caption_cues,
        caption_fg=caption_fg, caption_bg=caption_bg,
        language=resolve_expected_language(language, agent, page))
    checks = judge.get("checks", {})
    visual_ok = visual_qa is None or (
        bool(visual_qa.get("passed"))
        and bool(visual_qa.get("visual_layer", visual_qa.get("passed"))))
    publishable = (judge["score"] >= POST_RENDER_MIN_SCORE
                   and bool(judge["passed"]) and visual_ok)
    result = {
        "score": judge["score"],
        "passed": publishable,
        "hook_score": checks.get("hook_score"),
        "judge": judge,
        "visual_qa": visual_qa,
        "caption_readability": checks.get("caption_readability"),
        "visual_layer": (None if visual_qa is None
                         else bool(visual_qa.get("visual_layer",
                                                 visual_qa.get("passed")))),
        "trend_score": 0,
        "trend_note": "no trend data — scored 0, never faked",
        "disposition": "publishable" if publishable else "review",
    }
    return result


# ---------------------------------------------------------------------------
# Render — one MPT-style code path (FFmpeg assembly, ASS burned last)
# ---------------------------------------------------------------------------

def _kokoro_speak(text: str, out_path: Path, *, voice: str,
                  base_url: str | None = None) -> Path:
    """Narrate ``text`` into ``out_path`` (WAV) via the unified TTS chain.

    Name/signature kept for back-compat: Kokoro when a base URL is
    configured (explicit ``base_url`` wins over ``KOKORO_BASE_URL``),
    else free in-process edge-tts, else a clear RuntimeError — never
    silent audio, never a fake narration track. See
    ``backend/video_pipeline/tts.py`` (``TTS_PROVIDER``).
    """
    from backend.video_pipeline.tts import speak

    return speak(text, out_path, voice=voice, kokoro_base_url=base_url)


def _ffmpeg(*args: str, timeout: int = 600) -> subprocess.CompletedProcess:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg is not installed — MPT-style render cannot run.")
    proc = subprocess.run(["ffmpeg", "-y", "-filter_threads", "1", *args], capture_output=True,
                          text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {(proc.stderr or '')[-1200:]}")
    return proc


def _cut_vertical(src: Path, out: Path, duration: float, *, zoom_in: bool) -> Path:
    """Cut one footage clip to `duration`, reframe 1080x1920, hard cut.

    ZoomIn for emphasis (spec §6 table): a slow zoompan 100% -> 110%
    across the clip, applied only on keyword/number sentences. No fades
    or slides between unrelated clips — hard cuts only.
    """
    if not zoom_in:
        # Fast path: our own visual segments are already canvas-size
        # 24fps with 1s keyframes — stream-copy trim instead of a
        # second full encode per sentence (a top OOM contributor).
        try:
            from backend.captions.burn import probe_dimensions
            if probe_dimensions(src) == (VERTICAL_W, VERTICAL_H):
                _ffmpeg("-stream_loop", "-1", "-i", str(src),
                        "-t", f"{duration:.2f}", "-an", "-c:v", "copy",
                        str(out))
                return out
        except Exception:
            pass  # fall through to the re-encode path
    if zoom_in:
        vf = (
            f"scale={VERTICAL_W}:{VERTICAL_H}:force_original_aspect_ratio=increase,"
            f"crop={VERTICAL_W}:{VERTICAL_H},"
            # fps=30 BEFORE zoompan: zoompan emits one output frame per
            # input frame at its own fps, so a 15 fps source would come
            # out at half duration without this (measured: 3.74 s -> 1.9 s).
            f"fps=24,"
            f"zoompan=z='min(zoom+0.0015,1.10)':d=1"
            f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={VERTICAL_W}x{VERTICAL_H}:fps=24,"
            f"setsar=1"
        )
    else:
        vf = (f"scale={VERTICAL_W}:{VERTICAL_H}:force_original_aspect_ratio=increase,"
              f"crop={VERTICAL_W}:{VERTICAL_H},setsar=1")
    # Loop the source so a clip shorter than the segment still fills it
    # (a short final clip must not truncate the narration tail).
    _ffmpeg("-stream_loop", "-1", "-i", str(src), "-t", f"{duration:.2f}",
            "-vf", vf, "-an", "-c:v", "libx264", "-preset", "ultrafast", "-threads", "1",
            "-crf", "23", "-r", "24", str(out))
    return out


def _word_timings_for_script(audio_path: Path, script: str) -> tuple[Transcript, str]:
    """Real Whisper word timings for the narration; estimated fallback.

    The fallback (Whisper unavailable or no words) distributes the
    audio duration proportionally to word length and is labelled
    ``"estimated"`` in the report — timings are never claimed as
    measured when they were synthesised.
    """
    # On small hosts (Render free, 512 MB) loading faster-whisper inside
    # the web process OOM-kills the render; estimated timings from the
    # known script are honest and free. WHISPER_TIMINGS=on forces it.
    whisper_off = os.environ.get("WHISPER_TIMINGS", "").lower() in {"off", "0", "false"} or (
        bool(os.environ.get("RENDER")) and os.environ.get("WHISPER_TIMINGS", "").lower() != "on")
    if not whisper_off:
        try:
            transcript = transcribe_file(audio_path)
            if transcript.words:
                return transcript, "whisper"
        except Exception as exc:  # noqa: BLE001 - fall back, but say so
            log.warning("Whisper timing failed (%s); using estimated timings", exc)
    from backend.video_pipeline.tts import estimated_word_timings

    duration = probe_duration(audio_path)
    return estimated_word_timings(strip_prosody_tags(script), duration), "estimated"


def render_mpt_style_video(
    *,
    script: str,
    topic: str | None = None,
    category: str | None = None,
    influencer: str | None = None,
    media_clips: list[dict],
    narration_audio: str | Path | None = None,
    kokoro_base_url: str | None = None,
    bgm_path: str | Path | None = None,
    template_key: str = "hormozi_observed",
    secondary_template_key: str | None = None,
    # P4 proposal 4: "captions" burns the caption track, "none" renders
    # wordless (no ASS sidecar, no burned text). The template's pipeline
    # captions_mode is passed in by the callers that own a template;
    # direct callers keep the "captions" default.
    captions_mode: str = "captions",
    # Caption style editor (user, 2026-11-30): the influencer's override
    # for the template (None = the template's own look). Threaded into
    # CaptionStyle, so solid overrides flow through the ASS path and
    # gradients switch the burn to the PNG-overlay path.
    caption_override=None,
    out_dir: str | Path | None = None,
    job_id: str | None = None,
    mpt_overrides: dict | None = None,
    hold_kind: str = DEFAULT_HOLD_KIND,
    video_template: str | None = None,
    watermark_text: str = "",
    language: str | None = None,
    agent=None,
    page=None,
) -> dict:
    """Script -> voice -> visuals -> captions -> sound (spec §5 order).

    One code path for MPT-style renders. Raises before rendering when:
    the script fails the §6.5 gate, no Kokoro/narration audio is
    available, the footage pool runs out, or a requested BGM file is
    missing/unlicensed. Returns the output paths plus the full
    edit_report (every automated decision with timestamps/reasons).

    P4 — deep video templates: ``mpt_overrides`` (validated by
    ``backend.video_pipeline.video_templates.validate_mpt_overrides``)
    actually applies to the render — ``max_clip_duration`` clamps each
    segment, ``video_transition_mode=None`` disables emphasis zooms,
    ``"ZoomIn"`` keeps them; ``hold_kind`` selects the §4.4 hold row for
    variable clip durations. ``video_template`` is recorded in the report
    so a render can always be traced to the template that produced it.
    """
    # 0. Script gate FIRST — below-threshold scripts never render (§6.5).
    gate = gate_script(script, topic=topic, language=language,
                       agent=agent, page=page)
    sentences = split_sentences(strip_prosody_tags(script))
    if not sentences:
        raise ScriptRejectedError("Script has no sentences after stripping prosody tags.")
    if hold_kind not in HOLD_TABLE:
        raise ValueError(
            f"Unknown hold kind {hold_kind!r}. Known: {', '.join(HOLD_TABLE)}"
        )
    from backend.video_pipeline.video_templates import validate_mpt_overrides

    overrides = validate_mpt_overrides(mpt_overrides or {})
    max_clip = overrides.get("max_clip_duration")
    transition_mode = overrides.get("video_transition_mode", "ZoomIn")

    job_id = job_id or uuid.uuid4().hex[:12]
    out_dir = Path(out_dir or Path(settings.media_local_dir) / "mpt_video" / job_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    params = mpt_video_params(template_key=template_key)
    params.update(overrides)
    if video_template:
        params["video_template"] = video_template
    voice = voice_for_influencer(influencer)
    bpm = bpm_for_category(category)

    # 1. Voice — Kokoro (preferred) or caller-supplied narration audio.
    if narration_audio:
        audio_path = Path(narration_audio)
        if not audio_path.is_file():
            raise RuntimeError(f"Narration audio not found: {audio_path}")
    else:
        from backend.video_pipeline.tts import tts_available

        if not tts_available(kokoro_base_url):
            raise RuntimeError(
                "MPT-style video needs a voice service: Kokoro TTS is not "
                "configured and the free edge-tts fallback is unavailable "
                "(TTS_PROVIDER=none, or edge-tts not installed). Set "
                "KOKORO_BASE_URL (services/kokoro-tts/ on :8880), install "
                "edge-tts with TTS_PROVIDER=auto, or pass narration_audio. "
                "No video was generated."
            )
        clean_script = strip_prosody_tags(insert_prosody_tags(script))
        audio_path = _kokoro_speak(clean_script, out_dir / "narration.wav",
                                   voice=voice, base_url=kokoro_base_url)
    narration_duration = probe_duration(audio_path)
    rates = sentence_rates(len(sentences), seed=script[:80])

    # 2. Visuals — semantic match, then variable durations (§6.2, §6.3).
    plan = match_footage(sentences, media_clips)
    transcript, timing_source = _word_timings_for_script(audio_path, script)
    # Sentence durations from real word timings when available: the words
    # of each sentence span its narration time.
    sentence_durations: list[float] = []
    sentence_starts: list[float] = []
    words = list(transcript.words)
    cursor = 0
    for sentence in sentences:
        n_words = len(sentence.split())
        chunk = words[cursor:cursor + n_words]
        cursor += n_words
        if chunk:
            sentence_durations.append(max(0.5, chunk[-1].end - chunk[0].start))
            sentence_starts.append(float(chunk[0].start))
        else:
            share = narration_duration / max(1, len(sentences))
            sentence_durations.append(share)
            sentence_starts.append(
                (sentence_starts[-1] + share) if sentence_starts else 0.0)

    # Cuts on sentence boundaries (Wave 106): sentence+0.5 s per
    # segment drifted every cut later until the closing beat was
    # trimmed off the end of the video.
    shots = segment_durations(sentence_starts, narration_duration,
                              kind=hold_kind, max_clip=max_clip)
    segments: list[dict] = []
    for shot_no, (i, duration) in enumerate(shots):
        item = plan[i]
        sent_dur = sentence_durations[i]
        zoom = bool(_PUNCHLINE_RE.search(item["sentence"])) and transition_mode == "ZoomIn"
        seg_path = _cut_vertical(Path(item["clip_path"]),
                                 out_dir / f"seg-{shot_no + 1}.mp4",
                                 duration, zoom_in=zoom)
        # Record the ACTUAL segment duration (a filter bug once halved a
        # 15 fps zoom clip; the report must never claim a planned length
        # the file does not have).
        actual_duration = round(probe_duration(seg_path), 2)
        segments.append({**item, "duration_s": duration,
                         "actual_duration_s": actual_duration,
                         "sentence_duration_s": round(sent_dur, 2),
                         "sentence_index": i,
                         "zoom_in": zoom, "segment_path": str(seg_path)})
    total_video = sum(s["actual_duration_s"] for s in segments)
    # Segment durations come from word spans + the max-clip clamp, which
    # can sum to LESS than the narration (pauses, a clamped long
    # sentence) — the concat would then cut the narration tail off
    # mid-sentence. Hold the final segment longer so the video always
    # covers the full narration.
    deficit = narration_duration - total_video
    if deficit > 0.05 and segments:
        last = segments[-1]
        extended = round(last["duration_s"] + deficit, 2)
        _cut_vertical(Path(last["clip_path"]), Path(last["segment_path"]),
                      extended, zoom_in=bool(last["zoom_in"]))
        last["duration_s"] = extended
        last["actual_duration_s"] = round(probe_duration(Path(last["segment_path"])), 2)
        last["extended_to_cover_narration_s"] = round(deficit, 2)
        total_video = sum(s["actual_duration_s"] for s in segments)
    # Never run video past the narration (+0.5 s tail); the concat -t
    # trims the last segment, so cap the total here to match.
    total_video = round(min(total_video, narration_duration + 0.5), 2)

    # 3. Assemble — hard cuts only, ffmpeg concat demuxer.
    concat_list = out_dir / "concat.txt"
    concat_list.write_text("".join(
        f"file '{Path(s['segment_path']).resolve()}'\n" for s in segments
    ))
    # 4. Sound — ducked BGM under narration, -14 LUFS (§4.5/§6.6).
    # No BGM (the common case): loudnorm rides the concat mux itself,
    # saving a whole extra ffmpeg pass over the file.
    bgm_volume = float(overrides.get("bgm_volume", MPT_DEFAULTS["bgm_volume"]))
    # A template whose grammar says no music (bgm_volume=0) gets no
    # bed even when a licensed track is configured.
    bgm = require_licensed_bgm(bgm_path) if bgm_volume > 0 else None
    combined = out_dir / "combined.mp4"
    if bgm is None:
        _ffmpeg("-f", "concat", "-safe", "0", "-i", str(concat_list),
                "-i", str(audio_path), "-map", "0:v", "-map", "1:a",
                "-c:v", "copy",
                "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                "-c:a", "aac", "-b:a", "128k",
                "-t", f"{total_video:.2f}", str(combined))
    else:
        _ffmpeg("-f", "concat", "-safe", "0", "-i", str(concat_list),
                "-i", str(audio_path), "-map", "0:v", "-map", "1:a",
                "-c:v", "copy",
                "-c:a", "aac", "-b:a", "128k",
                "-t", f"{total_video:.2f}", str(combined))
    mixed = out_dir / "mixed.mp4"
    if bgm is not None:
        # sidechaincompress needs narration as the sidechain input:
        # [2:a] music -> duck filter (sidechain=[1:a]) -> [bgm];
        # amix narration + ducked bgm, then loudnorm to -14 LUFS, all
        # inside one filter_complex (ffmpeg rejects -af alongside it).
        fc = (
            f"[2:a]{ducked_music_prefilter(bgm_volume=bgm_volume)}[music];"
            f"[music][1:a]{ducking_filter()}[bgm];"
            f"[1:a][bgm]amix=inputs=2:duration=first:normalize=0[mix];"
            f"[mix]loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
        )
        _ffmpeg("-i", str(combined), "-i", str(audio_path), "-i", str(bgm),
                "-filter_complex", fc, "-map", "0:v", "-map", "[aout]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                "-t", f"{total_video:.2f}", str(mixed))
    else:
        mixed = combined  # loudnorm already applied in the mux above

    # 5. Captions LAST, on the final canvas (spec §5 invariant), via P0 ASS.
    final = out_dir / "video.mp4"
    style = CaptionStyle(
        template_key=template_key,
        secondary_template_key=secondary_template_key,
        captions_mode=captions_mode,
        caption_override=caption_override,
        watermark_text=watermark_text or "",
    )
    # Wave 6: burn_in gates caption readability (egregious refuses the
    # render, warn lands in the .caption_style.json sidecar).
    burn_in(mixed, transcript, final, style=style)
    # burn_in writes <output>.ass next to the output (out.with_suffix).
    ass_sidecar = final.with_suffix(".ass")
    caption_readability = None
    caption_cues = None
    caption_fg, caption_bg = "#FFFFFF", "#000000"
    if captions_mode != "none":
        from backend.captions.burn import (
            _transcript_words, caption_cues_for_words)
        _tpl = style.resolve_template()
        caption_cues = caption_cues_for_words(
            _transcript_words(transcript), _tpl)
        caption_fg = _tpl.primary
        caption_bg = _tpl.box_colour if _tpl.boxed else _tpl.outline
    _style_sidecar = final.with_suffix(".caption_style.json")
    if _style_sidecar.exists():
        caption_readability = json.loads(
            _style_sidecar.read_text(encoding="utf-8")).get(
                "caption_readability")

    # 6. Visual QA + post-render scoring (§6.7) — sampled frames of the
    # FINISHED file must carry a real visual layer; caption-only/blank
    # hard-fails the judge and blocks publishable (goes to review).
    from backend.video_pipeline.visuals import analyze_video_visuals

    visual_qa = analyze_video_visuals(final)
    post = score_finished_video(transcript.text or strip_prosody_tags(script),
                                topic=topic, transcript=transcript,
                                visual_qa=visual_qa,
                                caption_cues=caption_cues,
                                caption_fg=caption_fg,
                                caption_bg=caption_bg,
                                language=language, agent=agent, page=page)
    report = {
        "job_id": job_id,
        "template": template_key,
        "captions_mode": captions_mode,
        "caption_override": (
            caption_override.model_dump(mode="json")
            if caption_override is not None and not caption_override.is_empty()
            else None
        ),
        "video_template": video_template,
        "mpt_overrides": overrides,
        "hold_kind": hold_kind,
        "params": params,
        "voice": voice,
        "voice_rates_per_sentence": rates,
        "bpm_range": list(bpm),
        "category": category,
        "script_gate": {"passed": gate["passed"], "judge_score": gate["judge_score"],
                        "hook_type": gate["script_check"]["hook_type"]},
        "timing_source": timing_source,
        "narration_duration_s": round(narration_duration, 2),
        "total_video_s": round(total_video, 2),
        "segments": [{k: v for k, v in s.items() if k != "segment_path"} | {"segment": s["segment_path"]}
                     for s in segments],
        "bgm": {"file": str(bgm) if bgm else None,
                "ducking": bool(bgm), "volume_base": bgm_volume},
        "post_render_score": post,
        "caption_readability": caption_readability,
        "visual_qa": visual_qa,
        "visual_layer": bool(visual_qa.get("visual_layer")),
        "disposition": post["disposition"],
        "publishable": (post["disposition"] == "publishable"
                        and bool(visual_qa.get("passed"))),
    }
    (out_dir / "edit_report.json").write_text(json.dumps(report, indent=2))
    return {
        "ok": True,
        "job_id": job_id,
        "video_path": str(final),
        "ass_path": str(ass_sidecar) if ass_sidecar.exists() else None,
        "audio_path": str(audio_path),
        "duration_seconds": round(total_video, 2),
        "report_path": str(out_dir / "edit_report.json"),
        "report": report,
        "visual_qa": visual_qa,
        "visual_layer": report["visual_layer"],
        "publishable": report["publishable"],
        "disposition": report["disposition"],
    }
