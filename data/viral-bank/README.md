# Viral Bank — README

**What this is:** a structured dataset of viral posts, built 2026-11-29 by 6 research
agents (5 area studies + 1 bank builder) as the knowledge base the AI learns from,
then extended the same day by a 4-agent gap-fill program (URL verification, thin
formats, flop-vs-viral, direct observation). Research only — no code, no posts were
created by us, nothing was published.

## Files

| File | What it is |
|---|---|
| `bank.json` | 1,988 entries, one JSON object per post (schema below) |
| `bank.csv` | Same 1,988 entries as CSV (same header/order as JSON) |
| `COUNTS.md` | Counts by platform/category/format/platform×format, method, limits |
| `*-entries.json` | Per-area contribution files from the original build: `youtube-entries.json` (130), `shorts-entries.json` (151), `instagram-entries.json` (154), `facebook-x-entries.json` (155), `captions-entries.json` (80) |
| `gap1-url-upgrades.json` | 51 URL/count upgrades applied to existing entries (gap-fill) |
| `gap3-thin-formats-entries.json` | 127 new entries: stories, screenshot-reposts, live-clips, threads (gap-fill) |
| `gap4-flop-entries.json` | 31 new entries: 17 flops + 14 viral counterparts (gap-fill) |
| `gap5-observed-entries.json` | 6 new entries from direct observation (gap-fill) |
| `deep-dives/` | 53 original + 8 (gap 3) + 12 (gap 5) = 73 frame-by-frame / slide-by-slide analyses |
| `README.md` | This file (coordinator's final pass, 2026-11-29; updated after gap-fill) |

## Verified counts (recomputed by the gap-fill coordinator, 2026-11-29)

- **Total entries: 1,988** (1,824 original + 164 gap-fill: 127 thin-format + 31 flop-set + 6 observed). JSON and CSV reconcile exactly (1,988 rows each).
- **True duplicates: 0** (no two entries share creator + title + platform).
- **Unique URLs: 1,384** (604 entries share a URL with at least one other entry —
  see "URL quality" below).
- **Hooks:** 328 entries carry a verbatim-verified hook; the rest have `hook: null`
  (never fabricated).
- **View counts:** 68 entries carry `view_count`; **like counts:** 24 entries carry
  `like_count` (both added by gap-fill; all are dated snapshots, never live facts).
- **Outcomes:** 17 entries marked `outcome: "flop"`, 14 marked `"viral"` (the
  flop-vs-viral contrast set); all other entries have `outcome: null`.

### By platform

| platform | entries | direct post URL |
|---|---|---|
| instagram | 789 | 692 |
| youtube | 472 | 200 |
| facebook | 239 | 225 |
| tiktok | 225 | 33 |
| x | 181 | 9 |
| threads | 28 | 24 |
| twitch | 24 | 0* |
| linkedin | 15 | 0 |
| reddit | 15 | 0* |

\* Twitch entries point at list pages (Twitch clip IDs are not exposed in the
searchable sources used); Reddit entries point at subreddit/list pages; none has
a direct comment-thread URL.

### By format

| format | entries |
|---|---|
| short-video | 1,038 |
| long-video | 368 |
| carousel | 203 |
| text | 119 |
| picture-text | 99 |
| story | 41 |
| thread | 40 |
| live-clip | 40 |
| screenshot-repost | 40 |

### By category (39 categories)

Largest: comedy 297 (14.9%), food 166, music 165 (pre-existing only — no music
entries were added by gap-fill, per user instruction), sports 133, money 121,
health 99, gaming 95, relationships 82, lifestyle 81, animals 75, news 66,
cars 65, business 60, geography 50, faith 44, education 43, science 40,
true-crime 36, motivation 34, tech 32, history 31, beauty 17, mystery 15,
politics 14, fitness 13, home 13, viral-post 12, facts-list 11, what-if 11,
fashion 10, documentary 9, real-estate 9, wedding 7, books 6, gardening 6,
horror 5, travel 5, productivity 5, photography 5.
Largest single named creator: LEMMiNO 39 (2.0%); 50 entries have creator "unknown".
Caps held: no category over 25%, no creator over 15%.

## Schema (one entry)

```json
{
  "platform": "youtube | tiktok | instagram | facebook | x | threads | linkedin | reddit | twitch",
  "category": "comedy | money | ... (39 values, lowercase)",
  "format": "long-video | short-video | story | carousel | picture-text | text | screenshot-repost | live-clip | thread",
  "creator": "channel / account name (or \"unknown\")",
  "title": "video title or post first line",
  "url": "direct post URL where available; otherwise the verified list page where the post was found",
  "date_found": "2026-11-29",
  "hook": "verbatim first line/seconds if verified, else null — NEVER fabricated",
  "caption_style": "short label, e.g. \"karaoke word-by-word, yellow highlight, bottom-center\" (or null)",
  "edit_tags": ["jump-cut", "b-roll", "loop", "..."],
  "duration_seconds": 42,          // integer or null
  "why_it_worked": "one line",
  "view_count": 2400000000,         // integer or null — NEW (gap-fill); dated snapshot, source in the gap-1 file
  "like_count": 29500000,           // integer or null — NEW (gap-fill); dated snapshot
  "outcome": "viral | flop | null"  // NEW (gap-fill); only the 31 flop-set entries are non-null
}
```

`twitch` was added as a platform value by gap-fill: 24 live-clips that were
filed under `youtube` in the thin-formats worker's file were reclassified to
`twitch` at merge time (the clips are Twitch-native; the title still names the
clip). `view_count`, `like_count`, and `outcome` are optional fields, `null`
unless the gap-fill verified a value; every entry carries all 15 keys.

## URL quality — read this before using the bank

Entries fall into two grades (pattern used for this count — see note below):

- **Grade 1 — direct post URL (1,183 entries, 59.5%):** the `url` opens the post
  itself (youtube.com/watch or /shorts, tiktok.com/@handle/video/<id>,
  instagram.com/p|reel, facebook.com/reel or /posts/ or /videos/, x.com/status,
  threads.com/@handle/post/, …). Strongest on Facebook (225/239), Instagram
  (692/789), Threads (24/28).
- **Grade 2 — list-page URL (805 entries, 40.5%):** the `url` is a verified list
  article (e.g. a most-viewed-TikTok list, a Dexerto ranking) and the entry is
  identified by creator + title + platform. No URL or ID was guessed. Weakest on
  TikTok (only 33/225 direct), X (9/181 direct), Twitch (0/24), Reddit (0/15),
  LinkedIn (0/15). **Re-verify any Grade 2 entry before customer-facing use.**

**Why three different Grade-1 numbers exist.** The original README reported
1,089 (60%); the gap-1 worker's recompute gave 1,115 (61.1%); this file reports
1,183 (59.5% of the larger merged bank). The differences are pattern strictness,
not data changes: this count also treats `facebook.com/<page>/videos/<id>` and
bare `facebook.com/reel/<id>` URLs as direct (they are direct video-post URLs),
and the merged bank has 164 more entries, most of them Grade 2. The pattern used
here is documented in the merge script (`/tmp/merge_gaps.py`, coordinator's
working file) and reproduced in COUNTS.md. On the original 1,824 entries this
same pattern gives 1,159 Grade 1 (63.5%).

**Gap-fill data fixes applied at merge (documented, no entries deleted):**
- 3 entries reclassified `linkedin` → `instagram`: their URLs are Instagram
  reels (Christian Di Bratto ×2, AIfounded ×1) — the post lives on Instagram
  even though its subject is LinkedIn content.
- 24 entries reclassified `youtube` → `twitch` (see Schema above).
- Gap-fill upgraded 17 URLs to direct post URLs and added 37 view counts and
  24 like counts to existing entries (see `gap1-url-upgrades.json`).

## What the sibling files really are (coordinator's audit)

- `youtube-entries.json` (130): all posts; 130/130 merged into the bank.
- `shorts-entries.json` (151): all posts; 82 merged, 69 skipped as duplicates.
- `instagram-entries.json` (154): all posts; 154/154 merged.
- `facebook-x-entries.json` (155): **only 12 are posts.** The other 143 are hook
  banks, template lists, policy articles, and tool docs (Google Docs, PDFs, Meta
  newsroom) — useful research sources, not post records. Only the 12 post entries
  were merged. The file is kept on disk as a research source; do not cite its
  155 count as "155 posts".
- `captions-entries.json` (80): **0 are posts.** All are caption-tool/blog articles
  (Ascynd, ClipFlame, …) documenting caption *styles*. 0 merged as posts; kept as
  a style reference for the caption work.
- Gap-fill contribution files (`gap1-*`, `gap3-*`, `gap4-*`, `gap5-*`): all
  entries merged (164 total) except none skipped — 0 duplicates found at merge.

## Method (how entries were found)

Public sources only: `browser.search`, `browser.open`, `social.search` on public
posts, list articles, and public breakdowns. No login walls, no private accounts,
no bypassing protections. Gap-fill added: direct fetching of public post pages
where reachable (Instagram post pages fetch fully; TikTok video pages return full
metadata ~60% of the time and empty shells otherwise; x.com is policy-blocked in
this environment; YouTube watch pages return description + chapters but no counts
or transcript). No video was watched directly in a player; deep-dive timelines
are reconstructions from published breakdowns/transcripts unless marked directly
observed (12 gap-5 dives rest on fetched transcripts/metadata/post text). No
entry was invented: entries that could not be verified were dropped.

## Limits (honest)

- TikTok and X are the hard gaps (see URL quality above). X cannot be verified
  at all in this environment (policy block on x.com).
- Instagram/Facebook are login-walled in a live browser but well covered via
  `social.search` public posts with exact URLs — and Instagram post pages are
  in fact directly fetchable here (gap 5).
- Reels skew to cooking (38/65) — that is what the platform's search returned,
  not the true distribution of viral Reels.
- Story (41), live-clip (40), screenshot-repost (40), thread (40) formats are
  now solid samples, but stories were never observed live (they expire in 24h
  and are login-walled; all story entries are Grade 2 from teardown/case-study
  pages).
- View/like counts are dated snapshots from their sources (Aug 2025–Nov 2026)
  and have moved since; TikTok play counts above ~2.1B overflow to negative
  values on TikTok's own pages (signed-32-bit) and must be treated as corrupt.
  One earlier like count was caught wrong by direct fetch (245M claimed vs
  29.7M actual) — treat every count as a snapshot.
- Caption-style coverage in the bank itself is thin (the captions sibling file
  was not mergeable as posts) — use `docs/research/captions-editing.md` and
  `docs/CAPTION-MONEYPRINTER-SPEC.md` for caption knowledge instead.
- No Haitian Creole / Spanish patterns were studied (dropped per user
  instruction, 2026-11-29) and no music-category research was done in gap-fill
  (dropped per user instruction); the 165 pre-existing music entries were kept
  untouched, never deleted.
- Survivorship bias is now partially addressed by the 17-entry flop set, but
  the flop set is YouTube-only (TikTok/X view counts are not exposed in public
  text search) and "flop" is relative — MrBeast's flop still had 21.3M views.
- No retention/watch-time data anywhere — counts cannot separate bad packaging
  from bad content.

## How the AI will consume it

The bank is training/reference data, not runtime config. Intended uses:

- **Hook library:** `SELECT hook FROM bank WHERE hook IS NOT NULL AND platform = ?
  AND category = ?` — real opening lines per niche, for the prompt pack and the
  judge's hook scorer. (328 hooks are verbatim-verified; never present a null
  hook as a quote.)
- **Pattern lookup:** filter by `format` + `category` + `edit_tags` to answer
  "how do viral X in category Y edit?" — e.g. `format=carousel AND category=money`
  returns the save-trigger patterns the playbook summarises.
- **Deep dives as few-shot material:** `deep-dives/*.md` are shot/slide lists with
  timestamps — feed a dive to the video planner as the structural template for a
  new video in the same niche/format. Gap-5 dives are the most reliable (fetched
  transcripts/metadata); older dives are reconstructions, marked ≈.
- **Negative examples:** `WHERE outcome = 'flop'` — 17 real flops with their
  viral twins; the flop-vs-viral doc names the differentiating factor per pair.
  Use them to train the judge on what NOT to do.
- **Counts as dated snapshots only:** `view_count`/`like_count` rank entries
  within a source-date, never as live facts; never use a count above ~2.1B from
  TikTok at face value (32-bit overflow).
- **Negative examples:** entries with `hook: null` and thin `edit_tags` are
  catalog-level only — do not use them as evidence for a specific claim.
- **Example query (Python):**
  ```python
  import json
  bank = json.load(open('data/viral-bank/bank.json'))
  hooks = [e for e in bank if e['hook'] and e['platform'] == 'instagram'
           and e['category'] == 'money' and e['format'] == 'carousel']
  flops = [e for e in bank if e.get('outcome') == 'flop']
  ```

## Related docs

- `docs/VIRAL-PLAYBOOK.md` — the synthesised playbook (hooks, retention, editing
  grammar, per-platform/category patterns, what to build first).
- `docs/research/GAP-FILL-REPORT.md` — the gap-fill program's per-gap results
  and proposed playbook amendments (the playbook itself was NOT edited).
- `docs/research/flop-vs-viral.md` — 17 matched flop-vs-viral pairs + synthesis.
- `docs/CAPTION-MONEYPRINTER-SPEC.md` — caption + MoneyPrinterTurbo customization spec.
- `docs/research/` — the five area studies behind the playbook.
- `docs/DESIGN-SPECS.md`, `docs/TEMPLATE-BANK.md` — existing design/template docs
  (not edited by this program).
