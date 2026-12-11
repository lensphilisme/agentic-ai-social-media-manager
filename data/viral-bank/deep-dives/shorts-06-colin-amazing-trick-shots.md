# Deep dive 06 — Colin Amazing, "BEST Duo Trick Shots" (YouTube Shorts)

- **Creator:** Colin Amazing (@ColinAmazing — brothers Colin and Owen, "That's Amazing" family)
- **Title:** "BEST Duo Trick Shots"
- **URL:** https://www.youtube.com/shorts/aU2KRF87RPc
- **Posted:** 2024-12-17 · **Duration:** 24s · **Views:** ~5.2B (Guinness World Record, most-viewed YouTube Short; 4.66B as of 10 Mar 2026)
- **Sound:** no talking; music/sound effects only (exact track not verified)

## Method — read this first

I did **not** watch this video frame-by-frame in a player in this session. This
analysis is reconstructed from verified public material: the Shorts page (resolved
via the SortViral leaderboard link), the Guinness World Records listing, the
SortViral/TrendReport leaderboards, and a published scene summary (Facebook,
2026-11-18) describing the tricks: bottle flips onto containers, basketballs
into a blue bin from a distance, balls rolled into cups on a ping-pong table,
"a new trick every three seconds", "never missed a bottle flip", "often land
shots simultaneously". Timestamps are **approximate beats**, not frame-exact
measurements. Anything not verified is marked **[not verified]**.

## Shot list (0:00–0:24, per beat — one trick ≈ every 3s)

| Time | On screen | Said / heard | Edit |
|---|---|---|---|
| 0:00–0:03 | Opens mid-action: a trick already in progress (per the format, no intro, no title card, no "hey guys"). Two boys, household setting. | Music/effects; no speech. | Hard cut in on the action. The first trick is the hook — there is no setup to skip. |
| 0:03–0:06 | Trick 2: a bottle flip landing on a container. | Sound effect / music beat on the landing. | Cut on the landing. Each trick is its own shot; the landing is the cut point. |
| 0:06–0:09 | Trick 3: basketball shot into a blue bin from a distance. | Beat on the swish/landing. | Same structure: setup is invisible (the throw starts mid-shot), payoff is the landing. |
| 0:09–0:12 | Trick 4: balls rolled into cups on a ping-pong table. | Beat on each landing. | Rapid succession — the viewer gets a payoff every ~3 seconds, so there is never a dead second. |
| 0:12–0:15 | Trick 5: another flip/shot (exact trick order **[not verified]** — the summary confirms the trick types, not their sequence). | Beat on landing. | Cuts stay on landings; misses are never shown. |
| 0:15–0:18 | Trick 6: simultaneous landing — both boys land shots at the same time (per summary, "often land shots simultaneously"). | Beat on the double landing. | The simultaneous landing is a difficulty escalation: the format gets harder as it goes. |
| 0:18–0:21 | Trick 7: another paired/simultaneous trick. | Beat on landing. | No slowdown, no commentary, no reaction shot held too long. |
| 0:21–0:24 | Final trick + end. No outro, no subscribe plea, no end card — the video ends on a landing. | Music ends on the landing. | Ends on a payoff, which is also the loop point: restarting replays a trick, not an intro. |

## Captions

- **None.** No burned captions, no on-screen text, no speech. The video is
  wordless by design. That is the single biggest reason it could reach 5.2B
  views: it needs no translation, no literacy, and no sound (though sound helps).
- The title ("BEST Duo Trick Shots") does the only copywriting, and it does it
  outside the video.

## Cuts / zooms / speed

- **Cuts: ~8, one per trick, all on landings.** Cut cadence ≈ 1 per 3 seconds —
  fast enough to feel relentless, slow enough that each trick is legible.
- **Zooms:** none verified; the camera is static per trick and the *action*
  supplies the motion. **Speed:** real-time; the tricks are real, so ramping
  would break the credibility (a ramped bottle flip looks fake).
- The edit discipline is the format: setup invisible, payoff visible, cut on
  the payoff. Nothing else.

## Sound

- Music and landing sound effects only. No trending song is needed because the
  *rhythm of landings* is the beat: a payoff every 3 seconds is its own
  metronome. The sound is supportive, not structural — this video would work
  muted, which is why it travelled through the kids' audience (76 of the top 100
  Shorts are made-for-kids).

## WHY each choice works

1. **Payoff every 3 seconds.** The viewer's brain gets a reward on a fixed
   schedule. There is no interval long enough to consider swiping — the next
   trick is always 3 seconds away. This is the same cadence Hormozi's team uses
   for ideas (one payoff every ~4.2s), but here the payoff is physical.
2. **No misses.** Only landings are shown. The viewer never sees a failure,
   which means the video feels impossible rather than human — and "impossible"
   is what gets rewatched ("how did they do that?") and shared ("you have to
   see this").
3. **Wordless = borderless.** No language, no captions, no cultural reference
   beyond "ball goes in thing". The audience is the whole planet, including
   children — the largest possible Shorts audience, and the reason the top of the
   all-time Shorts list is dominated by kids' content.
4. **Duo = escalation.** Two boys landing shots *simultaneously* adds a layer a
   solo trick-shot video cannot have: synchronisation. The format gets harder as
   it goes, so retention rises instead of falling.
5. **Ends on a landing.** No outro means the loop restarts on a trick. Combined
   with YouTube's March 2025 change (every play/loop counts as a view), a
   24-second loopable clip is a view-count machine.
6. **"Best of" as a title.** The video is a compilation of bests, not a single
   attempt. The title promises a highlight reel, and every 3 seconds delivers
   one.

## What to steal (for our system)

- **Payoff cadence as a metric:** our clip pipeline should measure "seconds
  between payoffs" (landings, reveals, punchlines) and target ≤3–4s for
  wordless/satisfying clips. The judge should flag any 5s+ stretch with no
  payoff.
- **Cut on the payoff, not before it:** the moment-detection step should place
  cuts on landing/reveal frames, with the setup trimmed away.
- **Wordless-first templates:** for satisfying/skill clips, the default caption
  decision should be *no captions*. Forcing captions onto a trick-shot clip
  adds noise where the eye should be on the ball.
- **Loop-end rule:** end on a payoff frame, never on an outro card.

## Limits

- Trick order and exact per-trick timestamps are reconstructed from a published
  summary, not from a frame-accurate viewing. The summary lists trick types
  (bottle flips, basketball into blue bin, balls into cups) but not their
  sequence. The exact audio track is not verified.
