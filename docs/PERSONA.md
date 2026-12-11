# Influencer Persona — model: ElizaOS character file (reference only)

ElizaOS itself is **reference only** — we do NOT adopt its monorepo, runtime,
or plugins. What we borrow is its character-file schema, because it is the
best-tested shape for "who the influencer is" in an autonomous agent. Our
own persona lives in the `Agent` model / agent settings; this document is the
shape it should grow toward.

Source (read 2026-11-29, from the cloned repo, MIT):
- `vendor/eliza/packages/core/src/character.vibe` — `CharacterInput`
- `vendor/eliza/packages/core/src/types/agent.vibe` — `Character`,
  `CharacterSettings`
- `vendor/eliza/packages/core/src/character-schema.vibe` — `characterSchema`
  (Zod, `.strict()`), `validateCharacter()`

Notes from the schema (this vendored Eliza is a spec-driven fork — sources
are `.vibe` files, and there is **no example character JSON in the tree**):
- The Zod schema is `.strict()` — unknown top-level fields are rejected, and
  `name` is **required** even though the `Character` interface marks it optional.
- `knowledge` is a legacy alias — it is folded into `documents` and stripped
  by the schema transform; use `documents` for new personas.
- The Zod `settingsSchema` is stricter than the `CharacterSettings` interface
  (the interface adds `useMultiStep`, `maxMultistepIterations`,
  `enableRelationships`, `enableTrajectories`, `ENABLE_AUTONOMY`, etc. that the
  schema does not enforce) — the schema is the gate, the interface alone is
  not sufficient. `maxReplyTokens` is declared `z.never()` (effectively forbidden).
- `messageExamples` are `{examples: [{name, content: {text}}]}` groups; bare
  arrays are auto-wrapped. `name` in an example may use a `{{name1}}` placeholder.

## Character fields (ElizaOS `CharacterInput`)

| Field | Type | What it means for our influencer |
|---|---|---|
| `id` | string | Stable persona id |
| `name` | string | Display name of the influencer |
| `username` | string | Handle, e.g. `@handle` |
| `system` | string | System prompt — the core identity instruction |
| `bio` | string \| string[] | Short biography lines; the "about" of the influencer |
| `lore` | string[] | Backstory facts the agent may draw on (older Eliza field; still used in character JSONs) |
| `topics` | string[] | Subjects the influencer talks about — **this is the niche** |
| `adjectives` | string[] | Personality adjectives, e.g. `witty`, `warm`, `direct` |
| `messageExamples` | MessageExampleGroup[] | Few-shot chat examples: `{user, content}` pairs |
| `postExamples` | string[] | Example posts in the influencer's voice — the strongest style signal |
| `style` | `{all?, chat?, post?}` | Style rules, split by surface: `all` (everywhere), `chat` (replies), `post` (feed posts) |
| `knowledge` | (path \| directory)[] | Files/dirs of source material the influencer knows |
| `documents` | (path \| directory)[] | Reference documents |
| `plugins` | string[] | Capability plugins (Eliza-side; ours are the integrations in `backend/integrations/`) |
| `settings` | CharacterSettings | Runtime tuning (below) |
| `secrets` | Record<string, string> | Per-persona secrets — **never commit; use env/secret store** |
| `templates` | Record<string, TemplateType> | Prompt-template overrides |
| `advancedPlanning` / `advancedMemory` | boolean | Eliza flags; our equivalents are the LangGraph orchestrator + MemorySaver |

## `CharacterSettings` (runtime tuning)

- `shouldRespondModel` — model used for the reply/no-reply decision
- `useMultiStep`, `maxMultistepIterations` — multi-step planning
- `defaultTemperature`, `defaultFrequencyPenalty`, `defaultPresencePenalty`
- `alwaysRespondChannels` / `alwaysRespondSources` — where the agent always engages
- `enableRelationships`, `enableTrajectories` — memory/relationship features
- `ENABLE_AUTONOMY` — Eliza's autonomy flag; **our equivalent is the admin
  toggle `require_human_approval` (default OFF = autonomous) plus the judge
  gate, which always applies**

## How this maps to our system today

| Persona piece | Where it lives now |
|---|---|
| Name / handle | `Agent` model (display name), asked in a popup before playing/selecting rules in Domino; here, per-agent settings |
| Niche (`topics`) | Agent `topics` / topic rows — **still needs the user to pick the niche** |
| Voice (`postExamples`, `style.post`) | Agent `style` / system prompt in the LangGraph draft node |
| Bio / lore | Agent description fields |
| Knowledge | `knowledge` documents → discovery crawl results (`backend/integrations/discovery.py`) |
| Judge (quality bar) | `backend/orchestrator/judge.py` (deterministic, threshold 60); optional Autorubric backend when an LLM key exists |

## What still needs the user

- The niche (`topics`) — the single most important persona decision.
- 5–10 `postExamples` in the influencer's own voice (or examples to imitate).
- Adjectives + `style.post` rules (tone, length, emoji/hashtag policy).
- Bio lines and any lore/backstory facts.
