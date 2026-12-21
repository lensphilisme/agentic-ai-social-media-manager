"""Central skill registry + injection for every AI generation path.

User directive (2026-12-20): all skills must go to any AI connected
plus the gateway; every template generation must always use its skill.

Before this module the wiring was partial and uneven:

- deep video templates: ``prompt_block`` reached the LLM only when a
  caller remembered ``ContentRequest.video_template`` (Studio video
  did; nothing enforced it);
- motion templates: ``load_template_skill_playbooks`` only counted
  characters of the ``motion-design/skills/*/SKILL.md`` playbooks.
  No playbook text ever reached any AI, and the autonomous motion
  script was generated as a generic ``reel_script`` with no template
  skill at all;
- carousel: ``backend/prompts/carousel.md`` existed but
  ``compose_system_prompt(carousel=True)`` had no caller, and the
  manual carousel AI write/rewrite used a bare one-line system prompt;
- quote/story/text/comment paths got the voice pack but no
  family/template skill, and raw ``generate_json`` callers
  (evergreen caption rewrite, hashtag suggestions) got no skill;
- gateway art prompts (colored-pencil / storyboard-film) carried a
  style string but none of their template playbooks, and a direct
  ``POST /gateway/media`` with a template in params injected nothing.

This module is the single registry every path resolves through:

    block = resolve_skill(template_id="zack-d-style")   # or family=...
    prompt = inject_skill(prompt, block)                # idempotent
    require_skill(prompt, block)                        # fail closed

Resolution map (template id / family / content type / purpose -> skill):

- ``video`` templates   -> the template's full ``prompt_block`` from
  ``backend/video_pipeline/video_templates.py`` + the shared
  ``VIDEO_SCRIPT_DELIVERY`` rules;
- ``motion`` templates  -> excerpts of the template's OWN playbooks
  (``TEMPLATE_SKILLS`` in ``motion_design.py``, the user's template
  map) plus the script/hook/caption stages of the shared workflow
  (script-studio, stop-scroll, caption-design) when they are not
  already own skills;
- ``carousel``          -> ``backend/prompts/carousel.md`` in full,
  plus the slide template's spec when a slide id is given;
- ``story``             -> ``backend/prompts/story.md`` in full, plus
  the story template's spec when an id is given;
- ``quote``             -> quote guidance below plus the quote
  template's spec (phase2 bank or legacy renderer) when an id is
  given;
- text / caption / meme / image post / hashtags -> voice + hook
  guidance below (the human-voice pack itself is composed separately
  by ``backend/prompts/loader.py`` and stays in the prompt);
- comment reply / outreach / DM -> engagement reply rubric;
- judge / autorubric    -> the judge rubric (the deterministic judge
  stamps its result with this skill's id/hash/version; the optional
  LLM judge gets the text in its guidelines);
- series / caption A-B / hooks -> series and hook guidance (those
  generators are deterministic today; the skill is what any AI call
  made for them must carry, and ``generate_json(purpose=...)``
  enforces it);
- image                 -> image guidance plus a compact
  visual-design playbook excerpt.

Enforcement: an unknown template id, family, or purpose raises
:class:`SkillInjectionError` (a ``ValueError``) instead of silently
generating ungoverned. ``ContentGenerationEngine`` resolves and
injects before any provider call and before quota is reserved, so
the same skill block reaches Muse gateway, Gemini, Groq, OpenAI,
and Anthropic alike (providers only transport the system prompt).
``gateway.enqueue`` injects for template-bound media/text rows.

Caching: blocks are cached in-process keyed by (template, family,
purpose, compact) with a fingerprint of every source file
(path + mtime_ns + size) and every inline source hash. Editing a
SKILL.md / pack file invalidates the cached block on next resolve;
the block carries ``sha256`` + ``version`` so a prompt can be traced
to the exact skill text that governed it.
"""
from __future__ import annotations

import hashlib
import logging
import re
import threading
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[1]
PROMPTS_DIR = REPO_ROOT / "backend" / "prompts"
MOTION_SKILLS_DIR = REPO_ROOT / "motion-design" / "skills"

#: Marker prefix every injected block carries, e.g.
#: ``[[SKILL:motion:mindsetvibrations@a1b2c3d4e5f6]]``. Underscores in
#: ids are rendered as hyphens so the marker itself never trips the
#: prompt pack's banned-pattern scanner (``_word_`` markup).
MARKER_PREFIX = "[[SKILL:"

# Excerpt budgets (characters). A motion script prompt must stay well
# under the gateway prompt cap (60k) alongside the voice pack, agent
# style, topic, and memory; image prompts stay compact because image
# models weight early tokens and choke on essay-length prompts.
_MOTION_OWN_BUDGET = 2600
_MOTION_SHARED_BUDGET = 1000
_MOTION_TOTAL_BUDGET = 16000
_IMAGE_BUDGET = 1600
_COMPACT_BUDGET = 700


class SkillInjectionError(ValueError):
    """Template generation was asked to run without its skill.

    Subclasses ValueError so existing 400-style handling of unknown
    template keys keeps working.
    """


@dataclass(frozen=True)
class SkillBlock:
    skill_id: str
    family: str
    template_id: str | None
    text: str
    sha256: str
    version: str
    sources: tuple[str, ...] = ()

    @property
    def marker(self) -> str:
        shown = self.skill_id.replace("_", "-")
        return f"{MARKER_PREFIX}{shown}@{self.sha256[:12]}]]"

    def render(self) -> str:
        return (
            f"{self.marker}\n"
            "SKILL (mandatory): the rules below govern this generation. "
            "Follow them over any conflicting habit; if a rule cannot "
            "be followed, still return the requested format and follow "
            "every rule that can be followed.\n"
            f"{self.text.strip()}\n"
            f"[[/SKILL:{self.skill_id.replace('_', '-')}]]"
        )

    def metadata(self) -> dict:
        return {
            "skill_id": self.skill_id,
            "family": self.family,
            "template_id": self.template_id,
            "sha256": self.sha256,
            "version": self.version,
            "sources": list(self.sources),
            "marker": self.marker,
        }


# ---------------------------------------------------------------------------
# Guidance texts for families without a playbook file. Written in plain
# words and kept clear of the prompt pack's banned patterns: the pack
# scanner runs over composed system prompts in tests, and a skill block
# must never be the thing that dirties one.
# ---------------------------------------------------------------------------

_VOICE_HOOK_GUIDANCE = """\
Voice and hook rules for this draft:
- First line earns the read on its own: one specific, checkable fact, number, name, or plain claim. No greeting, no warm-up, no restating the topic as a heading.
- One point per post. Short sentences. Contractions. Say it the way a person who runs a page every day would say it out loud.
- Never invent a fact, quote, price, date, or person. If a detail is not known, leave it out.
- End with one clear next step at most: one specific question, one thing to try, or one choice. Never two asks.
- Hashtags only when asked for, few and specific to the topic, never a spam row.
- Read the draft back before returning it. Cut any line that sounds like a brochure, a lecture, or a helper bot."""

_QUOTE_GUIDANCE = """\
Quote template rules:
- The quote is the whole post. One line a reader can screenshot and send to a friend: plain words, one clear point, no lecture voice.
- Keep it short enough to read at thumbnail size on a phone. Two short lines at most; if it needs a paragraph, it is not a quote yet.
- Attribution only when the words are really that person's. Never put a made-up quote under a real name.
- The caption adds one new thing the quote does not say: a short story, a number, or one specific question. It never repeats the quote word for word.
- The image prompt (when asked for) describes a background or scene only. The quote text is set by the template renderer, never drawn by an image model, so the prompt must ask for no text, no letters, no watermark."""

# Wave 54: structured quote-family templates carried only the generic
# quote rules, so the AI was never told the shape the renderer parses
# (stat number+label, binary X-or-Y, question options) and autonomous
# cards fell back to This/That / giant-sentence rendering. These
# per-template shape rules are appended after the quote guidance.
_TEMPLATE_STRUCTURE_GUIDANCE = {
    "stat_card": """\
Stat card shape (this template is not a quote):
- Lead with one real number, then a label of at most nine words, then one short support sentence. Example shape: "87% of people quit in week one. The other 13% just made it smaller."
- The number is the hero and must be true and checkable; never invent a statistic to fill the card. No number, no stat card copy.""",
    "question_card": """\
Question card shape (this template is not a quote):
- Line one is the question. Then 2 to 4 answer options, one per line, each short enough to read in one glance.
- Options must be real, distinct choices a reader would actually pick between, never filler like "Option one".""",
    "question_binary": """\
This-or-that shape (this template is not a quote):
- Write exactly one choice as "X or Y?" with both sides named in the copy itself, each side at most sixteen words. Example shape: "Building quietly for six months or posting every day in public?"
- Never write a statement and hope the sides appear; unnamed sides render as generic This/That.""",
    "news_headline": """\
News headline shape (this template is not a quote):
- One headline sentence, specific and checkable, no attribution line and no second thought. If it needs a paragraph, it is not a headline yet.""",
    "x_post": """\
X post shape (this template is not a quote card):
- Write it like a real post from the account: one point, plain spoken words, short lines. No attribution, no quotation marks around the whole post.""",
    "x_post_light": """\
X post shape (this template is not a quote card):
- Write it like a real post from the account: one point, plain spoken words, short lines. No attribution, no quotation marks around the whole post.""",
    "x_post_square": """\
X post shape (this template is not a quote card):
- Write it like a real post from the account: one point, plain spoken words, short lines. No attribution, no quotation marks around the whole post.""",
}

_TEXT_GUIDANCE = """\
Text post rules:
- Hook first, point early, payoff in plain words, one ask at the end at most.
- Paragraphs of one to three short sentences, blank lines between them, so it reads fast on a phone.
- Take a stance when the topic allows it. A post with no point of view reads as filler."""

_CAPTION_GUIDANCE = """\
Caption rules:
- First line hooks and stands alone before the fold: the payoff or the sharpest fact, not a label for the media.
- Add what the media cannot say. Never describe the image or repeat on-screen words.
- One ask at most, specific and easy to answer. Hashtags few, specific, at the end."""

_MEME_GUIDANCE = """\
Meme rules:
- Top text sets up, bottom text lands it. Each line short enough to read in one glance.
- The joke must be about the topic, not a stock caption pasted on any image.
- The image prompt describes the scene only, with no text or letters in the image; the template sets the words."""

_IMAGE_POST_GUIDANCE = """\
Image post rules:
- The caption carries the point; the image prompt describes one clear scene that proves or sharpens it.
- Image prompt: one subject, one setting, plain composition words, no text, no letters, no watermark in the image."""

_HASHTAG_GUIDANCE = """\
Hashtag and search phrase rules:
- Specific beats big: tags a real viewer of this niche would search or follow, never generic spam tags.
- Never claim a tag is trending and never invent view counts or numbers.
- Search phrases are words a viewer would type, in their words, not marketing words."""

_ENGAGEMENT_GUIDANCE = """\
Reply rules (comment, outreach, and DM replies):
- Sound like the person who runs the page, not a support desk. Short: one to three sentences, matched to the other person's energy.
- No canned openers, no stiff politeness, never say or hint that an AI wrote it.
- Question: answer it directly; ask one quick clarifier only when the answer truly needs it.
- Complaint: name the specific point back, stay calm, say what happens next in plain words.
- Praise: reply warmly and add one small true detail or follow-up, not a copy-paste thanks.
- Never promise a price, date, refund, or result that was not given to you. Never ask for personal data in public; move that to DM only when the page's own rules say so.
- Outreach on someone else's post: be specific about their content, add value or a real question, never pitch, never ask for follows."""

_JUDGE_GUIDANCE = """\
Judge rubric (score the draft, never rewrite it):
- Hook: the first line is short, specific, and earns the read alone. A greeting, a topic restatement, or a vague promise fails the hook.
- Clarity: one point, plain words, no repeated paragraph or line, no placeholder text.
- On topic and specific: real names, numbers, or details from the topic; generic filler that fits any topic scores low.
- Voice: reads like a person who runs a page. Stock AI phrasing, brochure voice, or two or more banned-pattern tells fail the voice check.
- Ask discipline: at most one clear ask; engagement bait and stacked asks fail.
- Format fit: length and shape match the format (carousel slides carry real bodies, story is one line, quote fits a thumbnail, script beats are speakable).
- Hard fails always win: placeholders, invented facts, forbidden words, missing slide bodies, caption-only video. A high average never clears a hard fail."""

_SERIES_GUIDANCE = """\
Series rules:
- Each part stands alone for a reader who missed the earlier parts: name the series, the part number, and the one point of this part in the first lines.
- One step or one idea per part, in order, with a payoff inside the part itself. Never save all value for the last part.
- End each part with what the next part covers, in one plain line, plus at most one ask.
- Keep names, numbers, and terms the same across parts so the set reads as one work."""

_CAPTION_AB_GUIDANCE = """\
Caption variant rules:
- Every variant keeps the same facts, links, and meaning as the original. Change the hook, the order, or the ask, never the claims.
- Variants must differ in a real way a reader would notice: a sharper first line, a number moved up front, a shorter cut, one specific question.
- Keep hashtags from the original unless the variant is plainly about trimming them."""

_HOOK_GUIDANCE = """\
Hook rules:
- Five to ten words for a cover or first line when the format is visual; one short sentence for a text post.
- Use one proven shape with real specifics from the topic: numbered promise, contrarian claim, a question the reader cannot answer yet, a save-this promise, or a stop-doing-this warning.
- Name the reader or the payoff, with a number when the post is a list. Count the words before returning it."""

_IMAGE_GUIDANCE = """\
Image generation rules:
- One clear subject, one setting, composition a viewer reads in one glance at phone size.
- No text, no letters, no numbers, no watermark, no logo in the image unless the brief plainly asks for a real product shot. Words belong to the template renderer and captions, which stay sharp and spelled right.
- Leave calm empty space where the template or caption will sit when the brief names a layout.
- Match the template's palette and mood words when given; do not add extra people, props, or scenes the brief did not ask for."""

_REEL_GUIDANCE = """\
Short video script rules:
- Hook in the first spoken line: a specific claim, number, or question that pays off inside the video.
- Beats are speakable lines, one idea each, short enough to say in one breath. Plain spoken text only: no markup, no stage directions, no emoji, no links.
- A payoff every few seconds; no dead stretch where nothing new is said or shown.
- Every number, name, and date specific and checkable. Never invent a statistic or a source.
- End with one ask at most, said plainly."""

_FAMILY_GUIDANCE: dict[str, str] = {
    "text": _TEXT_GUIDANCE,
    "caption": _CAPTION_GUIDANCE,
    "meme": _MEME_GUIDANCE,
    "image_post": _IMAGE_POST_GUIDANCE,
    "hashtags": _HASHTAG_GUIDANCE,
    "quote": _QUOTE_GUIDANCE,
    "engagement": _ENGAGEMENT_GUIDANCE,
    "judge": _JUDGE_GUIDANCE,
    "series": _SERIES_GUIDANCE,
    "caption_ab": _CAPTION_AB_GUIDANCE,
    "hooks": _HOOK_GUIDANCE,
    "image": _IMAGE_GUIDANCE,
    "video": _REEL_GUIDANCE,
    "general": _TEXT_GUIDANCE,
}

_CONTENT_TYPE_FAMILY = {
    "text_post": "text",
    "image_post": "image_post",
    "meme_post": "meme",
    "quote_image": "quote",
    "carousel_post": "carousel",
    "story_image": "story",
    "reel_script": "video",
    "hashtags": "hashtags",
    "caption": "caption",
    "comment_reply": "engagement",
    "outreach_comment": "engagement",
}

_PURPOSE_FAMILY = {
    "general": "general",
    "text": "text",
    "caption": "caption",
    "caption_rewrite": "caption",
    "caption_ab": "caption_ab",
    "hashtags": "hashtags",
    "seo": "hashtags",
    "quote": "quote",
    "carousel": "carousel",
    "story": "story",
    "video": "video",
    "reel_script": "video",
    "motion": "motion",
    "image": "image",
    "comment_reply": "engagement",
    "outreach_comment": "engagement",
    "dm_reply": "engagement",
    "engagement": "engagement",
    "judge": "judge",
    "series": "series",
    "hooks": "hooks",
}

_KNOWN_FAMILIES = frozenset(
    set(_FAMILY_GUIDANCE) | {"carousel", "story", "motion"}
)

#: Purposes that name a skill (vs. cache/label purposes such as
#: "video_scene_visual" or "hashtag_suggestions", which do not).
SKILL_PURPOSES = frozenset(_PURPOSE_FAMILY)
SKILL_FAMILIES = _KNOWN_FAMILIES

# Shared-workflow stages that govern the SCRIPT an AI writes for a
# motion template. The other stages (animation, grading, audio,
# verification) govern the local render, which already loads the full
# playbooks via load_template_skill_playbooks; sending all 18 to the
# script writer would bury the template's own rules.
_MOTION_SCRIPT_STAGES = ("script-studio", "stop-scroll", "caption-design")


# ---------------------------------------------------------------------------
# Excerpts
# ---------------------------------------------------------------------------

_EXCERPT_KEYWORDS = (
    "script", "hook", "caption", "beat", "rule", "must", "never",
    "always", "text", "visual", "scene", "timing", "second", "word",
    "voice", "story", "shot", "frame", "layout", "type", "read",
)


def excerpt_markdown(text: str, *, budget: int) -> str:
    """Relevant excerpt of a playbook: intro plus the sections whose
    headings/body speak to generation (script, hook, caption, rules),
    in original order, within ``budget`` characters."""
    cleaned = re.sub(r"^---\n.*?\n---\n", "", text or "", flags=re.S)
    cleaned = cleaned.replace("—", "-").replace("–", "-")
    if len(cleaned) <= budget:
        return cleaned.strip()
    parts = re.split(r"(?m)^(#{1,3} .*)$", cleaned)
    # parts: [intro, heading, body, heading, body, ...]
    intro = parts[0].strip()
    sections: list[tuple[int, str]] = []
    for i in range(1, len(parts) - 1, 2):
        heading, body = parts[i].strip(), parts[i + 1].strip()
        if not body:
            continue
        hay = (heading + " " + body[:400]).lower()
        score = sum(hay.count(kw) for kw in _EXCERPT_KEYWORDS)
        if heading.startswith("# "):
            score += 5
        sections.append((score, f"{heading}\n{body}"))
    ranked = sorted(range(len(sections)), key=lambda i: -sections[i][0])
    chosen: set[int] = set()
    used = len(intro)
    for idx in ranked:
        size = len(sections[idx][1]) + 2
        if used + size > budget and chosen:
            continue
        chosen.add(idx)
        used += size
        if used >= budget:
            break
    out = [intro] if intro else []
    out += [sections[i][1] for i in sorted(chosen)]
    result = "\n\n".join(out).strip()
    if len(result) > budget:
        cut = result[:budget]
        result = cut[: cut.rfind("\n")].rstrip() if "\n" in cut else cut
    return result


def _read_excerpt(path: Path, *, budget: int) -> str:
    return excerpt_markdown(
        path.read_text(encoding="utf-8", errors="replace"), budget=budget
    )


# ---------------------------------------------------------------------------
# Template identification
# ---------------------------------------------------------------------------

def _base_template_id(template_id: str) -> str:
    tid = str(template_id or "").strip()
    if tid.startswith("user_style:") and tid.count(":") >= 2:
        return tid.split(":", 2)[2]
    return tid


def template_families_of(template_id: str) -> tuple[str, ...]:
    """Every family a template id can belong to, primary first.

    Most ids are unambiguous. Two are not, by design of the catalog:
    ``twitter_dark``/``twitter_light`` are both legacy quote cards and
    legacy story styles, so the caller's family/content type decides.
    Carousel slide ids are phase2 ``quote_image`` form but belong to
    the carousel family in the picker catalog, and carousel wins.
    """
    tid = _base_template_id(template_id)
    if not tid:
        return ()
    families: list[str] = []

    def add(fam: str | None) -> None:
        if fam and fam not in families:
            families.append(fam)

    try:
        from backend.template_catalog import CAROUSEL_IDS

        if tid in CAROUSEL_IDS:
            add("carousel")
    except Exception:
        pass
    try:
        from backend.video_pipeline.video_templates import VIDEO_TEMPLATES

        if tid in VIDEO_TEMPLATES:
            add("video")
    except Exception:
        pass
    try:
        from backend.video_pipeline.motion_design import TEMPLATE_SKILLS

        if tid in TEMPLATE_SKILLS:
            add("motion")
    except Exception:
        pass
    try:
        from backend.media_engine.providers.phase2_templates import TEMPLATES

        spec = TEMPLATES.get(tid)
        if spec:
            add({
                "quote_image": "quote",
                "carousel": "carousel",
                "story": "story",
            }.get(str(spec.get("form") or "")))
    except Exception:
        pass
    try:
        from backend.template_catalog import LEGACY_STORY_LABELS
        from backend.media_engine.quote_templates import QUOTE_TEMPLATES

        if tid in QUOTE_TEMPLATES:
            add("quote")
        if tid in LEGACY_STORY_LABELS:
            add("story")
    except Exception:
        pass
    try:
        from backend.series_planner import SERIES_TEMPLATES

        if tid in {t["id"] for t in SERIES_TEMPLATES}:
            add("series")
    except Exception:
        pass
    # Carousel slide ids: catalog family beats the phase2 form.
    if families[:1] == ["carousel"] and "quote" in families:
        families.remove("quote")
    return tuple(families)


def template_family_of(template_id: str) -> str | None:
    """Primary family for one template id, else None."""
    families = template_families_of(template_id)
    return families[0] if families else None


def _template_spec_text(template_id: str, family: str) -> tuple[str, tuple[str, ...]]:
    """Template-specific spec lines (name, form, size, description)."""
    tid = _base_template_id(template_id)
    lines = [f"Template: {tid.replace('_', '-')} (family: {family})."]
    sources: list[str] = []
    try:
        from backend.media_engine.providers.phase2_templates import TEMPLATES

        spec = TEMPLATES.get(tid)
        if spec:
            sources.append("backend/media_engine/providers/phase2_templates.py")
            if spec.get("name"):
                lines.append(f"Template name: {spec['name']}.")
            if spec.get("description"):
                desc = str(spec["description"]).replace("—", "-")
                lines.append(f"Template look: {desc}")
            if spec.get("size"):
                lines.append(
                    f"Canvas: {spec['size'][0]}x{spec['size'][1]}. "
                    "Write copy that fits that canvas at phone size."
                )
            if spec.get("spec_ref"):
                lines.append(f"Design spec reference: {spec['spec_ref']}.")
            return "\n".join(lines), tuple(sources)
    except Exception:
        pass
    try:
        from backend.template_catalog import LEGACY_QUOTE_LABELS, LEGACY_STORY_LABELS

        label = LEGACY_QUOTE_LABELS.get(tid) or LEGACY_STORY_LABELS.get(tid)
        if label:
            lines.append(f"Template look: {label}.")
            sources.append("backend/template_catalog.py")
    except Exception:
        pass
    return "\n".join(lines), tuple(sources)


# ---------------------------------------------------------------------------
# Registry (cached, mtime/hash invalidated)
# ---------------------------------------------------------------------------

_CACHE: dict[tuple, tuple[str, SkillBlock]] = {}
_CACHE_LOCK = threading.Lock()
_CACHE_STATS = {"hits": 0, "misses": 0}


def clear_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()
        _CACHE_STATS.update(hits=0, misses=0)


def cache_info() -> dict:
    with _CACHE_LOCK:
        return {"entries": len(_CACHE), **_CACHE_STATS}


def _fingerprint(files: list[Path], inline: list[str]) -> str:
    h = hashlib.sha256()
    for path in files:
        try:
            st = path.stat()
            h.update(f"{path}:{st.st_mtime_ns}:{st.st_size}\n".encode())
        except OSError:
            h.update(f"{path}:missing\n".encode())
    for text in inline:
        h.update(hashlib.sha256(text.encode()).digest())
    return h.hexdigest()


def _motion_plan(template_id: str, *, compact: bool):
    """(files, inline, build) for a motion template skill."""
    from backend.video_pipeline.motion_design import (
        MUSIC_OFF_TEMPLATES,
        TEMPLATE_SKILLS,
    )

    own = [e["skill"] for e in TEMPLATE_SKILLS[template_id]]
    # Compact = gateway-art image prompt: the template's OWN
    # playbooks govern the art; shared script stages (hook/caption
    # writing) would only dilute an image prompt, so they are omitted.
    shared = [] if compact else [
        s for s in _MOTION_SCRIPT_STAGES if s not in own]
    own_files = [MOTION_SKILLS_DIR / s / "SKILL.md" for s in own]
    shared_files = [MOTION_SKILLS_DIR / s / "SKILL.md" for s in shared]
    roles = {e["skill"]: e.get("role", "") for e in TEMPLATE_SKILLS[template_id]}
    notes = [
        f"Motion template: {template_id}. Write the script FOR this "
        "template: its beats, captions, and visual grammar below are "
        "the format, not background reading.",
        "Beats are the spoken/on-screen lines in order, one idea per "
        "beat, short enough for karaoke captions. The hook is beat "
        "one's job: specific, no warm-up.",
    ]
    if template_id in MUSIC_OFF_TEMPLATES:
        notes.append(
            "Music is OFF for this template by the owner's rule. Do "
            "not write lyrics, a music bed, or beat-grid timing into "
            "the script."
        )
    if template_id in {"colored-pencil", "storyboard-film"}:
        notes.append(
            "Art is generated per beat with no text in the image. "
            "Write beats as one clear drawable moment each."
        )
    if template_id in {"product-video", "raw_footage_topic_video"}:
        notes.append(
            "This template renders only from the owner's real "
            "uploaded media. Never write beats that ask AI art to "
            "stand in for the product or the footage."
        )

    def build() -> tuple[str, tuple[str, ...]]:
        own_budget = 500 if compact else _MOTION_OWN_BUDGET
        shared_budget = 400 if compact else _MOTION_SHARED_BUDGET
        sections = ["\n".join(notes)]
        sources: list[str] = []
        total = len(sections[0])
        for skill, path in zip(own, own_files):
            if not path.is_file():
                raise SkillInjectionError(
                    f"Motion skill {skill!r} for template "
                    f"{template_id!r} is missing: {path}. Refusing to "
                    "generate without the template skill."
                )
            excerpt = _read_excerpt(path, budget=own_budget)
            role = roles.get(skill, "")
            header = f"Playbook: {skill}" + (f" ({role})" if role else "")
            sections.append(f"{header}\n{excerpt}")
            sources.append(f"motion-design/skills/{skill}/SKILL.md")
            total += len(excerpt)
        for skill, path in zip(shared, shared_files):
            if total >= (_COMPACT_BUDGET * 3 if compact else _MOTION_TOTAL_BUDGET):
                break
            if not path.is_file():
                raise SkillInjectionError(
                    f"Shared motion skill {skill!r} is missing: {path}. "
                    "Refusing to generate without the template skill."
                )
            excerpt = _read_excerpt(path, budget=shared_budget)
            sections.append(f"Playbook: {skill} (shared script stage)\n{excerpt}")
            sources.append(f"motion-design/skills/{skill}/SKILL.md")
            total += len(excerpt)
        return "\n\n".join(sections), tuple(sources)

    return own_files + shared_files, notes, build


def _plan(*, template_id, family, purpose, compact):
    """Return (skill_id, family, files, inline, build)."""
    if family == "video" and template_id:
        from backend.prompts.loader import VIDEO_SCRIPT_DELIVERY
        from backend.video_pipeline.video_templates import resolve_video_template

        tpl = resolve_video_template(template_id)  # unknown raises
        inline = [tpl.prompt_block, VIDEO_SCRIPT_DELIVERY]

        def build_video():
            return (
                tpl.prompt_block.strip() + "\n\n" + VIDEO_SCRIPT_DELIVERY,
                ("backend/video_pipeline/video_templates.py",
                 "backend/prompts/loader.py:VIDEO_SCRIPT_DELIVERY"),
            )

        return f"video:{template_id}", family, [], inline, build_video

    if family == "motion":
        if not template_id:
            raise SkillInjectionError(
                "Motion generation needs a template id: every motion "
                "template has its own playbooks and there is no "
                "generic motion skill to fall back to."
            )
        files, inline, build = _motion_plan(template_id, compact=compact)
        return f"motion:{template_id}", family, files, inline, build

    if family == "carousel":
        path = PROMPTS_DIR / "carousel.md"
        spec_text, spec_sources = (
            _template_spec_text(template_id, family) if template_id else ("", ())
        )

        def build_carousel():
            if not path.is_file():
                raise SkillInjectionError(
                    f"Carousel skill file missing: {path}. Refusing "
                    "to generate a carousel without its skill."
                )
            text = path.read_text(encoding="utf-8").strip()
            text = re.sub(r"^<!--.*?-->\s*", "", text)
            if spec_text:
                text = spec_text + "\n\n" + text
            return text, ("backend/prompts/carousel.md",) + spec_sources

        skill_id = f"carousel:{template_id}" if template_id else "carousel"
        return skill_id, family, [path], [spec_text], build_carousel

    if family == "story":
        path = PROMPTS_DIR / "story.md"
        spec_text, spec_sources = (
            _template_spec_text(template_id, family) if template_id else ("", ())
        )

        def build_story():
            if not path.is_file():
                raise SkillInjectionError(
                    f"Story skill file missing: {path}. Refusing to "
                    "generate a story without its skill."
                )
            text = path.read_text(encoding="utf-8").strip()
            text = re.sub(r"^<!--.*?-->\s*", "", text)
            if spec_text:
                text = spec_text + "\n\n" + text
            return text, ("backend/prompts/story.md",) + spec_sources

        skill_id = f"story:{template_id}" if template_id else "story"
        return skill_id, family, [path], [spec_text], build_story

    if family == "image":
        path = MOTION_SKILLS_DIR / "visual-design" / "SKILL.md"
        spec_text, spec_sources = (
            _template_spec_text(template_id, family) if template_id else ("", ())
        )

        def build_image():
            sections = [_IMAGE_GUIDANCE]
            sources = ["backend/skill_injection.py:image"]
            if spec_text:
                sections.insert(0, spec_text)
                sources.extend(spec_sources)
            if path.is_file():
                sections.append(
                    "Playbook: visual-design (excerpt)\n"
                    + _read_excerpt(path, budget=_COMPACT_BUDGET if compact else _IMAGE_BUDGET)
                )
                sources.append("motion-design/skills/visual-design/SKILL.md")
            return "\n\n".join(sections), tuple(sources)

        skill_id = f"image:{template_id}" if template_id else "image"
        return skill_id, family, [path], [spec_text, _IMAGE_GUIDANCE], build_image

    guidance = _FAMILY_GUIDANCE.get(family)
    if guidance is None:
        raise SkillInjectionError(
            f"No skill registered for family {family!r}. Known: "
            + ", ".join(sorted(_KNOWN_FAMILIES))
        )
    spec_text, spec_sources = (
        _template_spec_text(template_id, family) if template_id else ("", ())
    )
    parts = []
    if spec_text:
        parts.append(spec_text)
    if family in {"text", "caption", "quote", "meme", "image_post", "general"}:
        parts.append(_VOICE_HOOK_GUIDANCE)
    parts.append(guidance)
    structure = _TEMPLATE_STRUCTURE_GUIDANCE.get(
        _base_template_id(template_id) if template_id else "")
    if structure:
        parts.append(structure)
    if family == "video":
        from backend.prompts.loader import VIDEO_SCRIPT_DELIVERY

        parts.append(VIDEO_SCRIPT_DELIVERY.replace("—", "-"))
    inline = list(parts)

    def build_guidance():
        return "\n\n".join(parts), (f"backend/skill_injection.py:{family}",) + spec_sources

    skill_id = f"{family}:{template_id}" if template_id else family
    if purpose and purpose not in {family, "general"} and not template_id:
        skill_id = f"{family}:{purpose}"
    return skill_id, family, [], inline, build_guidance


def resolve_skill(
    *,
    template_id: str | None = None,
    family: str | None = None,
    content_type: str | None = None,
    purpose: str | None = None,
    compact: bool = False,
) -> SkillBlock:
    """Resolve the skill block governing one generation.

    Exactly one of template/family/content_type/purpose normally
    identifies the work; when several are given they must agree.
    Unknown template ids, families, and purposes raise
    :class:`SkillInjectionError` — generation never proceeds
    ungoverned by accident.
    """
    tid = _base_template_id(template_id) if template_id else None
    fam = (family or "").strip().lower() or None
    explicit_family = fam is not None
    pur = (purpose or "").strip().lower() or None

    if fam is None and content_type:
        fam = _CONTENT_TYPE_FAMILY.get(str(content_type).strip().lower())
        if fam is None:
            raise SkillInjectionError(
                f"No skill registered for content type {content_type!r}."
            )
    if tid:
        tid_families = template_families_of(tid)
        tid_family = tid_families[0] if tid_families else None
        if tid_family is None:
            raise SkillInjectionError(
                f"Unknown template {template_id!r}: no skill is "
                "registered for it, so template generation without "
                "its skill is refused. Known families: "
                + ", ".join(sorted(_KNOWN_FAMILIES))
            )
        if explicit_family and fam not in tid_families:
            raise SkillInjectionError(
                f"Template {tid!r} is family {tid_family!r}, not "
                f"{fam!r}: refusing to inject the wrong skill."
            )
        # A content_type-derived family is only the format (a motion
        # script is still a reel_script); the template's own family
        # wins when the two differ.
        fam = fam if fam in tid_families else tid_family
    if fam is None and pur:
        fam = _PURPOSE_FAMILY.get(pur)
        if fam is None:
            raise SkillInjectionError(
                f"No skill registered for purpose {purpose!r}. Known: "
                + ", ".join(sorted(_PURPOSE_FAMILY))
            )
    if fam is None:
        fam = "general"
    if fam not in _KNOWN_FAMILIES:
        raise SkillInjectionError(
            f"No skill registered for family {fam!r}. Known: "
            + ", ".join(sorted(_KNOWN_FAMILIES))
        )
    if (pur and pur != "general" and pur in _PURPOSE_FAMILY
            and _PURPOSE_FAMILY[pur] != fam and not tid):
        # Purpose refines within its family; a conflicting purpose is
        # a caller bug and must not silently swap skills.
        raise SkillInjectionError(
            f"Purpose {pur!r} belongs to family "
            f"{_PURPOSE_FAMILY[pur]!r}, not {fam!r}."
        )

    skill_id, fam, files, inline, build = _plan(
        template_id=tid, family=fam, purpose=pur, compact=compact
    )
    fingerprint = _fingerprint(files, inline)
    key = (skill_id, compact)
    with _CACHE_LOCK:
        cached = _CACHE.get(key)
        if cached and cached[0] == fingerprint:
            _CACHE_STATS["hits"] += 1
            return cached[1]
        _CACHE_STATS["misses"] += 1
    text, sources = build()
    if not text.strip():
        raise SkillInjectionError(
            f"Skill {skill_id!r} resolved to empty text; refusing to "
            "generate without its skill."
        )
    digest = hashlib.sha256(text.encode()).hexdigest()
    file_version = 0
    for path in files:
        try:
            head = path.read_text(encoding="utf-8", errors="replace")[:200]
        except OSError:
            continue
        match = re.search(r"<!--\s*version:\s*(\d+)\s*-->", head)
        if match:
            file_version = max(file_version, int(match.group(1)))
    block = SkillBlock(
        skill_id=skill_id,
        family=fam,
        template_id=tid,
        text=text,
        sha256=digest,
        version=f"{file_version or 1}.{digest[:8]}",
        sources=sources,
    )
    with _CACHE_LOCK:
        _CACHE[key] = (fingerprint, block)
    return block


# ---------------------------------------------------------------------------
# Injection + enforcement
# ---------------------------------------------------------------------------

def has_skill(prompt: str, block: SkillBlock) -> bool:
    return block.marker in (prompt or "")


def inject_skill(prompt: str, block: SkillBlock) -> str:
    """Append the skill block to a prompt; idempotent by marker."""
    prompt = prompt or ""
    if has_skill(prompt, block):
        return prompt
    return (prompt.rstrip() + "\n\n" + block.render() + "\n") if prompt.strip() \
        else block.render() + "\n"


def require_skill(prompt: str, block: SkillBlock) -> str:
    """Fail closed when a prompt about to reach a provider/gateway
    does not carry its skill marker."""
    if not has_skill(prompt, block):
        raise SkillInjectionError(
            f"Prompt for skill {block.skill_id!r} does not carry its "
            f"skill marker {block.marker}; refusing to send "
            "template generation to an AI without its skill."
        )
    return prompt


def inject_into_prompt(
    prompt: str,
    *,
    template_id: str | None = None,
    family: str | None = None,
    content_type: str | None = None,
    purpose: str | None = None,
    compact: bool = False,
) -> tuple[str, SkillBlock]:
    block = resolve_skill(
        template_id=template_id, family=family,
        content_type=content_type, purpose=purpose, compact=compact,
    )
    return require_skill(inject_skill(prompt, block), block), block


__all__ = [
    "MARKER_PREFIX",
    "SkillBlock",
    "SkillInjectionError",
    "cache_info",
    "clear_cache",
    "excerpt_markdown",
    "has_skill",
    "inject_into_prompt",
    "inject_skill",
    "require_skill",
    "resolve_skill",
    "SKILL_FAMILIES",
    "SKILL_PURPOSES",
    "template_families_of",
    "template_family_of",
]
