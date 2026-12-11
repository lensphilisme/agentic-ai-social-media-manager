# Deep Dive 04 — OpusClip: Virality Scoring + Auto-Reframe (How the Reference Tool Works)

**What this is:** a breakdown of the best-documented commercial clipping tool, from its
own help center, developer blog and independent reviews — NOT from using OpusClip or
watching its output clips. No OpusClip clip was watched or scored in this pass.
**Sources:** OpusClip Help Center, "What is the Virality Score on OpusClip?"
(help.opus.pro/docs/article/virality-score, updated 2026-11-12); OpusClip Blog,
"Detect Viral Moments Programmatically (OpusClip API)" (opus.pro/blog/viral-moment-detection-api);
OpusClip, "YouTube Video Size" and "Resize MP4 Online" (opus.pro/tools/);
ScaleReach, "How Accurate Is the Opus Clip Virality Score?" (2026-09-26);
Clyper, "What is a virality score?"; DataStudios, "Opus Clip: ClipAnything…"
**Date found:** 2026-11-29.

## The Virality Score — what OpusClip publishes

- **Range:** 0–99 (help center). Note: OpusClip's own API blog and some marketing pages
  say 0–100 — the help center's 0–99 is the authoritative user-facing figure; the
  inconsistency is itself documented by ScaleReach.
- **Availability:** Pro and Starter plans only. Free-plan users cannot see it.
- **Display:** next to each clip; clips sorted highest-first by default.
- **Four published factors:**
  1. **Hook** — does the introduction grab attention and directly relate to the main topic?
  2. **Flow** — does the video flow logically from one part to the next, with a satisfying conclusion?
  3. **Value** — does it offer value, resonate emotionally, create a personal connection?
  4. **Trend** — is it aligned with current trends and audience interests?
  Plus prompt-relevance when using the ClipAnything model.
- **Not published:** the weighting between the four factors, and the training data behind
  the "Trend" judgement.

## The signals underneath (developer blog)

The API post lists the signals a viral-moment model uses, in three dimensions:

| Dimension | Signals |
|---|---|
| Transcript | Hook strength (first 3 s), narrative arc completion, information density, emotional valence, quotability |
| Audio | Speaker pace shifts, pitch range, background reactions (laughter, applause), pause patterns |
| Visual | Gesture intensity, facial expression, cut/edit dynamics |

**Training claim:** "hundreds of thousands of (clip, performance) pairs from real social
platforms", calibrated to predict above-median performance on TikTok, Reels and Shorts.
**Accuracy claim:** scores of 70+ predict above-median performance about 75% of the time
on talking-head content. The blog does not say how that was measured.

## How scoring is used (two patterns, per the API post)

1. **Standalone scoring** — submit arbitrary clip windows (start/end) and get scores back.
   Use it to grade existing edits or rank candidate cuts from your own pipeline.
2. **Auto-select** — as a step in clip generation, the model picks the top N moments above
   a configurable threshold.

This is the exact shape our `moments.py` should grow into: score windows, rank them,
review in score order. Our current heuristic (word count + "?" +15, "!" +8, topic
keywords +10) is a transparent placeholder for the transcript dimension only.

## ClipAnything — why it beats transcript-only clipping

ClipAnything analyzes four signals in parallel: visual cues (scene changes, subject
motion, on-screen graphics, reaction shots), audio sentiment (tone, volume peaks,
laughter, applause, music swells), facial expressions (surprise, excitement, focus,
tracked frame by frame), and emotional peaks. Because it is multimodal, it finds
self-contained moments in gaming footage, sports highlights and largely wordless content
where transcript-based competitors fail. A natural-language prompt can target a moment
directly ("find where he talks about pricing").

## ReframeAnything — auto-reframe done right

- Identifies key objects/actions and tracks them across frames; going 16:9 → 9:16 keeps
  the speaker centred instead of slicing them in half.
- Two people talking: tracks the active speaker, switching focus as the conversation
  moves; split-screen stacking is an alternative layout.
- **Failure mode (independent review, FindAIGuide via DataStudios):** if the presenter
  gestures to something off to the side, shares a detailed interface, or uses physical
  props, the 9:16 active-speaker crop cuts off the visual context — "it only cares
  about keeping the speaker's face in the center."
- **Our gap:** `clip.py` does centre crop only and labels face-tracking as "a later
  step". The spec (§4.6) adopts OpusClip's behavior plus the "widen when referenced"
  rule to cover the failure mode.

## The honest calibration (independent reviewers)

- **ScaleReach:** "treat the Virality Score as a queue, not a verdict." Trust it to
  rank a batch; do not trust it to predict views — no public calibration ties a score
  to real-world performance. Do not trust it outside talking-head content; OpusClip's
  own docs say to lower the threshold for non-talking content.
- **DataStudios:** independent testing found roughly 40% of generated clips get
  discarded; reviewers report the score is a useful shortlist, not a reliable predictor.
- **OpusClip's own admission (via Clyper):** some 60-scored clips outperform 85-scored ones.
- **Other tools' scores (Clyper):** quso.ai 75–99 across four categories; Eklipse weighs
  moment/chat/voice/motion/quality; Vizard scores hook strength and story flow. None
  publishes a calibration either.

## What OpusClip automates end-to-end (the checklist to match)

AI animated captions (~97% accuracy claimed), AI B-roll insertion, filler-word and
silence removal (Speech Cleanup), speech enhancement, brand templates, built-in editor
for boundaries/captions, direct auto-posting to TikTok/Reels/Shorts, XML export to
Premiere Pro/DaVinci Resolve. Scale (2026): 10M+ users, 172M+ clips generated.
Free plan: 60 minutes/month, 1080p, 3-day export expiry, auto reframe only.

## What to steal for our engine

- Scoring: hook/flow/value/trend sub-scores 0–25 each, total 0–100, ranking-only
  (spec §4.2). Record sub-scores and reasons per clip, exactly as our `moments.py`
  already records method + reason.
- Reframe: face/active-speaker tracking with smooth pans, split-screen option for two
  speakers (spec §4.6).
- Workflow: score → rank → review in score order → post strongest first. Never
  auto-publish on score alone until the judge has calibration data from real posts.

## Limits

No OpusClip account was used and no clip was generated or scored in this pass. All
figures are OpusClip's own claims or independent reviewers' reports. The 75%-at-70+
accuracy figure is unverified and the measurement method is unpublished.
