---
name: cartoon-channel
description: "Faceless cartoon channel system: write 5-episode batches (story + video scene prompt + title + description) for a kids' cartoon channel, queue them for overnight batch generation, post daily. The Muse step replaces the Claude Code writer step from the siddhantt.ai system. Use when the user wants cartoon episodes, a faceless channel, or a batch of short cartoon videos."
version: 1.0
license: MIT
---

# Cartoon Channel

The system (from siddhantt.ai, studied Nov 9, 2026): a free local video app
makes the cartoons, the writer writes every episode, five are queued
overnight, the channel posts every day. Two paths in the original post —
the cartoon channel, and motion-graphics videos built from 2 files with no
After Effects. The second path is already the user's HyperFrames
motion-reels pipeline (see motion-reel-design) — no new skill needed for it.

## The Muse step (replaces Claude Code)

The post's "Claude writes every episode" step is MY step now. One request
from the user → one batch of 5 episodes. Each episode carries: title,
one-line story, video scene prompt, YouTube description. No blank page, no
extra tools, no separate app for the writing.

What the user gives me per batch: the characters, the lesson/theme (sharing,
patience, kindness, courage — one per episode), and the style (cute 3D is
the post's register). What I return: 5 finished episodes, ready to queue.

## Episode factory — one batch = 5 episodes

Rules, each paid for in wasted generations elsewhere in this workspace:

- **One lesson per episode, one action per episode.** A kids' episode
  teaches exactly one thing and shows exactly one kind act. If an episode
  needs two lessons, split it.
- **One-line story:** who wants what, what happens, what changes.
  "Bear finds one cookie, Frog is hungry — Bear splits it." Not a paragraph.
- **Start in the middle of the moment.** No setup, no arrival, no "one day".
  The cookie is already in Bear's hand; the rain is already falling.
- **End on the kind act.** The split, the shared umbrella, the helping hand
  — the last image is the lesson happening, not an explanation of it.
- **Titles are kid-readable and searchable:** "The Last Cookie",
  "Rain Day", "Lost Balloon", "Bedtime Song". Short, concrete, one image.

## Scene prompt shape (Wan2GP / LTX-2.5)

One line, in this order — character + setting + ONE action + lighting/mood
+ duration. 8 seconds per episode clip (Shorts length).

```
{cute 3D character, species + color, verbatim}, {setting}, {one action},
{lighting/mood}, 8s
```

Worked shape from the post's examples: an orange 3D bear in a cozy bedroom
splitting a cookie with a small frog, soft Pixar lighting; the same bear and
a red frog under one umbrella on a rainy forest path, warm. Same characters,
same words, every episode — see the lock below.

## Character lock (same rule as film-character-lock)

The characters are locked with a VERBATIM string pasted into every episode's
scene prompt — "cute orange 3D bear", "small red frog" — identical words
every time. One re-description and the model recasts the character. If a new
character joins, write their lock string once and reuse it verbatim from
then on. Same species, same colors, same style words, every episode, or the
channel's cast drifts apart within a week.

## Batch queue discipline

- Queue all 5 at night; post 1 per day, every day. The schedule is the
  channel — a missed day costs more than a weak episode.
- Titles + descriptions are written BEFORE generation, in the same batch,
  so nothing waits on writing after the render finishes.
- Keep a running episode log: number, title, lesson, scene prompt used.
  Never repeat a lesson or a title within a season.
- Sound: the generator makes sound with the picture (LTX-2.5 in the post).
  Keep the scene prompt's action audible — a cookie splitting, rain falling,
  a song starting — so the sound is part of the scene, not pasted on.

## GPU gate — read before installing anything (verified Nov 9, 2026)

Wan2GP runs locally on a GPU ONLY. Its own README: "Run locally on your
own GPU"; 4 GB VRAM minimum to start, 8 GB comfortable; Nvidia GTX 10XX /
RTX 20XX and newer, AMD RDNA 2/3/3.5/4. A commenter on the post says the
14B model wants an RTX 3060 12–24 GB.

**This VM has NO GPU** (no nvidia-smi, no VGA device — verified Nov 9,
2026). **DO NOT install Wan2GP here** — it downloads gigabytes of models
and generates nothing. To actually run the channel: a GPU machine (rented,
or the user's own PC) running Wan2GP, or the cloud fallback below.

## Cloud fallback (this VM)

The episode factory does not change when the generator changes — only the
prompt shape does. On this VM, generate with what the user already has:
Higgsfield (account @lowfriction — check the live credit balance via the custom.higgsfield connector before
generating; 50 credits, plan Ultra, as of Nov 13, 2026) or the genart pipeline.
Rewrite the scene prompt into that tool's adapter (film-prompt-bank) and
keep the episode structure, character lock, and batch discipline identical.

## Honesty — what the post does NOT prove

The post's earnings claims ($28K in 28 days, 6.0M views; 2M views in
2 days) are the creator's unverified claims. A top commenter disputes them
(Claude cannot log into YouTube or collect revenue; the $28K figure is
unverifiable). **Never repeat them as fact, never promise income.** The
system is a method for making cartoons on a schedule — five episodes a day,
posted daily. Whether a channel earns is a YouTube question, not a
generation question.

## Sources

- siddhantt.ai Instagram carousels, Nov 9, 2026 (transcription + verification
  in ~/workspace/research_notes/siddhantt-ai-20261109/report.md).
- Wan2GP README (deepbeepmeep/Wan2GP, MIT) — GPU requirements quoted above.
- The post's second carousel (9 paid → free GitHub swaps) is recorded in the
  same research note. VoiceStudio, its ElevenLabs replacement, is already
  installed here (~/workspace/voicestudio) — nothing to install.
