# Browser verification and performance

Build `frontend/web` with `npm ci` and `npm run build`. From the repository root with the backend dependencies installed, run:

```text
python -m backend.tests.browser_smoke --lighthouse
```

The harness starts Next.js in production mode and FastAPI on temporary loopback ports. It creates a fresh SQLite database, a signed gateway, two separate accounts, private images, and delivery and analytics fixtures. It uses a deterministic text provider and leaves automation disabled. Playwright uses installed Microsoft Edge on Windows or its bundled Chromium. Add `--web-dir PATH` to test a separately staged production build. On a machine without Edge, install the test browser with `python -m playwright install chromium`.

The smoke test checks the main screens and setup forms at 320, 360, 390, 768, 1024, and 1440 pixels. It checks keyboard navigation, reduced motion, media access, account isolation, and session expiry. Its 390-pixel scenario follows data from the browser through the proxy and API into the fixture database, including draft autosave, schedule conversion across timezones, delivery reconciliation, job results, agent setup, and CSV export. It also checks the UI's error and loading states with a simulated outage and a throttled connection.

Lighthouse 13.6.0 uses an authenticated fixture cookie and mobile emulation for Dashboard, Studio, and Comments. The harness confirms each run stays on the requested private route and prints only the summary metrics. The Playwright interaction sample uses a 390-pixel viewport, 4× CPU slowdown, and Event Timing to report the longest captured duration from a small set of scripted interactions.

Field Core Web Vitals require representative production traffic and the 75th percentile of page loads. The good thresholds are LCP at or below 2.5 seconds, INP at or below 200 milliseconds, and CLS at or below 0.1. Lighthouse navigation reports total blocking time, and the Playwright sample covers specific lab interactions. [Web Vitals measurement guidance](https://web.dev/articles/vitals)

## Wave 21 frontend performance (2026-12-20, local)

Measure first: `node scripts/bundle-report.mjs` (in `frontend/web`,
after `npm run build`) prints per-route synchronous client JS from the
build manifests — Next 16/Turbopack no longer prints First Load JS.
Note the manifest marks lazy chunks as synchronous, so treat it as an
upper bound and confirm real loading in the browser network tab.

What changed:

- **Deferred chrome**: GlobalSearch, keyboard shortcuts, and the PWA
  manager load on intent/idle (`components/DeferredChrome.tsx`), not in
  every panel route's first paint. The Search button paints instantly
  as a placeholder; Cmd/Ctrl+K, `/`, hover, and the sidebar entry all
  open the real dialog. Likely next routes prefetch on idle, skipped
  on Save-Data/2g.
- **Lazy tab panels**: `SectionTabs keepMounted` now mounts a tab only
  after its first visit (typed forms still survive tab switches), and
  Account/Templates/Analytics tab panels, the Scheduler queue, the
  caption editor, the template picker in wizards/editors, and the hook
  library are `next/dynamic` with skeleton fallbacks. Hidden tabs no
  longer fetch on page load.
- **Preview economy**: `LazyPreviewImage` caches blobs LRU-style (60),
  caps concurrent preview fetches at 4, and retries 429/5xx once
  honouring `Retry-After`. The template catalog is shared module-wide
  (one fetch, 60s cache) instead of refetching per wizard mount.
- **Request economy** (`lib/api.ts`): identical signal-less GETs in
  flight share one request; `apiPrefetch()` warms a GET on hover/idle
  intent (consumed within 15s, dropped by any write); 429 retries
  honour `Retry-After`; one retry for plain connection failures on
  reads; offline requests fail fast with plain wording and an offline
  banner (`OfflineBanner`) that confirms when the connection returns.
- **Long lists**: `content-visibility: auto` utilities (`.cv-list`,
  `.cv-grid`, `.cv-row` in `globals.css`) skip off-screen layout/paint
  while keeping every row in the DOM for find-in-page, keyboard
  triage, and screen readers.
- **Skeletons**: shared `components/Skeleton.tsx` shapes for route
  `loading.tsx` files (16 panel routes), lazy panels, and client
  lists; `ErrorRetry` gives one error-with-retry shape.
- **Optimistic updates**: notification mark-read/read-all (centre +
  bell), agent pause/start, and dashboard pin/unpin flip instantly
  with rollback on failure.
- **Dashboard**: Top Comments fetches when it nears the viewport, not
  on mount. Notification polling pauses in hidden tabs.
- **Caching headers**: `/fonts/*` immutable for a year, app icon a
  week, manifest an hour (hashed `/_next/static` already immutable);
  `next/image` prefers AVIF/WebP with a 30-day minimum cache TTL.
- All raw `<img>` previews are `loading="lazy" decoding="async"`;
  Manual Studio video thumbnails go through `LazyPreviewImage`.

## Wave 41 PWA/offline/install + performance budgets (2026-12-20, local)

PWA shell v2 (`frontend/web/public/sw.js`, `components/PwaManager.tsx`,
pure decisions in `lib/pwa-ux.ts`):

- The service worker still caches only public static assets and never
  `/api/` or page HTML. New: a waiting worker no longer seizes open
  tabs — the panel offers "A new version is ready / Reload now /
  Later" and only then posts `SKIP_WAITING`; update checks run on
  focus/visibility return, throttled to hourly. Activation purges
  only `agentic-shell-*` caches (v1 deleted every cache on the
  origin), the runtime cache is bounded (160 entries, precache
  exempt), stable-name assets are stale-while-revalidate, hashed
  bundles cache-first, range/no-store/opaque responses untouched,
  and navigation preload is enabled.
- Install: dismissible banner when the browser offers a prompt (or
  iOS Share steps, since iOS never fires the prompt), snoozed 14
  days after "Not now"; Account's install card shows platform steps,
  real storage usage, and "Clear offline shell". Manifest gained
  192/512/maskable icons and shortcuts (Studio/Comments/Scheduler/
  Dashboard). The offline page names the attempted route and reloads
  itself when the connection returns.

Performance budgets (`frontend/web/scripts/perf-budget.mjs`,
`perf-budgets.json`; `npm run test:pwa` source-only, `npm run
test:perf` after build; both plus `test:a11y` run in the existing
Release checks frontend job — no new CI job):

- Source layer: manifest installability (icons generated from the
  text SVG in `src/lib/app-icon.ts` by force-static route handlers —
  Wave 51, since binaries cannot ride the text-only snapshot push;
  declared sizes/purpose must match the routes, a binary icon in
  `public/` fails), shortcut/start URLs are real routes,
  service-worker guards, precache files present, and public-asset
  size budgets. Build layer measures the generated icon PNGs
  (largest 110.0kB of 160kB; precache incl. generated icons 102.0kB
  of 160kB at Wave 51).
- Build layer: total static JS/CSS raw+gzip, largest chunk, and
  per-route synchronous JS gzip (default 52kB, scheduler override
  58kB). Over 90% of a budget warns; over 100% fails CI. Raising a
  budget is a deliberate edit to `perf-budgets.json` with the reason
  in the commit/PR — the script never auto-raises.
- Wave 62 (2026-12-20, local): the ES/HT UI dictionaries had pushed
  14 routes over the sync budget (activity 60.2kB of 52kB). Fixes,
  no budget raised: ES/HT dictionaries split into lazy chunks
  (`src/lib/i18n-es.ts` / `i18n-ht.ts`, loaded by `loadLocale()` on
  toggle or at startup for a stored choice; English stays
  synchronous and is the fallback; a pre-paint script in the root
  layout holds the body for a stored ES/HT choice until the pack
  lands so English never paints), HELP_TOPICS (~21kB) stopped
  riding sync JS via `openHelp` (now the light `src/lib/help-open.ts`;
  topics ship only in the lazy HelpCenter chunk), and 14 dictionary
  keys no surface referenced were deleted. Result on a fresh build:
  all 37 routes in budget (studio heaviest against the default at
  51.9kB of 52kB — thin margin, watch it; scheduler 52.5kB of its
  58kB override; activity 60.2→46.7kB, comments 59.5→46.0kB);
  total static JS 754→669kB gzip of 850kB. Guards:
  `test_wave47_i18n` fails if the dictionaries or help topics creep
  back into synchronous imports.
- Wave 113 (2026-12-21, local): route sync-JS headroom, no budget
  raised. Event-only banners (rate-limit/offline/slow) moved behind
  `components/DeferredBanners.tsx` — a tiny shim registers the
  listeners immediately, buffers early events and replays them once
  the lazy banner chunk mounts (first event or idle), so nothing is
  swallowed; the rate-limit toast now also covers non-panel routes.
  Growth's Comment-to-DM + Competitor sections
  (`components/GrowthSections.tsx`), the Topics RSS tab
  (`topics/TopicsRssTab.tsx`, loads on first tab visit) and wizard
  steps 5–6 Safety/Review (`agents/new/NewAgentLaterSteps.tsx`) are
  `next/dynamic` ssr:false with heading/skeleton fallbacks; state and
  actions stayed in the parents, JSX unchanged. Result on a clean
  build (`test:perf` PASS, 48 checks, 0 near limit): topics
  48,393→46,918 B gzip (90.9%→88.1% of 52kB), agents/new
  47,805→46,307 (89.8%→87.0%), growth/team 47,371→44,932
  (89.0%→84.4%), activity 88.5%→87.2%. Trade-off, honestly: total
  static JS gzip rose 775,406→779,625 B (89.1%→89.6% of 850kB) from
  extra chunk wrappers — sync headroom bought with async bytes.
- Wave 119 docs sync (2026-12-21, local): no perf change. Waves
  106/111/114–116 added no frontend routes or sync JS (What-If/
  template QA are backend render paths; watermark/bounds/SSRF
  hardening is backend validation; gateway-media renderer fetches
  moved to bounded `safe_get`, 25/25/64MiB caps). The Wave 113
  numbers above stand: 0 near-limit routes, total static JS
  779,625B gzip (89.6% of 850kB) is the tightest check, and the
  frozen frontend gate (lint/tsc/a11y 175 tsx/pwa/build/perf)
  still reruns on the final tree before any push. No Wave 117/118
  log entry exists at this sync.
