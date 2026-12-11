# Gap-Fill Report — Viral Bank, 2026-11-29

Coordinator's final pass. Four workers ran in parallel with the P0 build
(research only — no code was touched anywhere in this program). One planned
gap was cancelled before it started; one scope cut was applied mid-run. Both
are recorded below, not hidden.

## What changed in the bank

| | Before | After |
|---|---|---|
| Total entries | 1,824 | **1,988** (+164) |
| Grade 1 (direct post URL) | 1,089 reported / 1,159 recomputed* | **1,183 (59.5%)** |
| Grade 2 (list-page URL) | 735 | **805** |
| Verbatim-verified hooks | 272 | **328** |
| Entries with view_count | 0 | **68** |
| Entries with like_count | 0 | **24** |
| Entries with outcome (viral/flop) | 0 | **31** (14 viral / 17 flop) |
| Deep dives | 53 | **73** |
| Platforms | 8 | **9** (twitch added) |
| Story / thread / live-clip / screenshot-repost | 6 / 12 / 10 / 6 | **41 / 40 / 40 / 40** |

\* Three Grade-1 figures exist because the pattern differs: the original README
reported 1,089; the gap-1 worker's narrower recompute gave 1,115; this report's
broader pattern (also counting `facebook.com/<page>/videos/<id>` and bare
`facebook.com/reel/<id>`, which are direct video-post URLs) gives 1,159 on the
original 1,824 and 1,183 on the merged 1,988. The pattern is documented in
README.md and COUNTS.md. The merged bank's Grade-1 share is lower (59.5% vs
63.5%) because the 164 new entries are mostly Grade 2.

No entries were deleted. Zero duplicates found at merge. JSON and CSV reconcile
exactly (1,988 rows each).

## Gap 1 — Verify weak URLs + view counts (worker: done)

- Baseline recomputed: 1,115 Grade 1 / 709 Grade 2 on the original bank (worker).
- **17 URLs upgraded** to direct post URLs: TikTok 6 (Zach King ×3 incl. Magic
  Ride `6768504823336815877`, James Charles Christmas Party), X 6 (Boseman,
  Obama Mandela, Carter Nuggs, Biden "new day"), YouTube 5 (MrBeast Squid Game
  `0e3GPea1Tyg`, Last to Leave Circle, Hotel Room, Charlie Bit My Finger,
  Evolution of Dance).
- **37 view counts, 24 like counts added** (Wikipedia most-viewed/most-liked,
  LurkAPI Oct-2026, TokConnect Oct-2026, Dexerto, Filmora; MrBeast counts
  refreshed to fresher channel-page figures, e.g. Squid Game 983M).
- Coverage: 51 of 593 non-music Grade-2 entries (~9%). Not attempted:
  Instagram/Threads/LinkedIn/Reddit Grade-2 (brief prioritised TikTok/X/
  YouTube/Facebook).
- Could not find: ~146 TikTok (canonical video URLs aren't embedded in indexed
  articles beyond the famous top-10), ~98 X (articles quote tweets without
  status URLs), ~193 YouTube (creator-listicle rows with no per-video URL),
  Facebook 0 URLs (source article strips its video links in text extraction).
- Deliberately NOT applied: 5 bank entries carry old ThreadReader URLs that
  embed tweet IDs, from which `x.com` URLs could be derived. The brief forbids
  constructing URLs; the IDs remain in the stored URLs for a later explicit call.
- Noted for the bank: Zach King's "Wet Wall Illusion" and "Paint Loop" are the
  same video — both entries now carry the same URL (kept as two entries; the
  duplicate is a cataloguing artifact, not a new duplicate).
- Noted: LurkAPI reports 4 Wikipedia top-30 tweets are deleted; the bank's
  Biden election-win entry points at a deleted tweet.

## Gap 2 — Haitian Creole + Spanish patterns (CANCELLED)

Dropped entirely per user instruction (2026-11-29 10:58 EST): English only.
The worker was closed before producing anything — no `creole-spanish.md`, no
entries, nothing to clean up. **The playbook's open item stands**: no
non-English patterns have been studied, and this must be resolved before any
Creole (or Spanish) influencer launches.

## Music scope cut (applied mid-run, all workers)

Per user instruction (2026-11-29 10:58 EST): no music research anywhere.
Gap-1 removed 26 already-researched music entries from its output (which is
why YouTube like counts are 0 — the only exact like count found, "See You
Again" 47.2M, was a music entry). Gap-3 swapped a planned Snoop Dogg live-clip
for a gaming stream; gap-4 and gap-5 contain zero music entries. The 165
pre-existing music entries in the bank were kept untouched, never deleted —
the cut applies to new research, not to the existing catalog.

## Gap 3 — Thin formats (worker: done)

| Format | Before | Added | After | Target |
|---|---|---|---|---|
| story | 6 | 35 | 41 | ≥40 ✓ |
| screenshot-repost | 6 | 34 | 40 | ≥40 ✓ |
| live-clip | 10 | 30 | 40 | ≥30 ✓ |
| thread | 12 | 28 | 40 | ≥30 ✓ |

- 127 new entries, 52 verbatim hooks, 24 direct post URLs (rest Grade 2 per
  bank convention). 8 deep dives (2 per format) in `deep-dives/gap3-*`.
- Top pattern per format: **story** — text in frame + middle-third safe zone,
  first card must work as a complete ad, creator-led beats brand-made;
  **screenshot-repost** — test on X, distribute as screenshot (handle/likes/
  timestamp preserved as proof; image format earns multiples of a typed post's
  reach, 47 → 185,834 impressions in one case); **live-clip** — stakes before
  the moment + reaction bigger than the event, rawness is the format;
  **thread** — hook = specific number + time + constraint, proof before advice,
  one idea per post so each post survives being screenshotted alone.
- Limits: stories are the weakest grade (never observed live — ephemeral,
  login-walled; all 35 from teardown/case-study pages); live-clips were filed
  under `youtube` by the worker and reclassified to `twitch` at merge (24
  entries); X threads are reconstructions from verbatim openers, bodies after
  the opener inferred, not read in full.

## Gap 4 — Flop-vs-viral contrast set (worker: done)

- **17 matched pairs, 31 entries** (17 flops + 14 viral counterparts; 3 viral
  twins already in the bank were omitted after a creator+title check).
  All YouTube. Ratios 2.3x (MrBeast) to 4,059x (Lemon Lads); 15 of 17 exceed 20x.
- 5 most common flop factors: (1) no stakes / no payoff in the premise or
  opening (7 pairs); (2) topic too narrow, obscure, or off-brand (6);
  (3) inward-facing or promotional content (4 — sharpest single data point:
  Lemon Lads sponsored Short, 10,932 vs 44,369,818 views); (4) no curiosity
  gap / surprise / contrast in the title-premise (4); (5) depth mismatch —
  thin idea in the channel's thin format (5), with the caveat that Short-vs-
  Short pairs (31–4,059x gaps) prove format alone never explains a flop.
- How "flop" was established: public lifetime view counts from vidIQ channel
  pages (most- vs least-viewed within the most recent 48 uploads), except Pair 1
  (FastCompany's reporting of MrBeast's own first-22.5-hour screenshot) and
  Pair 13's viral count (youtuber.wiki/creatorrecon). "Flop" is strictly
  relative — MrBeast's flop had 21.3M views in 22 hours.
- Limits: YouTube-only (TikTok/X view counts aren't exposed in public text
  search); no retention/watch-time data; age confound flagged where the flop
  had <7 days to accumulate; factors are readings, not causes (only MrBeast
  and the Jaden Young case carry a creator's own diagnosis); one inferred
  field (Graham Stephan's viral recorded as long-form, length not in source).
- One entry's URL is a FastCompany article, not the video — Grade 2 by
  convention; the view count is what the article reported.

## Gap 5 — Fresh direct observation (worker: done)

- **12 deep dives** (`deep-dives/gap5-observed-*`): YouTube 3, TikTok 3,
  Instagram 2, Facebook 2, X 2. 11 of 12 rest on directly fetched primary
  text/metadata (transcripts, thread text, TikTok metadata, IG/FB post pages);
  1 partial (Zach King "Hiding Spots" — empty TikTok shell, Dexerto fallback).
  6 new bank entries; the other 6 dives cover posts already in the bank.
- No video was watched in a player — frame/caption/cut timing remains
  reconstruction in every file. The floor is higher than before (fetched
  transcripts, chapter lists, metadata, post text), the ceiling is the same.
- **Reachability log (this environment, 2026-11-29):** withtranscript.ai works
  per-video (MrBeast full transcript, 243 lines; Zack D. "No transcript
  available"); youtube.com/watch fetches (description + chapters, no counts,
  no transcript); TikTok video pages return full metadata ~60% of the time,
  empty shells otherwise; Instagram post pages fetch fully (slide summaries,
  comment threads); facebook.com/reel fetches (visual summary + engagement);
  **x.com is policy-blocked** (hard block, not retried) — X reachable only via
  mirrors/search; Dexerto/Fstoppers/Guinness and similar fetch fully.
- **Three things direct observation caught that reconstructions missed:**
  1. TikTok's play counter overflows above ~2.1B views (Zach King broom returns
     `plays: -1,894,967,296` = 2.4B − 2³²). Any scraper must treat play counts
     >2.147B as corrupt. Also an earlier dive's like count was wrong: ~245M
     claimed vs 29.7M actually fetched.
  2. The playbook's reachability map is inverted for two platforms: Instagram
     post pages ARE directly fetchable here; x.com is NOT. TikTok is neither
     open nor closed (~40% empty returns — a scraping pipeline needs a
     secondary-source fallback).
  3. Three playbook rules are wrong as stated: chapter rhythm is not 2–5 min
     (Zack D. runs 19 chapters in ~10 min, ~30s each); Kurzgesagt withholds its
     payoff until the final third (the dread section is setup, not failure);
     top TikTok winners have ZERO burned-in captions — "no captions" is the
     winning format, not an edge case. Bonus: the two herfirst100k carousels
     form a within-creator flop-vs-viral pair (story + conflict: 6,159 likes,
     4,513 comments vs one claim repeated 8×: 923 likes, 335 comments) — and
     the keyword CTA manufactures a scepticism thread the playbook doesn't
     mention.

## Top findings that change what the AI should do

1. **Treat every count as a dated snapshot.** One like count was caught wrong
   by a factor of 8; TikTok counts above 2.1B are corrupt by overflow. The
   judge and any ranking must never present a bank count as a live fact.
2. **"No captions" is a first-class output, not an edge case.** The top
   TikTok winners carry no burned-in captions; the caption engine needs an
   explicit no-captions mode (already in the P0 spec — this raises its priority).
3. **Payoff timing is niche-shaped, not universal.** Kurzgesagt withholds the
   payoff to the final third and wins; the "first payoff in the first minute"
   rule needs to become a per-niche parameter, not a global rule.
4. **Chapter/segment rhythm is ~30s in fast explainers, not 2–5 min.**
   Retention structure must be a per-niche parameter (the playbook already
   says pacing is per-niche; the numbers change).
5. **Flops are packaging failures first.** The 5 flop factors are almost all
   premise/title/opening failures — the judge's hook score and the swap-the-
   noun test now have 17 real negative examples behind them. Promotional /
   inward-facing content is the sharpest single flop signal (10,932 vs
   44,369,818).
6. **Screenshot-repost is a proven distribution mechanic, not just a format:**
   test on X, distribute as screenshot; the screenshot's preserved
   handle/likes/timestamp is the proof that earns the reach.
7. **Reachability is now mapped:** Instagram fetchable, X blocked, TikTok
   ~60% reliable. Any future scraping/discovery pipeline must be built around
   that map, with secondary sources as fallback — not assumed uniform access.

## Proposed amendments to docs/VIRAL-PLAYBOOK.md (NOT applied — for the next build)

1. §0/§13 reachability: Instagram post pages ARE directly fetchable here;
   x.com is policy-blocked; TikTok ~60% per-video. Replace the reachability
   table with the gap-5 log.
2. Chapter rhythm: change "2–5 minutes" to "~30s–5 min, per-niche parameter"
   (Zack D. evidence).
3. Payoff rule: change "first payoff in the first minute" to "first payoff
   timing is per-niche; some formats withhold to the final third" (Kurzgesagt
   evidence). Keep the 5s+ dead-stretch flag.
4. Captions: elevate "no captions" from edge case to a first-class output
   alongside the 8 templates (top TikTok winners carry none).
5. Judge: add the flop set as negative training (17 pairs) and the promotional/
   inward-facing flop signal as a check.
6. Bank usage: counts are dated snapshots; TikTok >2.1B corrupt; Grade-1
   figure is 1,183 (59.5%) under the documented pattern; 3 LinkedIn rows
   reclassified to Instagram; Twitch is now a 9th platform value.
7. Creole/Spanish research remains an open item (dropped per user instruction,
   not completed) — do not present the playbook as covering non-English
   patterns. Music research was cut the same way; the 165 pre-existing music
   entries were kept, not studied further.

## Remaining limits (carried forward)

- TikTok (~146) and X (~98) Grade-2 entries still un-upgraded; each needs an
  individual search. X cannot be verified in this environment at all.
- Stories never observed live; all 35 new story entries are Grade 2.
- Flop set is YouTube-only; no retention data anywhere.
- No Creole/Spanish patterns; no new music research.
- No video watched directly in a player (transcripts/metadata/post text only).
- Counts are dated snapshots (Aug 2025–Nov 2026 sources) and have moved.
