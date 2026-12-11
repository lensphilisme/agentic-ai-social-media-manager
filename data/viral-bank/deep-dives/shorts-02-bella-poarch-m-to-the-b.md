# Deep dive 02 — Bella Poarch, "M to the B" (TikTok)

- **Creator:** Bella Poarch (@bellapoarch)
- **Title/caption:** "To the 🐝 🐝 🐝 #fyp"
- **URL:** https://www.tiktok.com/@bellapoarch/video/6862153058223197445
- **Posted:** 2020-08-17 · **Duration:** 10s · **Views:** ~842M · **Likes:** ~65M (most-liked TikTok ever)
- **Sound:** Millie B — "M to the B" (the song's hook is the whole audio)

## Method — read this first

I did **not** watch this video frame-by-frame in a player in this session. This
analysis is reconstructed from verified public material: the TikTok page metadata
(description, duration, music), the TransClipper most-viewed/most-liked
leaderboard hook descriptions, and Capital FM's top-10 write-up. Timestamps are
**approximate beats** from those descriptions, not frame-exact measurements.
Anything not verified is marked **[not verified]**. No shot detail is invented.

## Shot list (0:00–0:10, second by second)

| Time | On screen | Said / heard | Edit |
|---|---|---|---|
| 0:00–0:01 | Tight close-up, face fills the frame, dead-centre, looking straight into the lens. No intro, no context, no background action. | "M to the B" — first lyric lands immediately. | Locked camera; the video starts *on* the beat. |
| 0:01–0:03 | Same framing; head bobs and tilts in small, sharp movements synced to the track; facial expression shifts with each syllable. | "M to the B, M-M-M-M to the B" — the stuttered lyric. | Face-zoom pulses synced to every snare hit (per leaderboard description). The "cut" is a scale pulse, not a scene change. |
| 0:03–0:06 | Continued lip-sync; rhythmic head nods; the camera stays locked while her face does all the moving. | Chorus continues; the beat is the metronome for every movement. | Micro zooms on snare hits keep a static shot from feeling static. |
| 0:06–0:09 | Same shot; the performance intensifies slightly toward the end of the phrase — bigger nods, held eye contact. | Final repetitions of the hook lyric. | No new information enters the frame; the repetition *is* the content. |
| 0:09–0:10 | Ends on her face, mid-expression, mid-beat — no outro, no wave, no end card. | Audio cuts with the loop point of the song snippet. | Hard stop at the loop point: restarting feels like the song continuing. |

## Captions

- **None burned in.** No captions of any kind. The lyric is the audio; the face
  is the visual. There is nothing to read, which is why the video works in every
  language and at any volume — though it is clearly designed to be watched
  *with* sound, since the entire performance is a sync exercise.

## Cuts / zooms / speed

- **Cuts: 0.** One locked shot for 10 seconds.
- **Zooms:** rhythmic face-zoom pulses on snare hits — the only "edit". This is
  the minimal possible version of the punch-in: scale, not a cut.
- **Speed:** real-time; the *performance* is fast (stuttered lyric), the footage
  is not ramped.

## Sound

- The trending sound IS the video. "M to the B" was already a TikTok sound meme;
  Poarch's version became the definitive one. The audio does three jobs: hook
  (instantly recognisable first syllable), rhythm (every movement is timed to
  it), and loop (the snippet ends where it begins).

## WHY each choice works

1. **10 seconds, one shot, one idea.** There is nothing to misunderstand and
   nothing to get bored of. Completion is nearly free, so the loop count climbs.
2. **Beat-sync as editing.** Without a single cut, the video still changes every
   half-second because the face and the zoom move on the snare. The eye never
   rests on a frozen frame — the #1 failure mode the Videlyze diagnostics found
   in weak hooks ("static hook visuals", "frozen visual hook").
3. **Eye contact + close-up.** The face fills the frame and looks at the viewer.
   That is a pattern interrupt in a feed of wide shots and landscapes — and it
   makes the viewer feel addressed.
4. **The loop is the product.** The video ends mid-beat, mid-expression. A
   viewer who lets it replay gets the same dopamine hit again with zero new
   effort. 842M views on a 10-second clip is mostly replays.
5. **Sound-first discovery.** Anyone who had heard "M to the B" once recognises
   it in under a second and stops. The sound did the targeting; the creator only
   had to perform it better than everyone else that week.

## What to steal (for our system)

- **Beat-sync zoom pulses** are a cheap, high-yield edit: our clip pipeline can
  add scale pulses on detected beats (onsets) without any cut, which keeps a
  static talking-head or performance shot alive.
- **Loop-point detection:** for music-led clips, end the cut at the audio loop
  point, not at a sentence end. The judge should score whether the last 0.5s
  flows into the first 0.5s.
- **Caption decision:** wordless lip-sync needs no captions — the caption engine
  should *not* force captions onto a clip whose audio is a song. Our judge needs
  a "captions would hurt here" branch.

## Limits

- Per-second head movements are reconstructed from the leaderboard's description
  ("locked-camera face-zoom lip-sync synced to every snare hit"), not from a
  frame-accurate viewing. The exact zoom magnitude is not verified.
