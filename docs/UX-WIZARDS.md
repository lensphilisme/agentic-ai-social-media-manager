# UX Wizards — guided step-by-step workflow (2026-11-30)

The whole app used to be long scrolling pages: every create-form stacked
all of its sections at once, and Studio stacked every mode on one screen.
Nobody could tell where they were, how much was left, or what to do next.
This pass converts every flow into a guided wizard and gives every
dashboard-style page a sense of place.

**Rule throughout:** no feature removed, no API route changed, no backend
behaviour changed. Wizard state lives in the parent component, so Back
never loses what the user typed. One clear primary action per step.

## Shared chrome — `frontend/web/src/components/Wizard.tsx`

- `WizardProgress` — "Step X of Y — label", a % bar, and numbered step
  pills. Reached steps are clickable; future steps are not.
- `WizardNav` — Back / Next in normal flow at the bottom of the step.
  Deliberately NOT a floating bar: a bottom-sticky bar floats over the
  form while scrolling and covers fields (that exact bug was fixed in P4).
- `WizardDone` — completion state (check, title, message, actions).

## Wizards built

### Create influencer — `components/InfluencerForm.tsx` (5 steps)
1. Identity — name, handle, adjectives, description, posts/day
2. Niche — niche-bank search + list + custom-niche toggle (logic untouched)
3. Pages — page checkboxes
4. Templates — preferred-template checkboxes
5. Review & create — read-only summary + Create button
Validation in-step: name required on step 1, ≥1 page on step 3.
Success still routes to `/influencers/{id}`.

### Agent builder — `app/(panel)/agents/new/page.tsx` (6 steps)
1. Basics — copy-from-agent, name, description, page, personality, tone,
   writing style, instructions (+ Notes as a hint box, step 1 only)
2. Content — quote-template checkboxes, content-mix weights
3. Stories & hashtags — stories box, hashtags box
4. Schedule & engagement — frequency, auto-reply, schedule, engagement style
5. Safety & topics — safety+approval, engagement settings, seed topics + RSS
6. Review & create — summary + Create Agent
Every field and the exact `submit()` payload are preserved.

### Manual Studio — `app/(panel)/studio/ManualStudio.tsx`
Step 1 **Setup** (influencer + pages + schedule time, shared by all modes),
step 2 **What to make** (8 mode cards), then per-mode steps
(mode step resets on mode change; typed input is kept):
- Type a post (5 total): Write → Style → Review & publish → Done
- Prompt → draft / Link → post (5): Input → Review draft → Decide → Done.
  Next from Input is disabled until a draft exists (generate-first gate).
- AI video (5): Prompt/link → Template (thumbnail grid, picker and
  `/manual/ai-video` call untouched) → Generate & result → Done
- Long video → shorts (4): Source → Run & clips
- Carousel (6): Topic & style → Ideas → Draft & review → Publish → Done
- Screenshot repost (5): URL & caption → Capture & review → Publish → Done
- Comment keywords (3): single step — list + edit + add, unchanged
Completion states offer "Make something else" (back to step 2).
The old 320px sidebar is gone; the wizard is one centered `max-w-3xl`
column. The shared done banner no longer duplicates the completion text
(`complete()` sets only the completion state).

### AI Studio (generate) — `app/(panel)/studio/StudioClient.tsx` (3 steps)
1. Generate — agent, page, content type, topic, Generate (+ Generate Image
   when a media suggestion exists; JobNotice on this step)
2. Review & media — editable draft, share-to-story, schedule, media
   preview + template select + Render, image text/attribution/background,
   raw-output JSON
3. Publish & done — summary + Save draft / Schedule / Publish now;
   created post renders as the completion state with "Create another"
   (returns to step 1 keeping the agent). Step-1 Next is allowed without
   a generated draft so typing your own draft on step 2 still works.
   The unsaved-draft `beforeunload` warning is kept.

## Pages that are not flows — sense of place instead of steps

- **Templates** (`app/(panel)/templates/page.tsx`) — one family at a time
  via `components/SectionTabs.tsx`: Video templates (7) / Carousel family
  (9 slides) / Quote templates (22). Previously all three sections stacked
  into one endless scroll.
- **Topics** (`app/(panel)/topics/topicsClient.tsx`) — the left panel is
  tabbed (Seed topics / RSS feed / Sources), and every table cell now
  carries `data-label`, so the mobile card view (built into
  `globals.css`) actually labels each value. Previously the mobile cards
  showed values with no labels.
- **Analytics** (`app/(panel)/analytics/page.tsx`) — sticky section nav
  (Overview / Engagement / Top posts / Learning loop) with anchor ids,
  and `data-label`s on both tables for the mobile card view.
- **Connect a page** (`app/(panel)/pages/connect/page.tsx`) — 3-step
  progress indicator for the discover flow (Paste token → Pick pages →
  Connect), driven by state.
- **Login** — single centered card, unchanged (already focused).
- **Dashboard** — unchanged; its 4-step Get Started cards already guide.
- **Influencer detail editor** — four independent save sections, unchanged
  (settings, not a flow). **Saved content (PostWorkspace)** — already
  tabbed (Drafts / Review / Scheduled / Published / Needs attention /
  Canceled), unchanged.

## Bugs found and fixed along the way

1. **Influencer create could never succeed** (pre-existing, blocking):
   the form's POST omitted `user_id`, which `InfluencerCreateRequest`
   requires — the backend 422'd. Fixed in `InfluencerForm.tsx` only by
   adding `user_id: 1` (the same placeholder the agent builder already
   uses). Without it, no influencer could ever be created from the UI.
2. **Duplicate "Hashtags Strategy" field** in the agent builder
   (pre-existing): a select (light/medium/heavy) AND a free-text input
   with the same label bound to the same state. The free-text duplicate
   is deleted; the select remains.
3. **Mobile table cards had no labels** (Topics, Analytics): `td`s lacked
   `data-label`, which the mobile CSS relies on. Added.
4. **Done banner duplicated the completion message** in Manual Studio:
   `complete()` set both; now it sets only the completion state.
5. **Templates page stacked three galleries** into one scroll; now tabbed.

## Verification (2026-11-30, localhost:3000, demo@local)

- `npx tsc --noEmit` in `frontend/web`: **clean**.
- Backend suite (recorded): full run **570 tests in ~880s, 2 errors** —
  both were Kokoro TTS being unreachable during the run (captured error:
  `RuntimeError: Could not reach Kokoro TTS at http://127.0.0.1:8880:
  [Errno 111] Connection refused`; Kokoro had died after the VM restart
  and was restarted). Re-run of all 5 Kokoro-dependent modules with
  Kokoro up: **111 tests, OK (skipped=3)**. A clean full-suite re-run
  was also started (log `/tmp/ux-suite-rerun.log`): at last check it
  stood at 412/570 with zero failures in the stream, still running
  slowly under CPU contention from several concurrent suite runs.
  The changes here are frontend-only (plus the one `user_id` payload
  field above), and no backend test covers them.
- Playwright, 390×844 and 1280×900, logged in as demo@local:
  - Influencer wizard: all 5 steps, Back preserves input, empty-name
    and no-page Next both block in-step, creation confirmed live —
    "UX Final Check" created as id 16, detail page `/influencers/16`
    renders it. (Under heavy concurrent backend load the POST is slow
    and the redirect takes seconds; uncontended it lands in ~10s.
    Creation itself never failed.)
  - Agent wizard: 44/44 probe checks; 8 probe agents created
    ("Wizard Agent Probe", ids 2, 3, 5, 6, 9, 10, 12, 13), all paused,
    landing on `/agents`.
  - Manual Studio type flow: Setup → What to make → Write → Style →
    Review → Save draft; Back kept typed text exactly; drafts #6
    (mobile) and #7 (desktop) saved and found in Saved content after
    reload. 0px horizontal overflow at both sizes.
  - Prompt → draft without an LLM key: clean in-step error
    ("No AI providers configured…"), Next stays disabled, no UI break.
  - AI-generate wizard: walked to step 3; generation fails cleanly
    without a key ("Generation failed (RuntimeError)…").
- Screenshots in `ux-proof/` (mobile + desktop): influencer steps 1–5
  and created detail; agent steps 1–5, review, created; studio setup,
  type review/done, prompt error, AI generate/review/publish; templates
  video/carousel/quote tabs; topics; analytics; connect. Probe script:
  `ux-proof/my_pages_shots.py`.

## Open items

- **Probe records in the demo account** (clearly labeled, not deleted):
  6 influencers "Wizard Probe*" (ids 4, 7, 8, 11, 14, 15) + "UX Final
  Check" (id 16); 8 agents "Wizard Agent Probe" (ids 2, 3, 5, 6, 9, 10,
  12, 13); typed drafts #5–#8 ("Wizard probe post…"). Delete them when
  the demo data is next reset.
- **Not verifiable live without keys:** prompt/link draft generation
  success, AI video generation, carousel drafting, screenshot capture,
  StudioClient publish / "Create another", shorts pipeline run,
  keywords add/edit end-to-end. Their wizard steps render; the
  underlying calls fail cleanly with the no-key error.
- The video-thumbnail card for Science Documentary on the Templates page
  is mostly empty navy — that is the real frame from its test render,
  not a layout bug.
- A VM restart during this job wiped /tmp and stopped all three local
  services; backend, frontend and Kokoro were restarted (backend
  `/health` ok, Kokoro `{"ok":true,"loaded":false}`) and one studio
  subagent died on the restart drain and was re-dispatched.
