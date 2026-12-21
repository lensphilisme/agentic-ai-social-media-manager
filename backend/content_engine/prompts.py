from __future__ import annotations

from dataclasses import dataclass

from backend.content_engine.models import ContentType, ViralPostSpec


@dataclass(frozen=True)
class AgentStyle:
    name: str
    description: str
    personality: str
    tone: str
    writing_style: str
    instructions: str
    hashtags_strategy: str
    permanent_hashtags: list[str]
    hashtag_bank: list[str]
    hashtags_per_post: int
    engagement_style: str
    guardrails: dict
    caption_language: str = "en"


def _load_pack_system_prompt() -> str:
    """Core system prompt, loaded from the human-voice prompt pack.

    ``backend/prompts/system.md`` is the source of truth; this constant is
    kept only for backward compatibility with callers that still import it.
    The engine itself composes the full system prompt (core + platform
    formula + tone + persona) via ``backend.prompts.loader``.
    """
    try:
        from backend.prompts.loader import load_pack

        return load_pack()["system"]
    except Exception:
        return (
            "You are an expert social media manager writing for Facebook Pages. "
            "Write like a real person who runs a page every day. Return JSON only."
        )


SYSTEM_PROMPT = _load_pack_system_prompt()


def _tone_line(spec: ViralPostSpec) -> str:
    tones = ", ".join(spec.tone) if spec.tone else "engaging"
    return f"Tone: {tones}"


def _agent_style_block(style: AgentStyle) -> str:
    g = style.guardrails or {}
    forbidden = g.get("forbidden_words") or g.get("forbidden") or []
    banned_phrases = g.get("banned_phrases") or g.get("disallowed_phrases") or []
    allow_domains = g.get("allow_domains") or g.get("domain_allowlist") or []
    voice_notes = g.get("voice_notes") or g.get("voice") or ""
    preview_mode = g.get("preview_mode")

    from backend.content_engine.language import language_directive

    return (
        "Agent Profile:\n"
        f"- {language_directive(style.caption_language)}\n"
        f"- Name: {style.name}\n"
        f"- Description: {style.description}\n"
        f"- Personality: {style.personality}\n"
        f"- Tone: {style.tone}\n"
        f"- Writing style: {style.writing_style}\n"
        f"- Instructions (must follow): {style.instructions}\n"
        f"- Hashtags strategy: {style.hashtags_strategy}\n"
        f"- Permanent hashtags: {style.permanent_hashtags}\n"
        f"- Hashtag bank: {style.hashtag_bank}\n"
        f"- Hashtags per post (non-permanent): {style.hashtags_per_post}\n"
        f"- Engagement style: {style.engagement_style}\n"
        f"- Guardrails forbidden_words: {forbidden}\n"
        f"- Guardrails banned_phrases: {banned_phrases}\n"
        f"- Guardrails allow_domains: {allow_domains}\n"
        f"- Guardrails voice_notes: {voice_notes}\n"
        f"- Guardrails preview_mode: {preview_mode}\n"
    )


def build_prompt(content_type: ContentType, spec: ViralPostSpec, style: AgentStyle, *, max_chars: int | None) -> str:
    """
    Prompt templates for Module 3.

    We ask the model to return a JSON object with specific keys for each content type.
    """
    common = (
        f"Task: Write a Facebook post about: {spec.topic}\n"
        f"{_tone_line(spec)}\n"
        "Guidelines:\n"
        "- Write like a human page admin, not a brand brochure.\n"
        "- It's okay to take a stance (agree/disagree), be a little spicy, or be funny when it fits the agent profile.\n"
        "- Don't label sections (no 'Hook:', 'Insight:', 'CTA:' headings). These keys are just for our JSON schema.\n"
        "- Avoid engagement-bait cliches (\"let me know\", \"drop a comment\", \"comment below\", \"thoughts?\").\n"
        "- If you ask a question, make it specific and natural (not generic).\n"
        "- Keep it skimmable: 1-3 short paragraphs.\n"
        # Wave 20 caption/hook quality: the judge gates on exactly
        # these, so the prompt must ask for them (it never did).
        "- First line is the hook: under 80 characters, specific (a "
        "number, a name, a question, or direct address to the reader). "
        "Never open with a greeting or summary ('hey guys', 'hola a "
        "todos', 'bonjou tout moun', 'in this video').\n"
        "- End with exactly ONE call to action (save, share, comment, "
        "or follow \u2014 pick one, never stack two asks).\n"
        "- At most 8 hashtags total, permanent ones included.\n"
        "- Never leave bracketed fill-in slots in the copy; write the "
        "real words.\n"
        + (f"- Max characters (body): {max_chars}\n" if max_chars else "")
        + (("- Include one short, natural question.\n") if spec.include_question else "")
        + "\n"
        + _agent_style_block(style)
        + "\n"
        + "Output notes:\n"
        + "- You may leave hook/insight/call_to_action empty when they would force a fake template.\n"
        + "- If you do use hook/insight/call_to_action, make them plain text fragments (no labels).\n"
    )

    if content_type == "text_post":
        return (
            common
            + "\nReturn JSON with keys: hook, insight, call_to_action, body, hashtags (array of strings)."
        )

    if content_type == "hashtags":
        return common + "\nReturn JSON with keys: hashtags (array of at most 8 strings)."

    if content_type == "caption":
        return common + "\nReturn JSON with keys: caption, hashtags (array of strings)."

    if content_type == "comment_reply":
        # For comment replies we repurpose spec.topic as: "post context + comment text".
        return (
            "Task: Write a reply to a Facebook comment as the page admin.\n"
            f"{_tone_line(spec)}\n"
            "Rules:\n"
            "- Sound like a real person. No stiff or overly polite tone.\n"
            "- Don't use canned openers like \"Great question\".\n"
            "- Keep it short (1-3 sentences). Match the comment's vibe.\n"
            "- If it's a complaint: acknowledge + ask for the specific point + stay calm.\n"
            "- If it's a question: answer directly; ask ONE quick clarifier only if needed.\n"
            "- If it's positive: reply warmly; add a tiny follow-up that feels natural.\n"
            "- Never mention being an AI.\n\n"
            + _agent_style_block(style)
            + "\nContext:\n"
            + spec.topic
            + "\n\nReturn JSON with keys: reply."
        )

    if content_type == "outreach_comment":
        return (
            "Task: Write a comment on someone else's Facebook content (a post, reel, or profile/page).\n"
            f"{_tone_line(spec)}\n"
            "Rules:\n"
            "- Be natural, specific, and non-spammy.\n"
            "- Add value: a thoughtful reaction, a helpful tip, or a genuine question.\n"
            "- Avoid asking for follows/likes or sounding promotional.\n"
            "- Do not mention being an AI.\n\n"
            + _agent_style_block(style)
            + "\nContext:\n"
            + spec.topic
            + "\n\nReturn JSON with keys: comment."
        )

    if content_type == "image_post":
        return (
            common
            + "\nReturn JSON with keys: caption, hashtags (array of strings), image_prompt."
        )

    if content_type == "story_image":
        return (
            common
            + "\nReturn JSON with keys: story_text (short, 1-2 lines, at most 90 characters so it fits the story card), image_prompt (optional)."
        )

    if content_type == "meme_post":
        return (
            common
            + "\nReturn JSON with keys: top_text, bottom_text, image_prompt, caption, hashtags (array of strings)."
        )

    if content_type == "quote_image":
        return (
            common
            + "\nReturn JSON with keys: quote (at most 280 characters so it fits the quote card), attribution (string or null, short name only), image_prompt, caption, hashtags (array of strings)."
        )

    if content_type == "carousel_post":
        return (
            common
            + "\nReturn JSON with keys: title, slides (array of 5-8 objects "
            '{"role":"cover|body|end","heading":"<=8 words","body":"60-140 characters"}; '
            "the cover heading is a 5-10 word hook; the end slide carries "
            "EXACTLY ONE call to action; "
            "EVERY slide including cover and end MUST have a real body of at "
            "least 8 words — a heading alone is not a slide), "
            "cover_image_prompt (string or null), slide_image_prompts (array, optional), caption, hashtags (array)."
        )

    if content_type == "reel_script":
        return (
            common
            + "\nReturn JSON with keys: hook (first beat, under 80 characters, no greeting), beats (array of 5-8 short beats, one idea each), call_to_action, "
            "on_screen_text (array), caption, hashtags (array)."
        )

    # Fallback to text post schema.
    return common + "\nReturn JSON with keys: hook, insight, call_to_action, body, hashtags (array of strings)."
