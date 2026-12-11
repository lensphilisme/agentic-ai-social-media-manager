"""Human-voice prompt pack loader.

The pack lives as plain files in this directory (``backend/prompts/``) and
those files are the source of truth. Nothing in this module hardcodes prompt
text: it reads the files, resolves a platform and a tone, and composes the
system prompt the content engine passes to the LLM.

The banned-patterns list is parsed from ``banned_patterns.md`` the same way:
each bullet there carries one backticked pattern plus a one-line why. The
composed system prompt never inlines those patterns verbatim, so the prompt
text itself stays clean; it points the model at the list and tells it to
re-read the draft against that list before returning. The list itself is
exposed here so the judge and tests can scan drafts and prompts against it
without duplicating it in Python.
"""
from __future__ import annotations

import re
from pathlib import Path

PACK_DIR = Path(__file__).resolve().parent
PACK_VERSION = 1

DEFAULT_PLATFORM = "facebook"
DEFAULT_TONE = "warm"

KNOWN_PLATFORMS = ("facebook", "x", "instagram", "story")
KNOWN_TONES = ("bold", "warm", "news")

_PLATFORM_ALIASES = {
    "fb": "facebook",
    "facebook": "facebook",
    "twitter": "x",
    "x": "x",
    "ig": "instagram",
    "instagram": "instagram",
    "stories": "story",
    "story": "story",
    "reel": "story",
}

_TONE_KEYWORDS = (
    ("bold", ("bold", "funny", "spicy", "sarcastic", "sharp", "witty")),
    ("news", ("news", "direct", "factual", "breaking")),
    ("warm", ("warm", "story", "friendly", "kind", "gentle", "storytelling")),
)

_VERSION_RE = re.compile(r"<!--\s*version:\s*(\d+)\s*-->")

#: Shared delivery rules appended to every video-template prompt (P4, worker C).
#: Sourced from linked Claude skills — see ``docs/VIDEO-SKILLS.md``:
#: - plain spoken text, no markup/stage directions/emoji/citation markers:
#'   ``spoken-audio`` ("Keep Markdown, citation markers and attachment
#:   syntax out of the spoken text") and ``generate_podcast`` script
#:   writing ("Leave out stage directions ... markup, emoji, citation
#:   numbers"). The script is read aloud by Kokoro TTS exactly as written
#:   AND burned in as captions, so markup would be spoken and shown.
#: - every number/name/date specific and checkable, never invent a
#:   statistic: ``social-publishing`` ("use facts from what they've told
#:   you ... Check each against what the user or their account says").
#: Deliberately NOT imported from those skills: writing numbers as words
#: ("three point eight centimetres") — the same script is the caption
#: track, where digits ("3.8 cm", "$2,400") read better, and Kokoro reads
#: digits correctly (proven by the 7 P4 proof renders). See VIDEO-SKILLS.md.
VIDEO_SCRIPT_DELIVERY = (
    "VIDEO SCRIPT DELIVERY — applies to every video template:\n"
    "Write plain spoken text only: no Markdown, no stage directions, no "
    "emoji, no citation markers, no links. The script is read aloud exactly "
    "as written and burned in as captions, so anything that is not speakable "
    "words will be spoken and shown.\n"
    "Every number, name and date must be specific and checkable — never "
    "invent a statistic, a date, or a named source."
)


def _read(name: str) -> str:
    return (PACK_DIR / name).read_text(encoding="utf-8")


def load_pack() -> dict[str, str]:
    """Load every pack file, keyed by file stem.

    ``README.md`` is the index for humans and is not prompt text, so it is
    left out. Every other ``.md`` file in this directory is included,
    including ``banned_patterns.md``.
    """
    pack: dict[str, str] = {}
    for path in sorted(PACK_DIR.glob("*.md")):
        if path.name == "README.md":
            continue
        pack[path.stem] = path.read_text(encoding="utf-8")
    return pack


def pack_versions() -> dict[str, int]:
    """Version header of every pack file, keyed by file stem."""
    versions: dict[str, int] = {}
    for path in sorted(PACK_DIR.glob("*.md")):
        if path.name == "README.md":
            continue
        match = _VERSION_RE.search(path.read_text(encoding="utf-8"))
        versions[path.stem] = int(match.group(1)) if match else 0
    return versions


def _word_regex(word: str) -> re.Pattern:
    # Match the word and its plain forms: "delve" also matches "delves"
    # and "delving", "elevate" also matches "elevated" and "elevating".
    stem = word[:-1] if word.endswith("e") else word
    return re.compile(r"\b" + re.escape(stem) + r"\w*\b", re.IGNORECASE)


def _phrase_regex(phrase: str) -> re.Pattern:
    # Literal phrase, tolerant of straight vs curly apostrophes and of
    # extra whitespace between words.
    parts = phrase.split()
    rendered: list[str] = []
    for part in parts:
        if "'" in part:
            head, tail = part.split("'", 1)
            rendered.append(re.escape(head) + "['’]?" + re.escape(tail))
        else:
            rendered.append(re.escape(part))
    return re.compile(r"\b" + r"\s+".join(rendered) + r"\b", re.IGNORECASE)


def _loose_regex(fragment: str) -> str:
    """Escape a fragment for regex use, with flexible spaces/apostrophes.

    Unlike :func:`_phrase_regex` this adds no word-boundary anchors, so
    fragments that start or end with punctuation (such as ", it is about")
    still match.
    """
    parts: list[str] = []
    for part in fragment.split():
        if "'" in part:
            head, tail = part.split("'", 1)
            parts.append(re.escape(head) + "['’]?" + re.escape(tail))
        else:
            parts.append(re.escape(part))
    return r"\s+".join(parts)


def _pattern_regex(raw: str) -> re.Pattern:
    raw = raw.strip()
    if raw == "_word_":
        # Underscores used as emphasis around a word.
        return re.compile(r"_[A-Za-z0-9][^_\n]{0,60}_")
    if raw == "\u2014":
        return re.compile("\u2014")
    if " / " in raw:
        alts = [_pattern_regex(alt) for alt in raw.split(" / ")]
        return re.compile("|".join(f"(?:{a.pattern})" for a in alts), re.IGNORECASE)
    if "X" in raw and "Y" in raw:
        # A pattern with slots, e.g. "it is not about X, it is about Y":
        # any words may sit in the X and Y slots. Split into the text
        # before X, between X and Y, and after Y, and allow words in
        # each slot.
        before, rest = raw.split("X", 1)
        middle, after = rest.split("Y", 1)
        loose = _loose_regex
        # Strip leading/trailing punctuation from the middle fragment:
        # the comma after the X slot belongs to the slot, not to the
        # words that follow it.
        tail = (r"\s+.+?" + loose(after.strip(" ,;:"))) if after.strip(" ,;:") else ""
        return re.compile(
            r"\b" + loose(before.strip(" ,;:")) + r"\s+.+?\s+" + loose(middle.strip(" ,;:")) + tail,
            re.IGNORECASE,
        )
    if " " in raw or "-" in raw:
        return _phrase_regex(raw)
    return _word_regex(raw)


def banned_patterns() -> list[dict]:
    """Parse ``banned_patterns.md`` into ``[{pattern, why, regex}]``.

    Only the first backticked span of each bullet is the pattern; the text
    after it is the one-line why. This file is the single source of truth.
    """
    text = _read("banned_patterns.md")
    entries: list[dict] = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("- `"):
            continue
        match = re.match(r"- `([^`]+)`\s*:?\s*(.*)$", line)
        if not match:
            continue
        raw, why = match.group(1).strip(), match.group(2).strip()
        entries.append({"pattern": raw, "why": why, "regex": _pattern_regex(raw)})
    return entries


def find_banned(text: str) -> list[str]:
    """Return the banned patterns found in ``text``, in pack order."""
    found: list[str] = []
    for entry in banned_patterns():
        if entry["regex"].search(text or ""):
            found.append(entry["pattern"])
    return found


def scan_text(text: str) -> dict:
    """Scan ``text`` against the banned list: ``{matches, clean}``."""
    matches = find_banned(text)
    return {"matches": matches, "clean": not matches}


def resolve_platform(value: str | None) -> str:
    """Map a platform name or alias to a known platform, else the default."""
    key = (value or "").strip().lower()
    return _PLATFORM_ALIASES.get(key, DEFAULT_PLATFORM)


def resolve_tone(value: str | list[str] | None) -> str:
    """Map a tone name, alias, or free-text tone to a known tone.

    Accepts a single string (an agent tone such as "bold sarcastic funny",
    or a persona adjective list joined with spaces) or a list of strings.
    Unknown or empty input falls back to the default tone.
    """
    if isinstance(value, (list, tuple)):
        text = " ".join(str(v) for v in value)
    else:
        text = str(value or "")
    lowered = text.lower()
    for tone, keywords in _TONE_KEYWORDS:
        if any(kw in lowered for kw in keywords):
            return tone
    return DEFAULT_TONE


def _persona_block(persona: dict | None, agent_name: str = "") -> str:
    """Render persona fields (PERSONA.md schema) as plain prompt text.

    Uses plain labels, never the JSON key names, so no underscores leak
    into the composed prompt. Empty fields are left out.
    """
    if not persona:
        return ""
    lines: list[str] = []
    name = persona.get("username") or persona.get("name") or agent_name
    if name:
        lines.append(f"Name and handle: {name}")
    adjectives = persona.get("adjectives") or []
    if adjectives:
        lines.append("Adjectives: " + ", ".join(str(a) for a in adjectives))
    bio = persona.get("bio")
    if bio:
        bio_text = "\n".join(str(b) for b in bio) if isinstance(bio, list) else str(bio)
        lines.append("Bio: " + bio_text)
    topics = persona.get("topics") or []
    if topics:
        lines.append("Niche and topics: " + ", ".join(str(t) for t in topics))
    examples = persona.get("postExamples") or persona.get("post_examples") or []
    if examples:
        lines.append("Example posts in this voice:")
        for example in list(examples)[:5]:
            lines.append("- " + " ".join(str(example).split())[:280])
    style = persona.get("style") or {}
    style_post = style.get("post") if isinstance(style, dict) else None
    if style_post:
        style_text = "\n".join(str(s) for s in style_post) if isinstance(style_post, list) else str(style_post)
        lines.append("Style rules for posts: " + style_text)
    if not lines:
        return ""
    return "Influencer persona:\n" + "\n".join(lines)


def compose_system_prompt(
    *,
    platform: str | None = None,
    tone: str | list[str] | None = None,
    persona: dict | None = None,
    agent_name: str = "",
    agent_style_text: str = "",
    carousel: bool = False,
    video_template: str | None = None,
) -> str:
    """Compose the system prompt from the pack files.

    Unknown platform or tone falls back cleanly to the defaults. The
    banned-patterns list is referenced by name, not inlined, so the
    composed prompt itself contains none of the banned patterns; the
    self-check section tells the model to re-read its draft against
    that list before returning. ``carousel=True`` appends the carousel
    drafting guidance (``backend/prompts/carousel.md``) for carousel
    drafts; it is off by default so non-carousel prompts are unchanged.

    P4 — deep video templates: ``video_template`` appends that template's
    ``prompt_block`` (``backend/video_pipeline/video_templates.py``) —
    the exact text block the LLM gets for script+visuals, composed like
    the rest of the pack — followed by the shared ``VIDEO_SCRIPT_DELIVERY``
    rules (plain spoken text, checkable facts) from the linked Claude
    skills. Unknown keys raise ``ValueError``; ``None`` leaves the prompt
    unchanged.
    """
    pack = load_pack()
    platform_key = resolve_platform(platform)
    tone_key = resolve_tone(tone)
    sections = [pack["system"], pack[platform_key], pack[f"tone_{tone_key}"]]
    persona_text = _persona_block(persona, agent_name=agent_name)
    if persona_text:
        sections.append(persona_text)
    if agent_style_text and agent_style_text.strip():
        sections.append(agent_style_text.strip())
    if carousel and "carousel" in pack:
        sections.append(pack["carousel"])
    if video_template:
        from backend.video_pipeline.video_templates import resolve_video_template

        sections.append(resolve_video_template(video_template).prompt_block)
        # Shared delivery rules from the linked Claude skills (see
        # VIDEO_SCRIPT_DELIVERY above and docs/VIDEO-SKILLS.md) — composed
        # for every video template, after that template's own block.
        sections.append(VIDEO_SCRIPT_DELIVERY)
    sections.append(
        "Before you return anything, run the self-check in the core prompt "
        "above: read the draft again against the banned-patterns list for "
        "this pack, rewrite any line that matches an entry on that list in "
        "plain words, and return only the rewritten draft in the JSON shape "
        "asked for."
    )
    return "\n\n".join(sections)


__all__ = [
    "PACK_DIR",
    "PACK_VERSION",
    "DEFAULT_PLATFORM",
    "DEFAULT_TONE",
    "KNOWN_PLATFORMS",
    "KNOWN_TONES",
    "load_pack",
    "pack_versions",
    "banned_patterns",
    "find_banned",
    "scan_text",
    "resolve_platform",
    "resolve_tone",
    "compose_system_prompt",
    "VIDEO_SCRIPT_DELIVERY",
]
