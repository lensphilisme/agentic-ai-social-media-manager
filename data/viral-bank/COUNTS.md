# Viral Bank — Counts and Method

**Total entries: 1,988** (1,824 original + 164 gap-fill, all `date_found: 2026-11-29`)

## By platform
| Platform | Entries | Direct post URL | Grade 2 |
| --- | --- | --- | --- |
| Instagram | 789 | 692 | 97 |
| YouTube | 472 | 200 | 272 |
| Facebook | 239 | 225 | 14 |
| TikTok | 225 | 33 | 192 |
| X | 181 | 9 | 172 |
| Threads | 28 | 24 | 4 |
| Twitch | 24 | 0 | 24 |
| LinkedIn | 15 | 0 | 15 |
| Reddit | 15 | 0 | 15 |
| **Total** | **1,988** | **1,183 (59.5%)** | **805** |

Direct-URL pattern used (documented in README.md): youtube.com/watch?v=,
youtu.be/, youtube.com/shorts/, tiktok.com/@handle/video/<id>,
instagram.com/p|reel|reels/, facebook.com/reel/ or /<page>/(posts|videos)/ or
/watch/?v=, x.com|twitter.com/<handle>/status/<id>,
threads.com/@handle/post/, linkedin.com/posts/, reddit.com/r/<sub>/comments/.
On the original 1,824 this same pattern gives 1,159 Grade 1 (63.5%); the
gap-fill's 164 new entries are mostly Grade 2, which lowers the share.

## By category
| Category | Entries |
| --- | --- |
| comedy | 297 |
| food | 166 |
| music | 165 |
| sports | 133 |
| money | 121 |
| health | 99 |
| gaming | 95 |
| relationships | 82 |
| lifestyle | 81 |
| animals | 75 |
| news | 66 |
| cars | 65 |
| business | 60 |
| geography | 50 |
| faith | 44 |
| education | 43 |
| science | 40 |
| true-crime | 36 |
| motivation | 34 |
| tech | 32 |
| history | 31 |
| beauty | 17 |
| mystery | 15 |
| politics | 14 |
| fitness | 13 |
| home | 13 |
| viral-post | 12 |
| facts-list | 11 |
| what-if | 11 |
| fashion | 10 |
| documentary | 9 |
| real-estate | 9 |
| wedding | 7 |
| books | 6 |
| gardening | 6 |
| horror | 5 |
| travel | 5 |
| productivity | 5 |
| photography | 5 |
| **Total** | **1,988** |

## By format
| Format | Entries |
| --- | --- |
| short-video | 1,038 |
| long-video | 368 |
| carousel | 203 |
| text | 119 |
| picture-text | 99 |
| story | 41 |
| thread | 40 |
| live-clip | 40 |
| screenshot-repost | 40 |
| **Total** | **1,988** |

## Platform x format
| Platform | short-video | long-video | carousel | text | picture-text | thread | live-clip | story | screenshot-repost |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Instagram | 500 | 0 | 199 | 0 | 20 | 0 | 5 | 41 | 24 |
| YouTube | 95 | 367 | 0 | 0 | 0 | 0 | 10 | 0 | 0 |
| Facebook | 201 | 0 | 0 | 0 | 35 | 0 | 1 | 0 | 2 |
| TikTok | 222 | 1 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| X | 14 | 0 | 0 | 97 | 32 | 35 | 0 | 0 | 3 |
| Threads | 4 | 0 | 2 | 9 | 2 | 5 | 0 | 0 | 6 |
| Twitch | 0 | 0 | 0 | 0 | 0 | 0 | 24 | 0 | 0 |
| LinkedIn | 0 | 0 | 0 | 10 | 0 | 0 | 0 | 0 | 5 |
| Reddit | 2 | 0 | 0 | 3 | 10 | 0 | 0 | 0 | 0 |
| **Total** | **1,038** | **368** | **203** | **119** | **99** | **40** | **40** | **41** | **40** |

## Gap-fill changes (2026-11-29, same day as the original build)

| Change | Count |
|---|---|
| New entries added (thin formats 127 + flop set 31 + observed 6) | +164 |
| URLs upgraded to direct post URLs (gap-1) | 17 |
| View counts added (gap-1) | 37 (68 entries now carry one) |
| Like counts added (gap-1) | 24 (24 entries now carry one) |
| Entries reclassified `linkedin` → `instagram` (URL is an IG reel) | 3 |
| Entries reclassified `youtube` → `twitch` (Twitch-native clips) | 24 |
| Entries deleted | 0 |
| Duplicates found at merge | 0 |
| Hooks now verbatim-verified (was 272) | 328 |
| Deep dives (was 53) | 73 |

New optional schema fields (all entries carry them, `null` unless verified):
`view_count`, `like_count`, `outcome` (`"viral"`/`"flop"`/null). `twitch` added
as a platform value. No music entries were added by gap-fill (per user
instruction); the 165 pre-existing music entries were kept untouched.

## Method

Public sources only — no login walls, no private accounts, no bypassing protections. Entries were gathered with `browser.search` / `browser.open` over public list pages and articles (Wikipedia most-viewed/most-liked lists, Dexerto, RouteNote, TrendReport, Financer, Filmora, ScrollSonar, Revid, Streamforge, Tom Sharman, and others) and with `social.search` (Instagram/Facebook/Threads, engagement-ranked) for the bulk of the Instagram/Facebook entries.

Each entry is a real public post/video actually found. `hook` is a verbatim first line/seconds only where verified in the source; otherwise `null` — hooks were never fabricated. `caption_style` is usually `null`; `edit_tags` and `why_it_worked` are the cataloguer's classification/analysis, not verbatim quotes. `date_found` is always 2026-11-29; no publish date is stored (there is no publish-date field).

**URL convention.** Where a search/social result returned an exact post URL verbatim (e.g. `youtube.com/watch?v=...`, `instagram.com/reel/...`, `facebook.com/reel/...`, `threads.com/@.../post/...`, `x.com/.../status/...`), that exact URL is used. Where a verified list/article page did not expose per-video canonical URLs in text search (e.g. Wikipedia list pages), the `url` is the verified source list page where the entry was found, and the entry is identified precisely by creator + title + platform. No video IDs or URLs were guessed or constructed — with one deliberate, documented exception noted by the gap-1 worker and NOT applied: 5 bank entries carry old ThreadReader URLs that embed tweet IDs, from which `x.com` URLs could be derived; the merger did not apply that derivation (it would be constructing URLs from stored IDs) and leaves the decision to a later explicit call. Dedupe is by exact URL and by (platform, creator, title). Social-sourced posts have no native title, so `title` is a short descriptive label derived from the verified post summary.

**Gap-fill method.** Four workers in parallel (URL verification, thin formats, flop-vs-viral, direct observation; the planned Creole/Spanish worker was cancelled per user instruction before producing anything). Each wrote its own contribution file; the coordinator merged them sequentially into `bank.json`/`bank.csv`, re-verified reconciliation (1,988 rows each, 0 duplicate creator+title+platform), and recomputed all counts. Gap 5 fetched public post pages directly where reachable (Instagram post pages, TikTok video metadata, YouTube descriptions/chapters, transcript sites) and marked its dives directly-observed vs reconstruction.

## Sibling contribution files consumed

| File | Entries | Merged | Skipped as duplicate | Skipped (not a post) |
| --- | --- | --- | --- | --- |
| data/viral-bank/youtube-entries.json | 130 | 130 | 0 | 0 |
| data/viral-bank/shorts-entries.json | 151 | 82 | 69 (65 same URL, 4 same post) | 0 |
| data/viral-bank/instagram-entries.json | 154 | 154 | 0 | 0 |
| data/viral-bank/facebook-x-entries.json | 155 | 12 | 0 | 143 |
| data/viral-bank/captions-entries.json | 80 | 0 | 0 | 80 |
| **Total siblings** | **670** | **378** | **69** | **223** |

Of the 1,824 original entries, **1,447 are the bank builder's own** and **377 are merged from siblings** (378 merged minus 1 removed: the sibling copy of Naval Ravikant's 'How to Get Rich' thread, which duplicated the builder's entry under a slightly different title; minus 1 more removed: a duplicate MrBeast '$1 vs $1,000,000 Hotel Room!' entry found twice among the builder's own rows).

Normalization applied to merged entries: platform names lowercased in siblings were mapped to canonical case (YouTube, TikTok, Instagram, Facebook, X); 'YouTube Shorts' -> YouTube, 'Instagram Reels' -> Instagram; format 'short' -> 'short-video'; missing `duration_seconds` filled with `null`; the extra `source` field in shorts-entries.json was dropped (schema allows exactly the 12 fields). Sibling category labels were also normalized to the bank's taxonomy (slash categories such as 'dance/music', 'food/challenge', 'kids/family' folded into their primary category; 'true crime' -> 'true-crime', 'finance' -> 'money', 'automotive' -> 'cars'; 134 entries remapped in total).

**Why facebook-x and captions were only partly merged.** The facebook-x file is mostly hook banks, template lists, policy articles and tool write-ups (e.g. '252 Viral Facebook Post Templates', 'WARNING to (audience) — 125 viral hook templates', Meta's engagement-bait policy article) — resources about viral content, not individual verified posts. Only the 12 entries with a real facebook.com / x.com / twitter.com post URL were merged. The captions file contains 80 caption-style studies and tool/blog articles (e.g. 'Hormozi Captions: Free Preset + Exact Font & Color', Submagic/CapsAI tool pages) with no post URLs at all — caption research, not posts — so 0 were merged. Both files remain on disk for the coordinator to revisit; nothing was deleted.

## Limits and honest gaps

- **TikTok and X were the hard gaps.** `social.search` covers only Instagram/Facebook/Threads, so TikTok/X entries come from browser-search list articles, which rarely expose per-video canonical URLs — hence the source-list-URL convention above. X reached 181 entries only after harvesting the full Wikipedia most-liked and most-retweeted tweet tables plus Nov 2026 viral-post roundups. Gap-fill recovered only 6 more X status IDs and 6 more TikTok video IDs; ~146 TikTok and ~98 X Grade-2 entries remain un-upgraded (each would need an individual search). X is policy-blocked for fetching in this environment, so its 9 direct URLs cannot be verified here.
- **Instagram/Facebook are login-walled in a live browser**, but `social.search` returned verifiable public posts with exact URLs, so those platforms are well covered (Instagram 789, Facebook 239). Gap 5 additionally showed Instagram post pages are directly fetchable here.
- **Some entries have creator 'unknown'** (50) where no handle was returned, mostly social-sourced posts and unattributed viral tweets quoted in roundups.
- **Caption/style coverage is thin in the bank itself**: the captions sibling file was not mergeable as posts (see above), so caption-style detail lives mainly in `caption_style` / `edit_tags` on video entries.
- **The bank is a verified-post catalog, not a view-count database**: only 68 entries carry a view count and 24 a like count, all dated snapshots (Aug 2025–Nov 2026 sources). TikTok play counts above ~2.1B overflow to negative values (signed-32-bit) and must be treated as corrupt; one earlier like count was caught wrong by direct fetch (245M claimed vs 29.7M actual).
- **Story / live-clip / screenshot-repost / thread formats are now solid samples** (41/40/40/40), but stories were never observed live (ephemeral, login-walled; all story entries are Grade 2 from teardown/case-study pages).
- **Comedy is the largest category** at 297 entries (14.9%), well under the 25% cap; the largest single named creator is LEMMiNO with 39 entries (2.0%), well under the 15% cap.
- **Flop set is YouTube-only** and "flop" is relative (MrBeast's flop had 21.3M views); no retention/watch-time data anywhere, so counts cannot separate bad packaging from bad content.
- **No Haitian Creole / Spanish research** (dropped per user instruction) and **no music research in gap-fill** (dropped per user instruction); the 165 pre-existing music entries were kept untouched.

## Files

- `bank.json` — the full catalog (JSON array, 15 fields per entry, no extra keys).
- `bank.csv` — the same entries as CSV (header: platform,category,format,creator,title,url,date_found,hook,caption_style,edit_tags,duration_seconds,why_it_worked,view_count,like_count,outcome; edit_tags semicolon-joined).
- `_raw.jsonl` — working intermediate from the original build (one JSON object per line; original 1,824 entries only, 12 fields — superseded by bank.json for the merged bank).
- `gap1-url-upgrades.json`, `gap3-thin-formats-entries.json`, `gap4-flop-entries.json`, `gap5-observed-entries.json` — gap-fill contribution files.
- `docs/research/GAP-FILL-REPORT.md` — the gap-fill program's report and proposed playbook amendments.
