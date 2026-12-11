# Studio — one walkthrough per tab (2026-11-30)

Follow-up to `docs/UX-WIZARDS.md`: the wizards themselves were already
step-by-step, but the Studio **page** still stacked three flows vertically,
so the user had to scroll past one flow to reach the next. This pass puts
each flow behind its own tab.

## Before / after flow counts

| | Before | After |
|---|---|---|
| Flows on the Studio page | **3 stacked on one page** — (1) Saved content (`PostWorkspace`, tabbed internally), (2) Manual Studio wizard, (3) AI Studio wizard ("Create new content"), with an anchor nav (`#saved` / `#generate`) at the top | **1 flow per tab** — exactly one visible at a time |
| Tabs | none (anchor links) | **Saved \| Manual Studio \| AI Studio** |
| Full page height (measured, localhost:3000) | 4497px @ 390×844 · 3067px @ 1280×900 | one flow per viewport; no second wizard below the fold on any tab |
| Horizontal overflow | 0px | 0px at both sizes, all tabs |

Before proof: `ux-proof/one-walkthrough/studio/before-mobile.png`,
`before-desktop.png` (full-page captures of the stacked page — Saved list,
then Manual Setup, then the AI Generate wizard, all on one scroll).

## What changed (3 files only, nothing else touched)

- `frontend/web/src/app/(panel)/studio/page.tsx` — server page reads
  `?tab=saved|manual|ai` (invalid value falls back to Saved) and passes it
  as `initialTab`. Default tab is Saved. When `?post=<id>` is present the
  Saved tab is forced with that post open (existing deep-link behaviour,
  unchanged). The anchor nav (`#saved` / `#generate`) is gone.
- `frontend/web/src/app/(panel)/studio/StudioWorkspace.tsx` — the three
  flows now render as tab panels under a `tablist` (Saved / Manual Studio /
  AI Studio). **All three stay mounted; hidden panels get `hidden`, they
  are never unmounted** — so switching tabs keeps each wizard's state
  (typed text, wizard step, completion state). Tab clicks also update the
  URL with `history.replaceState` (`/studio?tab=manual`, no navigation and
  no server re-fetch), so the tab is shareable/deep-linkable.
- `frontend/web/src/app/(panel)/scheduler/page.tsx` — one line: its link
  `/studio#manual` → `/studio?tab=manual` (the anchor no longer exists).

Deliberately **not** reused: `components/SectionTabs.tsx` renders only the
active tab's content, which would unmount the other two wizards and reset
their state on every switch. The new tab bar copies its pill styling
(emerald active pill) with custom state instead.

Deliberately untouched: `ManualStudio.tsx` and `StudioClient.tsx`
internals — the P5 fal.ai wiring (`render_style="ai"` select, judge gate,
draft stamping) and all wizard logic are exactly as they were. No feature
removed, no API route or backend change. Page title/top bar and Saved
behaviour are identical.

## Verification (2026-11-30, localhost:3000, demo@local)

- `npx tsc --noEmit` in `frontend/web`: **clean**.
- Playwright probe `ux-proof/one-walkthrough/studio/probe.py` (login
  demo@local / Demo1234!Local), final clean run: **25/25 checks pass at
  390×844 and 25/25 at 1280×900**:
  - 3 tabs present; Saved selected by default; exactly one flow visible
    per tab (asserted on the DOM, not just visually); 0px horizontal
    overflow on every tab.
  - Tab-switch state: typed text in Manual → Write survived switching to
    Saved and back, on the same step.
  - Manual type flow end-to-end: Setup → What to make → Write → Style →
    Review → Save draft; drafts **#15 (mobile)** and **#16 (desktop)**
    saved and found in Saved content in the final pre-restart run, and
    **#17/#18** in the post-restart re-run (see below). (The save asks a native
    `window.confirm("Save as a draft…?")` — the probe auto-accepts it, as
    a user tapping OK would; without that, Playwright auto-dismisses the
    confirm and the save silently aborts. That cost one debug round.)
  - AI Studio: 3-step wizard renders (Generate / Review & media /
    Publish & done).
  - fal.ai Render select: in Manual → "Prompt / link → AI video" →
    Template step, the Render select offers both options, including
    "AI video — fal.ai (paid per second, needs FAL_API_KEY)".
  - `?post=<id>` forces the Saved tab and opens that post (verified with
    the just-saved drafts #15/#16); invalid `?tab=bogus` falls back to
    Saved.
  - Scheduler link lands on `/studio?tab=manual` with the Manual tab
    active.
- Screenshots in `ux-proof/one-walkthrough/studio/`: `before-{mobile,
  desktop}.png`, `after-saved-{mobile,desktop}.png`,
  `after-manual-write/review/done-{mobile,desktop}.png`,
  `after-manual-aivideo-{mobile,desktop}.png`,
  `after-ai-{mobile,desktop}.png`, `after-saved-post-{mobile,desktop}.png`.
  Probe script: `probe.py` (plus `debug_mobile.py`, used for one
  mobile-only diagnosis round).

Honest notes on the verification runs: the first full runs were flaky
under CPU contention from concurrent work on this VM (a transient
`nextjs-portal` intercept on the mobile Next button, one login page that
did not hydrate in time, two checks that needed longer waits than the
probe first allowed). Every check passed in the final clean run, and the
two mobile-only failures in the run before it both passed immediately in
an isolated re-probe — they were probe timing, not app behaviour. No
check ever failed because of the restructure itself. Not verified live
without keys (unchanged from UX-WIZARDS.md): AI draft generation,
AI-video generation itself, carousel/screenshot/shorts flows, and
StudioClient publish — their steps render; the underlying calls fail
cleanly with the no-key error.

**VM restart mid-job:** the VM restarted after the clean run, wiping
`/tmp` (both server logs and the system Playwright install) and stopping
both local servers. Backend + frontend were restarted (backend
`/health` ok; frontend briefly landed on :3001 because :3000 looked
busy, then was restarted on :3000 once the port was confirmed free —
nothing on :3000 belonged to another agent), Playwright was reinstalled
(`pip install playwright`, Chromium binaries were still cached), and the
full probe was re-run: **25/25 mobile, 24/25 desktop** — the single
desktop miss was the `?post=` text wait timing out at 20s on the cold
post-restart backend; a direct re-check with a 60s wait passed
(`?post=18` opens draft #18, Saved tab selected). So every check passes
on the restarted stack too.

## Open items

- **Probe drafts in the demo account** (clearly labeled, not deleted):
  several "One-walkthrough probe post — tab state check." drafts
  (#9–#18 across the probe runs, incl. #17/#18 from the post-restart
  re-run). Delete them when the demo data is next reset. (Same standing
  note as the UX-WIZARDS.md probe records.)
- **Out of scope, found while verifying** (files I was told not to touch):
  `components/PostWorkspace.tsx:270` still links to `/studio#generate`
  in its empty state ("Create content in Studio") — that anchor no
  longer exists, so the link now lands on the Saved tab instead of the
  AI Studio. It should become `/studio?tab=ai`. Likewise
  `app/(panel)/activity/ActivityClient.tsx` builds
  `/studio?post=<id>#saved` — still works (the `?post=` forces Saved),
  the `#saved` fragment is just dead weight now.
- **Pre-existing cosmetic, unchanged:** the app's fixed mobile bottom
  nav overlaps the form's bottom edge while scrolling (already noted in
  UX-WIZARDS.md). Content is still reachable by scrolling.
- Nothing in this change is committed or pushed.
