# Gap-5 observed dive 04 — Zach King, "Magic Broomstick" (TikTok, short-video)

- **Creator:** Zach King (@zachking, verified)
- **Title/caption:** "They rejected my application to Hogwarts but I still found a way to be a wizard. 🧹 #illusion #magic #harrypotter"
- **URL:** https://www.tiktok.com/@zachking/video/6768504823336815877
- **Posted:** 2019-12-09 (create_time 1575915337 in the fetched page data) · **Duration:** 18s (directly observed)
- **Counts as fetched 2026-11-29 from the TikTok page itself:** likes 29,700,000;
  comments 802,600; shares 1,100,000; saves 1,009,082; music "Zach Kings Magic
  Broomstick"; author bio "Bringing a little more wonder into the world, 15 seconds
  at a time".
- **Counts NOT trusted:** the same fetch returns plays: **-1,894,967,296** — a
  negative number, i.e. a broken counter (see "What direct observation caught").

## Observation status — read this first

**DIRECTLY OBSERVED (fetched 2026-11-29):** the TikTok video page itself, which
returned structured metadata (author, description, duration, likes, comments,
shares, saves, music, verified status). Also directly observed: the Dexerto
most-watched list (fetched same day), which describes the video as "apparently
flying around on a broomstick without touching the floor" with "more than two
billion views and 712,100 comments", and the Guinness World Records page summary
(via search) confirming the caption verbatim and 2.2 billion views as of 15 March
2022, posted 9 December 2019.
**RECONSTRUCTION:** the shot-by-shot breakdown below (mirror rig, fake leg,
reveal timing) is reconstructed from published breakdowns — the same material the
earlier shorts-01 dive used. It is NOT frame-observed in this session: a text
fetch of a TikTok page returns metadata, not frames. This dive re-verifies
shorts-01 against fresh fetched metadata rather than replacing its shot list.
This video is NOT a music post (comedy/illusion; original sound + chimes).

## Evidence — description, verbatim from the fetched TikTok page

> "They rejected my application to Hogwarts but I still found a way to be a
> wizard. 🧹#illusion #magic #harrypotter"

Music field, verbatim from the fetch: "Zach Kings Magic Broomstick".

## Structure — beats as established by published breakdowns (RECONSTRUCTION)

| Beat | On screen (per published breakdowns) | Edit |
|---|---|---|
| 0:00–0:02 | Zach, side-on in Gryffindor-style robe, apparently hovering mid-air above a sunny parking lot on a broom. Camera tracks left-to-right. | One continuous tracking shot; the impossibility is the whole frame. No cut, no caption. |
| 0:02–0:07 | He keeps "flying" past pavement and parked cars; robe flows. | Still one take. The fantasy is held for ~7 seconds with no wink. |
| ~0:07 | "Got a Nimbus 2000." (line verified in two independent summaries) | — |
| ~0:07–0:12 | **Reveal:** camera lowers; he is standing on a longboard, a vertical mirror beneath him reflecting the pavement, a prop fake leg hanging from it. "Longboardium Leviosa!" | Reframe, not a hard cut — the same take reframes from magic to mechanics. |
| ~0:12–0:18 | Smiles, rides away on the skateboard, robe flowing. | Ends in motion, mid-glide — last frame rhymes with the first, which helps the loop. |

## What direct observation caught (new vs the reconstructions)

1. **The platform's own play counter is broken for this video.** The fetched
   page returns `plays: -1894967296`. That is a signed-32-bit overflow of a true
   count near 2.4 billion (2,400,000,000 − 2^32 = −1,894,967,296 — exactly the
   fetched value). Two consequences: (a) any system that scrapes TikTok play
   counts must treat counts above ~2.147B as overflow-corrupt, not as data;
   (b) the view figures quoted across sources (2.1B, 2.2B, 2.4B) disagree partly
   because the live counter itself wraps. The earlier deep dive quoted "~2.4B
   views / ~245M likes" — the freshly fetched like count is 29.7M, NOT 245M.
   The 245M figure appears to be a confusion (possibly total account likes or a
   different metric). **Fresh fetch corrects the dive: 29.7M likes, 802.6K
   comments, 1.1M shares, 1.01M saves as of 2026-11-29.**
2. **Saves are ~3.4% of likes (1.01M saves / 29.7M likes) — high for a
   wordless clip.** The playbook's save analysis is carousel-focused; this shows
   saves matter on short video too, and TikTok exposes the number directly.
3. **No captions at all — confirmed by absence.** The fetched page has no caption
   track, no on-screen-text field, and the video's two spoken lines are jokes,
   not information. The playbook's caption-height rule (55–70%) is simply
   inapplicable to the most-viewed TikTok of all time. The "no captions" output
   is not an edge case; it is the winning format for visual-first clips.

## Captions / cuts / sound

- **Captions:** none burned in (directly supported: no caption data in the page
  fetch; breakdowns describe no on-screen text). The post caption does the
  hook's copywriting job.
- **Cuts:** ~0 hard cuts (reconstruction, per breakdowns). The content of the
  frame changes (magic → mechanics) instead of the edit changing.
- **Sound:** original music "Zach Kings Magic Broomstick" + magical chimes
  (directly observed music field). Not a trending sound — the visual is the trend.

## Playbook check

- CONFIRMS §1.8 (wordless wins the all-time short lists; explicit "no captions"
  output needed) and §2 (visual hook in frame 1; no greeting).
- CONFIRMS §3 (loop design: end frame rhymes with start frame; no outro card).
- CORRECTS the earlier shorts-01 dive's like count (245M → 29.7M fetched) and
  adds the overflow warning for play counts >2.147B.

## Limits

- No frames were watched; shot timings (~0:07 reveal) come from published
  breakdowns, not measurement. View count cannot be stated from the fetch
  (negative overflow value); 2.2B (Guinness, Mar 2022) and 2.4B (Dexerto, Sep
  2025) are secondary-source figures as of their dates.
