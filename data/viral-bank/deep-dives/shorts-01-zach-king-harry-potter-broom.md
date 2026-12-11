# Deep dive 01 — Zach King, "Harry Potter broom" (TikTok)

- **Creator:** Zach King (@zachking)
- **Title/caption:** "They rejected my application to Hogwarts but I still found a way to be a wizard. 🧹 #illusion #magic #harrypotter"
- **URL:** https://www.tiktok.com/@zachking/video/6768504823336815877
- **Posted:** 2019-12-09 · **Duration:** 18s · **Views:** ~2.4B · **Likes:** ~245M (most-viewed and most-liked TikTok of all time)
- **Sound:** "Zach Kings Magic Broomstick" (original audio + magical chimes)

## Method — read this first

I did **not** watch this video frame-by-frame in a player in this session (no live
playback in this environment). This analysis is reconstructed from verified public
material: the TikTok page metadata (description, duration, music), the
TransClipper most-viewed leaderboard hook description, LADbible's report, the
StoryPick breakdown of how the illusion works, and published scene summaries of
the clip. Timestamps below are **approximate beats** from those breakdowns, not
frame-exact measurements. Anything I could not verify is marked **[not verified]**.
No shot detail is invented; where the sources are silent, I say so.

## Shot list (first 15s, then per beat)

| Time | On screen | Said / heard | Edit |
|---|---|---|---|
| 0:00–0:02 | Zach King, side-on, in Gryffindor-style robe (black, red lining), white shirt, striped tie, round glasses, holding a wooden broom between his legs — apparently hovering mid-air above a sunny parking lot. Camera tracks him left-to-right. | Magical chimes; no speech yet. | Single tracking shot; the impossibility is the whole frame. No cut, no caption. |
| 0:02–0:07 | He keeps "flying" past pavement, parked cars, warehouses. Robe flows; shadow and motion sell the levitation. | A second voice asks how he's doing it (per published summary). | Still one continuous shot. The video commits fully to the fantasy for the first ~7 seconds — no wink, no reveal. |
| ~0:07 | He jokes the line (per published summaries): "Got a Nimbus 2000." | Spoken line, verified in two independent summaries. | — |
| ~0:07–0:12 | **The reveal.** Camera angle lowers/shifts and the trick is exposed: he is standing on a longboard skateboard; a large vertical mirror hangs beneath him reflecting the pavement (hiding the board), with a prop fake leg in a black trouser leg hanging from it so the reflection reads as two legs. | "Longboardium Leviosa!" (verified in published summaries — a parody of "Wingardium Leviosa"). | The reveal is a camera-angle change + the mirror entering frame, not a hard cut to a different scene. The same continuous take reframes from magic to mechanics. |
| ~0:12–0:18 | He smiles at the camera, turns, and rides away on the skateboard, robe flowing behind him. | Chimes continue; no further speech. | Ends in motion, mid-glide — the last frame looks much like the first (riding away), which helps the loop: restart feels continuous. |

## Captions

- **None burned in.** No word-by-word captions, no on-screen text in the video
  itself. The only text is the post caption (the Hogwarts-rejection joke), which
  does the hook's copywriting job before the video even plays.
- The two spoken lines are short, quotable, and land exactly on the two beats
  (fantasy, then reveal). No caption is needed because the visual carries 100%.

## Cuts / zooms / speed

- **Cuts: ~0 hard cuts.** The video is effectively one tracked take with a
  reframing for the reveal. That is the opposite of the jump-cut talking-head
  style — and it works because the *content* of the frame changes (magic →
  mechanics) instead of the edit changing.
- **Zoom/punch-in:** none; the camera tracks laterally and lowers for the reveal.
- **Speed:** real-time throughout. No ramp; the glide speed is constant, which is
  what makes the mirror reflection believable.

## Sound

- Original music ("Zach Kings Magic Broomstick") + magical chimes. The sound is
  atmospheric, not a trending song — the video does not borrow discovery from a
  trend; the visual is the trend. Dialogue is two lines only, both jokes.

## WHY each choice works

1. **Impossible first frame.** The hook is purely visual and lands in frame 1:
   a man flying on a broom in a parking lot. No setup, no "hey guys". The
   pattern interrupt is the content.
2. **Seven seconds of commitment.** He does not wink early. The longer the fantasy
   holds, the bigger the reveal payoff — and the more likely a viewer is to
   rewatch to catch how it was done.
3. **The reveal is the second hook.** The video has two payoffs (flight, then
   explanation). Viewers who came for magic stay for the trick, and viewers who
   guessed the trick stay to confirm it. Comments are dominated by people
   explaining/debating the illusion — i.e. the video generates its own comment
   section.
4. **Loop-friendly ending.** He rides away mid-glide; restarting the video feels
   like the same ride continuing. At 18s, a second play costs the viewer nothing.
5. **Cultural shortcut.** Harry Potter + "Nimbus 2000" + "Longboardium Leviosa"
   means zero exposition: the audience already knows the reference, the joke,
   and the stakes.
6. **Debate as engagement.** Published comment summaries show viewers arguing
   whether it is AI, CGI, mirrors or editing — that argument is retention and
   comments, and it keeps the video circulating years later (still gaining views
   in 2026).

## What to steal (for our system)

- **Payoff-first, explanation-second** structure for illusion/how-it-works clips:
  show the impossible result in frame 1, reveal the method at ~60% of the clip.
- **Zero-caption visual clips** need no caption engine work — but the *post
  caption* (the Hogwarts line) is doing hook duty; our judge should score the
  caption text as part of the hook, not just the video.
- **Loop check:** ending frame should rhyme with the opening frame (same motion,
  same framing). Our clip pipeline should score end-to-start visual match.

## Limits

- Exact second marks for the reveal (~0:07) come from published summaries, not
  from a frame-accurate viewing. The "Got a Nimbus 2000" line is verified in two
  sources; the precise wording of the off-camera question is not verified.
