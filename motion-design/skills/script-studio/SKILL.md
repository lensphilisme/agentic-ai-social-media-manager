---
name: script-studio
description: "Use when the user asks to 'write the script', wants 'hook ideas', needs a 'script for a reel', says 'storyboard this video', or asks to 'make this go viral'. Concepts scored before production, hooks engineered before lines, storyboard approved before animation."
version: 1.0
license: MIT
---

# Script Studio — concepts, hooks, scripts, storyboards

Writing comes before animation, and scoring comes before writing. Nothing gets produced on the strength of a first draft.

## Related skills

- **motion-reel-design** — receives the approved staging table; builds only what the script specifies.
- **typography-design** — staging table sets the text-per-beat budget; type skill enforces it.
- **studio-audio** — voiceover/VO timing and mix targets for the script's spoken lines.
- **ai-presenter** — talking-head format: presenter framing, eyeline, delivery notes.
- **vfx-looks** — documentary/cinematic formats: grade and treatment notes per beat.

## When to use

- New video concept: score it, or kill it, before producing.
- Hook ideation: never write the script until the hook is locked.
- Any reel: script → staging table → storyboard → animation, in that order.
- Fact-heavy or claim-heavy content: facts-first pipeline.

## Virality scoring (1–10)

Score every concept on **four axes** before producing anything:

1. **Hook strength** — would a stranger stop scrolling for this?
2. **Clarity** — can the whole idea be said in one sentence?
3. **Novelty** — has the viewer seen this exact take this week?
4. **Payoff** — does the end deliver something worth the watch?

**Only produce 7+.** A sub-7 concept gets rewritten or killed — never filmed, never animated.

## The 10-route hook lab

Generate **10 hook variants** across these routes, then pick the strongest. Never ship the first draft hook:

1. Open loop — start the story mid-tension, withhold the end.
2. Direct promise — "In 30 seconds you'll know X."
3. Pattern interrupt — say/do the thing that breaks the pattern.
4. Negation — "This is NOT about X."
5. Curiosity gap — name the gap, not the answer.
6. Contrarian take — "Everything you know about X is wrong."
7. Number/stat — a concrete number as the opener.
8. Story cold-open — drop into a scene, no preamble.
9. Question — the one question the viewer is already asking.
10. Bold claim — a strong assertion the video must earn.

Score the 10, keep the winner, keep a runner-up as backup.

## 5-second cold-open micro-arc

The first five seconds are a three-act play:

- **0–1s: interrupt** — pattern break, motion, or shock. Stop the thumb.
- **1–3s: promise** — what the viewer gets if they keep watching.
- **3–5s: mini-hit** — the first payoff, proof the promise is real.

Test it on a timer. If the arc doesn't land in 5s, rewrite.

## SAY / WRITE / SHOW / ALIGN hook format

Every hook gets four lines:

- **SAY** — what's spoken (voiceover or dialogue).
- **WRITE** — on-screen text (3–7 words, hook-frame-as-thumbnail).
- **SHOW** — what the viewer sees (the strongest visual IS the first frame).
- **ALIGN** — how the three reinforce one beat, not three separate ideas.

If SAY, WRITE, and SHOW tell different stories, the hook is three hooks. Pick one.

## script.json — the script as structured data

The script lives as data, not prose. Minimum shape per beat:

```json
{
  "beats": [
    {
      "n": 1,
      "in": "0.0s",
      "out": "2.4s",
      "say": "You're lying if you say you don't want this.",
      "write": "YOU'RE LYING",
      "show": "Full-bleed lime, near-black Anton, hand-drawn swash under LYING",
      "sfx": "whoosh + low boom on LYING"
    }
  ]
}
```

Plus a **staging table** — beat #, in–out, line, visual, SFX, notes — written as a human-readable table and **APPROVED before any code or animation**. The staging table is the contract between script and build.

## Storyboard

- **Camera/cut table per beat**: what changes, when, and why. One row per beat or cut.
- **SFX plan**: every hit, whoosh, and silence mapped to a beat.
- **One visual idea per scene**, each growing out of the last. A scene that resets to nothing is a scene that loses the viewer.
- **Per-shot contract** (tuzhechen2005/opus-video-skills, MIT): one row per shot — headline, **visual mechanism** (the headline names it; the mechanism proves it — "every shot has a mechanism, not just words"), transition in, sound. The lead chapter gets ≈35–40% of runtime (time budget by emphasis). **Facts are sacred** — never invent real numbers; label anything illustrative `SCHEMATIC`.
- **Motion-language spec**: at storyboard time, write the one-page `MOTION-LANGUAGE.md` (see motion-reel-design) — locked ease family, timing unit, transition family, overshoot budget. It is audited pre-render.
- **Anti-PPT gate**: before build code, run visual-design's mechanical anti-PPT checks over the plan. ≥3 opacity-toggled scenes, >2 text tiers per scene, or Ken-Burns-as-sole-motion = back to the storyboard.

## Format palette

Format is a **deliberate choice**, not a default. Pick from the palette:

- Kinetic type / talking head / explainer / tutorial / documentary / whiteboard.

The look is **derived from the subject** — two videos about different things must not look alike. If the format doesn't change when the subject changes, you're decorating, not designing.

## Fact-check rule

- Every name, date, number, quote on screen comes from an **approved list** compiled before writing.
- Never invent stats, prices, or results. A fabricated number on screen is a lie with good kerning.
- If a fact can't be verified, cut it or mark it as a claim to verify — don't ship it.

## Resumable per-stage files

Each stage writes its own file so work can pause and resume cleanly:

- `hooks.md` — the 10 routes, scores, winner.
- `script.json` + `staging-table.md` — approved before building.
- `storyboard.md` — camera/cut table + SFX plan.

A later session reads the files, not the chat history.

## Retention contract

- **One idea per video.** Two ideas is two videos.
- **Open a loop in the first ~3s, close it last.** The viewer stays for the answer.
- **Hook text on screen by frame 1** — 85% watch muted; no text means no hook for most viewers.
- **Strongest visual IS the first frame.**
- **Never fade up from black.** The first frame is already there, full energy.
- **Pattern interrupt every 2–4s on UNEVEN intervals** — even intervals become predictable, predictability is skippable.
- **Scale the body, never the hook.** The hook stays tight; the middle carries the variation.

## Editing rules that start here

Script decisions that the editor inherits:

- **Never cut in the first second of the hook.** Let the cold open land.
- **Pace to speech, not music** — one change per spoken beat. The beat grid follows the voice; music is mixed to the grid, not the other way around.

## Do / Do Not

**Do:**
- Score every concept; produce only 7+.
- Write 10 hooks; never ship the first draft hook.
- Approve the staging table before building.
- Fact-check everything against the approved list.
- Read the script aloud against a timer.

**Do Not:**
- Produce a sub-7 concept.
- Ship the first hook.
- Invent numbers, stats, prices, or results.
- Fade up from black.
- Cut inside the first second of the hook.

## Verify loop

Before handing off to animation:

1. Read the script aloud against a timer — does the cold-open micro-arc land in 5s?
2. Confirm every name/date/number/quote against the approved fact list.
3. Confirm the staging table is complete: every beat has in–out, line, visual, SFX, notes.
4. Confirm the hook winner passed SAY/WRITE/SHOW/ALIGN and reads as one idea.
5. Only then does motion-reel-design start building.

## References

- **iart-ai/tiktok-video-skills** — retention contract (loop open/close, uneven interrupts, muted-first design), hook grammar.
- **iart-ai/explainer-video-skills** — script → storyboard pipeline, per-stage files.
- **iart-ai/javascript-animation-skills** — beat grid + shot list as structured data (script.json shape).
- **Barty-Bart/motion-graphics** — motion-broll plan table (camera/cut + SFX mapping).
- **charlie947/motion-graphics-skills** — facts-first workflow, reference-to-motion discipline.
