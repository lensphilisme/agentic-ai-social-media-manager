# Deep Dive 03 — Karaoke vs Word-by-Word vs Bounce (Three Kinetic Styles)

**What this is:** a cut-by-cut comparison of the three kinetic caption styles that
dominate music, motivation and high-energy short-form — reconstructed from three
published tutorials, NOT from watching specific videos. No video was watched directly.
**Sources:** VideoWizardTools, "CapCut Karaoke Captions Guide"
(videowizardtools.com/capcut-karaoke-captions/); Bratify, "How to Make Bouncing Karaoke
& Word-by-Word Highlight Captions" (bratify.app/blog/how-to-make-karaoke-style-scrolling-captions);
ScribeStamp, "How to Create Word-by-Word Animated Subtitles" (2026 Creator Guide);
Autoclip `backend/autoclip/pipeline/captions.py` (vendor, read-only — the ASS mechanics).
**Date found:** 2026-11-29.

## The three styles (Bratify's table, expanded)

| Style | Animation behavior | Best use case |
|---|---|---|
| Active Color Fill (Karaoke) | Inactive words muted grey; active word turns bright lime green or yellow | R&B, pop ballads, lyrical hip-hop |
| Bouncing Scale Pop | Active word scales up 115% for 100 ms, then returns to base | High-energy beat drops, EDM, phonk |
| Single-Word Flash (RSVP) | Only one word visible at any moment, centred at huge scale | Fast motivational clips, rap hooks, hyperpop |

## Style A — Active color fill (karaoke)

**Mechanics (VideoWizardTools, Method 1 — color transition):**
1. Base lyric line in large bold font (Bebas Neue or Montserrat Black), centred,
   grey `#888888` or white at 50% opacity ("unplayed" state).
2. Duplicate the layer; change color to bright yellow `#FFDD00`, cyan `#00DDFF`, or
   white ("played" state); align exactly over the grey layer.
3. Split the colored layer at word/phrase start points; delete segments before the
   lyric is sung.
4. Each colored segment starts exactly with the sung word; ends at the next word's
   start or holds through the line, then fades.
**CapCut reality:** CapCut has no built-in karaoke mode — this is manual layer work.
**ASS mechanics (Autoclip):** a `\kf` karaoke event sweeps the fill across each word
over its own duration (centiseconds); the inter-word gap (<0.5 s) is rolled into the
preceding word so the sweep stays locked to audio instead of drifting late.
**Colors in the wild:** active lime `#8ACE00` (Bratify manual keyframe recipe: default
fill `#777777` grey, active `#8ACE00`); green `#31E981` (Autoclip karaoke_fill);
yellow `#FFE500`.
**Manual cost:** 20–30 minutes per 15-second snippet by hand (Bratify) — the reason
this must be generated, not edited.

**Three karaoke sub-styles (VideoWizardTools):**
1. Line-by-line reveal — full line appears, highlights as sung, fades out.
2. Word-by-word reveal — each word appears + highlights individually in sync.
3. Syllable-by-syllable — individual syllables highlighted; advanced, beyond standard
   CapCut workflows.

## Style B — Bouncing scale pop

**Mechanics:** the active word scales to 115% for ~100 ms and returns (Bratify).
Autoclip's presets: bold_pop 118%, boxed 112%. MoneyPrinterTurbo's pop_spring: spring
curve `1 − e^(−6p)·cos(2.5πp)`, 0.18 s duration, overshoot cap 1.35×.
**ASS mechanics (Autoclip):** one Dialogue event per word; each event renders the full
group with the active word wrapped in `{\c<accent>\fscx118\fscy118}` and `{\r}` reset;
the last word's event is held to the group end so the caption never blinks out early.
**When it works:** beat drops, EDM, phonk — moments where the audio itself punches.
**When it fails:** applied to every word it reads as nervous. Reserve for emphasis
words; the pop is the punctuation, not the text.

## Style C — Single-word flash (RSVP)

**Mechanics:** one word on screen at a time, centred, huge. No read-ahead possible.
**When it works:** fast motivational clips, rap hooks, hyperpop — under ~15–20 s.
**When it fails:** anything longer; viewers cannot read ahead and fatigue fast.
**Engine rule (spec §2, T4):** hook-only. The engine must auto-switch to the
influencer's base template after the first 3–5 s.

## Reconstructed 15-second lyric/motivation timeline (illustrative)

| Time | Style | What happens |
|---|---|---|
| 0:00–0:03 | Single-word flash | Hook line, one huge word per beat, centred. Audio: cold open, no music bed yet or a single hit. |
| 0:03–0:08 | Bouncing scale pop | Beat drops; active word pops 115% for 100 ms on each downbeat; inactive words white. |
| 0:08–0:15 | Active color fill | Verse/lyric line visible in grey; words fill yellow/green as sung; viewer can read ahead. |

This sequence — flash for the hook, pop for the drop, fill for the verse — is the
progression the tutorials imply but none states outright; treat it as a hypothesis
for the engine's hook→body transition, not as an observed video.

## Timing rules common to all three

- Keyframe at the exact millisecond of the audio transient where the vocal syllable
  begins (Bratify manual recipe).
- Caption appears ON the word, never before it; the gap rolls into the preceding word.
- Per-word display 200–500 ms in speech (Ascynd, via the Hormozi analysis); faster in
  rap/lyric content, where syllable timing dominates.
- Word grouping: sentence punctuation first, then pauses >0.4 s, then the word cap
  (Autoclip) — a caption group never spans two sentences.

## What to steal for our engine

- Karaoke fill = template T3 (`\kf` sweep, accent `#31E981`); scale pop = T2
  (118%); single-word = T4 (hook-only). All three are already parameterized in
  `docs/CAPTION-MONEYPRINTER-SPEC.md` §2.
- The critical implementation detail is Autoclip's: per-word Dialogue events for
  scale-pop, `\kf` centisecond sweeps for karaoke, gap roll-in for both. Our SRT-only
  burn-in cannot do any of this — the ASS migration (spec P0-1) is the precondition.

## Limits

No lyric video or motivational clip was watched for this analysis. The 15-second
timeline is a reconstruction from tutorial rules, not a real video's frames. The
200–500 ms per-word figure comes from speech (Hormozi), not sung lyrics, where
syllable durations vary far more; lyric timing needs its own calibration pass.
