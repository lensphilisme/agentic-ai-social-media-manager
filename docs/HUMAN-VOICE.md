# Human Voice: How This System Writes Like a Person

This is the plain-words guide to the human-voice prompt pack in
`backend/prompts/`. The pack files are the source of truth for the words
the model is given. This document explains the rules; if this document and
a pack file ever disagree, the pack file wins.

## The idea in one paragraph

Real people write in a voice you can hear: short sentences mixed with
longer ones, one idea per post, a specific detail instead of a vague claim,
and a first line that earns the read. Language models, left alone, drift
toward a different voice: formal link words, inflated adjectives, stock
openers, and the same neat three-point shape every time. The pack pushes
the model back toward the first voice with three tools: a core system
prompt, a formula for each platform, and a banned-patterns list that the
model must check its draft against before returning it.

Research behind the formulas: public caption guides agree on the same
shape, hook first, one idea, one ending. Facebook cuts captions after
about 125 characters in the feed, so the first line has to work on its
own, and longer captions only work when the story earns them
([socialk.it](https://socialk.it/en/blog/how-to-write-facebook-captions),
[creatori.st](https://creatori.st/how-to-write-facebook-captions-that-drive-engagement-2025-guide)).
The banned tells come from the public anti-AI-writing lists that track
which words and shapes give model text away, including the field guides
at [evalyze-ai/founder-fundraising-outreach](https://github.com/evalyze-ai/founder-fundraising-outreach/blob/HEAD/references/anti-ai-tells.md),
[remove-ai-slop](https://github.com/sahilypatel/remove-ai-slop/blob/HEAD/skills/remove-ai-slop/SKILL.md),
and [openadapt-herald](https://github.com/openadaptai/openadapt-herald/blob/HEAD/herald/prompts/writing_guide.md).
Their shared lesson is that single words matter less than clusters: a
post that stacks formal words, neat threes, and a lecture closer reads as
generated even if no one word convicts it. The pack bans the words and
the shapes.

## The banned tells

The full list lives in `backend/prompts/banned_patterns.md`, one bullet
per pattern with a one-line why. It is the single source of truth. The
loader parses it at runtime, so adding a pattern means adding one bullet
there, not editing Python. The headline entries:

- Underscores used as emphasis (`_word_`). Real people typing on a phone do not do this.
- Fake contrasts: "it's not about X, it's about Y" and "not just X, but Y".
- Stock vocabulary: delve, tapestry, landscape as a metaphor, realm, testament, intricate, vibrant, pivotal, crucial, robust, seamless, leverage, harness, foster, showcase, streamline, empower, transformative, groundbreaking, synergy, paradigm, embark, utilize, facilitate, comprehensive, nuanced, multifaceted, unleash, supercharge.
- Stock openers and closers: "in today's fast-paced world", "in the world of", "let's dive in", "here's the thing", "in a nutshell", "at the end of the day", "in conclusion", "it's important to note", "it's worth noting".
- Hype verbs and slogans: unlock, elevate, game-changer, "take it to the next level", "move the needle", "bridge the gap".
- Formal link words: moreover, furthermore.
- "navigate" as a verb for coping or handling.
- The em dash used as a crutch to join thoughts that should be separate sentences.
- Self labels: "As an AI", "as a language model", and the canned reply opener "great question".

Why they read as AI: almost nobody says these words out loud to a friend,
and models say them all the time, so readers pattern-match on them. The
scanner in the loader is deliberately strict: `landscape` and `navigate`
are flagged in any use, even though a literal landscape photo or a map
direction is not the tell, because the strict rule keeps drafts safe.

### Why the list is not pasted into the prompt

Pasting the list into the system prompt would put every banned word into
the prompt text. The composed prompt must itself contain none of them,
and the tests enforce that. So the system prompt references the list by
name and tells the model to re-read its draft against it, while the
loader exposes the same list (`banned_patterns()`, `find_banned(text)`)
for the judge and the tests to scan drafts with. That is a known trade:
the model is told the list exists and must be followed, but the literal
words are not in its context. The deterministic judge (`backend/orchestrator/judge.py`)
is the backstop that actually catches a banned draft, and it always
applies, in autonomous mode and in approval mode alike.

## Per-platform formulas

| Platform | Formula | Length target | Hashtags | Emoji |
| --- | --- | --- | --- | --- |
| Facebook (`facebook.md`) | Hook in the first line, story beats in short paragraphs, one question or next step at the end | Everyday 80-250 chars; story 300-600 chars | 2-3 at most, at the end | 0-3, sparse |
| X (`x.md`) | One punchy line, at most one follow-up line, then stop | 70-180 chars | 0-2, at the end | 0-1, usually none |
| Instagram (`instagram.md`) | Hook first, story in short lines, one question or next step | Everyday 100-300 chars; story up to 600 | 3-5 at most, at the end | 1-3 |
| Story (`story.md`) | One line, one point, no caption underneath | 5-10 words, 15 words hard ceiling | None | 0-1 |

Hook patterns that work on Facebook: the thing that went against what
you expected, the direct question, the bold claim you can back up, the
specific scene, the open loop. Endings are one specific question tied to
the story ("What would you have done in that spot?"), never two asks and
never a generic "thoughts?".

Hashtag rule everywhere: few, relevant, at the end, never in the middle
of a sentence, never stuffed, never repeated. Emoji rule everywhere:
sparse, like a person typing on a phone, never a row of emojis as
decoration and never an emoji at the start of every line.

## Tone selection

Three tone variants, one file each: `tone_bold.md` (bold, funny, direct),
`tone_warm.md` (warm, story-led), `tone_news.md` (direct, factual). The
tone is selectable per influencer: it comes from the agent tone, the
per-request tone words, and the persona adjectives, in that order of
input, mapped by keyword in the loader (`resolve_tone`). Unknown or
empty tone falls back to `warm`. Platform selection works the same way
(`resolve_platform`), falling back to `facebook`; `twitter` maps to `x`,
and story content always uses the story formula.

Persona fields feed the prompt directly (see `docs/PERSONA.md` for the
schema): username and handle, adjectives, bio lines, niche and topics,
up to five post examples in the influencer's own voice, and style rules
for posts. Post examples are the strongest style signal: five real
examples in the influencer's voice beat a page of adjectives. The
influencer still needs a niche and those examples from the user; until
they exist, the pack falls back to the agent's flat personality and tone
fields.

## How any LLM uses the pack

The pack is provider-agnostic plain text. No provider-specific wording
lives in it. The flow:

1. The content engine (`backend/content_engine/engine.py`,
   `ContentGenerationEngine._generate`) builds the agent style block
   from the agent record, resolves platform and tone, and calls
   `backend/prompts/loader.py::compose_system_prompt(platform=...,
   tone=..., persona=..., agent_name=..., agent_style_text=...)`.
2. The loader reads `backend/prompts/*.md` at runtime, joins the core
   system prompt, the platform formula, the tone variant, the persona
   block, and the agent style block, and appends a self-check reminder.
3. The engine passes that composed text as the `system_prompt` to
   whichever provider is configured, OpenAI, Gemini, or Anthropic, via
   the provider's `generate_json(system_prompt=..., user_prompt=...)`.
   The user prompt is still built by `backend/content_engine/prompts.py::build_prompt`
   (topic, tone line, JSON shape). The old hardcoded `SYSTEM_PROMPT`
   constant in that file now loads from `backend/prompts/system.md` and
   is kept only for backward compatibility; the engine no longer uses it.
4. The model must return JSON only, in the shape the user prompt asks
   for, and must run the self-check in the system prompt first: read the
   draft out loud in its head, re-read it line by line against the
   banned-patterns list, rewrite any matching line in plain words, check
   the first line works on its own, check there is one clear ending, and
   only then return it.
5. The orchestrator judge scores the draft afterwards, and a failing
   draft never publishes. The prompt pack and the judge are separate
   gates: the pack tries to stop the tells at generation time, the judge
   catches what slips through.

To use the pack with a new provider, nothing in the pack changes: the
caller composes the system prompt with the loader and passes it as the
system prompt, exactly as the engine does. To change the voice, edit a
file in `backend/prompts/` and restart the backend. No code change is
needed, and no new platform is enabled by changing a prompt file: the
platform formulas for X, Instagram, and story exist so the pack is ready
when a platform is connected, but Facebook is still the only connected
channel, and Postiz stays a sidecar called over its API.

## Changing the pack

- New banned pattern: add one bullet to `banned_patterns.md` with the
  pattern in backticks and a one-line why. Then check that no other pack
  file contains the new pattern, or the pack-clean test will fail.
- New tone: add `tone_<name>.md` with a `<!-- version: 1 -->` header,
  add the name to `KNOWN_TONES` and the keywords to `_TONE_KEYWORDS` in
  `loader.py`, and add a test.
- New platform: add `<name>.md` with a version header, add the name and
  any aliases to the loader, and add a test. Enabling the platform for
  real is a separate decision, not a prompt change.
- Version: bump the `<!-- version: N -->` header in every file you
  change and the `PACK_VERSION` constant in `loader.py` when the pack as
  a whole changes. The tests assert every file is at version 1 today.
