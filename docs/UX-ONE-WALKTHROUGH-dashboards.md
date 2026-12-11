# UX One-Walkthrough — dashboards (Analytics + Account) and mobile nav clearance (2026-11-30)

Follow-up to `docs/UX-WIZARDS.md`. Same rule: **one tab, one thing — no
scrolling down to another section.** Two dashboard-style pages were still
stacking every section vertically, and the fixed mobile bottom nav had a
reported overlap with form content. Both are fixed here; nothing else
changed, no backend behaviour changed, nothing committed or pushed.

## What changed

| File | Change |
|---|---|
| `frontend/web/src/app/(panel)/analytics/page.tsx` | Sticky anchor `SectionNav` replaced by `SectionTabs` (Overview / Engagement / Top posts / Learning loop). Server component; every section is passed in as tab `content`, so all 7 server-side fetches are untouched. Section `id`s kept (harmless, still linkable). |
| `frontend/web/src/app/(panel)/account/page.tsx` | 5 stacked sections tabbed as Profile & usage / Security / Sessions & activity. Every form and action byte-identical, only regrouped: Profile = Timezone and usage form; Security = Change password + Two-step verification forms; Sessions & activity = Active sessions + Recent security activity. Uses `keepMounted` (below) so switching tabs never wipes typed input. |
| `frontend/web/src/components/SectionTabs.tsx` | New optional `keepMounted` prop: renders all tabs and hides inactive ones with `hidden` instead of unmounting them. For uncontrolled forms (Account) — tab switches keep typed-but-unsaved input. Default behaviour (render active tab only) unchanged for heavy read-only galleries (Templates, Analytics). |
| `frontend/web/src/app/globals.css` | `:root { --mobile-nav-h: 64px; }` — one source of truth for the nav height — and `scroll-padding-bottom` on mobile so anchor jumps and focus/`scrollIntoView` scrolls land content above the fixed nav instead of under it. See "Lightning CSS" note below. |
| `frontend/web/src/app/(panel)/layout.tsx` | `main` bottom padding `pb-28` → `pb-[calc(var(--mobile-nav-h)+env(safe-area-inset-bottom,0px)+3rem)]` — the same 112px with no safe-area, and it grows with the safe-area on a real phone instead of staying fixed. Desktop unchanged (`md:py-8` still wins there, 32px). |

## Before / after — section counts and page height

Measured with Playwright, logged in as demo@local, `scrollH` =
`document.documentElement.scrollHeight`.

| Page | Before | After |
|---|---|---|
| Analytics (390×844) | 4 sections stacked, scrollH **5401** | 1 section per tab: Overview **905**, Engagement **905**, Top posts **905**, Learning loop **4777** (see open item: pacing dump) |
| Analytics (1280×900) | 4 sections stacked, scrollH **3055** | Overview **900**, Engagement **900**, Top posts **900**, Learning loop **2594** |
| Account (390×844) | 5 sections stacked, scrollH **12168** | 1 tab at a time: Profile & usage **905**, Security **977**, Sessions & activity **15826** (see open item: session bloat) |
| Account (1280×900) | 5 sections stacked, scrollH **7744** | Profile **900**, Security **900**, Sessions & activity **9791** |

Tab checks (mobile and desktop): each Analytics tab shows exactly its one
section (`overview` / `engagement` / `top-posts` / `learning`); each Account
tab shows exactly its headings (Profile → "Timezone and usage"; Security →
"Change password", "Two-step verification"; Sessions → "Active sessions",
"Recent security activity").

## Mobile bottom-nav clearance — measured, not assumed

Nav measured live: **61.8px** tall (48px links + 2×.4rem padding + 1px
border, no safe-area in headless Chrome). `main` bottom padding measures
**112px** mobile / **32px** desktop. Method: on each page, scroll to the
very bottom, take the lowest visible interactive element's bounding box and
compare its bottom edge to the nav rect top (782.2px at 390×844).

| Page (390×844) | Last interactive element at page bottom | Clearance above nav |
|---|---|---|
| Analytics | "Overview" tab button, bottom 188 | **594.2px** |
| Account | "Save preferences", bottom 681 | **101.2px** |
| Influencer create | "Next", bottom 731.9 | **50.3px** |
| Agent create | "Next", bottom 731.9 | **50.3px** |
| Dashboard | "Refresh", bottom 647 | **135.2px** |
| Engagement | "Schedule", bottom 372.8 | **409.5px** |
| Browser | "Capture Screenshot", bottom 425 | **357.2px** |
| Templates | "Video templates" tab, bottom −2935 (top of page; bottom of page is non-interactive cards) | **3717.2px** |
| Topics | "Seed Topics" tab, bottom 488.1 | **294.2px** |

Minimum clearance anywhere is **50.3px** (the wizard Next buttons) — the
old `pb-28` already cleared the nav everywhere; the reported overlap does
not reproduce on any page now. The hardening above (nav-height-derived
padding + `scroll-padding-bottom`) makes that clearance structural instead
of a magic number.

**The one real gap found — `scrollIntoView` under the nav:** before the
fix, `scrollIntoView({block: 'end'})` on the influencer wizard's Next button
landed it at bottom **843.9px**, i.e. **61.7px under the nav** — a focused
field or anchor jump near the bottom could sit behind the fixed nav even
though the page bottom itself cleared it. After `scroll-padding-bottom`:
button bottom **763.9px**, clearance **+18.3px** above the nav. Verified
again after the VM restart below.

**Lightning CSS ate the first version of the rule.** The plain
`html{scroll-padding-bottom:calc(var(--mobile-nav-h) + env(safe-area-inset-bottom, 0px) + 1rem)}`
inside the mobile media query was dropped by the Tailwind/Lightning build
(the served stylesheet had no such rule; computed `scroll-padding-bottom`
was `auto`). The declaration is valid CSS — injected directly it computes
to 80px and fixes the scroll — so the build pipeline, not the browser,
discards it. The shipped fix is a fallback pair:
`scroll-padding-bottom:80px; scroll-padding-bottom:calc(...)` — the plain
80px survives the build (computed style now reads **80px** in headless,
which equals the calc with zero safe-area). On a real phone the calc
should win when kept; if the build drops it there too, the 80px fallback
still covers a ~62px nav, and leaves ~18px over a ~96px safe-area nav
for `scrollIntoView` — acceptable, but worth a re-check on a real device.

Horizontal overflow: **0px on every probed page at both 390×844 and
1280×900** (before and after).

## Account forms — verified live

- **Save end-to-end:** Profile tab, "Save preferences" with the current
  `daily_text_limit` (100) submitted unchanged → "Account preferences
  saved." notice shown. Passed in the first after-run; the post-restart
  probe's first attempt failed with no notice while the full backend test
  suite was hammering the same 1.5-CPU VM (login itself needed a retry);
  a clean retry immediately after passed. Not a code issue — contention.
- **Typed input survives tab switches** (`keepMounted`): typed a password
  on the Security tab, switched to Profile and back — value still there.
- Password change and TOTP setup/disable were **not** exercised live
  (would change demo credentials / 2FA state); their markup and handlers
  are untouched — only moved inside a tab.

## Re-audit of the remaining pages (all checked 2026-11-30)

| Page | Verdict |
|---|---|
| Dashboard | **Checked, leave as-is** — overview sections (Get Started, stat cards, chart, System Pulse, top comments), no step-flow; the task explicitly leaves it alone. |
| Influencers list | **Checked** — single list + intro + Create link. |
| Agents list | **Checked** — single list. |
| Comments | **Checked** — single CommentsClient. |
| Engagement | **Checked, leave as-is** — one queue workspace: Next Due card + Create/Bulk forms beside the task list. It stacks, but it is a single job (review the queue), not a step-flow and not a section sitting above/below a wizard. Flagged as the next candidate if the user wants it tabbed (Queue / Create / Bulk). |
| Activity | **Checked** — single ActivityClient. |
| Pages | **Checked** — single connection list. |
| Browser | **Checked** — single purpose: capture settings beside result. |
| Templates | **Checked** — already tabbed (Video / Carousel / Quote). |
| Topics | **Checked** — already tabbed (Seed topics / RSS / Sources). |
| Connect | **Checked** — already one 3-step walkthrough. |
| Login | **Checked** — single centered card. |
| Studio / InfluencerEditor / AgentEditor / detail pages | **Not touched** — other agents own those. |

## Verification

- `npx tsc --noEmit` in `frontend/web`: **clean**. (One self-inflicted
  syntax error on the way — a JSX `{/* */}` comment inside the `content: (`
  paren parsed as a JS block; converted to a plain `/* */` comment.)
- Playwright, 390×844 and 1280×900, demo@local, localhost:3000: all
  numbers above; probe script
  `ux-proof/one-walkthrough/dashboards/probe_clearance.py`.
- Full backend suite: **570 tests, OK, in 1449.7s** (`Ran 570 tests in
  1449.714s`, zero failures/errors, log `/tmp/ux-one-walkthrough-suite.log`).
  Started early as instructed; the first run was killed by the VM restart
  below and the count is from the restarted run. Kokoro stayed up for the
  whole run this time (it had died in the previous pass's run), so unlike
  that run there were no Kokoro errors at all.
- Screenshots in `ux-proof/one-walkthrough/dashboards/`: `before-*-{mobile,desktop}-bottom.png`
  and `after-*-{mobile,desktop}-bottom.png` for all 9 pages, per-tab shots
  `after-analytics-{overview,engagement,top-posts,learning-loop}-{390,1280}w.png`
  and `after-account-{profile-usage,security,sessions-activity}-{390,1280}w.png`,
  `after-account-save-mobile.png`, plus `before-measurements.json` /
  `after-measurements.json`.

## Open items

1. **Learning loop tab is still very long** (4777px mobile / 2594 desktop).
   Almost all of it is one card: Pacing (read-only) renders the whole
   `GET /pacing` payload as one row per key, values `JSON.stringify`d —
   the card alone is ~3991px tall of dense JSON (e.g. `animals`,
   `payoff_interval_s: 5 · …`). Real data, not a layout bug, but the tab
   is a wall of it. Candidate follow-up: collapse/truncate pacing rows or
   show the payload as one scrollable `<pre>` instead of a row per key.
2. **Sessions & activity tab is ~15.8k px tall on mobile** because the demo
   account has accumulated ~150+ sessions (every probe login creates one;
   the list grows with each run — 12168px → 12987px → 15826px across this
   job's probes). Not a layout bug, but the tab needs pagination or a
   "revoke all others" action eventually; demo sessions should be pruned
   on the next demo-data reset.
3. **Transient load flakes under suite contention** (both retried clean):
   one desktop Analytics tab click timed out at 30s, and one account-save
   attempt showed no notice — both while the full backend suite was
   running on the same 1.5-CPU VM. No code change indicated.
4. **VM restarted mid-job** (~07:20 UTC): /tmp wiped, all three local
   services died, the first full-suite run's log was lost with it. Backend,
   frontend (re-seated on port 3000 after it first came up on 3001) and
   Kokoro were restarted, the suite was restarted from scratch, and the
   full probe was re-run clean after the restart. Nothing in the repo was
   lost.
5. **Not verified on a real phone:** safe-area behaviour (headless
   safe-area is 0) and the `scroll-padding-bottom` calc vs its 80px
   fallback on a notched device — see the Lightning CSS note above.
