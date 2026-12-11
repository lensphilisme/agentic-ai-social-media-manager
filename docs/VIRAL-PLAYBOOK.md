# Viral Playbook — How Viral Content Is Actually Made

**Status:** RESEARCH ONLY — no code was changed to produce this document.
**Date:** 2026-11-29. **Amended:** 2026-11-29 (gap-fill — see Amendments log below).
**Research basis:** `docs/research/` (5 area studies, 6 research
agents, ~5 hours of study) + `data/viral-bank/` (1,988 catalogued posts, 73 deep dives, 9 platforms).
**How to use it:** this is the knowledge the AI is fed so it gets better and better.
Each pattern cites its evidence and its evidence tier. Patterns marked **P0** are what
to build first when coding resumes (§12).

## 0. How to read this document — evidence tiers

Not all claims here are equal. Every pattern below carries its tier:

- **Tier A — measured:** a number from a named dataset or a spec measured from
  multiple independent breakdowns that agree (e.g. Videlyze 5,778 TikToks; Socialinsider
  35M Instagram posts; HypeAuditor × ManyChat 6,000 creators).
- **Tier B — observed:** a pattern seen across many named public posts/videos, with
  examples cited in the area studies, but no controlled dataset behind it.
- **Tier C — practitioner consensus:** guides, tool docs, and creator breakdowns agree,
  but guides disagree with each other on exact numbers (both values are reported
  where they conflict).
- **Tier D — reconstructed:** deep-dive timelines rebuilt from published breakdowns,
  transcripts, or chapter lists — **no video was watched directly in a player** by any
  researcher. Timestamps marked ≈. Never treat a Tier D timeline as measured frames.

**Reachability (gap-5 log, this environment, 2026-11-29):** Instagram post
pages ARE directly fetchable here (slide summaries, comment threads);
facebook.com/reel fetches (visual summary + engagement); TikTok video pages
return full metadata ~60% of the time, empty shells otherwise — a scraping
pipeline needs a secondary-source fallback; **x.com is policy-blocked** (hard
block, not retried) — X is reachable only via mirrors/search. No story was
observed live (24h expiry + login wall). Post text in this program comes from
directly fetched post pages where reachable, otherwise from verified secondary
sources that reproduce it verbatim, public search records, or list articles —
each area study says which. The bank's URL quality is graded honestly in
`data/viral-bank/README.md`: 1,183 of 1,988 entries have a direct post URL
(59.5%, under the pattern documented in `README.md` and `COUNTS.md`); 805
point at the verified list page where the post was found (creator + title
identify the entry). **Re-verify any entry before customer-facing use.**

> **Amendment 2026-11-29 (gap-fill):** Corrected reachability — Instagram post pages are directly fetchable here and x.com is policy-blocked (the old claim that all three block anonymous fetching was wrong for Instagram); TikTok is ~60% reliable with secondary-source fallback. Bank counts updated to 1,183/1,988 Grade 1 (59.5%).

**Bank counts are dated snapshots, never live facts** (sources Aug 2025–Nov
2026; counts have moved since). TikTok play counts above ~2.1B are corrupt
(signed-32-bit overflow, e.g. Zach King broom returns −1,894,967,296 for
~2.4B views) — treat any such count as corrupt, not as a real figure. 3
LinkedIn rows were reclassified to Instagram at merge; Twitch is now a 9th
platform value in the bank.

> **Amendment 2026-11-29 (gap-fill):** Bank counts are dated snapshots, not live facts; TikTok counts above ~2.1B are corrupt by signed-32-bit overflow; Grade-1 figure is 1,183 (59.5%) under the documented pattern; 3 LinkedIn rows reclassified to Instagram; Twitch added as a 9th platform.

**One unresolved conflict — the Hormozi caption.** Two agents measured the same
creator differently. The captions agent (4 independent breakdowns) pins: Montserrat
Black, ALL CAPS, white `#FFFFFF`, one keyword `#FFD93D`, black stroke 10px, 1–3 words,
Y≈65%, pop ≤105%. The shorts agent (measured from clips) reports: 1–4 words (median 3),
whole-group swap every ~0.8–1.0s, mixed-case white, emphasis by extra-bold weight only,
*no* karaoke, *no* colour changes — and says the all-caps yellow look is the copy,
not the source. Both may be right at different times (Hormozi's editors and style
changed over the years; the exact font is unconfirmed). **Rule for the build:** treat
them as TWO templates (`hormozi_classic` = caps + yellow keyword; `hormozi_current` =
mixed-case + weight emphasis), A/B them, and let performance decide. Never hard-code
one as "the Hormozi style". This is also why the spec (`docs/CAPTION-MONEYPRINTER-SPEC.md`)
ships 8 templates, not one.

## Amendments — 2026-11-29 (gap-fill)

From `docs/research/GAP-FILL-REPORT.md` (bank 1,824 → 1,988 entries, 53 → 73
deep dives, 8 → 9 platforms). Each amendment is also noted at its point of change.

1. **Reachability (§0, §13):** Instagram post pages are directly fetchable here; x.com is policy-blocked; TikTok ~60% per-video with secondary-source fallback. The old claim that Facebook, X, and Instagram all block anonymous fetching is corrected.
2. **Chapter rhythm (§3, long video):** "sections of 2–5 minutes" → "~30s–5 min, per-niche parameter" (Zack D.: 19 chapters in ~10 min, ~30s each).
3. **Payoff rule (§1.3, §3):** "first payoff in the first minute" → "first payoff timing is per-niche; some formats withhold payoff to the final third" (Kurzgesagt). The 5s+ dead-stretch flag is unchanged.
4. **Captions (§1.8, §4):** "no captions" elevated from edge case to a first-class output alongside the 8 templates (top TikTok winners carry zero burned-in captions).
5. **Judge (§1.10, §9, §12):** flop set added as negative training — 17 matched pairs, YouTube-only, ratios 2.3x–4,059x — plus the promotional/inward-facing flop signal as a check (sponsored Short 10,932 vs 44,369,818 views).
6. **Bank usage (§0, §13):** counts are dated snapshots, never live facts; TikTok play counts above ~2.1B are corrupt (signed-32-bit overflow, e.g. −1,894,967,296); Grade-1 figure is 1,183 (59.5%) under the documented pattern; 3 LinkedIn rows reclassified to Instagram; Twitch is now a 9th platform value. Header stats updated (1,824 → 1,988 entries; 53 → 73 deep dives; 8 → 9 platforms).
7. **Scope honesty (§13, §9):** Creole/Spanish research remains an open item (dropped per user instruction, not completed) and music research was cut the same way (165 pre-existing music entries kept, not studied further) — the playbook does not cover non-English patterns.

---

## 1. The top 10 patterns (with evidence)

### 1. Hook quality is the dominant variable (Tier A)
Videlyze, 5,778 TikToks: hooks scored 9/10 → **14,206 median views** vs **502** at
2/10. Hooks under 2s beat 4–5s hooks by **23% completion**. The top hook failure is
visual, not verbal: a static/frozen visual hook. **Build implication:** the judge
must score the hook as its own dimension, and the first frame must move.

### 2. The hook is a specific, verifiable sentence — never a greeting (Tier B)
Across faceless YouTube: a wrong-answer question, a second-person death, a scale
fact. Never "hey guys", a logo, or a summary. On X: event-first, specific-effort-meets-
unfair-outcome (a 2.4k-follower account, 12.7M views), expectation-vs-reality,
labelled take, milestone + honest lesson. On carousels: 5–10-word cover hooks
correlate **+41% engagement**; 13 hook formulas are documented in
`docs/research/instagram.md` §1.

### 3. Payoff cadence ≤ 3–4 seconds (Tier B/C)
Colin Amazing lands a trick every ~3s; Hormozi lands an idea every ~4.2s. The
judge should score "seconds between payoffs" and flag any 5s+ dead stretch.
For long video, first payoff timing is per-niche; some formats withhold payoff
to the final third (Kurzgesagt) — and the LEMMiNO shape only works when the
middle is genuinely interesting research.

> **Amendment 2026-11-29 (gap-fill):** First-payoff timing is per-niche, not "in the first minute" — Kurzgesagt withholds payoff to the final third. The 5s+ dead-stretch flag is unchanged.

### 4. Retention shapes are niche-specific — one pace does not fit all (Tier B)
Elimination structure (mystery), show-then-tell ×3 (true crime), reverse chronology
+ countdown (what-if), numbered list with escalation (listicle). JCS holds uncut
takes for minutes; Zack D. cuts every 2–3s. **Build implication:** pacing is a
per-niche parameter, not a global constant. The orchestrator must pick a retention
shape by niche.

### 5. Carousels win on saves; saves are the IG currency (Tier A)
Socialinsider 2026, 35M posts: carousels **0.55%** engagement vs Reels 0.52%,
images 0.37% — driven by saves, **9× more saves than single images** (Metricool),
median 37 saves/post. Sweet spot 5–7 slides general, 8–10 educational, 9–12
tutorials; longer posts break out more. Captions over 100 words on carousels had
**2.5× save rates** vs under 20 words.

### 6. Comment-keyword automation is the dominant IG conversion mechanic (Tier A)
HypeAuditor × ManyChat, 6,000 creators: micro creators **46 vs 18 comments/post**
with automation (+156%). One-word keywords work best (PLAN, LIST, SAVE, RECIPE);
"SIGN ME UP" (a phrase expressing intent) also worked. Setup requires a Business/
Creator account + connected FB Page + "Allow access to messages" ON. **Build
implication:** carousels must be built with a keyword + end-slide CTA from the
start, not as an afterthought.

### 7. Both big text platforms rank predicted conversation, not applause (Tier A/B)
Facebook: meaningful interaction (comments, reply threads, shares with commentary).
X 2026 open-source weights (Phoenix): reply ~**7× a like**, mutual-follow reply
~**28×**, copy-link share 20.0 (heaviest action), like 0.708, bookmarks zero weight,
posts >48h filtered out. **Build implication:** drafts should be written to earn a
reply, not a like — end with a real question, a take, or a choice.

### 8. Wordless wins the all-time short lists (Tier B)
Top Shorts/TikToks are dominated by silent/visual clips (illusion, trick shots,
claymation, physical comedy) — no language barrier, no captions needed. **Build
implication:** the caption engine needs an explicit "no captions" output as a
first-class output alongside the 8 templates — top TikTok winners carry zero
burned-in captions — and the clip pipeline must not force captions onto
visual-first clips.

> **Amendment 2026-11-29 (gap-fill):** "No captions" elevated from edge case to a first-class output alongside the 8 templates — top TikTok winners carry zero burned-in captions.

### 9. Captions sit at 55–70% height, never the bottom (Tier C, unambiguous consensus)
CapCut's bottom default is wrong; TikTok UI covers the bottom ~15% + right rail.
Hormozi preset (see §0 conflict box): 1–3 words per beat, Y≈65%, pop ≤105%.
Keyword highlight: one word per beat, never two. Grey (not pure black) strokes
vanish after compression. Full template params: `docs/CAPTION-MONEYPRINTER-SPEC.md`.

### 10. The July 2025 rule punishes interchangeability, not AI (Tier B)
YouTube's "inauthentic content" policy (July 15, 2025) targets mass-produced,
interchangeable content. The judge test proposed by the YouTube study: **swap the
topic noun; if the video still makes sense, it fails.** Human voice is the brand
moat in mystery/true crime/horror; AI voice is acceptable only with a researched
script, distinctive visuals, and disclosure (March 2024 rule). LinkedIn confirmed
demotion of formulaic AI posts (May 2026); Meta labels AI content with no confirmed
IG reach penalty — followers flag generic templated output, no specifics, repetitive
phrasing, high-volume sameness. Value, not tooling, is the line. **Negative
training:** 17 matched flop-vs-viral pairs (YouTube-only, ratios 2.3x–4,059x)
show flops are packaging failures first — no stakes/payoff in the premise or
opening, too-narrow topic, no curiosity gap, depth mismatch. The sharpest
single flop signal is promotional / inward-facing content: a sponsored Short
at 10,932 views vs its viral counterpart at 44,369,818.

> **Amendment 2026-11-29 (gap-fill):** Flop set added as negative training for the judge (17 matched pairs, YouTube-only, ratios 2.3x–4,059x); promotional/inward-facing content is a flop check (10,932 vs 44,369,818 views).

---

## 2. Hooks — universal rules + per-platform patterns

**Universal (Tier B):** first frame moves; first sentence is specific and verifiable;
no greeting, no logo, no summary; the hook promises a payoff the rest of the piece
must deliver; the thumbnail/title (or cover/first line) split the curiosity job —
one teases, the other specifies.

| Platform | Hook patterns that work | Evidence |
|---|---|---|
| Faceless YouTube (15–30s) | Wrong-answer question; second-person death ("you die in…"); scale fact; cold open mid-action | 9 patterns, verbatim openings in `faceless-youtube.md` §2 |
| TikTok/Reels/Shorts (0–3s) | Visual movement in frame 1; spoken hook <2s; pattern interrupt; payoff tease | Videlyze 5,778 TikToks (Tier A) |
| Instagram carousel (cover) | 5–10 words; number+result; contrarian; confessional; "Save This" promise; borrowed authority | +41% engagement, 13 formulas (`instagram.md` §1) |
| Facebook text (line 1) | Story cold open; hot take; specific number; "I used to…" confession | HONY extreme proof; BuzzSumo length data |
| X (tweet 1) | Event-first; effort-meets-unfair-outcome; expectation-vs-reality; labelled take | 12.7M-view case at 2.4k followers |
| Stories (frame 1) | Poll/question immediately; "tap through" promise | Exit rate 23.8% frame 1 — frame 1 decides |

**Hook failure modes:** static visual hook; greeting/logo/summary open; hook that
the piece never pays off (retention cliff at the promise point); generic motivational
filler ("In today's fast-paced world…").

---

## 3. Retention structures

### Long video (YouTube faceless)
- **Open loops:** plant 2–3 unanswered questions in the first minute; close them
  on a schedule, never all at once. Close one, open another.
- **Pattern interrupts:** every 30–90s (niche-dependent) — a B-roll change, a
  graphic, a music drop, a direct-address question.
- **Chapter rhythm:** sections of ~30s–5 min, per-niche parameter, with a
  mini-payoff each; chapter titles that are promises, not labels.

> **Amendment 2026-11-29 (gap-fill):** Chapter rhythm changed from "2–5 minutes" to "~30s–5 min, per-niche parameter" (Zack D. runs 19 chapters in ~10 min, ~30s each).
- **First payoff timing is per-niche** — some formats withhold payoff to the
  final third (Kurzgesagt); the LEMMiNO shape works when the middle is
  genuinely interesting research (see §1.3).

> **Amendment 2026-11-29 (gap-fill):** First-payoff timing is per-niche, not "in the first minute" — Kurzgesagt withholds payoff to the final third. The 5s+ dead-stretch flag is unchanged.
- **Niche shapes:** elimination (mystery), show-then-tell ×3 (true crime), reverse
  chronology + countdown (what-if), numbered escalation (listicle), documentary
  arc (business/history).

### Short video (TikTok/Reels/Shorts)
- **Payoff every ≤3–4s.** Any 5s+ dead stretch is flagged by the judge.
- **Loop design (4 mechanisms):** sentence bridge (end sentence completes at the
  start), match cut (end frame = start frame), process loop (a process that
  restarts), no-arc loop (ambient/satisfying). End on a payoff, never an outro card.
- **Part 2 splits underperform:** Blossom 2026 — series posts reach 1.28× usual
  views vs 2.26× typical (~43% lower). Each part must stand alone; never end a
  part on a pure cliffhanger with no payoff.
- **Duet/stitch/comment-response:** reply-to-comment videos are a first-class
  format — the comment is the hook, the response is the payoff.

### Text + carousel
- **Facebook:** two games — <50 chars maximises likes/reactions; 450–700-char
  story posts maximise shares. HONY is the extreme proof of the long game.
- **Carousel:** one idea per slide; cover = hook; slides build curiosity; end
  slide = ONE ask only (follow / save / comment keyword / share — never two).
- **X threads:** 7–12 tweets, one idea each, link never in tweet 1, cliffhanger
  between tweets, payoff in the last 2.

---

## 4. Caption templates and shapes (summary — full params in the spec)

15 shapes catalogued (`docs/research/captions-editing.md` §1); 8 templates
specified (`docs/CAPTION-MONEYPRINTER-SPEC.md`). The shapes that matter:

| Shape | When | Key params |
|---|---|---|
| Hormozi classic | Business/finance/motivation shorts | Montserrat Black, ALL CAPS, white, 1 keyword `#FFD93D`, 10px black stroke, 1–3 words, Y≈65%, pop ≤105% |
| Hormozi current | Same niches, newer clips | Mixed-case white, emphasis by extra-bold weight only, no karaoke, no colour, group swap ~0.8–1.0s |
| Karaoke word-by-word | Music, fast speech, comedy | Active word fills/scales; `\kf` timing; 1 word active at a time |
| Keyword highlight | Education, finance, news | One word per beat highlighted; never two |
| Bold pop / single word | Punchline, motivation | 1 word, huge, centre, scale-in |
| Clean lower | Professional, news, accessibility | Full-line subtitle block, lower third, no animation |
| Boxed | Noisy visuals | Text on semi-opaque box for legibility |
| Two-speaker | Interviews, dialogues | Colour per speaker, position per speaker |

**Placement (Tier C, unambiguous):** 55–70% height, never the bottom; never under
the right rail; safe zone 60px minimum edge padding at 1080 wide; story text inside
the central 1080×1330 block. **Chunking:** 1–3 words per beat for shorts; full
lines only for clean-lower/accessibility. **Timing is the product:** a caption 2
frames late reads as broken; timing error >~100ms is an AI tell. **One style per
video, one style per influencer by default** — viewers learn where to look.
**"No captions" is a first-class output** alongside the 8 templates — top
TikTok winners carry zero burned-in captions — for visual-first clips (§1.8).

> **Amendment 2026-11-29 (gap-fill):** "No captions" elevated from edge case to a first-class output alongside the 8 templates — top TikTok winners carry zero burned-in captions.

**MoneyPrinterTurbo's generic tells are its defaults, not its code** (Tier B):
sentence-mode size-60 YaHei subtitles, fixed 5s random stock clips, static BGM
volume 0.2 (not ducking), fades/slides between unrelated clips. Config changes fix
most of it; keyword highlight + semantic footage matching need fork patches — see
the spec §7–8.

---

## 5. Editing grammar

### B-roll rules (Tier B/C — guides disagree on exact holds; both values reported)
- **When to cut to B-roll:** narration introduces a new entity, place, number, or
  claim that needs proof; emotion peaks; a list item changes.
- **Hold length:** 2–4s typical for shorts (guides range 1.5–5s); longer holds only
  for genuinely beautiful or informative shots; return to the speaker/face on
  sentence end or punchline.
- **What counts as good B-roll:** specific, not generic — a shot of the actual
  thing beats a stock "business handshake" every time. Random 5s stock clips are
  the #1 generic tell.
- **Sources + licensing:** Pexels, Pixabay, Mixkit (free), Coverr (free tier),
  Storyblocks/Artlist/Epidemic (paid); public-domain archives for history.
  **Licence is a hard gate** — only own / licensed / public-domain footage and
  music. MPT's bundled YouTube-ripped default music must be deleted, not used.
- **B-roll mix:** faceless long video is majority B-roll/stills/motion graphics;
  the exact % is niche-dependent (see `faceless-youtube.md` §5 tables).

### Cuts, zooms, sound
- **Jump cuts:** remove filler + silence (cut gaps >0.5s; delete um/uh; protect
  pre-punchline pauses) — the cheapest big win; Whisper word timings already
  exist, no new models needed.
- **Zooms/punch-ins:** on emphasis words and list numbers; scale 105–118%; never
  on a timer — cuts on a timer are an AI tell.
- **Sound:** music ducks under voice; SFX on transitions and payoffs; silence as
  a tool before a punchline. LUFS/ducking levels in `captions-editing.md` §2.
- **Pacing by category:** comedy/motivation fastest; finance/education mid;
  documentary/history slowest — exact cuts-per-minute tables in
  `captions-editing.md` §2 and `faceless-youtube.md` §7.
- **Reframing (long→short):** keep the face/subject in frame (face tracking over
  centre crop); what to keep when cropping 16:9 → 9:16 is a per-clip decision,
  not a fixed crop.

### Opus-style virality scoring (adopt with care)
OpusClip's score is a **ranking signal, not a predictor** (their own admission:
some 60-scored clips beat 85-scored ones; ~40% of clips discarded in independent
testing). The spec adopts its hook/flow/value/trend structure (0–100 sub-scores)
for **rank-only** use — never as a publish/no-publish gate.

---

## 6. Per-platform chapters (condensed)

### Faceless YouTube
13 niches; human voice is the moat in mystery/true crime/horror; AI voice only
with researched script + distinctive visuals + disclosure. Cadence must match
production cost (daily listicles vs yearly documentaries). RPMs (vidrush.ai, 7,038
channels): business $3.11, finance $3.01, history $2.99. Length sweet spots and
cadence per niche: `faceless-youtube.md` §9. Thumbnail–title split: one teases,
one specifies; formulas in §8.

### TikTok / Reels / Shorts
Hook <2s; payoff ≤3–4s; loop by design; wordless clips dominate all-time lists;
part-2 splits underperform; trending sounds vs original audio is a per-niche
choice; Reels skew cooking in the bank because that is what the platform's search
returned (not the true distribution — flagged). Differences TikTok vs Reels vs
Shorts: `tiktok-shorts.md` §8.

### Instagram
Carousels are the highest-engagement format (Tier A); comment-keyword automation
is the conversion mechanic; hashtag cap is now 5 (down from 30, Dec 2025);
stories: exit rate 23.8% frame 1 → 12.5% frame 15, reach peaks at frame 13,
Mosseri's 5-slide rule for conversion chains, poll/question stickers are the
ranking-signal play (replies strongest). Reels lead only under 5K followers;
carousels are native to finance/education/health/books/real-estate.

### Facebook + X
Rank predicted conversation. Facebook: <50 chars for likes, 450–700-char stories
for shares; engagement bait is a named demoted category since 2017 (react/share/
comment/tag/vote bait) while genuine help/advice asks are explicitly exempt; Pages
~1.25–1.65% organic reach vs active Groups 20–40% (passive Groups lost 60–70%
since 2021 — activity, not the container, is the advantage). X: reply ~7× a like,
copy-link share heaviest; threads 7–12 tweets; post 2–5×/day + replies, Tue–Thu
9am–3pm; Buffer's consistency finding (20+ weeks ≈ 450% more engagement/post).
Screenshot-reposts work on proof (handle + timestamp in the crop), a short additive
caption, and visible credit — and flop when the handle is cropped, the source is
private, or the screenshot is fabricated.

---

## 7. Per-category patterns (condensed from the bank + studies)

| Category | Native formats | What works | Watch out |
|---|---|---|---|
| Money/finance | Carousels, faceless long, X threads | Specific numbers, "how much" hooks, numbered lessons, keyword CTA | Generic guru filler; no specifics = AI tell |
| News | Short video, X, FB text | Event-first, timestamped, direct tone | Speed without verification; outdated hooks |
| Motivation | Shorts, quote images, Reels | One idea, punchline caption, bold type | Generic filler; "not X but Y" contrasts |
| History | Faceless long, carousels | Scale facts, archival B-roll, elimination structure | Slow opens; unverified claims |
| Science | Faceless long, Shorts | Counter-intuitive fact, visual demo, payoff fast | Jargon without translation |
| Sports | Shorts, Reels, X | Best moment first, replay/zoom, stat card | Copyrighted footage (licence gate!) |
| Health | Carousels, Reels | One tip per slide, save trigger, credible sourcing | Medical claims without sources |
| Comedy | Shorts, Reels, memes | Visual gag, timing, wordless wins | Forced punchlines; laugh-track energy |
| Music | Shorts, Reels | Hook in 1s, loop, trend sound | Copyrighted audio (licence gate!) |
| Food | Reels, carousels | Process shots, recipe keyword, ASMR sound | Slow intros; no payoff |
| Tech | Shorts, threads, carousels | Demo first, spec numbers, comparison | Spec-sheet reading |
| True crime | Faceless long | Show-then-tell ×3, human voice, research depth | Sensationalism; unverified claims |
| Animals | Shorts, Reels | Cute/funny moment first, wordless | Over-captioning |
| Education | Carousels, faceless long | One idea per slide, save trigger, examples | Wall of text per slide |
| Politics | X, FB text, Shorts | Labelled take, event-first, receipts | Rage-bait; unverified claims |

---

## 8. Posting cadence

- **YouTube faceless:** match production cost — daily listicles, weekly essays,
  monthly/yearly documentaries. Consistency beats bursts.
- **TikTok/Reels/Shorts:** 1–3/day for growth accounts; quality gate is payoff
  cadence, not volume.
- **Instagram:** carousels 3–5/week; Reels 3–5/week; stories daily (5-slide
  conversion chains max).
- **Facebook:** 3–5 posts/week, Tue–Thu mornings (studies disagree morning vs
  afternoon — own Page Insights wins).
- **X:** 2–5 posts/day plus replies, Tue–Thu 9am–3pm; replies are the growth
  engine, not just posts. Consistency: 20+ weeks posting ≈ 450% more
  engagement/post (Buffer).
- **Cross-platform:** same idea, each channel's own form — never blast the
  identical asset everywhere (see `docs/MULTI-INFLUENCER-MODEL.md`).

---

## 9. Caption rules for the prompt pack (additions from this research)

The prompt pack (`backend/prompts/`, 54 banned entries) gains these findings:
- **Single-word bans are perishable** ("delve" fell off in 2025; em-dash
  suppression shipped Nov 2025). Durable tells are **structural**: uniform sentence
  length, rule-of-three, "not X but Y" contrasts, sycophantic openers, chat-mode
  leakage ("Sure! Here's…"), meticulous/b bolster/garner/resonate/illuminate/
  holistic, "stands as a testament", "when it comes to". The Facebook/X study
  proposes ~40 new banned patterns — add them to `banned_patterns.md` on the next
  prompt-pack update (research note, not a code change).
- **AI-tell checklist for the judge** (TikTok study): robotic/flat voice, generic
  script (no numbers/names), caption style drift, caption timing error >~100ms,
  visuals changing style scene-to-scene, wasted opening, cuts on a timer.
  **Two concurrent tells = fail.**
- **Flop set as negative training for the judge:** 17 matched flop-vs-viral
  pairs (YouTube-only, ratios 2.3x–4,059x) — flops are packaging failures
  first. Promotional / inward-facing content is a check: a sponsored Short
  at 10,932 views vs 44,369,818 for its viral counterpart.

> **Amendment 2026-11-29 (gap-fill):** Flop set added as negative training for the judge (17 matched pairs, YouTube-only, ratios 2.3x–4,059x); promotional/inward-facing content is a flop check (10,932 vs 44,369,818 views).
- **Monetisation risk:** YouTube "inauthentic content" policy (Jul 2025) — the
  judge's swap-the-noun test (§1.10) is the backstop.
- **No non-English patterns were studied** (incl. Haitian Creole) — the prompt
  pack has no Creole/Spanish caption conventions. Creole/Spanish research
  remains an open item: it was dropped per user instruction (2026-11-29),
  not completed. Music research was cut the same way (165 pre-existing music
  entries kept, not studied further). Open item: repeat this research for
  Creole/Spanish voice before launching a Creole influencer.

> **Amendment 2026-11-29 (gap-fill):** Creole/Spanish research remains an open item (dropped per user instruction, not completed); music research was cut the same way — the playbook does not cover non-English patterns.

---

## 10. Templates justified by this research (future build — not built yet)

`docs/TEMPLATE-BANK.md` was NOT edited. These are justified for a future build,
from `docs/research/instagram.md` §9 and the other studies:
1. Carousel cover variants (number+result, contrarian, confessional, "Save This").
2. Carousel body/end templates with keyword-CTA end slide.
3. Story sequence templates (poll, question, countdown frames).
4. Stat-card / big-number templates (sports, finance).
5. Two-speaker interview caption template (see spec T8).
6. "No captions" clip variant (visual-first shorts).
7. Screenshot-repost frame template (handle + timestamp preserved, caption space).
8. News-headline template with timestamp line.
Each must render in both Pillow and Satori, with bundled fonts and per-influencer
watermark, per the existing bank rules.

---

## 11. What NOT to do (dead patterns + AI tells)

- Greeting/logo/summary opens; static visual hooks; outro cards on loops.
- Generic MPT defaults (sentence subtitles, random 5s stock, static BGM).
- SRT line-by-line burn as the default caption style.
- Engagement bait (react/share/comment/tag/vote) — named and demoted since 2017.
- Part-2 cliffhangers with no payoff in part 1.
- Blasting the identical asset to every channel.
- Uniform sentence length, rule-of-three, "not X but Y", sycophantic openers.
- Two concurrent AI tells in one asset (judge fails it).
- Reposting a screenshot with the handle cropped, the source private, or a
  fabricated screenshot.
- Copyrighted footage/music without a licence (sports, music) — hard gate.

---

## 12. What to build FIRST when coding resumes (P0 → P3)

- **P0 — caption engine:** ASS burn-in (replacing SRT), 8 templates from the spec
  (both Hormozi variants — A/B them), word-grouping rules, filler/silence EDL.
  Adopt vendored Autoclip `captions.py` (~70% of the spec already implemented)
  rather than reinventing. Cheapest big win, no new models.
- **P0 — judge upgrades:** hook score (own dimension), seconds-between-payoffs
  (flag 5s+ dead stretches), AI-tell checklist (two concurrent tells = fail),
  swap-the-noun test, no-captions output for visual-first clips. Flop set as
  negative training: 17 matched flop-vs-viral pairs (YouTube-only, ratios
  2.3x–4,059x), incl. the promotional/inward-facing flop check (sponsored
  Short 10,932 vs 44,369,818 views).

> **Amendment 2026-11-29 (gap-fill):** Flop set added as negative training for the judge (17 matched pairs, YouTube-only, ratios 2.3x–4,059x); promotional/inward-facing content is a flop check (10,932 vs 44,369,818 views).
- **P1 — MoneyPrinterTurbo customization:** config defaults first (subtitle
  style, BGM ducking, semantic footage matching), then the 7 fork patches in the
  spec. Delete the bundled YouTube-ripped default music.
- **P1 — prompt pack update:** add the ~40 new banned patterns; add Creole/Spanish
  voice research before any Creole influencer launches.
- **P2 — carousel system:** keyword-CTA end slides, comment-keyword automation
  plumbing (Business/Creator + FB Page + messages access), cover-hook formulas
  as a template family.
- **P2 — screenshot-repost feature:** public-URL-only capture, handle/timestamp
  in crop, caption-must-add rule, credit line, judge gates, max ~1 in 5 posts.
- **P3 — learning loop:** Opus-style hook/flow/value/trend sub-scores as
  rank-only signals; per-niche pacing parameters; A/B template selection by
  measured performance.
- **Not yet:** avatar/talking-head (GPU-gated), new platforms (Phase 3), Postiz
  sidecar live (needs Docker host).

---

## 13. Honest limits (read before quoting this playbook)

- No video was watched directly in a player; deep-dive timelines are
  reconstructions from published breakdowns/transcripts, marked ≈.
- Reachability (gap-5 log, this environment, 2026-11-29): Instagram post
  pages ARE directly fetchable here; facebook.com/reel fetches; TikTok video
  pages return full metadata ~60% of the time, empty shells otherwise
  (secondary-source fallback needed); **x.com is policy-blocked** — X is
  reachable only via mirrors/search. Stories were never observed live.

> **Amendment 2026-11-29 (gap-fill):** Corrected reachability — Instagram post pages are directly fetchable here and x.com is policy-blocked (the old claim that all three block anonymous fetching was wrong for Instagram); TikTok is ~60% reliable with secondary-source fallback.
- Bank URL quality: 1,183/1,988 entries have a direct post URL (59.5%, under
  the pattern documented in `data/viral-bank/README.md` and `COUNTS.md`); 805
  point at a verified list page (creator + title identify the entry). TikTok
  (27/225 direct) and X (3/154 direct) are the weakest — their entries come
  from list articles. **Bank counts are dated snapshots, never live facts**
  (sources Aug 2025–Nov 2026); TikTok play counts above ~2.1B are corrupt
  (signed-32-bit overflow, e.g. −1,894,967,296). 3 LinkedIn rows were
  reclassified to Instagram at merge; Twitch is now a 9th platform value.

> **Amendment 2026-11-29 (gap-fill):** Bank counts are dated snapshots, not live facts; TikTok counts above ~2.1B are corrupt by signed-32-bit overflow; Grade-1 figure is 1,183 (59.5%) under the documented pattern; 3 LinkedIn rows reclassified to Instagram; Twitch added as a 9th platform.
  The Facebook/X entries file is mostly hook banks/template docs, not posts
  (only 12 of its 155 entries merged into the bank as posts); the captions
  entries file is entirely tool/blog articles (0 merged as posts). Both files
  remain on disk for re-examination — they are research sources, not post records.
- Reels in the bank skew to cooking (38/65) because that is what the platform's
  search returned, not the true distribution.
- Retention/view-lift numbers and cuts-per-minute benchmarks are vendor/guide
  cited, not independently verified; guides disagree with each other — both
  values are reported where they conflict.
- Survivorship bias throughout: every viral list shows winners only; no base
  rates are estimated.
- No non-English (incl. Haitian Creole) virality patterns were studied.
  Creole/Spanish research remains an open item — it was dropped per user
  instruction (2026-11-29), not completed. Music research was cut the same
  way: the 165 pre-existing music entries were kept, not studied further.
  Do not present this playbook as covering non-English patterns.

> **Amendment 2026-11-29 (gap-fill):** Creole/Spanish research remains an open item (dropped per user instruction, not completed); music research was cut the same way — the playbook does not cover non-English patterns.
- The Hormozi caption conflict (§0) is unresolved by design — A/B it.

## Sources
The five area studies in `docs/research/` (each with its own sources section,
all public, accessed 2026-11-29) and `data/viral-bank/` (bank + 73 deep dives).
Start there for any claim you want to check; this playbook synthesises, it does
not replace them.
