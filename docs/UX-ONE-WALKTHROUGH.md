# UX One Walkthrough — one flow per page/tab (2026-11-30)

Follow-up to `docs/UX-WIZARDS.md`. The wizard pass left a real problem
behind: pages still stacked multiple step-flows vertically, so the user
scrolled down past one flow to reach another. The rule for this pass:

**Each page or tab has exactly ONE walkthrough. Never scroll down to reach
another step-flow. Steps that complement each other merge into one wizard;
steps that don't belong together go on another tab or page. One screen =
one step = one primary action.**

Same standing rules: no feature removed, no API route changed, no backend
behaviour changed, wizard state survives Back and tab switches without
losing typed input. Nothing committed or pushed.

## Per-page before / after

| Page | Before | After |
|---|---|---|
| **Studio** | 3 flows stacked on one page: Saved content + Manual Studio wizard + AI Studio wizard (4,497px tall on mobile) | 3 tabs — Saved \| Manual Studio \| AI Studio — one flow visible per tab |
| **Influencer detail** | 6 stacked sections: editor (4 save sections) + Recent runs + Adapted assets | 3 top-level tabs (Settings / Recent runs / Adapted assets); Settings holds 4 sub-tabs |
| **Agent editor** | 5 stacked sections + Advanced `<details>` in one form | 6 tabs inside the same single form (one draft state, one save bar) |
| **Analytics** | 4 stacked sections, scrollH 5,401px mobile / 3,055px desktop | 1 section per tab: Overview 905, Engagement 905, Top posts 905, Learning loop 4,777 (mobile) |
| **Account** | 5 stacked sections, scrollH 12,168px mobile / 7,744px desktop | 3 tabs: Profile & usage 905, Security 977, Sessions & activity 15,826 (mobile) |
| Dashboard, Influencers/Agents lists, Comments, Engagement, Activity, Pages, Browser, Templates, Topics, Connect, login | Checked — single-purpose, no stacked step-flow | Left as-is (Engagement flagged as the next tabbing candidate: Queue / Create / Bulk) |

## What changed, by area

### Studio — `docs/UX-ONE-WALKTHROUGH-studio.md`
- `app/(panel)/studio/page.tsx` + `StudioWorkspace.tsx`: three tabs under
  a `tablist`. All three flows stay mounted (hidden panels get `hidden`,
  never unmounted), so tab switches keep wizard state. Tab clicks update
  the URL via `history.replaceState` (`/studio?tab=manual`, no re-fetch).
  `?tab=saved|manual|ai` deep-links (invalid → Saved); `?post=<id>`
  forces Saved with that post open. Anchor nav removed.
- `app/(panel)/scheduler/page.tsx`: `/studio#manual` → `/studio?tab=manual`.
- `ManualStudio.tsx` / `StudioClient.tsx` untouched — P5 fal.ai wiring
  (`render_style="ai"`, judge gate, draft stamping) intact.
- Follow-up fix (coordinator, same pass): `components/PostWorkspace.tsx`
  empty state still linked to the dead `/studio#generate` anchor — now
  `/studio?tab=ai`. (`ActivityClient.tsx` builds
  `/studio?post=<id>#saved` — still works, the anchor is just dead
  weight, left alone.)

### Editors — `docs/UX-ONE-WALKTHROUGH-editors.md`
- `components/InfluencerEditor.tsx`: editor's 4 sections are sub-tabs
  (Pages / Templates / Schedule & topics / Screenshot post), each keeping
  its exact save button and API call. Also exports `EditorTabBar` and
  `InfluencerDetailTabs` (Settings / Recent runs / Adapted assets).
- `app/(panel)/influencers/[id]/page.tsx`: editor, runs, assets passed as
  panels; no fetch or section markup changed.
- `components/AgentEditor.tsx`: 5 sections + Advanced template weights
  are 6 tabs in the same single `<form>` — same draft state, validation,
  save payload (`save()` untouched), same sticky save bar.
- Deliberate deviation (both Studio and Editors): `SectionTabs` was NOT
  reused for the wizard/editor tabs — it unmounts inactive tabs, which
  would discard unsaved edits and reset wizard state. The new tab bars
  reuse its pill styling but keep all panels mounted-but-hidden.

### Dashboards + mobile nav — `docs/UX-ONE-WALKTHROUGH-dashboards.md`
- `app/(panel)/analytics/page.tsx`: sticky anchor `SectionNav` replaced
  by `SectionTabs` (Overview / Engagement / Top posts / Learning loop);
  server component, all 7 fetches untouched, sections passed as children.
- `app/(panel)/account/page.tsx`: 5 sections → 3 tabs (Profile & usage /
  Security / Sessions & activity); every form/action byte-identical, only
  regrouped.
- `components/SectionTabs.tsx`: new optional `keepMounted` prop (renders
  all tabs, hides inactive) so Account tab switches never wipe typed
  input. Default unmount behaviour unchanged for Templates/Analytics.
- `app/globals.css` + `app/(panel)/layout.tsx`: `--mobile-nav-h: 64px`
  source of truth; `main` bottom padding now derives from nav height +
  safe-area + 3rem (still 112px with no safe-area); mobile
  `scroll-padding-bottom` so anchor jumps / `scrollIntoView` land content
  above the fixed nav.

## Mobile bottom-nav clearance — measured, not assumed

Nav measured live at 390×844: **61.8px** tall; `main` padding 112px.
Method: scroll to the very bottom of each page, compare the lowest
interactive element's bounding box to the nav rect top (782.2px).

Minimum clearance anywhere is **50.3px** (wizard Next buttons). The
reported overlap does not reproduce — the old `pb-28` already cleared the
nav everywhere. The one real gap found and fixed: `scrollIntoView`
(`block: 'end'`) used to land the wizard Next button **61.7px under the
nav**; after `scroll-padding-bottom` it lands **+18.3px above** it.
Caveat: the Tailwind/Lightning build silently drops the `env()` calc
version of that rule, so it ships as a fallback pair (plain 80px first,
calc second); computed style confirms 80px in headless. On a real phone
the calc should win when kept; if the build drops it there too, the 80px
fallback still covers a ~62px nav. Re-check on a real device.

**0px horizontal overflow on every probed page at 390×844 and 1280×900.**

## Fix the leftovers (2026-11-30)

The user approved fixing the three open items above. All three are done;
proof in `ux-proof/fix-leftovers/` (per-fix folders). Proposals from the
same round live in `docs/PROPOSED-UPDATES.md` — not built, awaiting the
user's approval.

### 1. Learning-loop pacing dump — collapsed groups
- `app/(panel)/analytics/page.tsx` + new `components/PacingGroups.tsx`:
  `pacingRows()` (one flat row per key) replaced by `pacingGroups()` —
  34 groups, one per niche / top-level key, all **collapsed by default**
  with a summary line (`animals · 6 keys`) + chevron; tap expands to the
  real key/value rows. Header shows `34 groups · N expanded` plus
  **Expand all / Collapse all**. "Pacing (read-only)" heading and the
  `/pacing` link untouched; all 204 key/value rows reachable.
- Measured (`documentElement.scrollHeight`, Learning-loop tab):
  mobile 390×844 **4,777px → 2,765px** (one group expanded: 2,898px);
  desktop 1280×900 2,594px → 2,510px (desktop shrinks less — the
  collapsed 34-group list is still ~1,500px; a scrollable max-height on
  the list is the next step if desktop needs to be shorter too).
- 0px horizontal overflow in every state; `tsc` clean.

### 2. Sessions & activity — pagination + demo-data prune
- `app/(panel)/account/page.tsx` only, existing `GET /account/sessions`
  reused (already newest-first): **20 other sessions per page**, Prev/Next
  + "Page X of Y · N other sessions"; **current session pinned at the
  top**, out of the paged list, so it stays visible on every page. Revoke
  unchanged (`DELETE /account/sessions/:id`); page index clamps if a
  revoke empties the last page.
- Measured (Sessions & activity tab): mobile **16,907px → 3,509px**
  (21 rows: 1 pinned + 20); desktop 10,481px → 2,418px. After the prune:
  3,481px mobile, 2,418px desktop. Page 2 verified to show different
  sessions, zero overlap; revoke on page 2 verified live.
- Demo-data prune (dev DB only, user id 1; backup
  `agentic_dev.db.pre-prune-20261130` taken first; `PRAGMA
  integrity_check` ok, `foreign_key_check` empty): **122 sessions deleted**
  (142 → 20 newest); **15 probe posts deleted** (#4–#9–#18 — #4 was
  outside the enumerated range but byte-identical probe text to #6, so
  deleted under the content-match rule; restorable from the backup);
  **15 probe agents deleted** ("Wizard Agent Probe" ×8, "Wizard Probe*"
  ×6, "UX Final Check") + 7 dependent `agent_pages` rows. Left alone:
  posts #1–#3 (real Moon/space content on agent 1), agent #1
  Phase1Test, 3 `caption_jobs` with NULL `agent_id` (unrelated).
  Note: the session count grows ~1 per login, so it creeps back up
  until logins stop — pagination handles it; not a defect in the prune.
- 0px horizontal overflow; `tsc` clean.

### 3. Engagement — tabbed (Queue / Create / Bulk)
- New `app/(panel)/engagement/EngagementTabs.tsx` + regrouped
  `app/(panel)/engagement/page.tsx`: tablist pills, all three panels
  mounted-but-hidden (typed input survives switches), `?tab=` deep-links
  via `history.replaceState` (invalid → Queue). All fetches, all 8 server
  actions, every form/button/API call byte-identical — only regrouped.
  One copy tweak: empty-queue text "Add one on the left" → "Add one
  from the Create tab".
- Measured (whole page): mobile **1,786px → 905 / 1,103 / 1,244px**
  (Queue / Create / Bulk); desktop 1,350px → 900 / 900 / 976px.
  36/36 Playwright checks at both sizes; 0px horizontal overflow;
  `tsc` clean. Form submission not clicked live (would create real
  probe tasks) — behaviour unchanged by construction.

## Verification

- **Full backend suite: 570 tests, OK, in 1449.7s** (log
  `/tmp/ux-one-walkthrough-suite.log`, zero failures/errors). First run
  was killed by a mid-job VM restart; count is from the restarted run.
  Kokoro stayed up for the whole run — no Kokoro errors at all.
- **`npx tsc --noEmit`: clean** (all three areas).
- Playwright, 390×844 and 1280×900, demo@local, localhost:3000:
  - Studio: **25/25 checks at each size** — one flow per tab, wizard
    state (typed text + step) survives tab switches, Manual type flow
    end-to-end with drafts saved (#15–#18), AI Studio 3 steps render,
    fal.ai Render select present, `?post=` opens the right post, invalid
    `?tab=` falls back to Saved.
  - Editors: **45/46 checks** — each tab shows exactly one section;
    template toggle and schedule frequency saved, reloaded, confirmed
    persisted, then restored; screenshot draft survives sub-tab and
    top-level switches; agent edits survive mid-edit tab switches, save,
    persist after reload. The 1 miss was probe timing under CPU
    contention (save had succeeded; confirmed on re-check).
  - Dashboards: each Analytics/Account tab shows exactly its one
    section; Account save end-to-end ("Account preferences saved.");
    typed input survives tab switches; clearance table above.
- Screenshots in `ux-proof/one-walkthrough/` — `studio/` (before/after,
  per-tab, mobile + desktop), `editors/` (18 shots, mobile + desktop),
  `dashboards/` (before/after bottom shots for 9 pages × 2 sizes,
  per-tab shots, clearance measurements JSON).

## Honest notes / open items

- **No before-screenshots for the editors area**: code was changed before
  probing, and the working tree held other agents' uncommitted changes,
  so stashing to recapture the stacked layout was unsafe. Before-state
  there comes from the audit, not screenshots. (Studio and dashboards
  have real before-shots.)
- **Resolved 2026-11-30 (see §"Fix the leftovers" above):** Learning-loop
  pacing dump (collapsed groups), Sessions & activity length (pagination
  + probe prune), probe records in the demo account (deleted; backup
  `agentic_dev.db.pre-prune-20261130`), Engagement tabbing
  (Queue / Create / Bulk).
- **VM restarted mid-job twice** (~07:20 UTC and during the Studio job):
  /tmp wiped, all services died, first suite run's log lost. Services
  restarted, suite restarted from scratch, probes re-run clean. Nothing
  in the repo was lost.
- **Not verified on a real phone:** safe-area behaviour (headless
  safe-area is 0) and the `scroll-padding-bottom` calc vs its 80px
  fallback on a notched device. AI generation / AI video / publish still
  not verifiable live without keys (unchanged).
- Further updates are proposed, not built, in
  `docs/PROPOSED-UPDATES.md` — background-job AI-video render, global
  caption default to `hormozi_observed` (needs user confirmation),
  live public-URL screenshot check, comedy wordless variant.
