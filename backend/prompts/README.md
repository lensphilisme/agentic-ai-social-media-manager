# Human-voice prompt pack

Version: **1**. Every file in this directory carries a `<!-- version: 1 -->`
header; the loader reads the pack at runtime, so these files are the source
of truth. Do not hardcode prompt text in Python. To change the voice, edit
a file here and restart the backend. No code change is needed.

## Files

| File | What it is |
| --- | --- |
| `system.md` | Core system prompt: how the voice sounds, how a post is built, and the self-check step. Loaded for every generation. |
| `facebook.md` | Facebook caption formula: hook in the first line, story beats, one question or next step at the end. |
| `x.md` | X formula: one punchy line, at most one follow-up, then stop. |
| `instagram.md` | Instagram formula: hook first, story in short lines, one question or next step. |
| `story.md` | Story formula: one line, 5 to 10 words, no caption underneath. |
| `tone_bold.md` | Tone variant: bold, funny, direct. |
| `tone_warm.md` | Tone variant: warm, story-led. Default tone when no tone matches. |
| `tone_news.md` | Tone variant: news, direct, factual. |
| `banned_patterns.md` | Banned-patterns list, the single source of truth. Each bullet is one backticked pattern plus a one-line why. The loader parses it at runtime. |
| `loader.py` | Loader module: reads the files, resolves tone and platform, composes the system prompt, scans text against the banned list. |
| `README.md` | This index. Not loaded as prompt text. |

## How it is used

`backend/prompts/loader.py` exposes `compose_system_prompt(platform=...,
tone=..., persona=..., agent_name=..., agent_style_text=...)`. The content
engine (`backend/content_engine/engine.py`) calls it for every generation
and passes the result as the system prompt to whichever LLM provider is
configured (OpenAI, Gemini, or Anthropic). The pack is provider-agnostic
plain text; no provider-specific wording lives here.

Tone selection: the engine passes the agent tone plus the per-request tone
words. The loader maps them to `bold`, `warm`, or `news` by keyword, and
falls back to `warm` when nothing matches. Platform selection works the
same way, falling back to `facebook`.

Persona fields (from `docs/PERSONA.md`: username, adjectives, bio, topics,
post examples, style rules for posts) are rendered into the composed prompt
when the agent has a persona set.

## The banned list, and why it is not inlined

The composed system prompt references `banned_patterns.md` by name and
tells the model to re-read its draft against that list before returning.
The list itself is **not** pasted into the prompt, on purpose: pasting it
would put every banned word into the prompt text, and the prompt text must
itself contain none of them. The loader exposes `banned_patterns()` and
`find_banned(text)` so the judge and the tests can scan drafts and prompts
against the same list the model is told to follow.
