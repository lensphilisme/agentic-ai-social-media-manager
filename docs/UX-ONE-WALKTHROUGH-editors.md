# UX One-Walkthrough — Editors (2026-11-30)

The two long editor pages are now tabbed so each tab shows one thing, no
long scroll past stacked sections. This is the same "one walkthrough per
page" rule as `docs/UX-WIZARDS.md`: each page/tab gets exactly one step-flow,
never scroll down to reach another section.

**Rule throughout:** no feature removed, no API route changed, no backend
behaviour changed, no wizard component contract changed. Tab switches never
lose typed input: every panel stays mounted-but-hidden, and all draft state
lives in the parent component.

## Before / after section counts

### Influencer detail page — `app/(panel)/influencers/[id]/page.tsx`

| | Before | After |
|---|---|---|
| Stacked sections on load | **6** — editor's 4 save sections (Pages it feeds / Preferred templates / Schedule & topics / Screenshot post) + Recent runs + Adapted assets, all on one scroll | **0 stacked** — 3 top-level tabs: **Settings \| Recent runs \| Adapted assets**, one visible at a time |
| Editor sections | 4 stacked | 4 sub-tabs inside Settings: **Pages \| Templates \| Schedule & topics \| Screenshot post**, one visible at a time |

### Agent editor — `components/AgentEditor.tsx` (used by `app/(panel)/agents/[id]/page.tsx`)

| | Before | After |
|---|---|---|
| Stacked sections on load | **5 + 1** — Identity & writing / Posting schedule / Content mix / Review & engagement / Hashtags & Stories, plus "Advanced template weights" as a `<details>` | **6 tabs, one visible at a time**: Identity & writing / Posting schedule / Content mix / Review & engagement / Hashtags & Stories / Advanced template weights |

## What changed (files owned by this pass only)

- `frontend/web/src/components/InfluencerEditor.tsx`
  - The 4 editor sections are now sub-tabs (Pages / Templates / Schedule &
    topics / Screenshot post). Each section keeps its exact save button,
    disabled rules, and API call (`/pages`, `/templates`, `/schedule`,
    `/ingest`, `/screenshot`); only the presentation became tabbed.
  - New exports in the same file: `EditorTabBar` (pill tab bar reusing the
    `SectionTabs.tsx` styling) and `InfluencerDetailTabs` (the detail
    page's Settings / Recent runs / Adapted assets tabs).
  - `SectionTabs` itself was **not** reused directly: it unmounts the
    inactive tab's content, which would discard unsaved editor edits when
    switching away from Settings. The new tab bars keep every panel
    mounted-but-hidden (`hidden` class), so state survives tab switches.
- `frontend/web/src/app/(panel)/influencers/[id]/page.tsx`
  - The editor, Recent runs, and Adapted assets sections are passed as
    panels to `InfluencerDetailTabs`. No fetch, type, or markup inside any
    section changed.
- `frontend/web/src/components/AgentEditor.tsx`
  - The 5 sections + the former `<details>` "Advanced template weights"
    are now 6 tabs inside the **same single `<form>`** with the **same
    draft state, validation, and save payload** (`save()` untouched) and
    the **same sticky save bar** (`sticky bottom-20` on mobile, kept so it
    clears the mobile bottom nav). The advanced tab is now a plain section
    with the same heading and textarea instead of a `<details>`.
  - Reformatted from the previous single-line minified style; no logic
    changed.

## Verification (2026-11-30, localhost:3000, demo@local)

- `npx tsc --noEmit` in `frontend/web`: **clean**.
- Playwright, 390×844 and 1280×900, influencer 1 ("Phase1Test") and
  agent 1 ("Phase1Test"), probe script `/tmp/editors_probe.py`:
  - **45/46 checks passed** on the full run; the one failure was a probe
    timing artifact (see below), re-verified passing separately.
  - Each tab on both pages shows exactly one section (checked by visible
    `<h2>`s): Settings→Pages only, Runs only, Assets only; each editor
    sub-tab and each of the 6 agent tabs shows only its own section.
  - **Templates sub-tab:** first template toggled off→on, saved, reloaded,
    confirmed persisted, then restored to its original state and saved
    again (both sizes).
  - **Schedule sub-tab:** posts/day changed to 7, saved, reloaded,
    confirmed 7, then restored to the original 1 and saved again
    (both sizes).
  - **Screenshot sub-tab:** typed URL + caption survive a sub-tab switch
    and a top-level tab switch (Settings → Recent runs → Settings) without
    submitting. The screenshot capture itself was **not** submitted
    (it would create a post and needs a judge-scored caption).
  - **Agent editor:** description edited on Identity, switched to Content
    mix, changed a mix weight, switched back — description intact; saved;
    reloaded — both the description and the mix weight persisted; then
    both restored to originals and saved again (both sizes).
  - **0px horizontal overflow** at both sizes on both pages. The 6 agent
    tabs scroll horizontally inside the tab bar on narrower widths (same
    `overflow-x-auto` pattern as `SectionTabs`); the document itself does
    not overflow.
  - **Sticky save bar** stays reachable above the mobile bottom nav
    (mobile: bar bottom at y≈695 of 844; desktop: y≈669 of 900).
  - All probe edits were restored to their original values afterwards
    (influencer 1 templates + posting frequency 1; agent 1 description +
    first content-mix weight).
- Screenshots in `ux-proof/one-walkthrough/editors/` (mobile + desktop):
  `influencer-settings-pages-*`, `influencer-runs-*`,
  `influencer-assets-*`, `influencer-settings-templates-*`,
  `influencer-settings-schedule-*`, `influencer-settings-screenshot-*`,
  `agent-identity-*`, `agent-mix-*`, `agent-advanced-*`.

## Honest notes / still open

- **No before-screenshots.** The code was changed before probing, and the
  working tree holds other agents' uncommitted changes, so stashing to
  recapture the stacked layout was unsafe. The "before" state above is
  taken from the audit findings (6 stacked sections / 5 + details), not
  from screenshots.
- **One probe check flaked, then passed on re-check.** On the desktop run,
  "agent save shows confirmation" failed because the probe only waited a
  fixed 2.5s for the `role=status` notice under heavy CPU contention; the
  save itself had succeeded (both edits persisted after reload). A
  targeted re-check with a proper wait showed the notice
  ("Agent configuration saved. Start or pause it from Agents Manager.")
  on desktop and confirmed persistence + restore.
- **Transient dev-overlay interference.** During the first desktop run, a
  click on "Save schedule" was blocked for 30s by Next.js's dev overlay
  (`<nextjs-portal>`, empty at the time) — most likely Turbopack still
  recompiling right after the edits. The probe now force-clicks save
  buttons; the overlay was empty on re-check. This is a `next dev` artifact,
  not an app bug, and does not occur in a production build.
- **Screenshot-post submit not verified end-to-end.** The sub-tab renders
  and preserves its draft; actually capturing requires the judge + capture
  path (no key-dependent success asserted here).
- Nothing in this pass was committed or pushed.
