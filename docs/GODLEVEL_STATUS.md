# God-Level Status — local stack (Wave 119 docs sync Waves 106–116, 2026-12-21)

Live runs Waves 4–12 + skill-alignment fixes: sync-record head entries
through `e6da290` (282 files), `4aed3ea` (live-proof fixes), `77daa776`
(65 files) in
`~/workspace/agentic-ai-social-media-manager.muse-github-snapshot-sync.json`
— verify that record against GitHub at freeze; it is local bookkeeping,
not proof of the remote head (Wave 78 verified the record exists and
its last entry is `77daa776`, 65 paths). **Waves 13–116 below are local
only, not pushed** (owner's word required; see
`docs/PRE_PUSH_CHECKLIST.md`). Waves 100–101 were folded in at the
Wave 104 freeze prep (549-file manifest); Waves 105–116 are
summarized here and their files are in the 570-file manifest
(Wave 113 +4 lazy-split files, Wave 114 +1 test, Wave 116 +3,
Wave 111 +1 test, Wave 115 +2 tests). Wave 119 synced these docs
to Waves 106–116; **no Wave 117/118 entry exists in the per-wave
log at this sync** — noted, not invented. Full per-wave detail:
`~/workspace/agentic-godlevel-log.md`.

Live proof already passed 2026-12-20 (do not re-owe it): Sofia What-If
post #7 rendered on the free tier (42.9s, 720x1280, edge-tts narration
present) and published to Facebook + Instagram; post #4 Instagram retry
passed via resumable upload, Facebook never re-sent; LISAYSBEAUTY
carousel post #6 has real bodies on all 6 slides. Caveat recorded the
same day: post #7's visuals were local-motion procedural art, not the
skill-faithful zack-d-style visuals — template×skill visual alignment
(Waves 13C/16/20/39) is locally inspected, and a skill-faithful live
render is still the visual-quality proof owed after the next push.

## Evidence (local)

- Backend whole suite: Wave 52 ran 1862 tests / 5 stale-guard
  failures (skipped=18); **Wave 105 ran the frozen-tree gate clean:
  2185 tests OK (skipped=18)** after 9 in-module root-cause fixes
  (numeric caption cue, gateway/analytics one-query contracts, test
  fixtures/pins). Waves 106–116 changed code after that gate, so
  **one clean whole-suite rerun on the final frozen tree is owed
  again before push**. Skips include 9 live-Postgres tests gated on
  `AGENTIC_TEST_PG_URL` (`docs/POSTGRES_VERIFICATION.md`).
- Backend fuzz rounds since Wave 62: tenant-isolation/authz fuzz
  (Wave 67 — all 116 id-addressed routes cross-tenant from OpenAPI,
  existence-oracle + roles/API-key/session matrices; 2 leaks found and
  fixed, below), input/abuse fuzz (Wave 68 — 4,830 mutated-field cases
  + ~120 targeted raw-body/SSRF/traversal/import cases; 6 classes of
  500 and several stored-abuse leaks found and fixed), and the
  generation-concurrency slot (Wave 63, below). Each wave's new test
  module is in the manifest; no whole-suite rerun since Wave 52.
- Frontend latest snapshot (Waves 66–113; Wave 105 frozen gate
  passed lint/a11y 169 tsx/pwa/build/perf, Wave 112 a11y 171 tsx,
  Wave 113 a11y 175 tsx + perf headroom below — rerun frozen
  before push):
  **eslint src+scripts 0 errors / 0 warnings** (Wave 97 fixed the
  last 3 `react-hooks/set-state-in-effect` errors properly, no
  eslint-disable added), `next build` PASS in copies, `tsc --noEmit`
  clean in the build copy (the repo tree shows 2 stale `.next-build`
  validator errors from an old harness, none in touched files),
  `npm run test:a11y` OK (**175 tsx** at Wave 113, AA both themes),
  `npm run test:pwa` PASS and `test:perf` **PASS** (48 checks /
  37 routes, Wave 113: 0 near-limit routes — topics 46,918B gzip
  88.1%, agents/new 87.0%, growth/team 84.4% of the 52kB route
  budget; total static JS 779,625B = 89.6% of 850kB, now the
  tightest check); no budget raised
  (Wave 90 split Toast/DateRangePresets out of FormKit, Wave 96 split
  idea-ux/FormKitConfirm/DateTimePresets). Total static JS gzip
  781416/870400 at Wave 90. Playwright: Wave 90 32/32, Wave 96
  feed-health 126/126 (EN/ES/HT × 1280+390), Wave 97 52/52, Wave 98
  topics table 40/40 (1280+1024+390+360), Wave 100 toast
  click-through **116/116** (1280+390, real clicks under every fixed
  toast/banner type), 0 overflow / pageerrors. **This is still a snapshot, not a frozen-tree gate** —
  the frontend gate must rerun on the frozen tree before push.
  Malformed-API hardening covers session + every panel (Waves 66/69/
  70, Playwright bad/mixed/good mocks), visual sweep both themes
  (Wave 72), mobile header + light empty sweep (Wave 73), new-user
  journey (Wave 75) and session-expiry/`?next=` (Wave 76). Budgets
  are wired into `.github/workflows/checks.yml` and never auto-raise.
- Template content QA inspected frame-by-frame (Waves 13C, 16, 20, 39,
  round 3 in Wave 54, neuron/raw fixes in Wave 57;
  `~/workspace/agentic-template-qa/`): quote 28 / carousel 3 (body on
  every slide) / story 5 / motion 12 / video 6 incl. Three.js What-If
  corpus (57/57 stills after Wave 39 fixes), length ladder
  short→xlong, stress inputs (long-word/emoji/ES/HT/CJK/Arabic).
  Wave 54 fixed invisible twitter/unknown quote, carousel heading/body
  split, binary/stat/story truncation and caption widths; Wave 57
  fixed neuronvisuals long-beat ending drop (beat cascade, honest
  length gate) and raw_footage multi-pair sequencing (fixture pool —
  real footage stays pool-conditional). Wave 106 rendered the Sofia
  What-If Moon topic locally skill-faithfully (Three.js, 8/8 beats,
  hard cuts on sentence boundaries, scale trick, silent no-text
  visuals; frame-inspected vs the zack-d checklist) and Wave 115
  polished character/coast/captions and closed the owed p4 rerun
  (fast-caption re-cue fix; both VideoFlow tests OK). Wave 111
  re-tested motion 12/12 + video 5/5 + story 5/5 frame-by-frame
  (labelled local stand-ins for gateway art/pool) and hardened the
  judge: majority of sampled frames must carry a visual,
  filler/repeated/lorem slide bodies hard-fail, empty story text
  refused, caption width caps measured. Judge hard-fails title-only
  carousels and caption-only video. Never claim a template done on
  publish proof alone; live skill-faithful proof is still owed.
- UI sweeps: desktop 1280 + mobile 390 × dark/light, zero h-overflow /
  pageerrors, screenshots inspected per wave (evidence in
  `~/workspace/agentic-wave{37,40,41,42,43,45}-proof/` etc.).
- Push manifest: `~/workspace/godlevel-next-paths.txt` (+ NUL `.bin`) —
  **570 files** at this Wave 119 sync (549 at Wave 104, +3 Wave 108,
  +1 Wave 107, +1 Wave 109, +1 Wave 110, +1 Wave 112
  `InfluencerDetailSections.tsx`, +3 Wave 106, +4 Wave 113
  lazy-split files, +1 Wave 114 test, +3 Wave 116, +1 Wave 111
  test, +2 Wave 115 tests), 0 dupes, all exist, **100% UTF-8
  text, 0 binaries, no secret-pattern hits** (Wave 51 replaced the
  3 PNG PWA icons with generated-from-text routes), txt == bin
  (NUL-delimited, trailing NUL). Re-verify count and contents once
  more on the frozen tree before any push. The manifest
  file itself is the authority. It
  includes some already-live files (snapshot push is idempotent for
  those) — the push tool's diff vs live head decides what changes.

## What's in the local stack (Waves 13–116, grouped)

- **Speed/UX:** grouped nav + Cmd-K destinations/actions (13A), workflow
  friction + agent clone (13B), FormKit/forms/tables/undo (15, 17),
  frontend perf + lazy/skeletons/optimistic (21), mobile deep UX (26),
  dashboard/agent-health inline actions (28), studio/templates (29),
  comments/engagement/DM triage safety (30), account/team/security UX
  (31), scheduler/calendar/evergreen/series correctness (32),
  topics/RSS/ideas capture (33), Pages/connect/IG UX (34),
  notifications/activity/jobs/webhook-delivery ops UX (37).
- **Backend:** reliability fuzz + perf (14), gaps round 2 (18),
  auth/security round (19), HMAC v2 + DNS bound + soak/migration/backup
  round 2 (22), analytics honesty + chart a11y (24), AI provider
  resilience — fallback chains/quota/cache metrics (36) + resilience
  dashboard UI (38), perf round 2 — weekly report 133→10 SQL, template
  catalog cache, posts `summary=true` payload −64%, new indexes (44),
  frontend payload trimming — posts/agents/calendar summary wired
  (agents 307→16KB seeded, calendar −39%), search abort/cache (46);
  payload trimming round 2 — agents/new lazy config (initial load
  −95% seeded), operations/activity + alerts summary (−32%/−35%),
  agent-health summary (−37%) + `quota_only` (50); data-integrity
  audit — webhook delivery CAS lease fix, agent-delete FK/orphan
  guard, DM hourly-cap race, quota refund leaks + DST, analytics DST
  gap 400 (59); refund idempotency tokens (`generation_reservations`)
  + gateway active-dedupe partial unique index with migration-safe
  additive DDL (61).
- **Content quality:** template re-test + polish (13C, 16), content
  quality round (20), template re-test round 2 + Three.js quality (39:
  structure-from-text parsers EN/ES/HT, CJK font fallback in Dockerfile,
  metaphor-hijack and scene fixes), template QA round 3 (54),
  neuronvisuals beat cascade + raw_footage multi-pair (57).
- **i18n:** EN/ES/HT UI chrome + plain-language copy sweep (47),
  round 2 — GlobalSearch/HelpCenter/NotificationBell/login/dashboard/
  studio chrome, quick actions re-keyed to stable ids so Create-a-post
  lands on Manual Studio in every language (55); ES/HT dictionaries
  lazy-loaded as separate chunks with a no-wrong-language-flash hold,
  perf budgets back to PASS (62); round 3 deep page bodies (80) —
  633 deep keys in lazy ES/HT packs (`lib/i18n-deep.ts`, English inline
  at call site, English fallback) covering Studio Manual + AI flows,
  Comments inbox + auto-reply rules, Scheduler calendar (Intl
  month/weekday names), Agents list/editor, Notifications centre;
  stored status/category/sentiment values stay English, only display
  labels localize. UI language is independent of caption language.
  Wave 110 localized the influencer list controls; Wave 112 localized
  the influencers page header/intro, influencer editor, detail
  sections and create-influencer wizard (135 new deep keys).
  Still English: help topic bodies, dashboard widgets, most other page
  bodies, agent creation wizard chrome, shared TemplatePicker/
  CaptionStylesPanel bodies, long studio error/notice sentences,
  template/hook names, judge boxes, backend notification title/body,
  wizard "% done"/"Working…".
  Native-speaker review is still owed (see Honest remaining).
- **UX rounds 2:** user-speed audit — 1-click create CTAs, `n` key,
  stat-card links, view-state restore (53); first-run + mobile polish,
  shortcuts live from first paint (56); error/loading/offline audit —
  cold-start "waking up" UX (60s GET, slow-backend banner, root
  skeleton/error boundary), offline banner on login too, double-submit
  write dedupe, load-error retry dead ends fixed (58); deep-link +
  URL-state audit — shared `useUrlState`, tabs/filters deep-linkable
  with Back/Forward restore and invalid-param scrubbing (60);
  coverage finish — agents filter/search/sort, calendar view+anchor,
  topics tabs/filters, analytics invalid-param scrub, editor deep
  links Playwright-proven (64, landed during this sync).
- **PWA icons as text:** icon artwork is SVG in
  `frontend/web/src/lib/app-icon.ts`, rasterized to exact-size PNGs by
  force-static routes at build time; manifest is 100% text (51).
- **Docs/help:** in-app HelpCenter/HelpTip + guides EN/ES/HT + FAQ (23);
  docs/status/runbook syncs (49, 65, 78); help accuracy sweep — 26
  topics incl. session-expired/webhooks/captions-burn-in, accent-
  insensitive ES/HT search (87); USER_GUIDE + ES/HT summary synced to
  Waves 47–87 behaviour (89), i18n coverage wording re-synced to
  Wave 80 (91). Help topic bodies stay English (ES/HT chrome only).
- **Robustness/security rounds (63–70):** generation-concurrency slot —
  `reserve_generation_slot` serializes count+check+reserve+insert per
  user+kind (in-process lock, Postgres advisory lock cross-process),
  so concurrent enqueues admit exactly the cap and rejections never
  charge quota; captions-upload refund token threaded (63).
  Tenant/authz fuzz (67) fixed webhook list/deliveries readable by
  viewer/editor members (now admin+ for any method under
  `/notifications/webhooks`) and signed media URLs 401ing Meta's
  session-less fetcher (mount moved outside the session router;
  handler auths by signature or owning-workspace session). Input fuzz
  (68) bounded validation-error echo, deep-JSON/poison-row guards,
  control-char/non-finite rejection, SSRF spellings in RSS/engagement
  URLs, import caps. Malformed-API hardening (66/69/70): every panel
  plus the `/auth/me` session shape sanitises at the fetch boundary —
  whole payload wrong = honest error + Try again, bad rows dropped +
  counted, never a white screen, never invented numbers/IDs; strict
  confirmation for created posts/keys/secrets/invite links;
  WebhooksPanel shows an honest admin-only state on 403.
- **Bundle/visual/mobile/journey (71–76):** every route ≥4kB gzip
  headroom via lazy panels/deferred bell/nav (71, two measured-worse
  splits reverted); visual sweep fixed the unlayered-CSS cascade bug
  class (`.panel`/`.action` etc. moved to `@layer components` so
  Tailwind utilities win), nav-hint truncation EN/ES/HT, one
  `.action-solid` primary button and one `--popover-shadow` token
  (72; WebhooksPanel button finished in 73); mobile header stack
  230px → 60px TopBar offset at 390/360 (one sticky 53px bar, Sign
  out/Help in More, +Idea in Create) + light empty-state sweep (73);
  new-user journey 23 → 20 clicks / 22 → 21 screens, 6 dead ends
  removed (OAuth/token next steps, first-post CTAs, calendar CTA,
  resume bar, login `?next=`) (75); panel redirect now emits
  `/login?next=<exact path+query>` (internal-only, open-redirect
  spellings rejected), agent-preset journey click-tested, and
  session-expired-mid-work banner + wizard autosave/restore (76).
- **Quality bars:** browser journey + seeded E2E refresh (27),
  whole-suite integration gate (25), accessibility round 2 — focus
  traps/return, aria integrity, computed contrast fixes, reduced
  motion (40), design polish — token shadows/type, cheap-tell removal
  (42), PWA/offline/install UX + perf budgets CI (41), hardcoded-palette
  token sweep studio/comments/topics (43) and remainder app-wide with
  widened a11y ban (45: zero palette leftovers in tsx).

- **Waves 77–89:** captions burn-in accounting —
  `burning` counts as active work, transcribe-by-URL prepares outside
  the slot (77); a11y round 3 keyboard/SR-semantics simulation,
  184/184 checks, real screen reader still owed (79); deep i18n (80,
  above); captions re-burn from failed-with-transcript + daily-quota
  peek before download, peek advisory/in-slot reserve authoritative
  (81); `language=` wired through every judge/QA caller — explicit >
  Page override > agent > gate off, confident-only, caption A/B
  wrong-language taint fixed (82); scheduler/autonomous soak round 2 —
  14 simulated days/DST/6 timezones, 168 posts 0 lost/stuck, fair
  dispatch window, dead-token requeue, audit rows for every outcome
  (83); hook-bait calibration — synonym clusters/stem variants/
  spelled list promises, moneyprinter good-script false-positive
  closed, gate stays lexical (84); motion/render quota exhaustion
  joins per-owner per-kind deferral, render cap refunded on quota
  refusal (85); analytics/reporting seeded ground truth — weekly
  as-of fix, legacy-value clamps, true queue count, sample-cap
  labelling (86); help sweep (87, above); user-guide sync (89, above).
  Manifest reached **537** with Wave 80's five new frontend files.
- **Waves 88, 90–99:** backup export/import roundtrip fidelity —
  agents/posts/comments/rules/topics/series/ideas/presets/styles/
  media/settings all carried field-by-field, second import creates
  0, corrupt sections warn by name, secrets never exported (88);
  frontend release gate + perf trim, FormKitToast split (90); i18n
  docs re-sync (91); RSS/topics soak — exact cross-feed dedupe,
  quiet-feed discovery no longer rewrites the stored URL, claim
  races refill, OPML >500 excess counted, feed-health summary covers
  all sources, NAT64-embedded private IPs rejected (92);
  comments/DM engagement soak — edited comments reclassify,
  hidden/own park skipped, IG shapes + nested parents parse, cap
  counts creations, accent-fold whole-word keyword matching, DM
  unconfirmed delivery = `uncertain`, never auto-retried (93);
  comments platform-identity unique index
  `uq_comments_post_comment_id` on `(post_id, comment_id)` with
  migration-safe best-effort DDL (legacy dupes skip the index with a
  warning, never brick boot; poll inserts savepointed, race loser
  refreshes the winner row; publish sibling guard kept) (94);
  RSS `Retry-After` honoured (seconds + HTTP-date, 7d cap, never
  shortens the ladder) + honest seed/`clock_skew` feed health (95);
  frontend `feedState` mirror of backend `_source_state` order
  (disabled > seed > failing > never_fetched > clock_skew > stale >
  healthy) with EN/ES/HT labels/hints and source-row wrap fix (96);
  eslint to 0/0 (97); topics table Title-crush fix (grid lg→xl,
  Published xl→2xl, Title 266px at 1280) + future-dated
  last-fetched reads "in the future" (98); durable media soak —
  concurrent-put cap race closed (in-process lock + PG advisory),
  owner re-attribution on replace, corrupt-blob size/sha refusal,
  pool sha256 dedupe, orphan-free delete/export honesty, signed-URL
  ttl≤0 mints nothing (99). Manifest reached **548**.
- **Waves 100–101 (landed after the Wave 102/103 docs/audit):** toast
  placement/interaction — every fixed toast/banner body is now
  `pointer-events-none`, only its own controls take clicks
  (`[&_button]:pointer-events-auto`, session banner also `[&_a]`), so
  no toast (undo, rate-limit, offline/back-online, slow-backend,
  session-expired, PWA install/update, help hint, IG-retry) can block
  the primary action underneath it; help hint auto-hides after 20s
  unmarked, ToastStack cap eviction now expires the evicted toast for
  real (its Undo-delete commits; expiry side effects out of the state
  updater), pre-existing aria-live regions (slow banner's per-second
  tick is aria-hidden), banner slots stack via `globals.css` `:has()`
  rules, PWA "Not now" dismisses in-session, help hint + PWA banners
  portal to body (sticky-header backdrop-blur containing-block trap),
  PostWorkspace toast clock restarts per toast; Playwright 116/116
  real-click proof (100). Muse gateway broker soak — claim lease
  (text 300s, image/video 600s, >60s TTL left) returns a dead worker's
  row to pending and `pending_count` counts recoverable stale rows
  read-only, exactly-once answer via respond CAS; in-process enqueue
  lock closes the SQLite per-user cap race (Postgres advisory lock in
  prod); media quota reservation token tied to the gateway row,
  refunded exactly once (token-CAS) on fail / sweep-expire /
  wait-timeout, stripped from claim payload and dedupe/cache identity;
  ai_cache atomic hit_count + concurrent-put retry; non-ASCII
  HMAC/cron-secret headers reject cleanly instead of 500; cross-kind
  respond fields dropped; empty worker answer is honest
  `invalid_response`; fairness counts processing + recently-done
(101, 22 new tests). Manifest reached **549**.
- **Waves 105–116:** Wave 105 frozen-tree gates — backend whole suite
  **2185 OK (skipped=18)**, frontend lint/a11y/pwa/build/perf PASS
  (tsc clean after build regenerated stale validator), 9 root-cause
  fixes, no manifest growth. Wave 107 UX speed round 3 — influencer
  list search/filter/sort + per-card and bulk pause/start, debounced
  live search in Comments/Engagement, 20/50/100 page size in Comments
  + Studio Saved, Esc-clear on Activity/Notifications/Jobs searches
  (Playwright 53/53). Wave 108 backend hardening — media generation
  validates before reserving image quota (no charge on validation
  failure), `/media` errors are 400 not 500 (429 quota passthrough),
  request bounds, media save atomicity (no orphan asset/storage),
  comment ignore of a replied comment is 409 like bulk (15 tests).
  Wave 109 — date-bound overflow (`9999-12-31` end-of-day etc.) is a
  clean 400/422 everywhere, single comment pin enforced by partial
  unique index `uq_comments_one_pinned_per_post` + post-row lock,
  whitespace-only reply draft normalizes to cleared (24 tests).
  Wave 110 — Esc-clear on ApiKeys/Webhooks/MediaPools/Growth/
  HookLibrary searches, influencer list controls i18n'd, atomic
  `POST /influencers/bulk` (tenant-scoped, per-item results, one
  commit, start gate identical to PATCH) with per-item PATCH fallback
  on wholesale failure. Wave 112 — influencers header/intro + editor/
  detail/create deep surfaces i18n'd EN/ES/HT via `td()`/`DT` with
  parity tests; docs synced to Waves 105–110 (manifest 556).
  Wave 106 — What-If skill-faithful local render (above; segment
  boundary cuts + long-sentence shot splitting for all MPT
  templates, Three.js scene/spec fixes, render frames off tmpfs,
  edge-tts operator-CA trust; 10 tests). Wave 111 — template QA
  remaining (motion 12 + video 5 non-What-If + story 5, above;
  11 tests). Wave 113 — frontend perf headroom by lazy/split only
  (DeferredBanners, GrowthSections, TopicsRssTab,
  NewAgentLaterSteps; numbers above and in `docs/PERFORMANCE.md`).
  Wave 114 — security/tenant fuzz: **critical** `watermark_logo`
  arbitrary local-file read closed (own-media key only, validated
  at write/import/render, media-root confinement + size/pixel
  caps), influencer/screenshot/media-size bounds, huge bulk ids
  per-item/clean 422 (8 tests). Wave 115 — What-If residuals:
  p4 rerun closed via egregiously-fast caption re-cue (gate
  thresholds unchanged), character/coast polish, caption groups
  65→23 events (~0.98s mean — verbatim 2–4 words at ~2.9wps
  cannot honestly reach 2–3s/group), BGM honestly skipped (no
  free/local licensed asset in repo). Wave 116 — bounds/path
  audit round 2: agent + 19-schema field bounds vs columns,
  gateway-respond `media_url` SSRF/traversal/foreign-media
  closed, renderer gateway-media fetches on `safe_get`
  (DNS-pinned, bounded), X/YouTube admin media paths confined to
  the media root (11 tests). Manifest reached **570**.
  (No Wave 117/118 log entry at the Wave 119 sync.)

Earlier stack (Waves 4–12, live): autonomous motion/video (all 12 motion
templates), durable Postgres media, IG crosspost + resumable retry,
render-memory cuts (332→119MB peak), stale-job heartbeat/refund,
team workspace roles, gateway fairness + health, Meta App Review pack +
data-deletion callback, scheduler fairness/budgets, judge calibration +
caption readability gates, measured-only analytics + IG insights store,
security hardening, series planner, hook library, caption A/B, webhooks,
scoped API keys, backup/restore with chunked export, RTL Pillow cards.

## Honest remaining — live/owner only

1. Skill-faithful What-If visual proof live after push (post #7 proved
   render+narration+publish, not skill visuals). See checklist §5.
2. Live Postgres unproven (compile-level + SQLite fallback tested;
   Wave 44 indexes, the Wave 61 gateway dedupe index / refund-token
   table, the Wave 94 comments unique index race and the Wave 99
   media advisory-lock race not live-PG verified). Needs Neon branch
   or approval for embedded pgserver.
3. Real screen-reader pass (NVDA/JAWS/VoiceOver) + real-device visual
   check + real-device PWA install prompt — keyboard/AX-tree/
   computed-contrast checks done (Wave 40/45); install prompt owed
   since Wave 41/51.
3b. Native-speaker ES/HT review unproven — chrome (47/55/62) plus
   deep bodies (Wave 80 Studio Manual/AI, Comments, Scheduler, Agents,
   Notifications; Wave 110 influencer list; Wave 112 influencer
   editor/detail/create) are machine-drafted, not native-checked;
   help topic bodies, dashboard widgets, most other page bodies,
   agent creation-wizard chrome, shared TemplatePicker/
   CaptionStylesPanel bodies and backend notification text stay
   English.
4. Owner dashboard steps: register data-deletion callback in Meta app,
   Meta App Review submission (pack in `docs/META_APP_REVIEW.md`),
   cron-secret rotation (parked at owner's word 2026-12-16 — do not
   re-raise until they do).
5. DM/competitor/IG-insights need Meta App Review scopes; code is
   capability-gated and honest until granted.
6. Known local residuals (per-wave log): calendar summary is 219KB at
   the 500-item cap and search ILIKE still seq-scans on PG (46);
   activity summary ~198B/row, agent-health strings repeat (50);
   persisted ES/HT first paint held blank ~50–60ms local (62);
   perf headroom is ≥4kB/route but topics sits at 4094B after
   Wave 100 — any shared-chunk growth must be measured again, and the
   frontend gate (eslint/tsc/build/a11y/pwa/perf) is a moving-tree
   snapshot until rerun frozen;
   quota peek (81) is advisory under races (in-slot reserve stays
   authoritative, raced download discarded uncharged); hook-bait gate
   (84) is lexical — unclustered-niche synonym delivery can still
   false-fail; analytics top/template/best-time use latest snapshot
   while weekly is as-of week end, by design (86); scheduler dispatch
   window query proven on SQLite only, live Postgres unproven (83);
   legacy active gateway duplicates would skip the dedupe index until
   cleaned + restart (61); delivery retry synchronous in-request (37);
   provider metrics process-local by design (36/38); PWA install banner
   panel-only, no manifest screenshots (41); emoji stripped in Pillow
   cards, local-motion motifs template-keyed when gateway off (39);
   mobile table headers hidden from SR (40); topics source-health/
   trend/page and calendar agenda sort/page/search not URL-synced (64);
   admin-role API key with write scope can connect/disconnect Pages
   (documented cap), viewer members read workspace content by id,
   unaddressed team invites are bearer links by design (67);
   engagement/series `scheduled_at` accepts integer timestamps,
   unknown extra fields ignored by design (68); dropped-record counts
   aggregate per panel, numeric strings coerced (66/69/70); total
   static JS gzip grew with async-chunk duplication (71); sub-route
   breadcrumb keeps phone h1 at ~120px, language select shows codes,
   theme cycle can take 2 taps (73); session-expired banner chunk is
   async (a 401 before it mounts shows only the form error) and
   pages/connect short forms have no autosave (76); legacy DBs with
   duplicate comment rows run without `uq_comments_post_comment_id`
   until cleaned + restart (94); deleted comments absent from a poll
   payload cannot be parked (no webhook delete), DM `uncertain` rows
   need manual Meta reconcile, IG comment polling still App-Review
   gated (93); same-headline syndication still duplicates, discovery
   -path `Retry-After` not honoured, `clock_skew` value not rewritten
   in DB (92/95); Topics tab body beyond health labels stays English
   and Published column hides at 1280–1535 desktop (96/98); media
   `get_range` cannot sha-verify a slice, pool dedupe is item-level
   (same clip cannot fill both footage sides) (99); toasts still
   visually cover the label underneath while visible (clicks pass
   through; auto-dismiss bounds it), an expiry-misclick window remains
   if a toast vanishes as its body is clicked, undo pause-on-hover now
   triggers only over its buttons, and the all-4-banners stack reaches
   29.75rem (100); gateway lease recovery can duplicate work if the
   original worker is merely slow (answer still exactly-once),
   text-generation quota is still kept when the whole provider chain
   fails (needs engine-level token threading), legacy/system gateway
   rows without a quota token refund nothing, the SQLite enqueue lock
   and HMAC v2 nonce cache are per-process, and live-Postgres
   influencer bulk cap
   is 50 per call (larger selections fall back to per-item PATCHes),
   media partial-provider success still charges the full reservation
   by design, live-Postgres pin-lock/index behaviour unproven
   (108–110); What-If caption groups ~1s mean, no BGM until a
   licensed track is supplied, eclipse Moon exits frame (106/115);
   gateway-art/pool/video skill visuals are labelled local
   stand-ins, paint-mv/stick-toon caption gaps at shot boundaries,
   headline/border-only frames still pass pixel gates (111); total
   static JS 89.6% of budget is the tightest perf check (113);
   gateway/health rows stay outside tenant criteria by design,
   responses intentionally unbounded, gateway external https media
   still fetched (now public-only `safe_get`) (114/116); frozen
   gates must rerun after Waves 106–116.

## How to push (owner's word only)

```bash
github push-files --owner lensphilisme --repo agentic-ai-social-media-manager --branch main --message "God-level waves 13-116: UX speed, i18n EN/ES/HT, backend reliability/perf/data-integrity, AI resilience, a11y/design/PWA, template quality + What-If skill render, toast click-through, gateway lease/quota refund, influencer bulk, media/date-bound + watermark/SSRF/path hardening, frontend perf headroom" --source-dir ~/workspace/agentic-ai-social-media-manager --paths-file ~/workspace/godlevel-next-paths.bin
```

Before that command: complete `docs/PRE_PUSH_CHECKLIST.md` §0–§2 on the
frozen tree (incl. one clean whole-suite run; the PNG-icon binary
question is resolved — manifest is 100% text, Wave 51). Deploy order:
one snapshot push to `main` → Render backend + Vercel frontend
auto-deploy → watch `/health` (warnings empty), login, gateway
pending-count → append SHA + manifest paths to the sync record → run
checklist §5 live checks. Operator steps after the push: once the v2
frontend is live, set `GATEWAY_HMAC_REQUIRE_V2=true` on the backend to
close the v1 HMAC window (Wave 22); for the Meta app icon, download
`/app-icon-1024.png` from the live site (generated route, no repo
file); check boot logs for skipped `uq_gateway_active_dedupe` (Wave 61)
`uq_comments_post_comment_id` (Wave 94) and
`uq_comments_one_pinned_per_post` (Wave 109) indexes — legacy
duplicates skip the index with a warning; clean them and restart
to gain it. Rollback: redeploy
previous commit on Render/Vercel as a matched pair; DB migrations are
additive, no downgrade path (`docs/MIGRATION_SAFETY.md`).
